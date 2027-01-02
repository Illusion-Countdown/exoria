# -*- coding: utf-8 -*-
"""战斗结算奖励：普通 17 战 / 中途 Boss / 层守卫 的固定奖励规则。

奖励入账在 App.on_battle_finished -> settlement 确认流程里完成；本模块只做
纯规则计算与一次性原子入账，便于测试防重复、回溯与规则边界。
"""
BASE_SHARDS = {
    "ANNIHILATE": 3,
    "TIMED_CLEAR": 4,
    "BREAK_CORE": 4,
    "TIMED_BREAK_CORE": 5,
}
NORMAL_HEAL = 15
BOSS_HEAL = 35
BOSS_SHARDS = 8
BOSS_CARD_CHOICES = 5
BOSS_CARD_PICK = 2
GUARDIAN_MAX_HP_ADD = 16
GUARDIAN_SHARDS = 5
# 战后永久等级成长（统一采用 Lv.1~15 等级制：每级固定提升对应基础词条，增强升级实感）
BATTLE_LEVEL_GAINS = {"atk": 1}
BATTLE_PERFECT_LEVEL_GAINS = {"atk": 1, "crit_rate": 1}
BOSS_LEVEL_GAINS = {"atk": 1, "crit_rate": 1, "crit_dmg": 1}
GUARDIAN_LEVEL_GAINS = {"max_hp": 1, "atk": 1, "crit_rate": 1, "crit_dmg": 1}


def base_shards(mode):
    mode = str(mode or "ANNIHILATE").strip().upper()
    if mode not in BASE_SHARDS:
        raise ValueError("未知战斗目标: %s" % mode)
    return int(BASE_SHARDS[mode])


def make_settlement(mode="ANNIHILATE", node_type="battle",
                    hp_spent=0.0, layer_index=0):
    """返回单场结算明细；不直接改 RunState（由 apply_settlement 入账）。"""
    mode = str(mode or "ANNIHILATE").strip().upper()
    if mode not in BASE_SHARDS:
        raise ValueError("未知战斗目标: %s" % mode)
    kind = str(node_type or "battle")
    if kind == "guardian":
        first = int(layer_index or 0) == 0
        g_shards = GUARDIAN_SHARDS if first else 0
        return {
            "kind": "guardian_enter_next" if first else "guardian_final",
            "node_type": kind, "mode": mode, "title": "层守卫突破" if first else "远征完成",
            "base_shards": g_shards, "bonus_shards": 0, "shards": g_shards,
            "heal_hp": 0, "max_hp_add": GUARDIAN_MAX_HP_ADD if first else 0,
            "level_gains": dict(GUARDIAN_LEVEL_GAINS) if first else {},
            "full_heal": bool(first), "repair_dead": 0, "card_pick": 0,
            "perfect": False, "hp_spent": float(hp_spent or 0.0),
        }
    if kind == "boss":
        return {
            "kind": "boss", "node_type": kind, "mode": mode, "title": "Boss 补给",
            "base_shards": BOSS_SHARDS, "bonus_shards": 0, "shards": BOSS_SHARDS,
            "heal_hp": BOSS_HEAL, "max_hp_add": 0,
            "level_gains": dict(BOSS_LEVEL_GAINS),
            "full_heal": False,
            "repair_dead": 0, "card_pick": BOSS_CARD_PICK,
            "card_choices": BOSS_CARD_CHOICES, "perfect": False,
            "hp_spent": float(hp_spent or 0.0),
        }
    spent = max(0.0, float(hp_spent or 0.0))
    perfect = spent <= 1e-6
    base = int(BASE_SHARDS[mode])
    bonus = base // 2 if perfect else 0
    return {
        "kind": "battle", "node_type": "battle", "mode": mode,
        "title": "完美通关" if perfect else "战斗胜利",
        "base_shards": base, "bonus_shards": bonus, "shards": base + bonus,
        "heal_hp": 0 if perfect else NORMAL_HEAL,
        "max_hp_add": 0,
        "level_gains": dict(BATTLE_PERFECT_LEVEL_GAINS if perfect else BATTLE_LEVEL_GAINS),
        "full_heal": False,
        "repair_dead": 1 if perfect else 0, "card_pick": 0,
        "perfect": perfect, "hp_spent": spent,
    }


def apply_settlement(run, settlement):
    """把结算基础奖励与战后永久属性等级成长一次性写入 RunState；返回实际生效值。"""
    lv_gains = dict(settlement.get("level_gains") or {})
    applied_levels = {}
    out = {"heal_hp": 0, "max_hp_add": 0, "repair_dead": 0,
           "shards": int(settlement.get("shards", 0) or 0),
           "level_gains": applied_levels}
    kind = settlement.get("kind")
    for skey, delta in lv_gains.items():
        if int(delta or 0) <= 0:
            continue
        if kind == "guardian_enter_next" and skey == "max_hp":
            # 跨层守卫生命上限等级 +1（固定 +16，与 GUARDIAN_MAX_HP_ADD 同源，不重复叠加）
            _o, _n, g, _m = run.upgrade_stat_level("max_hp", int(delta), heal_hp=False)
            if g > 0:
                applied_levels["max_hp"] = g
                out["max_hp_add"] = g * GUARDIAN_MAX_HP_ADD
        elif hasattr(run, "upgrade_stat_level"):
            _o, _n, g, _m = run.upgrade_stat_level(skey, int(delta), heal_hp=False)
            if g > 0:
                applied_levels[skey] = g
    if kind == "guardian_enter_next":
        if out["max_hp_add"] <= 0:
            # 即使生命等级已满 15 级，跨层守卫仍保底给 +16 生命上限与全额回满
            run.max_hp = int(run.max_hp) + GUARDIAN_MAX_HP_ADD
            out["max_hp_add"] = GUARDIAN_MAX_HP_ADD
        run.hp = run.max_hp
        if out["shards"]:
            run.shards = int(run.shards) + out["shards"]
        out["heal_hp"] = run.max_hp
        return out
    if kind == "guardian_final":
        return out
    heal = int(settlement.get("heal_hp", 0) or 0)
    if heal > 0:
        before = float(run.hp)
        run.hp = min(float(run.max_hp), float(run.hp) + heal)
        out["heal_hp"] = max(0.0, float(run.hp) - before)
    if out["shards"]:
        run.shards = int(run.shards) + out["shards"]
    repair = int(settlement.get("repair_dead", 0) or 0)
    if repair > 0 and getattr(run.deck.grid, "dead", None):
        # 免费修复：cost_per=0 复用 repair_dead 仅修复坏死格（不自动装配仓库卡）。
        out["repair_dead"] = int(run.repair_dead(repair, 0))
    return out


def draw_boss_card_choices(run, count=BOSS_CARD_CHOICES):
    """Boss 选牌的候选：本层可用卡池去重随机展示 5 张。"""
    try:
        pool, _weights = run.card_pool()
        keys = []
        for k in list(pool):
            if k not in keys:
                keys.append(k)
        if not keys:
            return []
        n = min(int(count), len(keys))
        return list(run.rng.sample(keys, n))
    except Exception:
        return []
