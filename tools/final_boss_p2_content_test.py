# -*- coding: utf-8 -*-
"""P2 Sweep 内容配置回归：遭遇、六技能占位表、标记挂载、Buff 与阶段过渡。"""
import copy
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run.content.final_sweep import (
    FINAL_BOSS_POSITION, FINAL_MARK_POSITIONS, P2_SKILL_FIELDS,
    load_p2_sweep_config, validate_p2_sweep,
)
from memory_run.core.final_contract import (
    FINAL_BOSS_DEFAULT_POS, FINAL_BOSS_KIND, FINAL_MARK_KIND, FINAL_MARK_LAYOUT,
)


def main():
    data = load_p2_sweep_config()
    assert not validate_p2_sweep(data), validate_p2_sweep(data)
    assert data["value_status"] == "placeholder"

    # 正式遭遇：Boss 实体可攻击，初始无连接；四标记沿用 P1 同一布局。
    boss = data["boss"]
    assert boss["id"] == "runtime_final" and boss["kind"] == FINAL_BOSS_KIND
    assert boss["appearance"] == "entity"
    assert tuple(boss["p"]) == FINAL_BOSS_POSITION == tuple(FINAL_BOSS_DEFAULT_POS)
    assert boss["hp"] == 850 and boss["radius_design"] == 40
    for key in ("hostile", "selectable", "targetable", "damageable"):
        assert boss[key] is True, key
    assert boss["move"] == {
        "speed_design": 95, "stop_distance_design": 105, "margin_design": 30}
    assert data["edges"] == []

    assert len(data["marks"]) == 4
    for p2_mark in data["marks"]:
        assert p2_mark["id"] == "final_mark_" + p2_mark["slot"]
        assert p2_mark["name"] == "MARK.%s.%s" % (p2_mark["slot"].upper(), p2_mark["role"])
        assert p2_mark["kind"] == FINAL_MARK_KIND
        assert tuple(p2_mark["p"]) == FINAL_MARK_POSITIONS[p2_mark["slot"]]
        assert p2_mark["role"] == FINAL_MARK_LAYOUT[p2_mark["slot"]]["role"]
        assert p2_mark["dormant"] is False and p2_mark["linked"] is False
        for key in ("hostile", "selectable", "targetable", "damageable", "collectible"):
            assert p2_mark[key] is False, (p2_mark["id"], key)
        assert p2_mark["immortal"] is True and p2_mark["gc_exempt"] is True

    # 五个主动技能 + 独立的标记挂载，共六项；每个字段都落成配置。
    assert set(data["skills"]) == set(P2_SKILL_FIELDS) - {"mark_attach"}
    for key, fields in P2_SKILL_FIELDS.items():
        block = data["mark_attach"] if key == "mark_attach" else data["skills"][key]
        for field in fields:
            assert field in block, (key, field)
    contact = data["skills"]["contact_combo"]
    assert (contact["trigger_distance_design"], contact["radius_design"]) == (175, 145)
    assert contact["half_angle_rad"] == 0.50 and contact["combo_hits"] == 2
    assert contact["windup_s"] == [0.50, 0.58]
    assert contact["round_interval_s"] == [1.2, 1.5]
    assert contact["damage_per_hit"] == 8.0 and contact["applies_stun"] is False
    quake = data["skills"]["stack_quake"]
    assert (quake["trigger_range_design"], quake["max_radius_design"]) == (210, 180)
    assert (quake["trigger_chance"], quake["roll_interval_s"], quake["cooldown_s"]) == (0.37, 0.55, 5.0)
    assert (quake["expand_s"], quake["hold_s"], quake["fade_s"]) == (1.55, 0.25, 0.40)
    assert (quake["damage"], quake["stun_s"], quake["recover_s"]) == (20.0, 2.0, 1.5)
    dash = data["skills"]["jmp_dash"]
    assert (dash["min_range_design"], dash["max_range_design"]) == (250, 560)
    assert (dash["cooldown_s"], dash["windup_s"], dash["speed_design"]) == (6.0, 0.28, 1050)
    assert (dash["hit_radius_bonus_design"], dash["damage"], dash["knockback_design"]) == (45, 12.0, 60)
    assert (dash["recover_s"], dash["applies_stun"]) == (0.55, False)
    row = data["skills"]["row_scan"]
    assert (row["trigger_range_design"], row["radius_design"], row["half_angle_rad"]) == (250, 250, 1.10)
    assert (row["cooldown_s"], row["windup_s"], row["damage"]) == (8.0, 0.85, 14.0)
    assert (row["knockback_design"], row["recover_s"], row["applies_stun"]) == (90, 0.60, False)
    rush = data["skills"]["address_rush"]
    assert rush["trigger_min_distance_design"] == 400 and rush["cooldown_s"] == 10.0
    assert rush["fan_windup_s"] == [0.20, 0.30] and rush["fan_count"] == 5
    assert (rush["fan_half_angle_rad"], rush["fan_speed_design"], rush["fan_radius_design"]) == (0.50, 750, 8)
    assert (rush["fan_damage"], rush["fan_life_s"], rush["fan_delay_s"]) == (5.0, 2.0, 0.35)
    assert (rush["chase_speed_design"], rush["catch_radius_bonus_design"]) == (330, 25)
    assert (rush["catch_damage"], rush["catch_player_stun_s"], rush["recover_s"]) == (10.0, 0.35, 0.45)
    assert (rush["cut_stun_boss_s"], rush["on_cut"], rush["on_catch"]) == (
        1.5, "break_all_mark_links", "quake_pulse")

    # 标记挂载：P2 最多 3 条、逐标记 10s 禁连；低血优先回血，其余三角色随机池。
    attach = data["mark_attach"]
    assert attach["max_active_links"] == 3
    assert attach["break_lockout_s"] == 10.0 and attach["lockout_scope"] == "per_mark"
    assert (attach["cooldown_s"], attach["cast_s"], attach["low_hp_priority_ratio"]) == (9.0, 0.45, 0.60)
    assert attach["low_hp_priority_role"] == "REFILL"
    assert attach["otherwise_roles"] == ["WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"]
    assert attach["fallback_any_available"] is True

    buffs = data["buffs"]
    assert set(buffs) == {"REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"}
    assert all(block["status"] == "placeholder" for block in buffs.values())
    assert buffs["REFILL"]["heal_per_second"] == 5.0
    assert buffs["REFILL"]["heal_cap"] == "boss_max_hp"
    assert buffs["WRITE_PROTECT"]["damage_taken_multiplier"] == 0.55
    assert buffs["SHORT_SPAWN"]["summon_kind"] == "SHORT"
    assert buffs["SHORT_SPAWN"]["summon_count"] == 1
    assert buffs["SHORT_SPAWN"]["summon_interval_s"] > 0
    assert buffs["SHORT_SPAWN"]["max_alive_per_link"] == 1
    assert buffs["SHORT_SPAWN"]["summon_hp"] == 24
    assert buffs["OVERCLOCK"]["damage_multiplier"] > 1
    assert buffs["OVERCLOCK"]["attack_rate_multiplier"] > 1

    # 自然 AI 优先级与阶段交接：v0.2 明确 HP 归零转 Compact，开场回 30%。
    assert data["ai"]["natural_priority"] == [
        "address_rush", "jmp_dash", "row_scan",
        "mark_attach", "stack_quake", "contact_combo"]
    assert data["ai"]["fallback"] == "chase"
    assert data["transitions"] == {
        "enter": {"from_phase": "mark", "trigger": "p1_cleared", "boss_active": True},
        "exit": {"trigger": "boss_hp_zero", "to_phase": "compact", "next_boss_hp_ratio": 0.30},
    }

    # 每次加载都是独立副本。
    first = load_p2_sweep_config()
    first["buffs"]["REFILL"]["heal_per_second"] = 999
    assert load_p2_sweep_config()["buffs"]["REFILL"]["heal_per_second"] == 5.0

    # 坏数据拒绝：漏技能、超连接上限、漏 Buff、旧 50% 过渡、错标记状态/坐标。
    bad = copy.deepcopy(data)
    bad["skills"].pop("row_scan")
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["mark_attach"]["max_active_links"] = 4
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["mark_attach"]["break_lockout_s"] = 0
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["buffs"].pop("OVERCLOCK")
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["REFILL"] = "not-an-object"
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["OVERCLOCK"]["attack_rate_multiplier"] = 0.5
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["transitions"]["exit"]["next_boss_hp_ratio"] = 0.50
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["marks"][0]["dormant"] = True
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["marks"][2]["p"] = [0.18, 0.50]
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["boss"]["targetable"] = False
    assert validate_p2_sweep(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["contact_combo"].pop("damage_per_hit")
    assert validate_p2_sweep(bad)

    print("FINAL BOSS P2 CONTENT OK")


if __name__ == "__main__":
    main()
