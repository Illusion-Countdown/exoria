# -*- coding: utf-8 -*-
"""节点事件动态缩放：按地图位置深度（层 / 段 / 列）与节点随机种子调整数值收益与稀有度权重。

规则定位（遵循 docs/worldbuilding/WORLDBUILDING.md 5.2）：
- 商店、补给奖励、惩罚、奇遇在地图上统称为「林海事件 / 节点事件」；
- 部分结构性/离散收益保持固定（如内存扩格、插件名额、固定卡牌、坏死格修复等），
  但数值类正向收益（碎片、生命上限、回复、移速、百分比增幅等）和随机卡牌/插件稀有度
  会随节点在地图上出现的位置深度平滑提升，并附带适度的同局可复现随机浮动。

纯逻辑层（不依赖 pygame / ui）。
"""
import copy
import random

from memory_run.core.cards import CARD_DEFS

# 随位置缩放的正向数值类效果键（结构性/离散效果不缩放，保持稳定）
_SCALABLE_DELTA_TYPES = frozenset({
    "shards", "hp", "max_hp", "speed", "write_power",
})
_SCALABLE_PCT_TYPES = frozenset({
    "work_regen_pct", "write_damage_pct",
})
# 随机/多选卡牌与插件效果：附加 rarity_tier（1–4）提升深处高稀有度出现概率
_RARITY_TAGGED_TYPES = frozenset({
    "card_random", "card_random_upgraded", "card_draft", "grant_plugin", "plugin_draft",
})

# 按深度档位（1 前段 / 2 中段 / 3 后段或二层中前 / 4 二层后段）的稀有度权重（兼容 0–3 稀有度）
RARITY_WEIGHTS_BY_TIER = {
    1: {0: 1.00, 1: 0.45, 2: 0.14, 3: 0.06},
    2: {0: 0.85, 1: 1.00, 2: 0.48, 3: 0.22},
    3: {0: 0.55, 1: 1.00, 2: 0.95, 3: 0.50},
    4: {0: 0.35, 1: 0.95, 2: 1.35, 3: 0.85},
}


def depth_profile(commit=None, layer="runtime"):
    """计算某地图节点的深度参数：segment(1-3)、rank(0-14)、缩放倍率、稀有度档位与标签。"""
    c = commit if isinstance(commit, dict) else {}
    rank = int(c.get("rank") or 0)
    seg = int(c.get("segment") or 0)
    if seg not in (1, 2, 3):
        if rank <= 4:
            seg = 1
        elif rank <= 9:
            seg = 2
        else:
            seg = 3
    layer_idx = 1 if str(layer or "runtime") == "application" else 0
    # 归一化进度 0.0（起点）→ 1.0（守卫前）
    progress = max(0.0, min(1.0, rank / 13.0)) if rank > 0 else ((seg - 1) * 0.45)
    # 奇遇事件基础倍率：一层前段 ~0.95 → 一层后段 ~1.40；二层再叠 +0.20
    event_mult = 0.94 + progress * 0.46 + layer_idx * 0.20
    # 补给奖励房已有三段 stage_values，这里叠加列内微调 + 二层加成
    reward_mult = 0.96 + (progress * 0.12) + layer_idx * 0.18
    if layer_idx == 0:
        rarity_tier = seg                           # 1 / 2 / 3
    else:
        rarity_tier = 2 if seg == 1 else (3 if seg == 2 else 4)
    seg_cn = {1: "前段", 2: "中段", 3: "后段"}[seg]
    layer_cn = "应用层" if layer_idx else "运行时层"
    return {
        "layer": str(layer or "runtime"),
        "layer_idx": layer_idx,
        "segment": seg,
        "rank": rank,
        "progress": progress,
        "event_mult": event_mult,
        "reward_mult": reward_mult,
        "rarity_tier": rarity_tier,
        "depth_label": "%s · %s" % (layer_cn, seg_cn),
    }


def _scale_int(base, mult, rng, jitter=0.14):
    """按倍率与适度随机扰动缩放正整数收益，确保不低于合理下限。"""
    if base <= 0:
        return base
    factor = mult * rng.uniform(1.0 - jitter, 1.0 + jitter)
    val = int(round(base * factor))
    # 防止前段缩得太少或后段原地踏步
    floor_v = max(1, base - 1) if mult < 1.05 else max(base, 1)
    return max(floor_v, val)


