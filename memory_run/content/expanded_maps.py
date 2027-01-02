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
from memory_run.content.shop_names import name_shop_nodes

EXPANDED_DIR = Path(__file__).resolve().parent / "maps" / "expanded"
COLUMNS = 15
TYPES = ("battle", "event", "shop", "reward", "punishment")
MID_BOSS_POOL = ("refstorm", "gc_core", "captcha_vault", "grok_rival")


def mid_boss_order_for_seed(seed):
    """按本局种子将 4 位中 Boss 随机洗牌分配到一、二层的 4 个中 Boss 节点（同局不重复）。"""
    order = list(MID_BOSS_POOL)
    random.Random("mid-boss-order:%d" % int(seed)).shuffle(order)
    return tuple(order)

# 扩容地图配额（总槽位 26）：拉长单局流程（每层 10–11 场普通战 + 2 全新区段 Boss + 1 守卫），
# 并实行严格前/中/后段关卡池化，确保前期零精英、难度从易到难平滑递进。
LAYERS = {
    "runtime": {
        "keys": ("echo_gorge", "switchback", "fanout_coral", "twin_isles", "hollow_ring"),
        "names": ("回响裂谷", "盘山栈道", "扇出珊瑚", "双核浮岛", "环形空洞"),
        "quota": {"battle": 11, "event": 6, "shop": 4, "reward": 4, "punishment": 1},
        "ranges": {"battle": (4, 6), "event": (1, 5), "shop": (1, 2), "reward": (1, 3), "punishment": (0, 1)},
        # 第一层奖励关设计：前段 0 个、中段 2 个、后段 2 个。
        "reward_segments": {1: 0, 2: 2, 3: 2},
        "levels": (
            "l1_01_c1l", "l1_02_c2l", "l1_10_chain_gc", "l1_03_c4u",
            "l1_04_c5u", "l1_05_c7l", "l1_06_c8l", "l1_11_quant_pressure", "l1_12_gate_fortress",
            "l1_14_laser_corridor",
            "l1_07_c10l", "l1_08_c11l", "l1_09_c13l", "l1_13_loh_siege", "l1_15_relay_chain",
        ),
        "segment_levels": {
            1: ("l1_01_c1l", "l1_02_c2l", "l1_10_chain_gc", "l1_03_c4u"),
            2: ("l1_04_c5u", "l1_05_c7l", "l1_06_c8l", "l1_11_quant_pressure", "l1_12_gate_fortress", "l1_14_laser_corridor"),
            3: ("l1_07_c10l", "l1_08_c11l", "l1_09_c13l", "l1_13_loh_siege", "l1_15_relay_chain"),
        },
        "opener_levels": ("l1_01_c1l", "l1_02_c2l", "l1_10_chain_gc"),
        "required_levels": (),
    },
    "application": {
        "keys": ("double_helix", "stack_ascent", "popup_pulse", "cache_hive", "dual_bus"),
        "names": ("双螺旋握手", "栈帧攀升", "弹窗脉冲", "缓存蜂巢", "双轨总线"),
        "quota": {"battle": 10, "event": 6, "shop": 4, "reward": 4, "punishment": 2},
        "ranges": {"battle": (4, 6), "event": (1, 5), "shop": (1, 3), "reward": (1, 3), "punishment": (0, 2)},
        # 第二层奖励关设计：前段 0 个、中段 2 个、后段 2 个。
        "reward_segments": {1: 0, 2: 2, 3: 2},
        "levels": (
            "l2_09_ad_crossfire", "l2_10_endpoint_mesh", "l2_01_c1l",
            "l2_02_c4u", "l2_03_c5l", "l2_11_double_popup", "l2_04_c8u", "l2_05_c9u", "l2_14_bullet_mirror",
            "l2_06_c10u", "l2_07_c12u", "l2_12_splitter_cascade", "l2_13_pre_final_trial", "l2_15_rift_gauntlet", "l2_08_c14l",
        ),
        "segment_levels": {
            1: ("l2_09_ad_crossfire", "l2_10_endpoint_mesh", "l2_01_c1l"),
            2: ("l2_04_c8u", "l2_02_c4u", "l2_03_c5l", "l2_11_double_popup", "l2_05_c9u", "l2_14_bullet_mirror"),
            3: ("l2_06_c10u", "l2_07_c12u", "l2_12_splitter_cascade", "l2_13_pre_final_trial", "l2_15_rift_gauntlet", "l2_08_c14l"),
        },
        "opener_levels": ("l2_09_ad_crossfire", "l2_10_endpoint_mesh", "l2_01_c1l"),
        "required_levels": ("l2_04_c8u", "l2_06_c10u"),
    },
}

