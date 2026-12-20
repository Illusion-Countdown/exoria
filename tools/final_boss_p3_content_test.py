# -*- coding: utf-8 -*-
"""P3 Compact 内容配置回归：遭遇/过渡、标记 HP 与回收、Boss 30% 规则、十技能占位表。

配置断言只读 JSON；运行态断言用 A 的正式 Battle 当前占位实现交叉核对，
确保文档、配置与实机口径一致。所有数字均为占位/待调，不是平衡结论。
"""
import copy
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.battle.final_boss import FinalBossMixin
from memory_run.battle.constants import PLAYER_R, wf, ws
from memory_run.const import H, PLAY, W
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.content.final_compact import (
    FINAL_BOSS_POSITION, FINAL_MARK_POSITIONS, P3_MARK_COLLISION_RATIOS,
    P3_MARK_MAX_HP, P3_MARK_UNIT_HP, P3_MARK_UNITS,
    P3_SKILL_FIELDS, P3_SKILL_ORDER, P3_TRANSITIONS,
    load_p3_compact_config, validate_p3_compact,
)
from memory_run.content.final_sweep import load_p2_sweep_config
from memory_run.core.final_contract import (
    FINAL_BOSS_DEFAULT_POS, FINAL_BOSS_KIND, FINAL_MARK_KIND, FINAL_MARK_LAYOUT,
    FINAL_MARK_MAX_HP as CONTRACT_MARK_MAX_HP,
    FINAL_MARK_ROLES, FINAL_MARK_SLOTS as CONTRACT_MARK_SLOTS,
    FINAL_PHASE_COMPACT,
)
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def close(left, right, tol=1e-6):
    return abs(float(left) - float(right)) <= tol


# ====================================================================== 配置