def scale_node_content(content, kind, commit=None, layer="runtime", seed=0):
    """按地图节点位置深度与随机种子动态派生节点事件内容副本。

    - 只缩放正向收益（gain），不篡改结构性代价或离散机制；
    - 同一局同一节点可复现，不同节点/不同种子具有自然浮动；
    - 随机卡牌/插件收益自动写入 ``rarity_tier``，越深入高稀有度概率越高。
    """
    if not isinstance(content, dict):
        return content
    out = copy.deepcopy(content)
    prof = depth_profile(commit=commit, layer=layer)
    cid = str((commit or {}).get("id") or out.get("id") or "node")
    rng = random.Random("node_scale:%s:%s:%s:%s" % (int(seed or 0), prof["layer"], cid, kind))
    mult = prof["reward_mult"] if kind == "reward" else prof["event_mult"]
    tier = prof["rarity_tier"]

    if kind in ("event", "reward"):
        for opt in out.get("options") or []:
            for eff in opt.get("gain") or []:
                etype = eff.get("type")
                if etype in _SCALABLE_DELTA_TYPES:
                    delta = int(eff.get("delta", 0) or 0)
                    if delta > 0:
                        eff["delta"] = _scale_int(delta, mult, rng)
                elif etype in _SCALABLE_PCT_TYPES:
                    pct = int(eff.get("pct", 0) or 0)
                    if pct > 0:
                        eff["pct"] = _scale_int(pct, mult, rng)
                elif etype in _RARITY_TAGGED_TYPES:
                    # 固定指定 id 的插件不打随机池标签，其余随机/三选一全部接入稀有度权重
                    if etype == "grant_plugin" and eff.get("id"):
                        continue
                    eff["rarity_tier"] = tier

    out["_node_depth_label"] = prof["depth_label"]
    out["_rarity_tier"] = tier
    out["_depth_mult"] = round(mult, 2)
    return out


def weighted_card_pick(run, keys, count, rarity_tier=None):
    """按位置稀有度档位加权不放回抽卡（无 tier 时若持有探索稀有度插件也可提升档位）。"""
    pool = list(keys or [])
    if not pool:
        return []
    n = max(1, int(count or 1))
    bonus_tier = run.event_rarity_bonus() if hasattr(run, "event_rarity_bonus") else 0
    if rarity_tier is None and bonus_tier <= 0:
        return [run.rng.choice(pool) for _ in range(n)]
    eff_tier = min(4, max(1, int(rarity_tier or 1) + int(bonus_tier)))
    wmap = RARITY_WEIGHTS_BY_TIER.get(eff_tier, RARITY_WEIGHTS_BY_TIER[2])
    picked = []
    avail = list(pool)
    for _ in range(n):
        if not avail:
            avail = list(pool)
        weights = [
            float(wmap.get(int((CARD_DEFS.get(k) or {}).get("rarity", 0) or 0), 1.0))
            for k in avail
        ]
        choice = run.rng.choices(avail, weights=weights, k=1)[0]
        picked.append(choice)
        if choice in avail:
            avail.remove(choice)
    return picked


def weighted_plugin_pick(run, candidate_ids, catalog, count, rarity_tier=None):
    """按位置稀有度档位加权不放回抽插件（叠加探索类插件的稀有度档位加成）。"""
    pool = list(candidate_ids or [])
    if not pool:
        return []
    n = max(1, min(len(pool), int(count or 1)))
    bonus_tier = run.event_rarity_bonus() if hasattr(run, "event_rarity_bonus") else 0
    if rarity_tier is None and bonus_tier <= 0:
        return run.rng.sample(pool, n)
    eff_tier = min(4, max(1, int(rarity_tier or 1) + int(bonus_tier)))
    wmap = RARITY_WEIGHTS_BY_TIER.get(eff_tier, RARITY_WEIGHTS_BY_TIER[2])
    by_id = getattr(catalog, "by_id", None) or {}
    picked = []
    avail = list(pool)
    for _ in range(n):
        weights = [
            float(wmap.get(int((by_id.get(pid) or {}).get("rarity", 0) or 0), 1.0))
            for pid in avail
        ]
        choice = run.rng.choices(avail, weights=weights, k=1)[0]
        picked.append(choice)
        avail.remove(choice)
    return picked