# 正式入口实际使用的 17 场普通战斗关卡（第一层 9 + 第二层 8）；
# 历史试玩关 rt_08_app_popup_ad / rt_09_app_login_verify 不在其中。
FORMAL_BATTLE_LEVEL_CODES = tuple(
    code for info in LAYERS.values() for code in info["levels"])

# 退火搜索参数：硬约束（配额 / 路线总量 / 第一列）优先；满足后再压低排布聚集度。
# 软能量 = 相邻同型次数（战斗 ×5 权重，优先打散连续战斗） + 整列同型列数 × 120。
_STEPS = 16000
_HARD_PENALTY = 10000000
_MONO_WEIGHT = 120
_BATTLE_ADJ_WEIGHT = 5
_START_TEMPERATURE = 3000.0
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
def _layout_problem_from_skeleton(data, layer, key):
    """从任意骨架 dict 预计算路线与交换影响的纯数据。"""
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
    segments = tuple(int(rank_of[cid].get("segment") or 0) for cid in slots)
    bounds = tuple(info["ranges"][t] for t in TYPES)
    # 路线相邻槽位权重：同一对槽位在多少条路线上首尾相接（用于打散连排）。
    adj_weight = collections.defaultdict(int)
    for route in routes:
        for u, v in zip(route, route[1:]):
            if u > v:
                u, v = v, u
            adj_weight[(u, v)] += 1
    neighbours = [[] for _ in slots]
    for (u, v), weight in sorted(adj_weight.items()):
        neighbours[u].append((v, weight))
        neighbours[v].append((u, weight))
    # 同一列的槽位（宽度 ≥2 才可能整列同型）。
    by_column = collections.defaultdict(list)
    for i, cid in enumerate(slots):
        by_column[int(rank_of[cid].get("rank", 0))].append(i)
    slot_cols = []
    for i, cid in enumerate(slots):
        col = tuple(by_column[int(rank_of[cid].get("rank", 0))])
        slot_cols.append(col if len(col) >= 2 else None)
    return {"slots": slots, "routes": tuple(routes), "symdiff": symdiff,
            "first_rank": first_rank, "bounds": bounds,
            "neighbours": tuple(tuple(n) for n in neighbours),
            "slot_cols": tuple(slot_cols), "quota": dict(info["quota"]),
            "segments": segments,
            "reward_segments": dict(info.get("reward_segments") or {})}


@functools.lru_cache(maxsize=32)
def _layout_problem(layer, key):
    """预计算静态骨架路线与交换影响的纯数据，供按 seed 的随机布局搜索使用。"""
    return _layout_problem_from_skeleton(_load_skeleton_cached(layer, key), layer, key)


def _violation(count, low, high):
    if count < low:
        return low - count
    if count > high:
        return count - high
    return 0