def test_config(data):
    assert not validate_p3_compact(data), validate_p3_compact(data)
    assert data["schema"] == 1
    assert data["id"] == "final_boss_p3_compact"
    assert data["code"] == "RUNTIME_FINAL_P3" and data["phase"] == "compact"
    assert data["value_status"] == "placeholder"

    # ---------- 遭遇与阶段：Boss 位置/血量继承 P2，四标记沿用 #172 契约。
    boss = data["boss"]
    p2 = load_p2_sweep_config()
    assert boss["id"] == "runtime_final" and boss["kind"] == FINAL_BOSS_KIND
    assert boss["appearance"] == "entity" and boss["name"]
    assert tuple(boss["p"]) == FINAL_BOSS_POSITION == tuple(FINAL_BOSS_DEFAULT_POS)
    assert boss["max_hp"] == p2["boss"]["hp"] == 600
    assert boss["radius_design"] == p2["boss"]["radius_design"] == 40
    assert boss["hp_ratio_on_enter"] == 0.30
    assert boss["hp_on_enter"] == boss["max_hp"] * boss["hp_ratio_on_enter"] == 180
    for key in ("stationary", "hostile", "selectable", "targetable", "damageable"):
        assert boss[key] is True, key

    assert len(data["marks"]) == 4
    assert set(FINAL_MARK_ROLES) == set(P3_MARK_UNITS) == set(P3_MARK_MAX_HP)
    for p3_mark in data["marks"]:
        slot, role = p3_mark["slot"], p3_mark["role"]
        assert CONTRACT_MARK_SLOTS.count(slot) == 1
        assert p3_mark["id"] == "final_mark_" + slot
        assert p3_mark["name"] == "MARK.%s.%s" % (slot.upper(), role)
        assert p3_mark["kind"] == FINAL_MARK_KIND
        assert role == FINAL_MARK_LAYOUT[slot]["role"]
        assert tuple(p3_mark["p"]) == FINAL_MARK_POSITIONS[slot]
        assert tuple(p3_mark["p"]) == tuple(FINAL_MARK_LAYOUT[slot]["p"])
        assert p3_mark["dormant"] is False and p3_mark["linked"] is True
        for key in ("hostile", "selectable", "targetable", "damageable"):
            assert p3_mark[key] is True, (p3_mark["id"], key)
        assert p3_mark["collectible"] is False
        assert p3_mark["immortal"] is True and p3_mark["gc_exempt"] is True
        # 四标记 HP 与分格：上 400（4 格），其余 200（2 格），每格 100。
        assert p3_mark["unit_hp"] == P3_MARK_UNIT_HP == 100.0
        assert p3_mark["units"] == P3_MARK_UNITS[role]
        assert p3_mark["max_hp"] == P3_MARK_MAX_HP[role] == CONTRACT_MARK_MAX_HP[role]
        assert p3_mark["max_hp"] == p3_mark["unit_hp"] * p3_mark["units"]
        assert p3_mark["collision_damage_ratio"] == P3_MARK_COLLISION_RATIOS[role]
    assert {role: data["marks"][index]["max_hp"] for index, role in enumerate(
        ("REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"))} == {
        "REFILL": 400, "WRITE_PROTECT": 200, "SHORT_SPAWN": 200, "OVERCLOCK": 200}
    assert {role: data["marks"][index]["collision_damage_ratio"] for index, role in enumerate(
        ("REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"))} == {
        "REFILL": 0.12, "WRITE_PROTECT": 0.06, "SHORT_SPAWN": 0.04, "OVERCLOCK": 0.06}
    assert data["edges"] == [
        {"src": "runtime_final", "dst": "final_mark_" + slot, "kind": "STRONG", "role": role}
        for slot, role in (
            ("top", "REFILL"), ("bottom", "WRITE_PROTECT"),
            ("left", "SHORT_SPAWN"), ("right", "OVERCLOCK"))]

    # ---------- Boss 血量：30% 锁只看回血标记存活；回血只在连接时生效。
    assert data["boss_hp_rules"] == {
        "status": "placeholder",
        "lock": {
            "role": "REFILL", "requires_alive": True, "requires_link": False,
            "floor_ratio": 0.30, "release_on": "REFILL_destroyed",
        },
        "defeat": {"trigger": "boss_hp_zero"},
    }

    # ---------- 标记规则：无敌帧、CUT、5 秒重连、撞击百分比。
    assert data["mark_rules"] == {
        "status": "placeholder",
        "max_active_links": 4,
        "link_kind": "STRONG",
        "hit_iframe_s": 0.35,
        "cut_hp_damage": 100.0,
        "cut_breaks_link": True,
        "cut_disables_buff": True,
        "cut_ignores_hit_iframe": True,
        "reconnect_delay_s": 5.0,
        "reconnect_requires_alive": True,
        "reconnect_one_link_per_mark": True,
        "destroy_requires_hp_zero": True,
        "destroy_forced_gc": True,
        "destroy_removes_link": True,
        "destroy_permanently_loses_buff": True,
        "collision_hp_source": "boss_max_hp",
        "collision_boss_hp_floor": 1.0,
    }

    # ---------- 四 Buff 占位。
    buffs = data["buffs"]
    assert set(buffs) == {"REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"}
    assert all(block["status"] == "placeholder" for block in buffs.values())
    assert buffs["REFILL"] == {
        "status": "placeholder", "requires_alive": True, "requires_link": True,
        "heal_per_second": 5.0, "heal_cap": "boss_max_hp",
    }
    assert buffs["WRITE_PROTECT"] == {
        "status": "placeholder", "requires_link": True,
        "damage_taken_multiplier": 0.55,
    }
    assert buffs["SHORT_SPAWN"] == {
        "status": "placeholder", "requires_link": True, "summon_kind": "SHORT",
        "summon_count": 1, "first_summon_delay_s": 1.0, "summon_interval_s": 6.0,
        "max_alive_per_link": 1, "summon_hp": 12, "summon_radius_design": 18,
        "spawn_distance_design": 170, "spawn_margin_design": 40,
        "source_mark_scoped": True, "persistent_while_linked": True,
    }
    assert buffs["OVERCLOCK"] == {
        "status": "placeholder", "requires_link": True, "damage_multiplier": 1.20,
        "attack_rate_multiplier": 1.0, "applies_to": "direct_skill_damage",
    }

    # ---------- AI：站桩、十技能轮转、虚弱额外延迟但仍会施放。
    assert data["ai"] == {
        "status": "placeholder",
        "mode": "stationary_round_robin",
        "skill_order": list(P3_SKILL_ORDER),
        "first_cast_delay_s": 1.5,
        "cooldown_after_cast_s": 2.6,
        "action_lock_s": 0.35,
        "weakened": {
            "trigger": "all_marks_destroyed", "flag": "final_weak",
            "gate_delay_s": 3.0, "pauses_cooldown_during_gate": True,
            "casts_again": True,
        },
    }

    # ---------- 十技能：字段齐全、全部占位，逐项锁定当前实机占位值。
    skills = data["skills"]
    assert tuple(skills) == P3_SKILL_ORDER
    assert set(P3_SKILL_FIELDS) == set(P3_SKILL_ORDER)
    for key, fields in P3_SKILL_FIELDS.items():
        assert skills[key]["status"] == "placeholder", key
        for field in fields:
            assert field in skills[key], (key, field)
        assert skills[key]["display_name"].strip() and skills[key]["type"].strip()

    pulse = skills["pulse_shot"]
    assert pulse["aim_at_player_on_cast"] is True
    assert pulse["projectile_count"] == 3
    assert pulse["fan_angle_offsets_rad"] == [-0.08, 0.0, 0.08]
    assert (pulse["speed_design"], pulse["radius_design"], pulse["life_s"], pulse["damage"]) == (
        420, 6, 6.0, 4.0)
    assert pulse["damage_scaled_by_overclock"] is True

    footprint = skills["footprint_blast"]
    assert footprint["anchor"] == "player_position_at_cast" and footprint["same_anchor"] is True
    assert footprint["circle_count"] == 3
    assert footprint["trigger_delays_s"] == [0.5, 0.9, 1.3]
    assert (footprint["radius_design"], footprint["damage"]) == (140, 8.0)
    assert footprint["damage_scaled_by_overclock"] is True

    volley = skills["short_volley"]
    assert (volley["summon_kind"], volley["summon_count"], volley["summon_hp"]) == ("SHORT", 5, 12)
    assert (volley["summon_radius_design"], volley["spawn_distance_design"]) == (18, 170)
    assert (volley["spawn_angle_rad"], volley["spawn_margin_design"]) == (1.7, 40)
    assert volley["spawn_pattern"] == "same_point" and volley["uses_normal_short_ai"] is True
    assert volley["damage_scaled_by_overclock"] is False

    zone = skills["reserved_zone"]
    assert zone["candidate_marks"] == "alive" and zone["mark_selection"] == "random_distinct"
    assert (zone["min_marks_protected"], zone["max_marks_protected"]) == (1, 2)
    assert (zone["padding_design"], zone["duration_s"], zone["tick_interval_s"]) == (90, 6.0, 0.5)
    assert zone["player_damage_per_tick"] == 4.0
    assert zone["first_tick_immediate"] is True
    assert zone["damage_scaled_by_overclock"] is False
    assert zone["protected_marks_immune_to_damage"] is True
    assert zone["protected_marks_cuttable"] is True

    pull = skills["reference_pull"]
    assert (pull["link_kind"], pull["link_target"]) == ("STRONG", "player")
    assert pull["distance_gate"] is False
    assert (pull["windup_s"], pull["pull_duration_s"], pull["pull_speed_design"]) == (1.0, 2.0, 360)
    assert pull["stop_distance_bonus_design"] == 40
    assert (pull["damage"], pull["applies_stun"]) == (0.0, False)
    assert pull["cut_cancels"] is True and pull["releases_link_on_end"] is True

    shock = skills["reference_aftershock"]
    assert shock["anchor"] == "boss_position_at_cast"
    assert shock["stage_count"] == 3
    assert shock["radius_designs"] == [130, 190, 250]
    assert shock["trigger_delays_s"] == [1.0, 1.6, 2.2]
    assert (shock["damage"], shock["stun_s"]) == (10.0, 1.5)
    assert shock["damage_scaled_by_overclock"] is True and shock["stops_remaining_on_hit"] is True

    boundary = skills["boundary_check"]
    assert boundary["stage_count"] == 4
    assert boundary["sides"] == ["top", "right", "bottom", "left"]
    assert boundary["trigger_delays_s"] == [0.8, 1.5, 2.2, 2.9]
    assert (boundary["thickness_design"], boundary["gap_half_extent_ratio"]) == (150, 0.22)
    assert boundary["gap_center"] == "play_center"
    assert boundary["damage"] == 9.0 and boundary["applies_stun"] is False
    assert boundary["damage_scaled_by_overclock"] is True

    radial = skills["radial_barrage"]
    assert radial["pattern"] == "two_gap_ring"
    assert (radial["ring_slots"], radial["skip_slot_indices"], radial["projectile_count"]) == (
        16, [0, 8], 14)
    assert close(radial["angle_step_rad"], math.tau / 16)
    assert (radial["speed_design"], radial["radius_design"], radial["life_s"], radial["damage"]) == (
        260, 6, 6.0, 5.0)
    assert radial["damage_scaled_by_overclock"] is True

    snapshot = skills["snapshot_replay"]
    assert snapshot["anchor"] == "player_position_at_cast"
    assert (snapshot["snapshot_count"], snapshot["delay_s"], snapshot["radius_design"], snapshot["damage"]) == (
        1, 1.2, 120, 12.0)
    assert snapshot["damage_scaled_by_overclock"] is True

    protocol = skills["refill_protocol"]
    assert protocol["target_role"] == "REFILL"
    assert (protocol["trigger_hp_at_or_below"], protocol["restore_hp"], protocol["restore_cap"]) == (
        100.0, 100.0, "target_max_hp")
    assert protocol["cast_s"] == 1.0
    for key in ("once_per_battle", "requires_alive", "requires_link", "cancel_on_cut", "auto_trigger"):
        assert protocol[key] is True, key

    assert data["transitions"] == P3_TRANSITIONS
    assert data["transitions"]["enter"] == {
        "from_phase": "sweep", "trigger": "boss_hp_zero", "to_phase": "compact",
        "boss_active": True, "link_all_marks": True, "link_kind": "STRONG",
    }

    # ---------- 每次加载都是独立副本。
    first = load_p3_compact_config()
    first["marks"][0]["max_hp"] = 1
    first["skills"]["pulse_shot"]["projectile_count"] = 999
    first["buffs"]["REFILL"]["heal_per_second"] = 999
    fresh = load_p3_compact_config()
    assert fresh["marks"][0]["max_hp"] == 400
    assert fresh["skills"]["pulse_shot"]["projectile_count"] == 3
    assert fresh["buffs"]["REFILL"]["heal_per_second"] == 5.0


