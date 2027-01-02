# -*- coding: utf-8 -*-
"""Git 地图的数据结构、校验、归一化与读写。

地图文件放在 ``memory_run/content/maps/*.json``，1.20 第一层契约见
Issue #128。地图里的“节点”叫 commit，避免和战斗引用图的 node 混淆。

本模块只依赖标准库，不 import battle / ui / run。
"""
import copy
import json
from pathlib import Path

SCHEMA_VERSION = 2

MAP_DIR = Path(__file__).resolve().parent / "maps"

LANES = ("L1", "L2", "L3")
NODE_TYPES = ("start", "battle", "event", "shop", "reward",
              "punishment", "boss", "guardian")
LINK_KINDS = ("path", "rung")
LAYER_IDS = ("runtime", "application", "kernel")

START_RANK = 0
GUARDIAN_RANK = 10
# 扩容地图（两层 × 5 张 × 30 节点）用 ``columns`` 声明显式列数：
# 旧 25 节点地图没有该字段，继续沿用 rank 0..10；扩容地图 15 列即 rank 0..14。
EXPANDED_COLUMNS = 15
MAX_COLUMNS = 24
# 1.20：每条路线恰好经过 2 个区 Boss（guardian 单独计）。
MIN_BOSS_PER_PATH = 2
MAX_BOSS_PER_PATH = 2
PLACEHOLDER = "placeholder"


class MapError(ValueError):
    """地图数据或地图文件不合法。"""


# ---------------------------------------------------------------- 工具
def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_text(v):
    return isinstance(v, str) and bool(v.strip())


def lane_index(lanes, lane):
    """返回 lane 在顺序表中的下标；不存在返回 -1。"""
    try:
        return list(lanes).index(lane)
    except ValueError:
        return -1


def map_path(map_id):
    """``<MAP_DIR>/<id>.json``；id 里不安全的字符会被替换。"""
    text = str(map_id).strip()
    cleaned = "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                      for ch in text).strip("_")
    return MAP_DIR / ((cleaned or "map") + ".json")


def _normalize_id(value):
    return str(value).strip() if isinstance(value, str) else ""