def _anneal_layout(problem, seed):
    """带种子退火的随机类型布局。

    硬约束：全局配额、每条路线各类区间、第一列只出战斗/事件。
    软目标：减少路线上的同型相邻（战斗权重更高）与整列同型，避免战斗连排、
    前半全是战斗后半全是商店/剧情。返回最优的类型下标表；无可行解返回 None。
    """
    slots = problem["slots"]
    routes = problem["routes"]
    symdiff = problem["symdiff"]
    bounds = problem["bounds"]
    first = problem["first_rank"]
    neighbours = problem["neighbours"]
    slot_cols = problem["slot_cols"]
    quota = problem["quota"]
    segments = problem["segments"]
    reward_segments = problem["reward_segments"]
    reward_index = TYPES.index("reward")
    size = len(slots)
    route_count = len(routes)
    base = []
    for ti, name in enumerate(TYPES):
        base.extend([ti] * quota[name])
    if len(base) != size:
        raise MapError("类型配额之和 %d 与槽位数 %d 不一致" % (len(base), size))
    rng = random.Random(seed)
    indexes = tuple(range(size))
    types = list(base)
    rng.shuffle(types)
    type_count = len(TYPES)
    counts = [[0] * type_count for _ in range(route_count)]
    for ri, route in enumerate(routes):
        row = counts[ri]
        for si in route:
            row[types[si]] += 1
    bad = 0
    for ri in range(route_count):
        row = counts[ri]
        for ti in range(type_count):
            bad += _violation(row[ti], bounds[ti][0], bounds[ti][1])
    early = sum(1 for i in first if types[i] >= 2)
    reward_counts = collections.Counter()
    if reward_segments:
        for i, ti in enumerate(types):
            if ti == reward_index:
                reward_counts[segments[i]] += 1
    # 分段奖励配额偏差：只统计配置了目标的段；其它段不约束。
    reward_bad = sum(abs(reward_counts.get(seg, 0) - target)
                     for seg, target in reward_segments.items())

    def type_weight(ti):
        return _BATTLE_ADJ_WEIGHT if ti == 0 else 1

    def is_mono(col):
        if not col:
            return 0
        first_type = types[col[0]]
        for si in col[1:]:
            if types[si] != first_type:
                return 0
        return 1

    mono = sum(is_mono(col) for col in slot_cols)
    adj = 0
    for si in range(size):
        ti = types[si]
        for other, weight in neighbours[si]:
            if other > si and types[other] == ti:
                adj += weight * type_weight(ti)
    best_score = (bad + early + reward_bad) * _HARD_PENALTY + adj + _MONO_WEIGHT * mono
    best = list(types)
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
            d_early += (1 if b >= 2 else 0) - (1 if a >= 2 else 0)
        if j in first:
            d_early += (1 if a >= 2 else 0) - (1 if b >= 2 else 0)
        # 奖励分段配额（只对 reward 类型的交换有影响）。
        d_reward_bad = 0
        if reward_segments and (a == reward_index or b == reward_index):
            seg_i, seg_j = segments[i], segments[j]
            affected_segs = {seg for seg in (seg_i, seg_j) if seg in reward_segments}
            old_bad = sum(abs(reward_counts.get(seg, 0) - reward_segments[seg])
                          for seg in affected_segs)
            # 交换后：seg_i 失去 a、得到 b；seg_j 失去 b、得到 a。
            new_counts = dict(reward_counts)
            if a == reward_index:
                new_counts[seg_i] = new_counts.get(seg_i, 0) - 1
                new_counts[seg_j] = new_counts.get(seg_j, 0) + 1
            if b == reward_index:
                new_counts[seg_j] = new_counts.get(seg_j, 0) - 1
                new_counts[seg_i] = new_counts.get(seg_i, 0) + 1
            new_bad = sum(abs(new_counts.get(seg, 0) - reward_segments[seg])
                          for seg in affected_segs)
            d_reward_bad = new_bad - old_bad
        # 同型相邻的软能量变化（交换后 i 变成 b、j 变成 a）。
        d_adj = 0
        weight_a, weight_b = type_weight(a), type_weight(b)
        for other, weight in neighbours[i]:
            if other == j:
                continue
            other_type = types[other]
            if other_type == a:
                d_adj -= weight * weight_a
            if other_type == b:
                d_adj += weight * weight_b
        for other, weight in neighbours[j]:
            if other == i:
                continue
            other_type = types[other]
            if other_type == b:
                d_adj -= weight * weight_b
            if other_type == a:
                d_adj += weight * weight_a
        col_i, col_j = slot_cols[i], slot_cols[j]
        if col_i is col_j:
            affected_cols = (col_i,) if col_i else ()
        else:
            affected_cols = tuple(c for c in (col_i, col_j) if c)
        old_mono = sum(is_mono(col) for col in affected_cols)
        types[i], types[j] = b, a
        new_mono = sum(is_mono(col) for col in affected_cols)
        types[i], types[j] = a, b
        d_mono = new_mono - old_mono
        d_score = (delta + d_early + d_reward_bad) * _HARD_PENALTY + d_adj + _MONO_WEIGHT * d_mono
        frac = step / max(1, _STEPS - 1)
        temperature = _START_TEMPERATURE * (1.0 - frac) ** 2 + 0.2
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
            if reward_segments and (a == reward_index or b == reward_index):
                if a == reward_index:
                    reward_counts[segments[i]] -= 1
                    reward_counts[segments[j]] += 1
                if b == reward_index:
                    reward_counts[segments[j]] -= 1
                    reward_counts[segments[i]] += 1
                reward_bad += d_reward_bad
            adj += d_adj
            mono += d_mono
            score = (bad + early + reward_bad) * _HARD_PENALTY + adj + _MONO_WEIGHT * mono
            if score < best_score:
                best_score = score
                best = list(types)
    if best_score < _HARD_PENALTY:  # 仅当硬约束全部为 0
        return best
    return None


