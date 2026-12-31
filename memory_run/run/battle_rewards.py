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
# 战后永久面板成长：让每场战斗都带来清晰可感、但不过度膨胀的属性跃升
BATTLE_ATK_ADD = 1.0
BATTLE_PERFECT_ATK_BONUS = 1.0
BATTLE_CRIT_RATE_ADD = 0.01
BATTLE_PERFECT_CRIT_DMG_ADD = 0.03
BOSS_ATK_ADD = 3.0
BOSS_CRIT_RATE_ADD = 0.02
BOSS_CRIT_DMG_ADD = 0.10
GUARDIAN_ATK_ADD = 5.0
GUARDIAN_CRIT_RATE_ADD = 0.03
GUARDIAN_CRIT_DMG_ADD = 0.15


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
            "atk_add": GUARDIAN_ATK_ADD if first else 0.0,
            "crit_rate_add": GUARDIAN_CRIT_RATE_ADD if first else 0.0,
            "crit_dmg_add": GUARDIAN_CRIT_DMG_ADD if first else 0.0,
            "full_heal": bool(first), "repair_dead": 0, "card_pick": 0,
            "perfect": False, "hp_spent": float(hp_spent or 0.0),
        }
    if kind == "boss":
        return {
            "kind": "boss", "node_type": kind, "mode": mode, "title": "Boss 补给",
            "base_shards": BOSS_SHARDS, "bonus_shards": 0, "shards": BOSS_SHARDS,
            "heal_hp": BOSS_HEAL, "max_hp_add": 0,
            "atk_add": BOSS_ATK_ADD,
            "crit_rate_add": BOSS_CRIT_RATE_ADD,
            "crit_dmg_add": BOSS_CRIT_DMG_ADD,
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
        "atk_add": BATTLE_ATK_ADD + (BATTLE_PERFECT_ATK_BONUS if perfect else 0.0),
        "crit_rate_add": BATTLE_CRIT_RATE_ADD,
        "crit_dmg_add": BATTLE_PERFECT_CRIT_DMG_ADD if perfect else 0.0,
        "full_heal": False,
        "repair_dead": 1 if perfect else 0, "card_pick": 0,
        "perfect": perfect, "hp_spent": spent,
    }


def apply_settlement(run, settlement):
    """把结算基础奖励与战后永久面板成长一次性写入 RunState；返回实际生效值。"""
    atk_add = float(settlement.get("atk_add", 0.0) or 0.0)
    cr_add = float(settlement.get("crit_rate_add", 0.0) or 0.0)
    cd_add = float(settlement.get("crit_dmg_add", 0.0) or 0.0)
    out = {"heal_hp": 0, "max_hp_add": 0, "repair_dead": 0,
           "shards": int(settlement.get("shards", 0) or 0),
           "atk_add": atk_add, "crit_rate_add": cr_add, "crit_dmg_add": cd_add}
    kind = settlement.get("kind")
    if atk_add > 0.0:
        run.atk_bonus = float(getattr(run, "atk_bonus", 0.0) or 0.0) + atk_add
    if cr_add > 0.0:
        run.crit_rate_bonus = float(getattr(run, "crit_rate_bonus", 0.0) or 0.0) + cr_add
    if cd_add > 0.0:
        run.crit_dmg_bonus = float(getattr(run, "crit_dmg_bonus", 0.0) or 0.0) + cd_add
    if kind == "guardian_enter_next":
        run.max_hp = int(run.max_hp) + GUARDIAN_MAX_HP_ADD
        run.hp = run.max_hp
        if out["shards"]:
            run.shards = int(run.shards) + out["shards"]
        out["max_hp_add"] = GUARDIAN_MAX_HP_ADD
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
