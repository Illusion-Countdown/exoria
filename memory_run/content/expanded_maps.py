# -*- coding: utf-8 -*-
"""两层 × 5 张 30 节点扩容地图的运行时生成器。

设计定稿见 #290 / #308 / #321：第一层运行时层 5 张、第二层应用/运行时混合层 5 张，
每张固定 15 列、30 个节点（起点 1 + 内容槽 26 + 中途 Boss 2 + 守卫 1）。

- 骨架：``content/maps/expanded/layer{1,2}_<key>.json``（固定节点 / 连线 / 纵坐标）。
- 类型：每个 seed 在固定配额下随机分配，满足每条路线的战斗 3–5 等区间约束。
- 内容：事件 / 奖励从现有内容池按 seed 不放回抽取；战斗槽随机分配本层正式关卡池。
- 同 seed 同结果、局内固定；入口预览与正式地图、第二层均走本模块。

本模块只依赖标准库与 content_pools / map_schema，不 import battle / ui / run。
"""
import collections
import copy
import functools
import json
import math
import random
from pathlib import Path

from memory_run.content import content_pools
from memory_run.content.map_schema import MapError, PLACEHOLDER, SCHEMA_VERSION

EXPANDED_DIR = Path(__file__).resolve().parent / "maps" / "expanded"
COLUMNS = 15
TYPES = ("battle", "event", "shop", "reward")

# #290 2026-12-24 更新后的最新定稿配额（每张地图相同）。
LAYERS = {
    "runtime": {
        "keys": ("echo_gorge", "switchback", "fanout_coral", "twin_isles", "hollow_ring"),
        "names": ("回响裂谷", "盘山栈道", "扇出珊瑚", "双核浮岛", "环形空洞"),
        "quota": {"battle": 9, "event": 8, "shop": 4, "reward": 5},
        "ranges": {"battle": (3, 5), "event": (3, 5), "shop": (1, 2), "reward": (1, 3)},
        "levels": (
            "l1_01_c1l", "l1_02_c2l", "l1_03_c4u", "l1_04_c5u", "l1_05_c7l",
            "l1_06_c8l", "l1_07_c10l", "l1_08_c11l", "l1_09_c13l",
        ),
    },
    "application": {
        "keys": ("double_helix", "stack_ascent", "popup_pulse", "cache_hive", "dual_bus"),
        "names": ("双螺旋握手", "栈帧攀升", "弹窗脉冲", "缓存蜂巢", "双轨总线"),
        "quota": {"battle": 8, "event": 9, "shop": 5, "reward": 4},
        "ranges": {"battle": (3, 5), "event": (2, 5), "shop": (1, 3), "reward": (1, 3)},
        "levels": (
            "l2_01_c1l", "l2_02_c4u", "l2_03_c5l", "l2_04_c8u",
            "l2_05_c9u", "l2_06_c10u", "l2_07_c12u", "l2_08_c14l",
        ),
    },
}

# 退火搜索参数：按 seed 起跑，找到首个满足全部硬约束的布局即返回。
_RESTARTS = 4
_STEPS = 6000
_PENALTY = 100000
_FALLBACK_SEED = 20261226


def layer_info(layer):
    if layer not in LAYERS:
        raise MapError("未知地图层: %r" % (layer,))
    return LAYERS[layer]


def map_keys(layer="runtime"):
    return tuple(layer_info(layer)["keys"])


def map_name(layer, key):
    info = layer_info(layer)
    try:
        return info["names"][info["keys"].index(key)]
    except ValueError:
        raise MapError("未知扩容地图: %s/%s" % (layer, key))


def map_key_for_seed(seed, layer="runtime"):
    """同 seed 稳定选图：五张等概率轮换（seed % 5），与 UI 变体选图一致。"""
    keys = map_keys(layer)
    try:
        return keys[int(seed) % len(keys)]
    except (TypeError, ValueError):
        return keys[0]