def _macro_center(profile, t, flip, phase):
    """7 种宏观大曲线轮廓，保留 c6d77e6 风格的整体大起伏。"""
    if profile == 0:  # 盘山大 S
        val = 2.4 * math.sin(t * math.pi * 2.0 + phase * 0.25) - 0.8 * (t - 0.5)
    elif profile == 1:  # 倒 S
        val = -2.4 * math.sin(t * math.pi * 2.0 + phase * 0.25) - 0.6 * (t - 0.5)
    elif profile == 2:  # 高拱桥
        val = -2.5 * math.sin(t * math.pi) + 0.4 * math.sin(t * math.pi * 3.0 + phase)
    elif profile == 3:  # 深谷
        val = 2.5 * math.sin(t * math.pi) + 0.4 * math.sin(t * math.pi * 3.0 + phase)
    elif profile == 4:  # 双波峰
        val = 2.0 * math.sin(t * math.pi * 3.0 + phase * 0.4)
    elif profile == 5:  # 珊瑚斜扇
        val = 2.1 - 4.2 * t + 0.8 * math.sin(t * math.pi * 2.0 + phase * 0.3)
    else:  # 环形空洞
        val = 0.7 * math.sin(t * math.pi * 2.0 + phase * 0.2)
    return val * flip


def _count_paths(forward, start, guardian, cap=1200):
    memo = {}

    def rec(cid):
        if cid == guardian:
            return 1
        if cid in memo:
            return memo[cid]
        total = 0
        for nxt in forward.get(cid, ()):
            total += rec(nxt)
            if total >= cap:
                memo[cid] = cap
                return cap
        memo[cid] = total
        return total

    return rec(start)