def test_bad_config(data):
    bad = copy.deepcopy(data)
    bad["value_status"] = "final"
    assert validate_p3_compact(bad)

    # Boss / 阶段。
    bad = copy.deepcopy(data)
    bad["boss"]["hp_on_enter"] = 600
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["boss"]["p"].append(0.1)
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["boss"]["stationary"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["boss"]["targetable"] = False
    assert validate_p3_compact(bad)

    # 四标记身份 / 状态 / HP / 坐标 / 撞击比例。
    bad = copy.deepcopy(data)
    bad["marks"].pop()
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][0]["role"] = "OVERCLOCK"
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][1]["p"] = [0.50, 0.66]
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][0]["dormant"] = True
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][0]["linked"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][1]["max_hp"] = 300
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][1]["collision_damage_ratio"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][2]["unit_hp"] = 120
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["marks"][0]["immortal"] = False
    assert validate_p3_compact(bad)

    # 四连边：不能缺、不能重、不能弱边。
    bad = copy.deepcopy(data)
    bad["edges"].pop()
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["edges"][3]["dst"] = "final_mark_top"
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["edges"][1]["kind"] = "WEAK"
    assert validate_p3_compact(bad)

    # Boss 30% 锁与回血。
    bad = copy.deepcopy(data)
    bad["boss_hp_rules"]["lock"]["requires_link"] = True
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["boss_hp_rules"]["lock"]["floor_ratio"] = 0.50
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["boss_hp_rules"]["lock"]["release_on"] = "cut"
    assert validate_p3_compact(bad)

    # 无敌帧 / CUT / 重连 / 撞击。
    bad = copy.deepcopy(data)
    bad["mark_rules"]["max_active_links"] = 3
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["mark_rules"]["hit_iframe_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["mark_rules"]["cut_hp_damage"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["mark_rules"]["reconnect_delay_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["mark_rules"]["destroy_forced_gc"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["mark_rules"]["collision_hp_source"] = "boss_current_hp"
    assert validate_p3_compact(bad)

    # Buff。
    bad = copy.deepcopy(data)
    bad["buffs"].pop("OVERCLOCK")
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["REFILL"]["heal_per_second"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["REFILL"]["requires_link"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["WRITE_PROTECT"]["damage_taken_multiplier"] = 1.2
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["SHORT_SPAWN"]["summon_interval_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["SHORT_SPAWN"]["source_mark_scoped"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["OVERCLOCK"]["damage_multiplier"] = 0.9
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["buffs"]["OVERCLOCK"]["attack_rate_multiplier"] = 0.9
    assert validate_p3_compact(bad)

    # AI / 过渡。
    bad = copy.deepcopy(data)
    bad["ai"]["skill_order"].pop()
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["ai"]["first_cast_delay_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["ai"]["weakened"]["casts_again"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["ai"]["weakened"]["gate_delay_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["ai"]["weakened"]["pauses_cooldown_during_gate"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["transitions"]["enter"]["from_phase"] = "mark"
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["transitions"]["weakened"]["trigger"] = "turn"
    assert validate_p3_compact(bad)

    # 十技能：缺技能、乱序、缺字段、负值、列表长度/递增/公式错误。
    bad = copy.deepcopy(data)
    bad["skills"].pop("radial_barrage")
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    reordered = {key: bad["skills"][key] for key in reversed(P3_SKILL_ORDER)}
    bad["skills"] = reordered
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["pulse_shot"].pop("damage")
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["pulse_shot"]["fan_angle_offsets_rad"] = [-0.08, 0.08]
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["footprint_blast"]["circle_count"] = 6
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["footprint_blast"]["trigger_delays_s"] = [1.3, 0.9, 0.5]
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["short_volley"]["summon_count"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["short_volley"]["summon_kind"] = "MINION"
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reserved_zone"]["min_marks_protected"] = 3
    bad["skills"]["reserved_zone"]["max_marks_protected"] = 2
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reserved_zone"]["protected_marks_cuttable"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reference_pull"]["windup_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reference_pull"]["cut_cancels"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reference_aftershock"]["radius_designs"] = [190, 130, 250]
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["reference_aftershock"]["stops_remaining_on_hit"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["boundary_check"]["sides"] = ["top", "bottom", "right", "left"]
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["boundary_check"]["gap_half_extent_ratio"] = 1.0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["radial_barrage"]["projectile_count"] = 16
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["radial_barrage"]["angle_step_rad"] = 0.5
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["snapshot_replay"]["delay_s"] = 0
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["refill_protocol"]["once_per_battle"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["refill_protocol"]["cancel_on_cut"] = False
    assert validate_p3_compact(bad)
    bad = copy.deepcopy(data)
    bad["skills"]["refill_protocol"]["status"] = "final"
    assert validate_p3_compact(bad)


# ====================================================================== 运行态


def make_p3_battle():
    """新建独立战斗，走正式 P2→P3 受击转场进入 Compact。"""
    run = RunState(level=load_p1_mark_encounter(), deck_keys=[])
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    battle.final_enter_p2()
    battle.apply_damage(battle.final_boss, 99999, source="test")
    assert battle.final_state.phase == FINAL_PHASE_COMPACT
    return battle


def test_runtime_enter_and_marks(data):
    battle = make_p3_battle()
    boss = battle.final_boss
    boss_cfg = data["boss"]
    assert boss.hp == float(boss_cfg["hp_on_enter"]) == 180.0
    assert boss.max_hp == float(boss_cfg["max_hp"]) == 600.0
    assert boss.r == ws(boss_cfg["radius_design"])
    assert close(boss.x, battle.final_pos(boss_cfg["p"])[0])
    assert close(boss.y, battle.final_pos(boss_cfg["p"])[1])
    assert boss.hostile is True and boss.targetable is True and boss.alive is True
    assert boss.immortal is True and boss.collectible is False
    assert battle.final_linked_mark_count() == len(data["edges"]) == 4

    for mark_cfg in data["marks"]:
        mark = battle.final_marks[mark_cfg["slot"]]
        assert mark.data["final_role"] == mark_cfg["role"]
        assert mark.data["final_slot"] == mark_cfg["slot"]
        assert mark.hp == mark.max_hp == float(mark_cfg["max_hp"])
        assert mark.r == ws(26)
        assert close(mark.x, battle.final_pos(mark_cfg["p"])[0])
        assert close(mark.y, battle.final_pos(mark_cfg["p"])[1])
        assert mark.alive and mark.hostile and mark.targetable
        assert mark.immortal and not mark.collectible
        assert mark.data["final_linked"] is True and mark.data["linked"] is True
        state = battle.final_state.marks[mark_cfg["slot"]]
        assert state.alive and state.linked and state.hp == state.max_hp == float(mark_cfg["max_hp"])
        assert battle.graph.between(boss, mark, "STRONG")
        assert battle.final_mark_linked(mark_cfg["role"])

    # ---- 受击无敌帧：普攻扣实际伤害，无敌期内不再受伤；CUT 不被无敌帧拦截。
    mark = battle.final_marks["top"]
    rules = data["mark_rules"]
    hp = mark.hp
    battle.apply_damage(mark, 50, source="test")
    assert mark.hp == hp - 50
    assert close(mark.data["final_mark_iframe"], rules["hit_iframe_s"])
    battle.apply_damage(mark, 50, source="test")
    assert mark.hp == hp - 50, "无敌帧内伤害应被忽略"
    edge = next(iter(battle.graph.incoming(mark, "STRONG")))
    assert battle.cut_edge(edge) is True
    assert mark.hp == hp - 50 - rules["cut_hp_damage"], "CUT 无视受击无敌帧"
    assert close(mark.data["final_lockout"], rules["reconnect_delay_s"])
    assert close(mark.data["final_mark_iframe"], rules["hit_iframe_s"])
    assert battle.final_linked_mark_count() == 3
    assert not battle.final_mark_linked("REFILL")

    # ---- CUT 断回血但 30% 锁仍在；5 秒后自动重连，回血恢复；重连不回标记 HP。
    battle = make_p3_battle()
    boss = battle.final_boss
    mark = battle.final_marks["top"]
    boss.hp = 180.0
    edge = next(iter(battle.graph.incoming(mark, "STRONG")))
    assert battle.cut_edge(edge) is True
    assert mark.hp == 400.0 - rules["cut_hp_damage"]
    assert close(mark.data["final_lockout"], rules["reconnect_delay_s"])
    battle.final_p3_update(1.0)
    assert boss.hp == 180.0, "CUT 后回血停止，但 30% 锁不解除"
    battle.apply_damage(boss, 9999, source="test")
    assert boss.hp == 180.0, "REFILL 存活期间 Boss 不能低于 30%"
    battle.final_update(rules["reconnect_delay_s"])
    assert battle.graph.between(boss, mark, "STRONG"), "5 秒后应自动重连"
    assert battle.final_linked_mark_count() == 4
    assert mark.hp == 300.0, "重连不回标记 HP"
    battle.final_p3_update(1.0)
    assert close(boss.hp, 180.0 + FinalBossMixin.FINAL_REFILL_HEAL_RATE)


def test_runtime_boss_rules(data):
    boss_cfg = data["boss"]
    rules = data["mark_rules"]
    buffs = data["buffs"]
    boss_max_hp = float(boss_cfg["max_hp"])
    enter_hp = float(boss_cfg["hp_on_enter"])

    # ---- REFILL：回血 5/s、上限 max_hp、仅在连接存活时生效。
    battle = make_p3_battle()
    boss = battle.final_boss
    assert close(boss.hp, enter_hp)
    battle.final_p3_update(1.0)
    assert close(boss.hp, enter_hp + FinalBossMixin.FINAL_REFILL_HEAL_RATE)
    battle.final_boss.hp = 598.0
    battle.final_p3_update(1.0)
    assert close(battle.final_boss.hp, boss_max_hp), "回血不能超过 Boss 最大生命"

    # ---- WRITE_PROTECT：连接时承伤 0.55x，CUT 后立即恢复 1.0x。
    battle = make_p3_battle()
    boss = battle.final_boss
    assert close(battle.final_boss_damage_mult(boss), buffs["WRITE_PROTECT"]["damage_taken_multiplier"])
    boss.hp = 300.0
    battle.apply_damage(boss, 10.0, source="test")
    assert close(boss.hp, 300.0 - 10.0 * buffs["WRITE_PROTECT"]["damage_taken_multiplier"])
    bottom = battle.final_marks["bottom"]
    assert battle.cut_edge(next(iter(battle.graph.incoming(bottom, "STRONG"))))
    assert close(battle.final_boss_damage_mult(boss), 1.0)
    before = boss.hp
    battle.apply_damage(boss, 10.0, source="test")
    assert close(boss.hp, before - 10.0), "CUT 后减伤 Buff 立即失效"

    # ---- OVERCLOCK：连接时伤害 1.20x，CUT 后 1.0x；当前实机不改施放频率。
    battle = make_p3_battle()
    boss = battle.final_boss
    assert close(battle.final_overclock_mult(), buffs["OVERCLOCK"]["damage_multiplier"])
    right = battle.final_marks["right"]
    assert battle.cut_edge(next(iter(battle.graph.incoming(right, "STRONG"))))
    assert close(battle.final_overclock_mult(), 1.0)
    assert buffs["OVERCLOCK"]["attack_rate_multiplier"] == 1.0

    # ---- SHORT_SPAWN：连接期间约 1 秒首次、每 6 秒补 1 只；同一连接同时最多 1 只。
    battle = make_p3_battle()
    mark = battle.final_marks["left"]
    short_cfg = buffs["SHORT_SPAWN"]

    def spawned():
        return [node for node in battle.graph.nodes
                if node.alive and node.kind == "SHORT"
                and node.data.get("final_source_mark") == mark.uid]

    battle.final_p3_update(short_cfg["first_summon_delay_s"] - 0.01)
    assert spawned() == []
    battle.final_p3_update(0.02)
    summons = spawned()
    assert len(summons) == 1
    summon = summons[0]
    assert summon.name == "FINAL.SHORT"
    assert summon.hp == float(short_cfg["summon_hp"]) == 12.0
    assert summon.r == ws(short_cfg["summon_radius_design"])
    assert summon.hostile and summon.targetable and summon.immortal
    battle.final_p3_update(short_cfg["summon_interval_s"])
    assert len(spawned()) == 1, "同一标记连接最多同时保留 1 只 SHORT"

    # ---- 撞击百分比：归零后碎块飞向 Boss，到达才按最大生命 12/6/4/6% 扣血。
    for mark_cfg in data["marks"]:
        battle = make_p3_battle()
        boss = battle.final_boss
        mark = battle.final_marks[mark_cfg["slot"]]
        drop = boss_max_hp * mark_cfg["collision_damage_ratio"]
        battle.apply_damage(mark, 99999, source="test")
        assert not mark.alive
        assert not battle.graph.between(boss, mark, "STRONG")
        assert close(boss.hp, enter_hp), "飞行中不应提前扣血"
        assert len(battle.final_mark_collisions) == 1
        collision = battle.final_mark_collisions[0]
        assert collision["slot"] == mark_cfg["slot"]
        assert close(collision["damage"], drop)
        battle.final_update_mark_collisions(battle.FINAL_MARK_COLLISION_TIME / 2.0)
        assert battle.final_mark_collisions and close(boss.hp, enter_hp)
        assert 0.0 < collision["progress"] < 1.0
        battle.final_update_mark_collisions(battle.FINAL_MARK_COLLISION_TIME / 2.0)
        assert not battle.final_mark_collisions
        assert close(boss.hp, enter_hp - drop), (mark_cfg["role"], boss.hp, drop)
        assert not battle.final_mark_linked(mark_cfg["role"]), "撞击后永久失去该 Buff"

    battle = make_p3_battle()
    boss = battle.final_boss
    top = battle.final_marks["top"]
    boss.hp = 10.0
    battle.apply_damage(top, 99999, source="test")
    assert close(boss.hp, 10.0)
    battle.final_update_mark_collisions(battle.FINAL_MARK_COLLISION_TIME)
    assert close(boss.hp, rules["collision_boss_hp_floor"]), "撞击不能把 Boss 打到 1 HP 以下"

    # ---- 回血标记回收才解除 30% 锁：回收撞击后血量可低于 30%，之后可正常受伤。
    battle = make_p3_battle()
    boss = battle.final_boss
    top = battle.final_marks["top"]
    battle.apply_damage(boss, 10.0, source="test")
    assert boss.hp == 180.0
    battle.apply_damage(top, 99999, source="test")
    assert not top.alive
    assert close(boss.hp, 180.0), "撞击到点后再结算"
    battle.final_update_mark_collisions(battle.FINAL_MARK_COLLISION_TIME)
    assert close(boss.hp, 180.0 - 600.0 * 0.12)
    assert boss.hp < boss.max_hp * 0.30
    before = boss.hp
    battle.apply_damage(boss, 10.0, source="test")
    assert boss.hp < before, "REFILL 回收后 30% 锁解除"
    assert not battle.final_refill_alive()

    # ---- 四标记全清 → 虚弱：3s 门控，门控等待期间不扣技能冷却；
    #      当前实机在常规帧步长下因此几乎停止施放，仅保留再次施放分支。
    battle = make_p3_battle()
    boss = battle.final_boss
    for mark_cfg in data["marks"]:
        mark = battle.final_marks[mark_cfg["slot"]]
        battle.apply_damage(mark, 99999, source="test")
    assert not any(mark.alive for mark in battle.final_marks.values())
    assert boss.data.get("final_weak") is True
    weak = data["ai"]["weakened"]
    step = 0.5
    gate_calls = int(round(weak["gate_delay_s"] / step))
    cooldown_calls = int(math.ceil(data["ai"]["first_cast_delay_s"] / step))
    expected_calls = gate_calls * cooldown_calls
    for _ in range(expected_calls - 1):
        battle.final_p3_boss_ai(boss, step)
        assert boss.data.get("final_action") is None
    # 门控使首次冷却每个 3s 周期只扣一帧 step；第 3 个周期到点才允许再次施放。
    battle.final_p3_boss_ai(boss, step)
    assert boss.data.get("final_action") == P3_SKILL_ORDER[0], "虚弱期仍保留再次施放分支"


def test_runtime_ai_timing(data):
    battle = make_p3_battle()
    boss = battle.final_boss
    ai = data["ai"]
    start = (boss.x, boss.y)
    assert tuple(battle.P3_SKILLS) == tuple(ai["skill_order"]) == tuple(data["skills"])
    battle.final_p3_boss_ai(boss, ai["first_cast_delay_s"] - 0.01)
    assert boss.data.get("final_action") is None
    battle.final_p3_boss_ai(boss, 0.02)
    assert boss.data.get("final_action") == P3_SKILL_ORDER[0]
    assert close(boss.data.get("final_action_t"), ai["action_lock_s"])
    assert close(boss.data.get("final_p3_cd"), ai["cooldown_after_cast_s"])
    assert (boss.x, boss.y) == start, "P3 Boss 站桩不移动"
    battle.final_p3_boss_ai(boss, ai["action_lock_s"])
    assert boss.data.get("final_action") is None
    battle.final_p3_boss_ai(boss, ai["cooldown_after_cast_s"] - 0.01)
    assert boss.data.get("final_action") is None
    battle.final_p3_boss_ai(boss, 0.02)
    assert boss.data.get("final_action") == P3_SKILL_ORDER[1]
    assert (boss.x, boss.y) == start


def test_runtime_skills(data):
    skills = data["skills"]
    damage_scale = FinalBossMixin.FINAL_P3_DAMAGE_SCALE
    windup_scale = FinalBossMixin.FINAL_P3_WINDUP_SCALE
    overclock = data["buffs"]["OVERCLOCK"]["damage_multiplier"] * damage_scale

    # ---- 脉冲点射：对玩家方向 3 发窄扇，4.0 基础伤害 × 超频。
    battle = make_p3_battle()
    boss = battle.final_boss
    battle.player_node.x, battle.player_node.y = boss.x + 300.0, boss.y
    battle.projectiles.clear()
    assert battle.final_use_p3_skill("pulse_shot") is True
    cfg = skills["pulse_shot"]
    pulse_hazards = [h for h in battle.final_hazards
                     if h.get("kind") == "pulse_shot"]
    assert len(pulse_hazards) == 1
    assert close(pulse_hazards[0]["t"],
                 FinalBossMixin.FINAL_P3_PULSE_WINDUP_S)
    assert not battle.projectiles, "脉冲点射先给预警前摇，不能起手立即出弹"
    assert battle.final_state.warning["skill"] == "pulse_shot"
    assert battle.final_state.warning["shapes"][0]["kind"] == "fan"
    battle.final_update_hazards(FinalBossMixin.FINAL_P3_PULSE_WINDUP_S)
    projectiles = list(battle.projectiles)
    assert len(projectiles) == cfg["projectile_count"] == 3
    speed = wf(cfg["speed_design"])
    for projectile, offset in zip(projectiles, cfg["fan_angle_offsets_rad"]):
        assert close(projectile.vx, math.cos(offset) * speed)
        assert close(projectile.vy, math.sin(offset) * speed)
        assert projectile.r == ws(cfg["radius_design"])
        assert projectile.life == cfg["life_s"]
        assert close(projectile.dmg, cfg["damage"] * overclock)

    # ---- 足迹爆破：施放时锁定玩家位置，同点 3 圈按 0.5/0.9/1.3s 结算。
    battle = make_p3_battle()
    cfg = skills["footprint_blast"]
    player = battle.player_node
    player.x, player.y = PLAY.x + PLAY.w * 0.30, PLAY.y + PLAY.h * 0.40
    anchor = (player.x, player.y)
    battle.final_hazards.clear()
    assert battle.final_use_p3_skill("footprint_blast") is True
    hazards = [h for h in battle.final_hazards if h.get("kind") == "footprint"]
    assert len(hazards) == cfg["circle_count"] == 3
    assert [h["t"] for h in hazards] == [
        t * windup_scale for t in cfg["trigger_delays_s"]]
    for hazard in hazards:
        assert (hazard["x"], hazard["y"]) == anchor and cfg["same_anchor"] is True
        assert hazard["r"] == ws(cfg["radius_design"])
        assert close(hazard["damage"], cfg["damage"] * overclock)
    player.x += 200.0
    assert all((h["x"], h["y"]) == anchor for h in hazards), "足迹圈不追着玩家移动"

    # ---- 短路齐射：一次 5 只 SHORT，12 HP / 18 半径，当前同点生成。
    battle = make_p3_battle()
    boss = battle.final_boss
    cfg = skills["short_volley"]
    before = {node.uid for node in battle.graph.nodes}
    assert battle.final_use_p3_skill("short_volley") is True
    volley_hazard = next(h for h in battle.final_hazards
                         if h.get("kind") == "short_volley")
    assert volley_hazard["count"] == battle.FINAL_P3_SUMMON_COUNT == 3
    assert close(volley_hazard["t"], FinalBossMixin.FINAL_P3_SHORT_WINDUP_S)
    assert {node.uid for node in battle.graph.nodes} == before
    battle.final_update_hazards(FinalBossMixin.FINAL_P3_SHORT_WINDUP_S)
    new_nodes = [node for node in battle.graph.nodes if node.uid not in before]
    assert len(new_nodes) == battle.FINAL_P3_SUMMON_COUNT == 3
    margin = ws(cfg["spawn_margin_design"])
    expected_x = min(max(boss.x + math.cos(cfg["spawn_angle_rad"]) * ws(cfg["spawn_distance_design"]),
                         PLAY.x + margin), PLAY.right - margin)
    expected_y = min(max(boss.y + math.sin(cfg["spawn_angle_rad"]) * ws(cfg["spawn_distance_design"]),
                         PLAY.y + margin), PLAY.bottom - margin)
    for node in new_nodes:
        assert node.kind == "SHORT" and node.name == "FINAL.SHORT"
        assert node.hp == float(cfg["summon_hp"]) == 12.0
        assert node.r == ws(cfg["summon_radius_design"])
        assert node.hostile and node.targetable and node.immortal
        assert node.data.get("final_source_mark") is None
        assert close(node.x, expected_x) and close(node.y, expected_y)
    assert cfg["spawn_pattern"] == "same_point"
    assert len({(round(node.x, 6), round(node.y, 6)) for node in new_nodes}) == 1

    # ---- 保留区：随机保护 1–2 个存活标记，区间内玩家持续掉血；被保护标记免伤但可 CUT。
    battle = make_p3_battle()
    cfg = skills["reserved_zone"]
    battle.run.rng.seed(20261219)
    assert battle.final_use_p3_skill("reserved_zone") is True
    zone = battle.final_reserved
    assert zone is not None and zone["t"] == cfg["duration_s"] and zone["tick"] == 0.0
    protected = [mark for mark in battle.final_marks.values()
                 if battle.final_mark_protected(mark)]
    assert cfg["min_marks_protected"] <= len(protected) <= cfg["max_marks_protected"]
    xs = [mark.x for mark in protected]
    ys = [mark.y for mark in protected]
    assert close(zone["x"], min(xs) - ws(cfg["padding_design"]))
    assert close(zone["y"], min(ys) - ws(cfg["padding_design"]))
    assert close(zone["w"], max(xs) - min(xs) + ws(cfg["padding_design"] * 2))
    assert close(zone["h"], max(ys) - min(ys) + ws(cfg["padding_design"] * 2))
    target = protected[0]
    target_hp = target.hp
    battle.apply_damage(target, 50, source="test")
    assert target.hp == target_hp, "保留区内被保护标记不可受伤"
    edge = next(iter(battle.graph.incoming(target, "STRONG")))
    assert battle.cut_edge(edge) is True
    assert target.hp == target_hp - data["mark_rules"]["cut_hp_damage"], "被保护标记仍可 CUT"
    player = battle.player_node
    player.x, player.y = zone["x"] + zone["w"] / 2.0, zone["y"] + zone["h"] / 2.0
    hp = battle.hp
    battle.final_p3_update(0.016)
    assert close(hp - battle.hp,
                 cfg["player_damage_per_tick"] * damage_scale), "进区立即结算首跳"
    assert close(zone["tick"], cfg["tick_interval_s"])
    hp = battle.hp
    battle.final_p3_update(cfg["tick_interval_s"] - 0.01)
    assert battle.hp == hp, "未到下一跳间隔不掉血"

    # ---- 引用牵引：无距离门槛、1s 前摇、拉近速度 360（设计值）、CUT 立即解除。
    battle = make_p3_battle()
    boss = battle.final_boss
    player = battle.player_node
    cfg = skills["reference_pull"]
    distance = math.hypot(player.x - boss.x, player.y - boss.y)
    assert distance > boss.r + PLAYER_R + ws(cfg["stop_distance_bonus_design"])
    player_hp = battle.hp
    assert battle.final_use_p3_skill("reference_pull") is True
    assert boss.data.get("final_action") == "reference_pull"
    assert boss.data.get("final_stage") == "windup"
    pull_windup = cfg["windup_s"] * windup_scale
    assert close(boss.data.get("final_action_t"), pull_windup)
    edge = battle.final_pull_edge
    assert edge is not None and edge is battle.final_player_edge
    assert edge.kind == cfg["link_kind"] and edge.src is boss and edge.dst is player
    battle.final_p3_advance_pull(boss, pull_windup / 2.0)
    assert boss.data.get("final_stage") == "windup"
    battle.final_p3_advance_pull(boss, pull_windup / 2.0)
    assert boss.data.get("final_stage") == "pull"
    assert close(boss.data.get("final_action_t"), cfg["pull_duration_s"])
    before = math.hypot(player.x - boss.x, player.y - boss.y)
    battle.final_p3_advance_pull(boss, 0.1)
    after = math.hypot(player.x - boss.x, player.y - boss.y)
    assert close(before - after, wf(cfg["pull_speed_design"]) * 0.1)
    assert battle.hp == player_hp and battle.player_stun == 0.0
    # CUT 可解：新开一场，建立连接后直接剪断。
    battle = make_p3_battle()
    boss = battle.final_boss
    assert battle.final_use_p3_skill("reference_pull") is True
    edge = battle.final_pull_edge
    assert edge is not None and battle.cut_edge(edge) is True
    assert battle.final_pull_edge is None and battle.final_player_edge is None
    assert boss.data.get("final_action") is None

    # ---- 引用余震：三段扩大半径 130/190/250，1.0/1.6/2.2s，10×超频伤害 + 1.5s 眩晕；
    #      任一段命中后取消同组后续段。
    battle = make_p3_battle()
    boss = battle.final_boss
    cfg = skills["reference_aftershock"]
    battle.final_hazards.clear()
    assert battle.final_use_p3_skill("reference_aftershock") is True
    hazards = [h for h in battle.final_hazards if h.get("kind") == "reference_aftershock"]
    assert len(hazards) == cfg["stage_count"] == 3
    assert [h["r"] for h in hazards] == [ws(v) for v in cfg["radius_designs"]]
    shock_delays = [t * windup_scale for t in cfg["trigger_delays_s"]]
    assert [h["t"] for h in hazards] == shock_delays
    assert len({h["group"] for h in hazards}) == 1
    for hazard in hazards:
        assert close(hazard["damage"], cfg["damage"] * overclock)
        assert hazard["stun"] == cfg["stun_s"]
    battle.player_node.x, battle.player_node.y = boss.x, boss.y
    battle.player_stun = 0.0
    hp = battle.hp
    battle.final_update_hazards(shock_delays[0])
    assert close(hp - battle.hp, cfg["damage"] * overclock)
    assert close(battle.player_stun, cfg["stun_s"])
    assert [h for h in battle.final_hazards if h.get("kind") == "reference_aftershock"] == []
    # 未命中则保留后续段：玩家远离全部半径。
    battle = make_p3_battle()
    boss = battle.final_boss
    battle.player_node.x, battle.player_node.y = PLAY.x + 8.0, PLAY.y + 8.0
    battle.final_hazards.clear()
    battle.final_use_p3_skill("reference_aftershock")
    battle.final_update_hazards(shock_delays[0])
    assert len([h for h in battle.final_hazards if h.get("kind") == "reference_aftershock"]) == 2

    # ---- 边界检查：上/右/下/左四连，0.8s 起每 0.7s，150 厚，中央 22% 半宽为安全缺口。
    cfg = skills["boundary_check"]
    for label, px, py, hit in (
        ("gap", PLAY.centerx, PLAY.y, False),
        ("edge", PLAY.centerx + PLAY.w * 0.30, PLAY.y, True),
        ("outside-band", PLAY.centerx + PLAY.w * 0.30, PLAY.y + ws(cfg["thickness_design"]) + 1.0, False),
    ):
        battle = make_p3_battle()
        assert battle.final_use_p3_skill("boundary_check") is True
        hazards = [h for h in battle.final_hazards if h.get("kind") == "boundary"]
        assert [h["side"] for h in hazards] == cfg["sides"] == ["top", "right", "bottom", "left"]
        assert cfg["trigger_delays_s"] == [0.8, 1.5, 2.2, 2.9]
        assert len(hazards) == len(cfg["trigger_delays_s"])
        boundary_delays = [t * windup_scale for t in cfg["trigger_delays_s"]]
        assert all(close(h["t"], t) for h, t in zip(hazards, boundary_delays))
        assert all(h["gap"] == cfg["gap_half_extent_ratio"] for h in hazards)
        battle.player_node.x, battle.player_node.y = px, py
        battle.player_stun = 0.0
        hp = battle.hp
        battle.final_update_hazards(boundary_delays[0])
        if hit:
            assert close(hp - battle.hp, cfg["damage"] * overclock), label
        else:
            assert battle.hp == hp, label
        assert battle.player_stun == 0.0, label
        assert len([h for h in battle.final_hazards if h.get("kind") == "boundary"]) == 3
        assert all(h["side"] != "top" for h in battle.final_hazards)

    # ---- 放射弹幕：16 槽跳过 0/8，共 14 发两缺口环；速度 260、5×超频伤害。
    battle = make_p3_battle()
    cfg = skills["radial_barrage"]
    battle.projectiles.clear()
    assert battle.final_use_p3_skill("radial_barrage") is True
    radial_hazard = next(h for h in battle.final_hazards
                         if h.get("kind") == "radial_barrage")
    assert close(radial_hazard["t"], FinalBossMixin.FINAL_P3_RADIAL_WINDUP_S)
    assert not battle.projectiles, "放射弹幕起手只给预警，前摇结束才生成"
    assert sorted(radial_hazard["safe_angles"]) == [0.0, math.pi]
    battle.final_update_hazards(FinalBossMixin.FINAL_P3_RADIAL_WINDUP_S)
    projectiles = list(battle.projectiles)
    assert len(projectiles) == cfg["projectile_count"] == 14
    speed = wf(cfg["speed_design"])
    for projectile in projectiles:
        assert close(math.hypot(projectile.vx, projectile.vy), speed)
        assert projectile.r == ws(cfg["radius_design"])
        assert projectile.life == cfg["life_s"]
        assert close(projectile.dmg, cfg["damage"] * overclock)
    expected_angles = sorted(
        index * math.tau / cfg["ring_slots"] for index in range(cfg["ring_slots"])
        if index not in cfg["skip_slot_indices"])
    actual_angles = sorted(math.atan2(p.vy, p.vx) % math.tau for p in projectiles)
    assert len(expected_angles) == len(actual_angles) == 14
    assert all(close(a, b, 1e-9) for a, b in zip(actual_angles, expected_angles))

    # ---- 快照回放：施放时记录玩家位置，1.2s 后原地 120 半径 12×超频伤害。
    battle = make_p3_battle()
    cfg = skills["snapshot_replay"]
    player = battle.player_node
    player.x, player.y = PLAY.centerx + 123.0, PLAY.centery + 45.0
    anchor = (player.x, player.y)
    battle.final_hazards.clear()
    assert battle.final_use_p3_skill("snapshot_replay") is True
    hazards = [h for h in battle.final_hazards if h.get("kind") == "snapshot"]
    assert len(hazards) == cfg["snapshot_count"] == 1
    hazard = hazards[0]
    assert (hazard["x"], hazard["y"]) == anchor and cfg["anchor"] == "player_position_at_cast"
    assert hazard["r"] == ws(cfg["radius_design"]) and \
        close(hazard["t"], cfg["delay_s"] * windup_scale)
    assert close(hazard["damage"], cfg["damage"] * overclock)
    player.x += 180.0
    assert (hazard["x"], hazard["y"]) == anchor, "快照固定在记录位置，不跟随玩家"

    # ---- 回填协议：回血标记最后 1 格（<=100）且连接完整时自动读条 1s，+100 一格，仅一次。
    battle = make_p3_battle()
    boss = battle.final_boss
    top = battle.final_marks["top"]
    cfg = skills["refill_protocol"]
    battle.apply_damage(top, 300.0, source="test")
    assert top.hp == 400.0 - 300.0 == cfg["trigger_hp_at_or_below"]
    battle.final_p3_update(0.5)
    assert close(top.data["final_refill_protocol"], cfg["cast_s"] - 0.5)
    assert top.hp == 100.0 and not top.data["final_refill_used"], "读条中尚未回填"
    battle.final_update(0.2)
    assert close(top.data["final_refill_protocol"], cfg["cast_s"] - 0.7)
    assert top.hp == 100.0
    battle.final_p3_update(0.5)
    assert top.hp == 100.0 + cfg["restore_hp"] == 200.0
    assert top.data["final_refill_used"] is True
    assert battle.final_state.marks["top"].hp == 200.0
    assert top.data["final_refill_protocol"] == 0.0
    battle.final_p3_update(5.0)
    assert top.hp == 200.0, "回填协议每场只触发一次"

    # CUT 打断：读条中剪断回血标记连接（最后 1 格再 -100 直接归零回收），不执行回填。
    battle = make_p3_battle()
    boss = battle.final_boss
    top = battle.final_marks["top"]
    battle.apply_damage(top, 300.0, source="test")
    battle.final_p3_update(0.5)
    assert top.data["final_refill_protocol"] > 0
    boss_hp_before_cut = boss.hp
    edge = next(iter(battle.graph.incoming(top, "STRONG")))
    assert battle.cut_edge(edge) is True
    assert top.data["final_refill_protocol"] == 0.0
    assert top.data["final_refill_used"] is False
    assert not top.alive
    assert close(boss.hp, boss_hp_before_cut), "CUT 归零后碎块仍在飞行"
    after_cut_hp = boss_hp_before_cut - 600.0 * 0.12
    battle.final_update_mark_collisions(battle.FINAL_MARK_COLLISION_TIME)
    assert close(boss.hp, after_cut_hp)
    battle.final_p3_update(5.0)
    assert not top.alive and top.data["final_refill_used"] is False
    assert close(boss.hp, after_cut_hp), "被打断后不会延迟回填"


def main():
    data = load_p3_compact_config()
    test_config(data)
    test_bad_config(data)
    pygame.init()
    pygame.display.set_mode((W, H))
    try:
        test_runtime_enter_and_marks(data)
        test_runtime_boss_rules(data)
        test_runtime_ai_timing(data)
        test_runtime_skills(data)
    finally:
        pygame.quit()
    print("FINAL BOSS P3 CONTENT OK")


if __name__ == "__main__":
    main()