def skeleton_path(layer, key):
    layer_info(layer)
    if key not in map_keys(layer):
        raise MapError("未知扩容地图: %s/%s" % (layer, key))
    return EXPANDED_DIR / ("%s_%s.json" % ("layer1" if layer == "runtime" else "layer2", key))


@functools.lru_cache(maxsize=32)
def _load_skeleton_cached(layer, key):
    path = skeleton_path(layer, key)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MapError("%s: 读取失败: %s" % (path.name, exc))
    except json.JSONDecodeError as exc:
        raise MapError("%s: JSON 解析失败: %s" % (path.name, exc))
    commits = data.get("commits") or []
    if len(commits) != 30 or data.get("columns") != COLUMNS:
        raise MapError("%s: 扩容骨架必须是 %d 列 30 节点" % (path.name, COLUMNS))
    return data


def load_skeleton(layer="runtime", key=None):
    """读取一张 30 节点运行时骨架（只读副本；调用方可自由修改）。"""
    if key is None:
        key = map_keys(layer)[0]
    return copy.deepcopy(_load_skeleton_cached(layer, key))


# ---------------------------------------------------------------- 路线 / 约束
@functools.lru_cache(maxsize=32)
def _layout_problem(layer, key):
    """预计算路线与交换影响的纯数据，供按 seed 的随机布局搜索使用。"""
    data = _load_skeleton_cached(layer, key)
    info = layer_info(layer)
    slots = tuple(c["id"] for c in data["commits"] if c.get("role") == "slot")
    rank_of = {c["id"]: c for c in data["commits"]}
    slot_index = {cid: i for i, cid in enumerate(slots)}
    forward = collections.defaultdict(list)
    for link in data["links"]:
        if link.get("kind") == "path":
            forward[link["from"]].append(link["to"])
    routes = []

    def dfs(cid, cur):
        if cid == data["guardian"]:
            picked = tuple(slot_index[x] for x in cur if x in slot_index)
            if picked:
                routes.append(picked)
            return
        for nxt in forward.get(cid, ()):
            cur.append(nxt)
            dfs(nxt, cur)
            cur.pop()

    dfs(data["start"], [])
    if not routes:
        raise MapError("%s: 无法枚举起点到守卫的路线" % key)
    slot_routes = [set() for _ in slots]
    for ri, route in enumerate(routes):
        for si in route:
            slot_routes[si].add(ri)
    symdiff = {}
    for i in range(len(slots)):
        for j in range(len(slots)):
            if i != j:
                symdiff[i * len(slots) + j] = (
                    tuple(sorted(slot_routes[i] - slot_routes[j])),
                    tuple(sorted(slot_routes[j] - slot_routes[i])),
                )
    first_rank = tuple(i for i, cid in enumerate(slots) if rank_of[cid].get("rank") == 1)
    bounds = tuple(info["ranges"][t] for t in TYPES)
    return {"slots": slots, "routes": tuple(routes), "symdiff": symdiff,
            "first_rank": first_rank, "bounds": bounds,
            "quota": dict(info["quota"])}


def _violation(count, low, high):
    if count < low:
        return low - count
    if count > high:
        return count - high
    return 0