def _build_procedural_skeleton(layer, key, seed):
    """按 seed 程序化生成 15 列 / 30 节点 / 3 主线 + 适度跨线交叉 + 大曲线轮廓骨架。"""
    base = _load_skeleton_cached(layer, key)
    rng = random.Random("expanded-proc:%s:%s:%d" % (layer, key, int(seed)))
    prefix = str(base["start"]).split("_")[0]
    lanes = list(base["lanes"])
    boss_commits = sorted((c for c in base["commits"] if c.get("role") == "boss"),
                          key=lambda c: int(c["rank"]))
    guard_commit = next(c for c in base["commits"] if c.get("role") == "guardian")
    boss_by_rank = {int(c["rank"]): c for c in boss_commits}
    b_ranks = sorted(boss_by_rank.keys())
    slot_ranks = [r for r in range(1, COLUMNS - 1) if r not in boss_by_rank]

    # 1) 分配 26 个内容槽到 11 个内容列：保持 2～3 条优雅并行主线，相邻列宽度差 ≤1（零突兀收缩/膨胀）
    counts = {r: 2 for r in slot_ranks}
    remaining = 26 - 2 * len(slot_ranks)  # 4 个额外槽位
    # 优先把 3 车道排在各段中腹（形成自然“宽腹 → 收束 → 宽腹”呼吸节奏）
    mid_cands = [r for r in slot_ranks if r not in (1, b_ranks[0] - 1, COLUMNS - 2)]
    rng.shuffle(mid_cands)
    for r in mid_cands:
        if remaining <= 0:
            break
        counts[r] = 3
        remaining -= 1
    for r in slot_ranks:
        if remaining <= 0:
            break
        if counts[r] < 3:
            counts[r] = 3
            remaining -= 1
    if counts.get(1, 0) < 2:
        counts[1] = 2

    # 2) 生成宏观曲线轮廓（7 种轮廓 + 垂直镜像 + 柔和相位），节点严格对称排布、零歪扭抖动
    profile = rng.randrange(7)
    flip = rng.choice((-1.0, 1.0))
    phase = rng.uniform(-0.9, 0.9)
    commits = []
    cols = {}
    for r in range(COLUMNS):
        t = r / float(COLUMNS - 1)
        center = _macro_center(profile, t, flip, phase)
        col_ids = []
        if r == 0:
            cid = "%s_c00_0" % prefix
            commits.append({"id": cid, "rank": 0, "lane": lanes[0],
                            "y": round(center, 3), "role": "start"})
            col_ids.append(cid)
        elif r in boss_by_rank:
            bc = boss_by_rank[r]
            cid = "%s_c%02d_0" % (prefix, r)
            commits.append({"id": cid, "rank": r, "lane": lanes[0],
                            "y": round(center, 3), "role": "boss",
                            "boss": bc["boss"], "buff_pool": bc.get("buff_pool") or "runtime"})
            col_ids.append(cid)
        elif r == COLUMNS - 1:
            cid = "%s_c14_0" % prefix
            commits.append({"id": cid, "rank": r, "lane": lanes[0],
                            "y": round(center, 3), "role": "guardian",
                            "boss": guard_commit["boss"],
                            "buff_pool": guard_commit.get("buff_pool") or "runtime"})
            col_ids.append(cid)
        else:
            k = counts[r]
            if r < b_ranks[0]:
                seg = 1
            elif len(b_ranks) < 2 or r < b_ranks[1]:
                seg = 2
            else:
                seg = 3
            # 顺滑的呼吸展幅：中腹略宽、靠近 Boss 自然收束，无随机歪扭
            base_spread = (1.38 if profile == 6 else 1.08) + 0.24 * math.sin(t * math.pi)
            if k == 1:
                ys = [center]
            else:
                total_h = base_spread * (k - 1)
                ys = [center + (i / float(k - 1) - 0.5) * total_h for i in range(k)]
            for i, yv in enumerate(ys):
                cid = "%s_c%02d_%d" % (prefix, r, i)
                lane = lanes[min(len(lanes) - 1, i)]
                commits.append({"id": cid, "rank": r, "lane": lane,
                                "y": round(yv, 3), "role": "slot", "segment": seg})
                col_ids.append(cid)
        cols[r] = col_ids

    # 3) 构建严格平面（零交叉打结）主线边 + 适度相邻轨道交流边
    start_id = cols[0][0]
    guard_id = cols[COLUMNS - 1][0]
    link_set = set()
    opt_edges = []

    def _crosses(existing_pairs, ni, nj):
        for ei, ej in existing_pairs:
            if (ei < ni and ej > nj) or (ei > ni and ej < nj):
                return True
        return False

    col_pairs_map = {}
    for r in range(COLUMNS - 1):
        a_list = cols[r]
        b_list = cols[r + 1]
        na, nb = len(a_list), len(b_list)
        pairs = []
        covered_b = set()
        for i in range(na):
            j = int(round(i * (nb - 1) / float(max(1, na - 1)))) if nb > 1 else 0
            pairs.append((i, j))
            covered_b.add(j)
        for j in range(nb):
            if j not in covered_b:
                i = int(round(j * (na - 1) / float(max(1, nb - 1)))) if na > 1 else 0
                if (i, j) not in pairs:
                    pairs.append((i, j))
        col_pairs_map[r] = pairs
        for i, j in pairs:
            link_set.add((a_list[i], b_list[j]))
        # 仅在不会产生任何 X 交叉的前提下，挑选适度的分叉/汇合交流边
        cand_pairs = []
        for i in range(na):
            base_j = int(round(i * (nb - 1) / float(max(1, na - 1)))) if nb > 1 else 0
            for dj in (-1, 1):
                j = base_j + dj
                if 0 <= j < nb and (i, j) not in pairs:
                    if rng.random() < 0.45:
                        cand_pairs.append((r, i, j))
        rng.shuffle(cand_pairs)
        opt_edges.extend(cand_pairs)

    rng.shuffle(opt_edges)
    forward = collections.defaultdict(list)
    for u, v in link_set:
        forward[u].append(v)
    for r, i, j in opt_edges:
        pairs = col_pairs_map[r]
        if _crosses(pairs, i, j):
            continue
        u, v = cols[r][i], cols[r + 1][j]
        forward[u].append(v)
        if _count_paths(forward, start_id, guard_id, cap=600) < 600:
            link_set.add((u, v))
            pairs.append((i, j))
        else:
            forward[u].pop()

    # 排序保证同 seed 输出绝对稳定
    id_order = {c["id"]: idx for idx, c in enumerate(commits)}
    links = [{"from": u, "to": v, "kind": "path"}
             for u, v in sorted(link_set, key=lambda pair: (id_order[pair[0]], id_order[pair[1]]))]
    return {
        "schema": base.get("schema", SCHEMA_VERSION),
        "id": "%s_p%d" % (base.get("id") or ("expanded_%s_%s" % (layer, key)), int(seed) % 1000000),
        "map_key": key,
        "title": base.get("title") or map_name(layer, key),
        "layer": layer,
        "status": base.get("status") or "runtime_skeleton",
        "start": start_id,
        "guardian": guard_id,
        "lanes": lanes,
        "columns": COLUMNS,
        "segments": copy.deepcopy(base.get("segments") or []),
        "commits": commits,
        "links": links,
    }


