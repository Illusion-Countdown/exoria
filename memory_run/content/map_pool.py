# -*- coding: utf-8 -*-
"""两层正式地图池：每层 4 份骨架、固定战斗排、按路线均衡的随机槽位。

这一层只做数据生成，不 import battle / run / ui，也不改旧 ``mapgen.generate``
的兼容入口。正式入口通过 :func:`generate_layer` 取第一层或第二层地图。

生成契约：
- 每层四份骨架等概率由 ``seed`` 选择；
- rank 2 / 6 / 9 三排共 9 个槽位固定为 ``battle``；
- 其余 12 个槽位按层的类型预算随机分配，且：
  * 每种类型在 L1/L2/L3 三条 lane 上的数量差不超过 1；
  * rank 1 不允许商店；
  * 商店不在有向相邻格同时出现；
  * 奖励不超出对应 segment 的可用奖励条目数；
- 在所有满足硬约束的分配中，选使各条前向路线类型数量方差最小的一批，
  再用本局 seed 随机取一个，保证同 seed 可复现、不同 seed 会变化。
"""
import itertools
import json
import random
from collections import Counter
from functools import lru_cache
from pathlib import Path

from memory_run.content import content_pools, mapgen
from memory_run.content.map_schema import MapError, validate_map

POOL_DIR = Path(__file__).resolve().parent / "maps" / "_src" / "pool"
POOL_VERSION = 2

LAYER_ORDER = ("runtime", "application")

LAYER_TITLES = {
    "runtime": "第一层 · 运行时层",
    "application": "第二层 · 应用/运行时混合层",
}

SKELETONS = {
    "runtime": (
        "skeleton_A_weave",
        "skeleton_B_tide",
        "skeleton_C_stagger",
        "skeleton_D_zigzag",
    ),
    "application": (
        "skeleton_S1_cascade",
        "skeleton_S2_star_relay",
        "skeleton_S3_side_swap",
        "skeleton_S4_bridge_rails",
    ),
}

# 第一层：9 战斗 / 7 事件 / 3 商店 / 2 奖励（21）
# 第二层：9 战斗 / 7 事件 / 2 商店 / 3 奖励（21）
TYPE_BUDGETS = {
    "runtime": {"battle": 9, "event": 7, "shop": 3, "reward": 2},
    "application": {"battle": 9, "event": 7, "shop": 2, "reward": 3},
}

BATTLE_RANKS = (2, 6, 9)

BATTLE_CODES = {
    "runtime": (
        "custom_02", "custom_04", "custom_03", "custom_05", "custom_07",
        "custom_02", "custom_04", "custom_03", "custom_05",
    ),
    "application": (
        "rt_08_app_popup_ad", "rt_09_app_login_verify", "custom_02",
        "custom_04", "custom_03", "rt_08_app_popup_ad",
        "rt_09_app_login_verify", "custom_05", "custom_07",
    ),
}

PAYLOAD = {
    "runtime": {
        "battle": {"levels": list(BATTLE_CODES["runtime"])},
        "event": {"event": "runtime_event_pool"},
        "shop": {"pool": "runtime_shop"},
        "reward": {"reward": "runtime_reward"},
    },
    "application": {
        "battle": {"levels": list(BATTLE_CODES["application"])},
        "event": {"event": "runtime_event_pool"},
        "shop": {"pool": "runtime_shop"},
        "reward": {"reward": "runtime_reward"},
    },
}


def skeleton_path(map_id):
    return POOL_DIR / (map_id + ".json")