# ---------------------------------------------------------------- 校验
def validate_map(data):
    """校验地图数据，返回错误列表；空列表表示合法。"""
    errors = []

    if not isinstance(data, dict):
        return ["地图必须是 JSON 对象（dict）"]

    if data.get("schema", SCHEMA_VERSION) != SCHEMA_VERSION:
        errors.append("schema 必须是 %d" % SCHEMA_VERSION)

    if not _is_text(data.get("id")):
        errors.append("id 必须是非空字符串")
    if not _is_text(data.get("title")):
        errors.append("title 必须是非空字符串")
    if data.get("layer") not in LAYER_IDS:
        errors.append("layer 必须是 %s" % ", ".join(LAYER_IDS))

    lanes = data.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        errors.append("lanes 必须是非空数组")
        lanes = []
    else:
        seen_lanes = set()
        for i, lane in enumerate(lanes):
            if not _is_text(lane):
                errors.append("lanes[%d] 必须是非空字符串" % i)
            elif lane in seen_lanes:
                errors.append("lane 重复: %s" % lane)
            else:
                seen_lanes.add(lane)

    max_rank = GUARDIAN_RANK
    columns = data.get("columns")
    if columns is not None:
        if not _is_int(columns) or columns < 2 or columns > MAX_COLUMNS:
            errors.append("columns 必须是 2..%d 的整数" % MAX_COLUMNS)
        else:
            max_rank = columns - 1

    # ------------------------------------------------------------ commits
    commits = data.get("commits")
    by_id = {}
    start_id = None
    guardian_id = None
    if not isinstance(commits, list) or not commits:
        errors.append("commits 必须是非空数组")
        commits = []
    else:
        for i, spec in enumerate(commits):
            where = "commits[%d]" % i
            if not isinstance(spec, dict):
                errors.append("%s 必须是对象" % where)
                continue

            cid = spec.get("id")
            if not _is_text(cid):
                errors.append("%s.id 必须是非空字符串" % where)
                continue
            cid = cid.strip()
            if cid in by_id:
                errors.append("commit id 重复: %s" % cid)
                continue
            by_id[cid] = spec

            ctype = spec.get("type")
            if ctype not in NODE_TYPES:
                errors.append("%s.type 非法: %r（允许 %s）"
                              % (where, ctype, ", ".join(NODE_TYPES)))

            lane = spec.get("lane")
            if lane not in lanes:
                errors.append("%s.lane 非法: %r" % (where, lane))

            rank = spec.get("rank")
            if not _is_int(rank) or rank < START_RANK or rank > max_rank:
                errors.append("%s.rank 必须是 %d..%d 的整数"
                              % (where, START_RANK, max_rank))

            status = spec.get("status")
            if status is not None and status != PLACEHOLDER:
                errors.append("%s.status 只允许 %r" % (where, PLACEHOLDER))

            if ctype == "start":
                if start_id is not None:
                    errors.append("只能有一个 start")
                start_id = cid
                if rank != START_RANK:
                    errors.append("start 的 rank 必须是 %d" % START_RANK)
            elif ctype == "guardian":
                if guardian_id is not None:
                    errors.append("只能有一个 guardian")
                guardian_id = cid
                if rank != max_rank:
                    errors.append("guardian 的 rank 必须是 %d" % max_rank)

            if status != PLACEHOLDER:
                if ctype == "battle" and not _is_text(spec.get("level")):
                    errors.append("%s.level 必须是非空字符串" % where)
                elif ctype == "event" and not _is_text(spec.get("event")):
                    errors.append("%s.event 必须是非空字符串" % where)
                elif ctype == "shop" and not _is_text(spec.get("pool")):
                    errors.append("%s.pool 必须是非空字符串" % where)
                elif ctype == "reward" and not _is_text(spec.get("reward")):
                    errors.append("%s.reward 必须是非空字符串" % where)
                elif ctype in ("boss", "guardian"):
                    if not _is_text(spec.get("boss")):
                        errors.append("%s.boss 必须是非空字符串" % where)
                    if not _is_text(spec.get("buff_pool")):
                        errors.append("%s.buff_pool 必须是非空字符串" % where)

        if start_id is None:
            errors.append("缺少 start commit")
        if guardian_id is None:
            errors.append("缺少 guardian commit")

        declared_start = data.get("start")
        if declared_start is not None and declared_start != start_id:
            errors.append("start 字段与 start commit 不一致")
        declared_guardian = data.get("guardian")
        if declared_guardian is not None and declared_guardian != guardian_id:
            errors.append("guardian 字段与 guardian commit 不一致")

    # ------------------------------------------------------------ links
    links = data.get("links")
    if not isinstance(links, list):
        errors.append("links 必须是数组")
        links = []

    incoming = {cid: 0 for cid in by_id}
    outgoing = {cid: 0 for cid in by_id}
    pairs = set()
    for i, link in enumerate(links):
        where = "links[%d]" % i
        if not isinstance(link, dict):
            errors.append("%s 必须是对象" % where)
            continue

        a = link.get("from")
        b = link.get("to")
        kind = link.get("kind")
        if not _is_text(a) or not _is_text(b):
            errors.append("%s 的 from/to 必须是非空字符串" % where)
            continue
        if a not in by_id or b not in by_id:
            missing = [x for x in (a, b) if x not in by_id]
            errors.append("%s 的端点不存在: %s" % (where, ", ".join(missing)))
            continue
        if a == b:
            errors.append("%s 不能是自环（%s）" % (where, a))
            continue

        if kind not in LINK_KINDS:
            errors.append("%s.kind 必须是 path 或 rung" % where)
            continue

        pair = (a, b, kind)
        if pair in pairs:
            errors.append("%s 是重复连接（%s -> %s, %s）"
                          % (where, a, b, kind))
            continue
        pairs.add(pair)

        spec_a, spec_b = by_id[a], by_id[b]
        if kind == "path":
            if spec_a.get("rank") + 1 != spec_b.get("rank"):
                errors.append("%s 的 path 必须是 rank +1" % where)
        else:  # rung
            if spec_a.get("rank") != spec_b.get("rank"):
                errors.append("%s 的 rung 必须位于同一 rank" % where)
            ia = lane_index(lanes, spec_a.get("lane"))
            ib = lane_index(lanes, spec_b.get("lane"))
            if ia < 0 or ib < 0 or abs(ia - ib) != 1:
                errors.append("%s 的 rung 只能连接相邻 lane" % where)

        outgoing[a] = outgoing.get(a, 0) + 1
        incoming[b] = incoming.get(b, 0) + 1

    for cid in by_id:
        if cid == start_id:
            if incoming.get(cid, 0):
                errors.append("start 不能有入边: %s" % cid)
        elif incoming.get(cid, 0) == 0:
            errors.append("commit 缺少入边: %s" % cid)

        if cid == guardian_id:
            if outgoing.get(cid, 0):
                errors.append("guardian 不能有出边: %s" % cid)
        elif outgoing.get(cid, 0) == 0:
            errors.append("commit 缺少出边: %s" % cid)

    if not errors:
        errors.extend(_validate_graph(by_id, links, lanes,
                                      start_id, guardian_id,
                                      skip_boss_count=bool(data.get("tutorial"))))

    return errors