def _anneal_layout(problem, seed):
    """带种子退火的随机类型布局；只接受使硬约束变好的交换，返回类型下标表或 None。"""
    slots = problem["slots"]
    routes = problem["routes"]
    symdiff = problem["symdiff"]
    bounds = problem["bounds"]
    first = problem["first_rank"]
    quota = problem["quota"]
    size = len(slots)
    route_count = len(routes)
    base = []
    for ti, name in enumerate(TYPES):
        base.extend([ti] * quota[name])
    if len(base) != size:
        raise MapError("类型配额之和 %d 与槽位数 %d 不一致" % (len(base), size))
    rng = random.Random(seed)
    indexes = tuple(range(size))
    for _restart in range(_RESTARTS):
        types = list(base)
        rng.shuffle(types)
        counts = [[0, 0, 0, 0] for _ in range(route_count)]
        for ri, route in enumerate(routes):
            row = counts[ri]
            for si in route:
                row[types[si]] += 1
        bad = 0
        for ri in range(route_count):
            row = counts[ri]
            for ti in range(4):
                bad += _violation(row[ti], bounds[ti][0], bounds[ti][1])
        early = sum(1 for i in first if types[i] in (2, 3))
        if bad == 0 and early == 0:
            return types
        for step in range(_STEPS):
            i = rng.choice(indexes)
            j = rng.choice(indexes)
            a, b = types[i], types[j]
            if a == b:
                continue
            delta = 0
            only_i, only_j = symdiff[i * size + j]
            for ri in only_i:
                row = counts[ri]
                old = _violation(row[a], bounds[a][0], bounds[a][1]) + _violation(row[b], bounds[b][0], bounds[b][1])
                new = _violation(row[a] - 1, bounds[a][0], bounds[a][1]) + _violation(row[b] + 1, bounds[b][0], bounds[b][1])
                delta += new - old
            for ri in only_j:
                row = counts[ri]
                old = _violation(row[a], bounds[a][0], bounds[a][1]) + _violation(row[b], bounds[b][0], bounds[b][1])
                new = _violation(row[a] + 1, bounds[a][0], bounds[a][1]) + _violation(row[b] - 1, bounds[b][0], bounds[b][1])
                delta += new - old
            d_early = 0
            if i in first:
                d_early += (1 if b in (2, 3) else 0) - (1 if a in (2, 3) else 0)
            if j in first:
                d_early += (1 if a in (2, 3) else 0) - (1 if b in (2, 3) else 0)
            d_score = (delta + d_early) * _PENALTY
            frac = step / max(1, _STEPS - 1)
            temperature = 5.0 * _PENALTY * (1.0 - frac) ** 2 + 0.5
            if d_score <= 0 or rng.random() < math.exp(-d_score / temperature):
                types[i], types[j] = b, a
                for ri in only_i:
                    row = counts[ri]
                    row[a] -= 1
                    row[b] += 1
                for ri in only_j:
                    row = counts[ri]
                    row[a] += 1
                    row[b] -= 1
                bad += delta
                early += d_early
                if bad == 0 and early == 0:
                    return types
    return None


def assign_types(layer, key, seed):
    """按 seed 生成该图的内容槽类型；同 seed 可复现，不同 seed 通常不同。"""
    problem = _layout_problem(layer, key)
    label = "expanded-types:%s:%s:%d" % (layer, key, int(seed))
    chosen = _anneal_layout(problem, label)
    if chosen is None:
        # 极端情况下用固定种子兜底，保证生成器永远给出满足配额的合法地图。
        chosen = _anneal_layout(problem, "expanded-types:%s:%s:%d" % (layer, key, _FALLBACK_SEED))
    if chosen is None:
        raise MapError("%s/%s: 找不到满足路线约束的类型布局" % (layer, key))
    return {problem["slots"][i]: TYPES[ti] for i, ti in enumerate(chosen)}


def route_stats(layer, key, types):
    """调试/测试辅助：返回该布局每条路线各类数量的 (min,max) 与配额计数。"""
    problem = _layout_problem(layer, key)
    out = {}
    for name in TYPES:
        values = [sum(1 for si in route if types[problem["slots"][si]] == name)
                  for route in problem["routes"]]
        out[name] = (min(values), max(values))
    counts = collections.Counter(types.values())
    return {"routes": out, "counts": dict(counts), "path_count": len(problem["routes"])}