@lru_cache(maxsize=None)
def load_skeleton(map_id):
    path = skeleton_path(map_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MapError("%s: 读取失败: %s" % (path.name, exc))
    except json.JSONDecodeError as exc:
        raise MapError("%s: JSON 解析失败: %s" % (path.name, exc))
    return data


def load_rules(layer):
    """按层返回 mapgen.build 可消费的规则对象。"""
    if layer not in TYPE_BUDGETS:
        raise MapError("未知正式层: %r" % (layer,))
    return {
        "schema": POOL_VERSION,
        "types": dict(TYPE_BUDGETS[layer]),
        "constraints": {
            "fixed_battle_ranks": list(BATTLE_RANKS),
            "lane_balance": True,
            "no_shop_at_rank": [1],
            "no_adjacent_shop": True,
        },
        "payload": PAYLOAD[layer],
    }


def layer_order():
    return list(LAYER_ORDER)


def pick_skeleton(layer, seed):
    """按 seed 为某层等概率选一份骨架。"""
    ids = SKELETONS.get(layer)
    if not ids:
        raise MapError("未知正式层: %r" % (layer,))
    rng = random.Random("map_pool:%s:skeleton:%d" % (layer, int(seed)))
    return load_skeleton(ids[rng.randrange(len(ids))])


def _slot_cells(skeleton):
    lanes = list(skeleton["lanes"])
    cells = [c for c in skeleton["commits"] if c.get("role") == "slot"]
    cells.sort(key=lambda c: (int(c["rank"]), lanes.index(c["lane"])))
    return cells


def fixed_battle_ids(skeleton):
    return [c["id"] for c in _slot_cells(skeleton)
            if int(c["rank"]) in BATTLE_RANKS]


def random_slot_ids(skeleton):
    return [c["id"] for c in _slot_cells(skeleton)
            if int(c["rank"]) not in BATTLE_RANKS]


def forward_routes(skeleton):
    """所有只走 path 的 start→guardian 路线（列表元素是节点 id 列表）。"""
    children = {}
    for link in skeleton["links"]:
        if link.get("kind") == "path":
            children.setdefault(link["from"], []).append(link["to"])
    routes = []

    def walk(cid, trail):
        if cid == skeleton["guardian"]:
            routes.append(list(trail))
            return
        for nxt in children.get(cid, ()):
            trail.append(nxt)
            walk(nxt, trail)
            trail.pop()

    walk(skeleton["start"], [skeleton["start"]])
    return routes


def _reward_caps():
    caps = Counter()
    for reward in content_pools.load_rewards():
        caps[int(reward.get("segment") or 0)] += 1
    return caps


@lru_cache(maxsize=None)
def _candidate_layouts(layer, map_id):
    """枚举满足硬约束的槽位类型布局，返回按均衡分排序的候选。

    每个候选用 12 个 ``battle/event/shop/reward`` 字符串表示，顺序同
    :func:`random_slot_ids`。缓存只依赖层与骨架，不依赖 seed。
    """
    skeleton = load_skeleton(map_id)
    lanes = list(skeleton["lanes"])
    cells = _slot_cells(skeleton)
    cells = [c for c in cells if int(c["rank"]) not in BATTLE_RANKS]
    if len(cells) != 12:
        raise MapError("%s: 随机槽位应为 12，实际 %d" % (map_id, len(cells)))
    ids = [c["id"] for c in cells]
    lane_of = [c["lane"] for c in cells]
    idx = {cid: i for i, cid in enumerate(ids)}
    budget = TYPE_BUDGETS[layer]
    n_event = int(budget["event"])
    n_shop = int(budget["shop"])
    n_reward = int(budget["reward"])
    if n_event + n_shop + n_reward != len(cells):
        raise MapError("%s: 层 %s 随机预算与随机槽位数不匹配" % (map_id, layer))

    routes = forward_routes(skeleton)
    route_masks = []
    for route in routes:
        picks = tuple(idx[cid] for cid in route if cid in idx)
        if picks:
            route_masks.append(picks)
    if not route_masks:
        raise MapError("%s: 没有可用于均衡校验的前向路线" % map_id)

    adj = set()
    for link in skeleton["links"]:
        if link.get("kind") != "path":
            continue
        a, b = link.get("from"), link.get("to")
        if a in idx and b in idx:
            adj.add(tuple(sorted((idx[a], idx[b]))))

    reward_caps = _reward_caps()
    cells_by_index = list(enumerate(cells))
    total = len(cells)
    all_idx = set(range(total))
    mean = {
        "event": n_event * 4.0 / total,
        "shop": n_shop * 4.0 / total,
        "reward": n_reward * 4.0 / total,
    }
    scored = []
    for e_pos in itertools.combinations(range(total), n_event):
        e_set = set(e_pos)
        rest = sorted(all_idx - e_set)
        for s_pos in itertools.combinations(rest, n_shop):
            s_set = set(s_pos)
            r_set = all_idx - e_set - s_set
            # 三条 lane 上每种类型数量差不超过 1。
            balanced = True
            for typ, pos_set in (("event", e_set), ("shop", s_set),
                                 ("reward", r_set)):
                counts = Counter(lane_of[i] for i in pos_set)
                vals = [counts.get(lane, 0) for lane in lanes]
                if max(vals) - min(vals) > 1:
                    balanced = False
                    break
            if not balanced:
                continue
            # rank 1 不出商店（起点直接后继）。
            if any(cells[i]["rank"] == 1 for i in s_set):
                continue
            # 有向相邻不出现两家商店。
            if any(a in s_set and b in s_set for a, b in adj):
                continue
            # 奖励不能超过各段可用的不重复奖励条目数。
            rw_seg = Counter(int(cells[i].get("segment") or 0) for i in r_set)
            if any(n > reward_caps.get(seg, 0) for seg, n in rw_seg.items()):
                continue
            types = ["event"] * total
            for i in s_set:
                types[i] = "shop"
            for i in r_set:
                types[i] = "reward"
            # 每条前向路线上的类型数量方差（越小越均衡）。
            score = 0.0
            for typ in ("event", "shop", "reward"):
                for picks in route_masks:
                    c = 0
                    for i in picks:
                        c += 1 if types[i] == typ else 0
                    score += (c - mean[typ]) ** 2
            score /= float(len(route_masks))
            scored.append((round(score, 9), tuple(types)))

    if not scored:
        raise MapError("%s: 找不到满足硬约束的类型布局" % map_id)
    scored.sort(key=lambda item: item[0])
    return tuple(scored)


def choose_types(layer, skeleton, seed):
    """返回 ``{slot_id: type}``；固定战斗排 + seed 选择的均衡随机布局。"""
    map_id = skeleton["map"]
    cells = _slot_cells(skeleton)
    types = {c["id"]: "battle" for c in cells
             if int(c["rank"]) in BATTLE_RANKS}
    scored = _candidate_layouts(layer, map_id)
    best = scored[0][0]
    # 允许极小方差窗口内的近最优解，避免每局布局完全固定。
    window = [types_tuple for score, types_tuple in scored
              if score <= best + 0.08]
    rng = random.Random("map_pool:%s:types:%s:%d" % (layer, map_id, int(seed)))
    picked = window[rng.randrange(len(window))]
    for cid, typ in zip(random_slot_ids(skeleton), picked):
        types[cid] = typ
    return types


def _assign_content(layer, skeleton, types, seed):
    slots = []
    for c in skeleton["commits"]:
        if c.get("role") != "slot":
            continue
        typ = types.get(c["id"])
        if typ in content_pools.CONTENT_TYPES:
            slots.append({"id": c["id"], "type": typ,
                          "segment": c.get("segment")})
    rng = random.Random("map_pool:%s:content:%s:%d"
                        % (layer, skeleton["map"], int(seed)))
    try:
        return content_pools.draw_layer_slots(slots, rng)
    except (content_pools.ContentError, OSError, ValueError, KeyError):
        return {}


def generate_layer(layer, seed):
    """生成指定层的正式地图；同 ``(layer, seed)`` 结果稳定。"""
    skeleton = pick_skeleton(layer, seed)
    rules = load_rules(layer)
    types = choose_types(layer, skeleton, seed)
    assignments = _assign_content(layer, skeleton, types, seed)
    data = mapgen.build(skeleton, rules, types, seed, assignments)
    data["pool_version"] = POOL_VERSION
    data["skeleton_key"] = skeleton["map"]
    data["layer_name"] = layer
    data["title"] = skeleton.get("title") or LAYER_TITLES[layer]
    errors = validate_map(data)
    if errors:
        raise MapError("%s/%s: 生成非法地图: %s" % (layer, skeleton["map"],
                                                  "；".join(errors[:4])))
    return data


def layer_for_attempt(seed):
    """正式入口预览用：返回第一层及是否回退（新池生成失败才回退旧图）。"""
    try:
        return generate_layer("runtime", seed), False
    except MapError:
        try:
            return mapgen.load_fallback(), True
        except MapError:
            return None, True


def layer_counts(data):
    """统计地图实际类型数量与 lane 分布，供测试/入口展示。"""
    out = {}
    by_lane = {}
    for c in data.get("commits", []):
        typ = c.get("type")
        if not typ or typ in ("start", "boss", "guardian"):
            continue
        out[typ] = out.get(typ, 0) + 1
        by_lane.setdefault(c.get("lane"), Counter())[typ] += 1
    return out, by_lane