# ---------------------------------------------------------------- 图
def _adjacency(by_id, links):
    """返回 (向前边, 无向边)。path 有向；rung 双向。"""
    forward = {cid: [] for cid in by_id}
    lateral = {cid: [] for cid in by_id}
    for link in links:
        a, b, kind = link["from"], link["to"], link["kind"]
        if kind == "path":
            forward[a].append(b)
        else:
            lateral[a].append(b)
            lateral[b].append(a)
    return forward, lateral


def _reachable(by_id, forward, lateral, start):
    seen = {start}
    stack = [start]
    while stack:
        cid = stack.pop()
        for nxt in forward[cid] + lateral[cid]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def _reaches_guardian(by_id, forward, lateral, guardian):
    seen = {guardian}
    stack = [guardian]
    while stack:
        cid = stack.pop()
        parents = [a for a, targets in forward.items() if cid in targets]
        for prev in parents + lateral[cid]:
            if prev not in seen:
                seen.add(prev)
                stack.append(prev)
    return seen


def _boss_counts(by_id, forward, lateral, start, guardian, limit=200000):
    """枚举 start→guardian 的简单路径，返回经过的 boss 数量集合。"""
    counts = set()
    stack = [(start, frozenset((start,)),
              1 if by_id[start]["type"] == "boss" else 0)]
    visited = 0
    while stack:
        cid, seen, amount = stack.pop()
        if cid == guardian:
            counts.add(amount)
            continue
        for nxt in forward[cid] + lateral[cid]:
            if nxt in seen:
                continue
            visited += 1
            if visited > limit:
                return None
            extra = 1 if by_id[nxt]["type"] == "boss" else 0
            stack.append((nxt, seen | {nxt}, amount + extra))
    return counts


def _validate_graph(by_id, links, lanes, start_id, guardian_id, skip_boss_count=False):
    errors = []
    forward, lateral = _adjacency(by_id, links)

    reached = _reachable(by_id, forward, lateral, start_id)
    for cid in by_id:
        if cid not in reached:
            errors.append("commit 从 start 不可达: %s" % cid)

    back = _reaches_guardian(by_id, forward, lateral, guardian_id)
    for cid in by_id:
        if cid not in back:
            errors.append("commit 无法到达 guardian: %s" % cid)

    if not skip_boss_count:
        counts = _boss_counts(by_id, forward, lateral, start_id, guardian_id)
        if counts is None:
            errors.append("路线数量过多，无法校验 Boss 数量")
        elif not counts:
            errors.append("无法计算 guardian 的 Boss 数量")
        else:
            for amount in sorted(counts):
                if amount < MIN_BOSS_PER_PATH:
                    errors.append("存在只经过 %d 个区 Boss 的路线" % amount)
                if amount > MAX_BOSS_PER_PATH:
                    errors.append("存在经过 %d 个区 Boss 的路线" % amount)

    return errors