def _assign_types_for_problem(layer, key, problem, rank_of, seed):
    label = "expanded-types:%s:%s:%d" % (layer, key, int(seed))
    chosen = None
    for attempt in range(6):
        salt = label if attempt == 0 else "%s:q%d" % (label, attempt)
        picked = _anneal_layout(problem, salt)
        if picked is not None and _layout_quality_ok(layer, key, problem, picked, rank_of=rank_of):
            chosen = picked
            break
    if chosen is None:
        for attempt in range(4):
            salt = "expanded-types:%s:%s:%d" % (layer, key, _FALLBACK_SEED)
            if attempt:
                salt += ":q%d" % attempt
            picked = _anneal_layout(problem, salt)
            if picked is not None and _layout_quality_ok(layer, key, problem, picked, rank_of=rank_of):
                chosen = picked
                break
    if chosen is None:
        return None
    return {problem["slots"][i]: TYPES[ti] for i, ti in enumerate(chosen)}


def assign_types(layer, key, seed):
    """按 seed 生成该图的内容槽类型；同 seed 可复现，不同 seed 通常不同。"""
    problem = _layout_problem(layer, key)
    skeleton = _load_skeleton_cached(layer, key)
    rank_of = {c["id"]: int(c["rank"]) for c in skeleton["commits"]}
    result = _assign_types_for_problem(layer, key, problem, rank_of, seed)
    if result is None:
        raise MapError("%s/%s: 找不到满足路线约束的类型布局" % (layer, key))
    return result