# ---------------------------------------------------------------- 生成
@functools.lru_cache(maxsize=512)
def _generate_cached(layer, key, seed):
    info = layer_info(layer)
    skeleton = _load_skeleton_cached(layer, key)
    types = assign_types(layer, key, seed)
    rng = random.Random("expanded-content:%s:%s:%d" % (layer, key, int(seed)))

    slots = []
    slot_by_id = {}
    for commit in skeleton["commits"]:
        if commit.get("role") == "slot":
            item = {"id": commit["id"], "rank": int(commit["rank"]), "y": float(commit.get("y") or 0.0),
                    "segment": int(commit["segment"]), "type": types[commit["id"]]}
            slots.append(item)
            slot_by_id[commit["id"]] = item
    slots.sort(key=lambda s: (s["rank"], s["y"], s["id"]))

    # 战斗：本层正式关卡池按 seed 洗牌后不重复填入所有战斗槽。
    levels = list(info["levels"])
    battle_slots = [s for s in slots if s["type"] == "battle"]
    if len(levels) != len(battle_slots):
        raise MapError("%s/%s: 战斗槽 %d 个与关卡池 %d 个不一致" % (layer, key, len(battle_slots), len(levels)))
    rng.shuffle(levels)
    for slot, code in zip(battle_slots, levels):
        slot["level"] = code

    # 事件 / 奖励：复用现有内容池抽取（同 seed 不放回、可复现）。
    try:
        assigned = content_pools.draw_layer_slots(
            [{"id": s["id"], "type": s["type"], "segment": s["segment"]} for s in slots], rng)
    except Exception as exc:  # 内容缺失时不让整张图生成失败，退化为占位节点。
        assigned = {}
    for slot in slots:
        got = assigned.get(slot["id"]) or {}
        if slot["type"] == "battle":
            continue
        if slot["type"] == "event":
            event_id = got.get("event")
            if event_id and content_pools.get_event(event_id) is not None:
                slot["event"] = event_id
            else:
                slot["event"] = content_pools.EVENT_POOL_ID
                slot["status"] = PLACEHOLDER
        elif slot["type"] == "reward":
            reward_id = got.get("reward")
            if reward_id and content_pools.get_reward(reward_id) is not None:
                slot["reward"] = reward_id
            else:
                slot["reward"] = content_pools.REWARD_POOL_ID
                slot["status"] = PLACEHOLDER
        elif slot["type"] == "shop":
            slot["pool"] = "runtime_shop"

    commits = []
    for commit in skeleton["commits"]:
        role = commit.get("role")
        item = {"id": commit["id"], "lane": commit["lane"], "rank": int(commit["rank"]),
                "y": float(commit.get("y") or 0.0)}
        if role == "slot":
            item.update({k: v for k, v in slot_by_id[commit["id"]].items()
                         if k not in ("id", "rank", "y")})
            item["segment"] = int(commit["segment"])
        elif role == "start":
            item["type"] = "start"
        elif role in ("boss", "guardian"):
            item["type"] = role
            item["boss"] = commit["boss"]
            item["buff_pool"] = commit.get("buff_pool") or "runtime"
        else:
            raise MapError("%s: 未知骨架 role: %r" % (key, role))
        commits.append(item)

    data = {
        "schema": SCHEMA_VERSION,
        "id": skeleton.get("id") or ("expanded_%s_%s" % (layer, key)),
        "title": skeleton.get("title") or map_name(layer, key),
        "layer": layer,
        "map_key": key,
        "map_variant": key,
        "columns": COLUMNS,
        "lanes": list(skeleton["lanes"]),
        "start": skeleton["start"],
        "guardian": skeleton["guardian"],
        "commits": commits,
        "links": [{"from": l["from"], "to": l["to"], "kind": l.get("kind", "path")}
                  for l in skeleton["links"]],
        "seed": int(seed),
        "rules_version": 1,
        "expanded": True,
    }
    return data


def generate(seed, layer="runtime", key=None):
    """生成一张 30 节点扩容地图（返回独立副本）。"""
    layer_info(layer)
    try:
        seed = int(seed)
    except (TypeError, ValueError):
        seed = 0
    if key is None:
        key = map_key_for_seed(seed, layer)
    data = _generate_cached(layer, key, seed)
    return copy.deepcopy(data)


def generate_default(seed, layer="runtime"):
    """正式流程入口：layer + seed → 映射到该层五张地图之一并生成。"""
    return generate(seed, layer=layer, key=map_key_for_seed(seed, layer))