# ---------------------------------------------------------------- 归一化
def normalize_map(data):
    """整理成统一形状；非法输入由 :func:`validate_map` 负责。"""
    if not isinstance(data, dict):
        raise MapError("地图必须是 JSON 对象（dict）")

    out = copy.deepcopy(data)
    out["schema"] = SCHEMA_VERSION
    out["id"] = _normalize_id(out.get("id")) or "map"
    out["title"] = _normalize_id(out.get("title")) or out["id"].upper()
    out["layer"] = (out.get("layer")
                    if out.get("layer") in LAYER_IDS else "runtime")

    lanes = out.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        lanes = list(LANES)
    out["lanes"] = [str(lane).strip() for lane in lanes if _is_text(lane)]

    commits = []
    start_id = None
    guardian_id = None
    for i, spec in enumerate(out.get("commits")
                              if isinstance(out.get("commits"), list) else []):
        if not isinstance(spec, dict):
            continue
        commit = copy.deepcopy(spec)
        commit["id"] = _normalize_id(commit.get("id")) or "commit_%d" % (i + 1)
        commit["type"] = str(commit.get("type") or "").strip().lower()
        commit["lane"] = str(commit.get("lane") or "").strip()
        rank = commit.get("rank", START_RANK)
        commit["rank"] = int(rank) if _is_int(rank) else START_RANK
        status = commit.get("status")
        if isinstance(status, str) and status.strip().lower() == PLACEHOLDER:
            commit["status"] = PLACEHOLDER
        else:
            commit.pop("status", None)
        if commit["type"] == "start":
            start_id = commit["id"]
        elif commit["type"] == "guardian":
            guardian_id = commit["id"]
        commits.append(commit)
    out["commits"] = commits
    if start_id is not None:
        out["start"] = start_id
    if guardian_id is not None:
        out["guardian"] = guardian_id

    links = []
    for link in (out.get("links") if isinstance(out.get("links"), list) else []):
        if not isinstance(link, dict):
            continue
        a = _normalize_id(link.get("from"))
        b = _normalize_id(link.get("to"))
        kind = str(link.get("kind") or "").strip().lower()
        if not a or not b or kind not in LINK_KINDS:
            continue
        links.append({"from": a, "to": b, "kind": kind})
    out["links"] = links

    return out


# ---------------------------------------------------------------- 读写
def load_map_file(path):
    """读取并校验单个地图文件，返回归一化后的数据。"""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MapError("%s: 读取失败: %s" % (path.name, exc))

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MapError("%s: JSON 解析失败: %s" % (path.name, exc))

    errors = validate_map(data)
    if errors:
        raise MapError("%s: %s" % (path.name, "；".join(errors)))
    return normalize_map(data)


def load_maps(folder=None):
    """读取目录下全部 ``*.json``，按 id 排序。"""
    folder = Path(folder) if folder is not None else MAP_DIR
    if not folder.is_dir():
        return []
    maps = []
    for path in sorted(folder.glob("*.json")):
        maps.append(load_map_file(path))
    maps.sort(key=lambda item: str(item.get("id", "")))
    return maps


def save_map(map_data, path=None):
    """校验后写入 JSON；校验失败抛 :class:`MapError` 且不落盘。"""
    errors = validate_map(map_data)
    if errors:
        raise MapError("；".join(errors))

    data = normalize_map(map_data)
    target = Path(path) if path is not None else map_path(data["id"])
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = target.with_name(target.name + ".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise MapError("写入失败: %s: %s" % (target, exc))
    return target