def _layout_quality_ok(layer, key, problem, types_index, rank_of=None):
    """与 expanded_maps_test 对齐的排布质量：不三连、战斗不全挤前半。"""
    if rank_of is None:
        skeleton = _load_skeleton_cached(layer, key)
        rank_of = {c["id"]: int(c["rank"]) for c in skeleton["commits"]}
    names = [TYPES[ti] for ti in types_index]
    max_runs = collections.Counter()
    early = total = 0
    for route in problem["routes"]:
        seq = [names[si] for si in route]
        run = 1
        for a, b in zip(seq, seq[1:]):
            run = run + 1 if a == b else 1
            max_runs[b] = max(max_runs[b], run)
        for si in route:
            if names[si] == "battle":
                total += 1
                if rank_of[problem["slots"][si]] <= 7:
                    early += 1
    if max_runs["battle"] > 3 or max_runs.get("shop", 0) > 2 or max_runs["event"] > 3:
        return False
    if not total:
        return False
    share = early / float(total)
    return 0.2 <= share <= 0.86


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
def _generate_cached(layer, key, seed, procedural=False):
    info = layer_info(layer)
    if procedural:
        skeleton = None
        types = None
        for attempt in range(5):
            sub_seed = int(seed) if attempt == 0 else int(seed) * 1009 + attempt * 73
            cand_sk = _build_procedural_skeleton(layer, key, sub_seed)
            try:
                cand_prob = _layout_problem_from_skeleton(cand_sk, layer, key)
            except MapError:
                continue
            rank_of = {c["id"]: int(c["rank"]) for c in cand_sk["commits"]}
            cand_types = _assign_types_for_problem(layer, key, cand_prob, rank_of, seed)
            if cand_types is not None:
                skeleton = cand_sk
                types = cand_types
                break
        if skeleton is None:
            skeleton = _load_skeleton_cached(layer, key)
            types = assign_types(layer, key, seed)
    else:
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

    # 战斗：严格按前/中/后段池化抽关，保证第 1 列温和开局、难度从易到难递进且同图不重关。
    battle_slots = [s for s in slots if s["type"] == "battle"]
    seg_pools = {seg: list(codes) for seg, codes in (info.get("segment_levels") or {}).items()}
    for codes in seg_pools.values():
        rng.shuffle(codes)
    used_levels = set()
    openers = [c for c in (info.get("opener_levels") or ()) if c in info["levels"]]
    rng.shuffle(openers)
    required = list(info.get("required_levels") or ())

    def _take_from(pool_list):
        while pool_list:
            cand = pool_list.pop(0)
            if cand not in used_levels:
                used_levels.add(cand)
                return cand
        return None

    # 1) 优先确保必出特征关（如第二层弹窗教学/破核关）落在对应段位
    for req_code in required:
        req_seg = next((seg for seg, codes in (info.get("segment_levels") or {}).items()
                        if req_code in codes), None)
        cands = [s for s in battle_slots if "level" not in s and (req_seg is None or s["segment"] == req_seg)]
        if not cands:
            cands = [s for s in battle_slots if "level" not in s]
        if cands:
            pick_slot = rng.choice(cands)
            pick_slot["level"] = req_code
            used_levels.add(req_code)

    # 2) 第一列（rank == 1）战斗固定从温和开局池抽取
    for slot in battle_slots:
        if "level" in slot:
            continue
        if slot["rank"] == 1 and openers:
            code = _take_from(openers)
            if code is not None:
                slot["level"] = code

    # 3) 其余战斗槽严格优先取本段池；本段抽完时再按相邻段（Seg1 绝不借用 Seg3）回退
    fallback_order = {1: (1, 2), 2: (2, 1, 3), 3: (3, 2, 1)}
    for slot in battle_slots:
        if "level" in slot:
            continue
        seg = int(slot.get("segment") or 1)
        code = None
        for fb in fallback_order.get(seg, (1, 2, 3)):
            code = _take_from(seg_pools.get(fb, []))
            if code is not None:
                break
        if code is None:
            leftover = [c for c in info["levels"] if c not in used_levels]
            code = leftover[0] if leftover else info["levels"][0]
            used_levels.add(code)
        slot["level"] = code

    # 事件 / 奖励 / 惩罚：按层复用内容池抽取（同 seed 不放回、可复现）。
    try:
        assigned = content_pools.draw_layer_slots(
            [{"id": s["id"], "type": s["type"], "segment": s["segment"]} for s in slots],
            rng, layer=layer)
    except Exception:  # 内容缺失时不让整张图生成失败，退化为占位节点。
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
        elif slot["type"] == "punishment":
            pun_id = got.get("punishment")
            if pun_id and content_pools.get_punishment(pun_id) is not None:
                slot["punishment"] = pun_id
            else:
                slot["punishment"] = content_pools.PUNISHMENT_POOL_ID
                slot["status"] = PLACEHOLDER
        elif slot["type"] == "shop":
            slot["pool"] = "runtime_shop"

    # 4 位中 Boss 跨两层按本局种子随机出场（每层 2 位，同局 4 位全遇不重复）
    mid_order = mid_boss_order_for_seed(seed)
    layer_mid_bosses = list(mid_order[:2] if layer == "runtime" else mid_order[2:4])
    boss_commits_sorted = sorted(
        (c for c in skeleton["commits"] if c.get("role") == "boss"),
        key=lambda c: (int(c.get("rank", 0)), str(c.get("id", ""))),
    )
    mid_boss_map = {
        c["id"]: layer_mid_bosses[i]
        for i, c in enumerate(boss_commits_sorted)
        if i < len(layer_mid_bosses)
    }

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
            item["boss"] = mid_boss_map.get(commit["id"], commit["boss"]) if role == "boss" else commit["boss"]
            item["buff_pool"] = commit.get("buff_pool") or "runtime"
        else:
            raise MapError("%s: 未知骨架 role: %r" % (key, role))
        commits.append(item)
    # 每个商店节点在生成时落一个固定店名；地图标签、右侧预览和进店共用。
    name_shop_nodes(commits, layer)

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


def generate(seed, layer="runtime", key=None, procedural=False):
    """生成一张 30 节点扩容地图（返回独立副本）。"""
    layer_info(layer)
    try:
        seed = int(seed)
    except (TypeError, ValueError):
        seed = 0
    if key is None:
        key = map_key_for_seed(seed, layer)
    data = _generate_cached(layer, key, seed, bool(procedural))
    return copy.deepcopy(data)


def generate_default(seed, layer="runtime"):
    """正式流程入口：layer + seed → 生成程序化 3 主线随机分支地图。"""
    return generate(seed, layer=layer, key=map_key_for_seed(seed, layer), procedural=True)
