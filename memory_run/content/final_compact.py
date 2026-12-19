# -*- coding: utf-8 -*-
"""最终 Boss P3 Compact 的内容层配置（C 侧）。

只保存可直接读取的数据与最小校验，不实现 Boss AI、伤害或渲染。
配置沿用 ``memory_run/core/final_contract.py`` 的节点 kind、槽位角色与
归一化 PLAY 坐标，并记录 A 的 #198 正式实现当前的占位值；正式表现由 B 接入。

所有数值均为占位/待调，后续调优只改 JSON，不在内容层写战斗分支。
本模块只负责 P3，不依赖 P1/P2 的加载器；跨阶段继承值由测试校验一致。
"""
from copy import deepcopy
import json
import math
from numbers import Real
from pathlib import Path


P3_COMPACT_FILE = "p3_compact.json"
FINAL_BOSS_DATA_DIR = Path(__file__).resolve().parent / "final_boss"

# 内部最终 Boss 节点 kind；不加入公开关卡编辑器的 KEEP_ENEMIES。
FINAL_BOSS_KIND = "RUNTIME_FINAL"
FINAL_MARK_KIND = "FINAL_MARK"

# 方位决定角色与 Buff，P1/P2/P3 共用，不能随意换位。
FINAL_MARK_SLOTS = {
    "top": "REFILL",
    "bottom": "WRITE_PROTECT",
    "left": "SHORT_SPAWN",
    "right": "OVERCLOCK",
}
FINAL_MARK_POSITIONS = {
    "top": (0.50, 0.34),
    "bottom": (0.50, 0.72),
    "left": (0.18, 0.53),
    "right": (0.82, 0.53),
}
FINAL_BOSS_POSITION = (0.50, 0.53)

# 四标记在 P3 全部变为可受伤目标；100 HP = 1 格，格数沿用接口占位。
P3_MARK_UNIT_HP = 100.0
P3_MARK_UNITS = {
    "REFILL": 4,
    "WRITE_PROTECT": 2,
    "SHORT_SPAWN": 2,
    "OVERCLOCK": 2,
}
P3_MARK_MAX_HP = {
    role: units * P3_MARK_UNIT_HP for role, units in P3_MARK_UNITS.items()
}
# HP 归零后撞向 Boss 的百分比，基数为 Boss 最大生命。
P3_MARK_COLLISION_RATIOS = {
    "REFILL": 0.12,
    "WRITE_PROTECT": 0.06,
    "SHORT_SPAWN": 0.04,
    "OVERCLOCK": 0.06,
}
P3_BUFF_ROLES = ("REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK")

# 十个技能的轮转顺序，与 A 的 Battle.P3_SKILLS / final_use_p3_skill 一致。
P3_SKILL_ORDER = (
    "pulse_shot", "footprint_blast", "short_volley", "reserved_zone",
    "reference_pull", "reference_aftershock", "boundary_check",
    "radial_barrage", "snapshot_replay", "refill_protocol",
)
P3_SKILL_FIELDS = {
    "pulse_shot": (
        "display_name", "type", "status", "aim_at_player_on_cast",
        "projectile_count", "fan_angle_offsets_rad", "speed_design",
        "radius_design", "life_s", "damage", "damage_scaled_by_overclock",
    ),
    "footprint_blast": (
        "display_name", "type", "status", "anchor", "same_anchor",
        "circle_count", "trigger_delays_s", "radius_design", "damage",
        "damage_scaled_by_overclock",
    ),
    "short_volley": (
        "display_name", "type", "status", "summon_kind", "summon_count",
        "summon_hp", "summon_radius_design", "spawn_distance_design",
        "spawn_angle_rad", "spawn_margin_design", "spawn_pattern",
        "uses_normal_short_ai", "damage_scaled_by_overclock",
    ),
    "reserved_zone": (
        "display_name", "type", "status", "candidate_marks",
        "min_marks_protected", "max_marks_protected", "mark_selection",
        "padding_design", "duration_s", "tick_interval_s",
        "player_damage_per_tick", "first_tick_immediate",
        "damage_scaled_by_overclock", "protected_marks_immune_to_damage",
        "protected_marks_cuttable",
    ),
    "reference_pull": (
        "display_name", "type", "status", "link_kind", "link_target",
        "distance_gate", "windup_s", "pull_duration_s", "pull_speed_design",
        "stop_distance_bonus_design", "damage", "applies_stun",
        "cut_cancels", "releases_link_on_end",
    ),
    "reference_aftershock": (
        "display_name", "type", "status", "anchor", "stage_count",
        "radius_designs", "trigger_delays_s", "damage", "stun_s",
        "damage_scaled_by_overclock", "stops_remaining_on_hit",
    ),
    "boundary_check": (
        "display_name", "type", "status", "stage_count", "sides",
        "trigger_delays_s", "thickness_design", "gap_half_extent_ratio",
        "gap_center", "damage", "damage_scaled_by_overclock", "applies_stun",
    ),
    "radial_barrage": (
        "display_name", "type", "status", "pattern", "ring_slots",
        "skip_slot_indices", "angle_step_rad", "projectile_count",
        "speed_design", "radius_design", "life_s", "damage",
        "damage_scaled_by_overclock",
    ),
    "snapshot_replay": (
        "display_name", "type", "status", "anchor", "snapshot_count",
        "delay_s", "radius_design", "damage", "damage_scaled_by_overclock",
    ),
    "refill_protocol": (
        "display_name", "type", "status", "target_role",
        "trigger_hp_at_or_below", "restore_hp", "restore_cap", "cast_s",
        "once_per_battle", "requires_alive", "requires_link", "cancel_on_cut",
        "auto_trigger",
    ),
}
P3_TRANSITIONS = {
    "enter": {
        "from_phase": "sweep",
        "trigger": "boss_hp_zero",
        "to_phase": "compact",
        "boss_active": True,
        "link_all_marks": True,
        "link_kind": "STRONG",
    },
    "weakened": {
        "trigger": "all_marks_destroyed",
        "flag": "final_weak",
    },
    "defeat": {
        "trigger": "boss_hp_zero",
        "phase": "compact",
    },
}


def _is_number(value):
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _positive(value):
    return _is_number(value) and float(value) > 0.0


def _nonnegative(value):
    return _is_number(value) and float(value) >= 0.0


def _close(left, right, tol=1e-9):
    return abs(float(left) - float(right)) <= tol


def _same_position(actual, expected):
    return (
        isinstance(actual, (list, tuple))
        and len(actual) == 2
        and all(_is_number(v) for v in actual)
        and all(_close(a, b) for a, b in zip(actual, expected))
    )


def _positive_list(value, length=None):
    if not isinstance(value, list):
        return False
    if length is not None and len(value) != length:
        return False
    return all(_positive(v) for v in value)


def _strictly_increasing(values):
    return all(float(a) < float(b) for a, b in zip(values, values[1:]))


def _check_true(block, keys, errors, label):
    for key in keys:
        if block.get(key) is not True:
            errors.append("%s.%s 必须为 true" % (label, key))


def _check_false(block, keys, errors, label):
    for key in keys:
        if block.get(key) is not False:
            errors.append("%s.%s 必须为 false" % (label, key))


def _validate_boss(data, errors):
    boss = data.get("boss")
    if not isinstance(boss, dict):
        errors.append("缺少 boss")
        return None
    if boss.get("id") != "runtime_final" or boss.get("kind") != FINAL_BOSS_KIND:
        errors.append("boss 必须是 runtime_final / %s" % FINAL_BOSS_KIND)
    if boss.get("appearance") != "entity":
        errors.append("P3 boss.appearance 必须为 entity")
    if not str(boss.get("name", "")).strip():
        errors.append("boss 缺少 name")
    if not _same_position(boss.get("p"), FINAL_BOSS_POSITION):
        errors.append("boss 坐标应为 %r" % (FINAL_BOSS_POSITION,))
    _check_true(boss, ("stationary", "hostile", "selectable", "targetable",
                       "damageable"), errors, "boss")
    for key in ("max_hp", "radius_design", "hp_on_enter"):
        if not _positive(boss.get(key)):
            errors.append("boss.%s 必须为正数占位" % key)
    ratio = boss.get("hp_ratio_on_enter")
    if not _is_number(ratio) or not 0.0 < float(ratio) <= 1.0:
        errors.append("boss.hp_ratio_on_enter 必须在 (0, 1] 内")
    elif _positive(boss.get("max_hp")) and _positive(boss.get("hp_on_enter")):
        if not _close(boss["hp_on_enter"], float(boss["max_hp"]) * float(ratio)):
            errors.append("boss.hp_on_enter 必须等于 max_hp * hp_ratio_on_enter")
    return boss


def _validate_marks(data, errors):
    marks = data.get("marks")
    marks_by_id = {}
    unit_hps = []
    if not isinstance(marks, list) or len(marks) != len(FINAL_MARK_SLOTS):
        errors.append("marks 必须正好有 4 个固定标记")
        return marks_by_id
    seen_slots = set()
    for index, mark in enumerate(marks):
        label = "marks[%d]" % index
        if not isinstance(mark, dict):
            errors.append(label + " 必须是对象")
            continue
        slot = mark.get("slot")
        if slot not in FINAL_MARK_SLOTS:
            errors.append("%s 的 slot 非法: %r" % (label, slot))
            continue
        if slot in seen_slots:
            errors.append("标记槽位重复: %s" % slot)
        seen_slots.add(slot)
        role = mark.get("role")
        expected_role = FINAL_MARK_SLOTS[slot]
        if role != expected_role:
            errors.append("%s 的 role 应为 %s，实际为 %r"
                          % (label, expected_role, role))
        mark_id = mark.get("id")
        if not isinstance(mark_id, str) or not mark_id.strip():
            errors.append(label + " 缺少 id")
        elif mark_id in marks_by_id:
            errors.append("标记 id 重复: %r" % mark_id)
        else:
            marks_by_id[mark_id] = mark
        if mark.get("kind") != FINAL_MARK_KIND:
            errors.append("%s 的 kind 应为 %s" % (label, FINAL_MARK_KIND))
        if not _same_position(mark.get("p"), FINAL_MARK_POSITIONS[slot]):
            errors.append("%s 的固定坐标应为 %r，实际为 %r"
                          % (label, FINAL_MARK_POSITIONS[slot], mark.get("p")))
        if not str(mark.get("name", "")).strip():
            errors.append(label + " 缺少 name")

        # P3：四标记全部变为可被选中的受伤目标，但不能被普通 GC 抹除。
        _check_true(mark, ("linked", "hostile", "selectable", "targetable",
                           "damageable", "immortal", "gc_exempt"),
                    errors, label)
        _check_false(mark, ("dormant", "collectible"), errors, label)

        unit_hp = mark.get("unit_hp")
        units = mark.get("units")
        max_hp = mark.get("max_hp")
        if not _positive(unit_hp):
            errors.append(label + ".unit_hp 必须为正数占位")
        else:
            unit_hps.append(float(unit_hp))
        if not _is_int(units) or units <= 0:
            errors.append(label + ".units 必须为正整数")
        if not _positive(max_hp):
            errors.append(label + ".max_hp 必须为正数占位")
        if _positive(unit_hp) and _is_int(units) and units > 0 \
                and _positive(max_hp) and not _close(max_hp, float(unit_hp) * units):
            errors.append(label + ".max_hp 必须等于 unit_hp * units")
        collision = mark.get("collision_damage_ratio")
        if not _is_number(collision) or not 0.0 < float(collision) <= 1.0:
            errors.append(label + ".collision_damage_ratio 必须在 (0, 1] 内")
    if seen_slots != set(FINAL_MARK_SLOTS):
        errors.append("标记槽位必须完整覆盖 %r" % sorted(FINAL_MARK_SLOTS))
    if unit_hps and any(not _close(value, unit_hps[0]) for value in unit_hps):
        errors.append("四个标记的 unit_hp 必须一致")
    return marks_by_id


def _validate_edges(data, marks_by_id, errors):
    edges = data.get("edges")
    expected_roles = set(FINAL_MARK_SLOTS.values())
    if not isinstance(edges, list) or len(edges) != len(FINAL_MARK_SLOTS):
        errors.append("P3 入场时 edges 必须正好是 Boss→四标记的 4 条 STRONG 连接")
        return
    linked_roles = set()
    for index, edge in enumerate(edges):
        label = "edges[%d]" % index
        if not isinstance(edge, dict):
            errors.append(label + " 必须是对象")
            continue
        if edge.get("src") != "runtime_final":
            errors.append("%s.src 必须为 runtime_final" % label)
        if edge.get("kind") != "STRONG":
            errors.append("%s.kind 必须为 STRONG" % label)
        mark = marks_by_id.get(edge.get("dst"))
        if mark is None:
            errors.append("%s.dst 不是本配置中的标记: %r" % (label, edge.get("dst")))
            continue
        role = mark.get("role")
        if edge.get("role") != role:
            errors.append("%s.role 应为 %r" % (label, role))
        if role in linked_roles:
            errors.append("同一标记只能有 1 条 Boss 连接: %s" % role)
        linked_roles.add(role)
    if linked_roles != expected_roles:
        errors.append("P3 入场必须四标记全连，缺少 %r" % sorted(expected_roles - linked_roles))


def _validate_boss_hp_rules(data, boss, errors):
    rules = data.get("boss_hp_rules")
    if not isinstance(rules, dict):
        errors.append("缺少 boss_hp_rules")
        return
    if rules.get("status") != "placeholder":
        errors.append("boss_hp_rules.status 必须为 placeholder")
    lock = rules.get("lock")
    if not isinstance(lock, dict):
        errors.append("boss_hp_rules 缺少 lock")
    else:
        if lock.get("role") != "REFILL":
            errors.append("boss_hp_rules.lock.role 必须为 REFILL")
        if lock.get("requires_alive") is not True:
            errors.append("30% 锁定必须要求 REFILL 存活")
        if lock.get("requires_link") is not False:
            errors.append("30% 锁定只要求 REFILL 存活，不要求连接仍在")
        if lock.get("release_on") != "REFILL_destroyed":
            errors.append("30% 锁定只能在 REFILL 被回收/销毁后解除")
        floor = lock.get("floor_ratio")
        if not _is_number(floor) or not 0.0 < float(floor) <= 1.0:
            errors.append("boss_hp_rules.lock.floor_ratio 必须在 (0, 1] 内")
        elif isinstance(boss, dict) and _is_number(boss.get("hp_ratio_on_enter")) \
                and not _close(floor, boss["hp_ratio_on_enter"]):
            errors.append("lock.floor_ratio 必须与 boss.hp_ratio_on_enter 一致")
    defeat = rules.get("defeat")
    if not isinstance(defeat, dict) or defeat.get("trigger") != "boss_hp_zero":
        errors.append("boss_hp_rules.defeat.trigger 必须为 boss_hp_zero")


def _validate_mark_rules(data, errors):
    rules = data.get("mark_rules")
    if not isinstance(rules, dict):
        errors.append("缺少 mark_rules")
        return
    if rules.get("status") != "placeholder":
        errors.append("mark_rules.status 必须为 placeholder")
    if rules.get("max_active_links") != 4:
        errors.append("mark_rules.max_active_links 必须为 4（P3 四标记全连）")
    if rules.get("link_kind") != "STRONG":
        errors.append("mark_rules.link_kind 必须为 STRONG")
    for key in ("hit_iframe_s", "cut_hp_damage", "reconnect_delay_s",
                "collision_boss_hp_floor"):
        if not _positive(rules.get(key)):
            errors.append("mark_rules.%s 必须为正数占位" % key)
    _check_true(rules, (
        "cut_breaks_link", "cut_disables_buff", "cut_ignores_hit_iframe",
        "reconnect_requires_alive", "reconnect_one_link_per_mark",
        "destroy_requires_hp_zero", "destroy_forced_gc",
        "destroy_removes_link", "destroy_permanently_loses_buff",
    ), errors, "mark_rules")
    if rules.get("collision_hp_source") != "boss_max_hp":
        errors.append("mark_rules.collision_hp_source 必须为 boss_max_hp")


def _validate_buffs(data, errors):
    buffs = data.get("buffs")
    if not isinstance(buffs, dict) or set(buffs) != set(P3_BUFF_ROLES):
        errors.append("buffs 必须正好包含四标记角色 %r" % (list(P3_BUFF_ROLES),))
        return
    for role in P3_BUFF_ROLES:
        if not isinstance(buffs[role], dict) or buffs[role].get("status") != "placeholder":
            errors.append("buffs.%s 必须是 placeholder 配置" % role)

    refill = buffs.get("REFILL")
    if isinstance(refill, dict):
        _check_true(refill, ("requires_alive", "requires_link"), errors, "REFILL")
        if not _positive(refill.get("heal_per_second")):
            errors.append("REFILL.heal_per_second 必须为正数")
        if refill.get("heal_cap") != "boss_max_hp":
            errors.append("REFILL.heal_cap 暂定为 boss_max_hp")

    protect = buffs.get("WRITE_PROTECT")
    if isinstance(protect, dict):
        if protect.get("requires_link") is not True:
            errors.append("WRITE_PROTECT.requires_link 必须为 true")
        taken = protect.get("damage_taken_multiplier")
        if not _is_number(taken) or not 0.0 < float(taken) <= 1.0:
            errors.append("WRITE_PROTECT.damage_taken_multiplier 必须在 (0, 1] 内")

    short = buffs.get("SHORT_SPAWN")
    if isinstance(short, dict):
        if short.get("summon_kind") != "SHORT":
            errors.append("SHORT_SPAWN.summon_kind 必须为 SHORT")
        _check_true(short, ("requires_link", "source_mark_scoped",
                            "persistent_while_linked"), errors, "SHORT_SPAWN")
        for key in ("summon_count", "max_alive_per_link"):
            value = short.get(key)
            if not _is_int(value) or value <= 0:
                errors.append("SHORT_SPAWN.%s 必须为正整数" % key)
        for key in ("summon_hp", "summon_radius_design",
                    "spawn_distance_design", "summon_interval_s"):
            if not _positive(short.get(key)):
                errors.append("SHORT_SPAWN.%s 必须为正数占位" % key)
        for key in ("first_summon_delay_s", "spawn_margin_design"):
            if not _nonnegative(short.get(key)):
                errors.append("SHORT_SPAWN.%s 必须为非负数占位" % key)

    overclock = buffs.get("OVERCLOCK")
    if isinstance(overclock, dict):
        if overclock.get("requires_link") is not True:
            errors.append("OVERCLOCK.requires_link 必须为 true")
        value = overclock.get("damage_multiplier")
        if not _is_number(value) or float(value) <= 1.0:
            errors.append("OVERCLOCK.damage_multiplier 必须大于 1 才是增益")
        rate = overclock.get("attack_rate_multiplier")
        if not _is_number(rate) or float(rate) < 1.0:
            errors.append("OVERCLOCK.attack_rate_multiplier 必须 >= 1（当前实机为 1.0，待调）")
        if overclock.get("applies_to") != "direct_skill_damage":
            errors.append("OVERCLOCK.applies_to 当前实机只作用于 direct_skill_damage")


def _validate_ai(data, errors):
    ai = data.get("ai")
    if not isinstance(ai, dict):
        errors.append("缺少 ai")
        return
    if ai.get("status") != "placeholder":
        errors.append("ai.status 必须为 placeholder")
    if ai.get("mode") != "stationary_round_robin":
        errors.append("ai.mode 必须为 stationary_round_robin（站桩轮转）")
    if ai.get("skill_order") != list(P3_SKILL_ORDER):
        errors.append("ai.skill_order 必须与十技能轮转顺序一致")
    for key in ("first_cast_delay_s", "cooldown_after_cast_s", "action_lock_s"):
        if not _positive(ai.get(key)):
            errors.append("ai.%s 必须为正数占位" % key)
    weak = ai.get("weakened")
    if not isinstance(weak, dict):
        errors.append("ai 缺少 weakened")
    else:
        if weak.get("trigger") != "all_marks_destroyed":
            errors.append("ai.weakened.trigger 必须为 all_marks_destroyed")
        if weak.get("flag") != "final_weak":
            errors.append("ai.weakened.flag 必须为 final_weak")
        if not _positive(weak.get("gate_delay_s")):
            errors.append("ai.weakened.gate_delay_s 必须为正数占位")
        if weak.get("pauses_cooldown_during_gate") is not True:
            errors.append("虚弱门控等待期间不扣技能冷却")
        if weak.get("casts_again") is not True:
            errors.append("虚弱期仍保留再次施放技能的分支")


def _validate_pulse(block, errors):
    _check_true(block, ("aim_at_player_on_cast", "damage_scaled_by_overclock"),
                errors, "skills.pulse_shot")
    count = block.get("projectile_count")
    if not _is_int(count) or count <= 0:
        errors.append("pulse_shot.projectile_count 必须为正整数")
    offsets = block.get("fan_angle_offsets_rad")
    if not isinstance(offsets, list) or not offsets or not all(_is_number(v) for v in offsets):
        errors.append("pulse_shot.fan_angle_offsets_rad 必须是非空数字列表")
    elif _is_int(count) and len(offsets) != count:
        errors.append("pulse_shot.fan_angle_offsets_rad 长度必须等于 projectile_count")
    elif not _strictly_increasing(offsets):
        errors.append("pulse_shot.fan_angle_offsets_rad 必须递增")
    for key in ("speed_design", "radius_design", "life_s", "damage"):
        if not _positive(block.get(key)):
            errors.append("pulse_shot.%s 必须为正数占位" % key)


def _validate_footprint(block, errors):
    if block.get("anchor") != "player_position_at_cast":
        errors.append("footprint_blast.anchor 必须为 player_position_at_cast")
    _check_true(block, ("same_anchor", "damage_scaled_by_overclock"),
                errors, "skills.footprint_blast")
    count = block.get("circle_count")
    if not _is_int(count) or count <= 0:
        errors.append("footprint_blast.circle_count 必须为正整数")
    delays = block.get("trigger_delays_s")
    if not _positive_list(delays, count if _is_int(count) else None):
        errors.append("footprint_blast.trigger_delays_s 必须为正数列表且长度等于 circle_count")
    elif not _strictly_increasing(delays):
        errors.append("footprint_blast.trigger_delays_s 必须递增")
    for key in ("radius_design", "damage"):
        if not _positive(block.get(key)):
            errors.append("footprint_blast.%s 必须为正数占位" % key)


def _validate_short_volley(block, errors):
    if block.get("summon_kind") != "SHORT":
        errors.append("short_volley.summon_kind 必须为 SHORT")
    if block.get("spawn_pattern") != "same_point":
        errors.append("short_volley.spawn_pattern 当前实机为 same_point")
    if block.get("uses_normal_short_ai") is not True:
        errors.append("short_volley.uses_normal_short_ai 必须为 true")
    if block.get("damage_scaled_by_overclock") is not False:
        errors.append("short_volley 的 SHORT 伤害当前不乘 OVERCLOCK")
    if not _is_int(block.get("summon_count")) or block.get("summon_count") <= 0:
        errors.append("short_volley.summon_count 必须为正整数")
    if not _positive(block.get("summon_hp")):
        errors.append("short_volley.summon_hp 必须为正数占位")
    if not _positive(block.get("summon_radius_design")):
        errors.append("short_volley.summon_radius_design 必须为正数占位")
    if not _positive(block.get("spawn_distance_design")):
        errors.append("short_volley.spawn_distance_design 必须为正数占位")
    if not _is_number(block.get("spawn_angle_rad")):
        errors.append("short_volley.spawn_angle_rad 必须为数字（弧度）")
    if not _nonnegative(block.get("spawn_margin_design")):
        errors.append("short_volley.spawn_margin_design 必须为非负数占位")


def _validate_reserved_zone(block, errors):
    if block.get("candidate_marks") != "alive":
        errors.append("reserved_zone.candidate_marks 必须为 alive")
    if block.get("mark_selection") != "random_distinct":
        errors.append("reserved_zone.mark_selection 必须为 random_distinct")
    minimum, maximum = block.get("min_marks_protected"), block.get("max_marks_protected")
    if not _is_int(minimum) or minimum <= 0 or minimum > len(FINAL_MARK_SLOTS):
        errors.append("reserved_zone.min_marks_protected 必须在 1..4 内")
    if not _is_int(maximum) or maximum <= 0 or maximum > len(FINAL_MARK_SLOTS) \
            or (_is_int(minimum) and maximum < minimum):
        errors.append("reserved_zone.max_marks_protected 必须在 min..4 内")
    _check_true(block, (
        "first_tick_immediate", "protected_marks_immune_to_damage",
        "protected_marks_cuttable",
    ), errors, "skills.reserved_zone")
    if block.get("damage_scaled_by_overclock") is not False:
        errors.append("reserved_zone 的持续伤害当前不乘 OVERCLOCK")
    for key in ("duration_s", "tick_interval_s", "player_damage_per_tick"):
        if not _positive(block.get(key)):
            errors.append("reserved_zone.%s 必须为正数占位" % key)
    if not _nonnegative(block.get("padding_design")):
        errors.append("reserved_zone.padding_design 必须为非负数占位")


def _validate_reference_pull(block, errors):
    if block.get("link_kind") != "STRONG":
        errors.append("reference_pull.link_kind 必须为 STRONG")
    if block.get("link_target") != "player":
        errors.append("reference_pull.link_target 必须为 player")
    _check_false(block, ("distance_gate", "applies_stun"), errors,
                 "skills.reference_pull")
    _check_true(block, ("cut_cancels", "releases_link_on_end"), errors,
                "skills.reference_pull")
    for key in ("windup_s", "pull_duration_s", "pull_speed_design"):
        if not _positive(block.get(key)):
            errors.append("reference_pull.%s 必须为正数占位" % key)
    for key in ("stop_distance_bonus_design", "damage"):
        if not _nonnegative(block.get(key)):
            errors.append("reference_pull.%s 必须为非负数占位" % key)


def _validate_aftershock(block, errors):
    if block.get("anchor") != "boss_position_at_cast":
        errors.append("reference_aftershock.anchor 必须为 boss_position_at_cast")
    _check_true(block, ("damage_scaled_by_overclock", "stops_remaining_on_hit"),
                errors, "skills.reference_aftershock")
    count = block.get("stage_count")
    radii = block.get("radius_designs")
    delays = block.get("trigger_delays_s")
    if not _is_int(count) or count <= 0:
        errors.append("reference_aftershock.stage_count 必须为正整数")
    if not _positive_list(radii, count if _is_int(count) else None):
        errors.append("reference_aftershock.radius_designs 必须为正数列表且长度等于 stage_count")
    elif not _strictly_increasing(radii):
        errors.append("reference_aftershock.radius_designs 必须逐段扩大")
    if not _positive_list(delays, count if _is_int(count) else None):
        errors.append("reference_aftershock.trigger_delays_s 必须为正数列表且长度等于 stage_count")
    elif not _strictly_increasing(delays):
        errors.append("reference_aftershock.trigger_delays_s 必须递增")
    for key in ("damage", "stun_s"):
        if not _positive(block.get(key)):
            errors.append("reference_aftershock.%s 必须为正数占位" % key)


def _validate_boundary(block, errors):
    sides = block.get("sides")
    if sides != ["top", "right", "bottom", "left"]:
        errors.append("boundary_check.sides 必须为 top/right/bottom/left 四连")
    count = block.get("stage_count")
    delays = block.get("trigger_delays_s")
    if not _is_int(count) or count <= 0 or not isinstance(sides, list) \
            or count != len(sides):
        errors.append("boundary_check.stage_count 必须与 sides 数量一致")
    if not _positive_list(delays, count if _is_int(count) else None):
        errors.append("boundary_check.trigger_delays_s 必须为正数列表且长度等于 stage_count")
    elif not _strictly_increasing(delays):
        errors.append("boundary_check.trigger_delays_s 必须递增")
    if block.get("gap_center") != "play_center":
        errors.append("boundary_check.gap_center 必须为 play_center")
    if not _positive(block.get("thickness_design")):
        errors.append("boundary_check.thickness_design 必须为正数占位")
    gap = block.get("gap_half_extent_ratio")
    if not _is_number(gap) or not 0.0 < float(gap) < 1.0:
        errors.append("boundary_check.gap_half_extent_ratio 必须在 (0, 1) 内")
    if not _positive(block.get("damage")):
        errors.append("boundary_check.damage 必须为正数占位")
    _check_true(block, ("damage_scaled_by_overclock",), errors, "skills.boundary_check")
    _check_false(block, ("applies_stun",), errors, "skills.boundary_check")


def _validate_radial(block, errors):
    if block.get("pattern") != "two_gap_ring":
        errors.append("radial_barrage.pattern 当前实机为 two_gap_ring")
    slots = block.get("ring_slots")
    skip = block.get("skip_slot_indices")
    count = block.get("projectile_count")
    if not _is_int(slots) or slots <= 0:
        errors.append("radial_barrage.ring_slots 必须为正整数")
    if not isinstance(skip, list) or not all(_is_int(v) for v in skip):
        errors.append("radial_barrage.skip_slot_indices 必须是整数列表")
    elif _is_int(slots) and (len(set(skip)) != len(skip) or
                             any(v < 0 or v >= slots for v in skip)):
        errors.append("radial_barrage.skip_slot_indices 不能重复或越界")
    elif _is_int(slots) and _is_int(count) and count != slots - len(skip):
        errors.append("radial_barrage.projectile_count 必须等于 ring_slots - 跳过的槽位数")
    if not _is_int(count) or count <= 0:
        errors.append("radial_barrage.projectile_count 必须为正整数")
    step = block.get("angle_step_rad")
    valid_slots = _is_int(slots) and slots > 0
    if not _is_number(step) or (valid_slots and not _close(step, math.tau / slots)):
        errors.append("radial_barrage.angle_step_rad 必须等于 2π / ring_slots")
    for key in ("speed_design", "radius_design", "life_s", "damage"):
        if not _positive(block.get(key)):
            errors.append("radial_barrage.%s 必须为正数占位" % key)
    _check_true(block, ("damage_scaled_by_overclock",), errors, "skills.radial_barrage")


def _validate_snapshot(block, errors):
    if block.get("anchor") != "player_position_at_cast":
        errors.append("snapshot_replay.anchor 必须为 player_position_at_cast")
    _check_true(block, ("damage_scaled_by_overclock",), errors, "skills.snapshot_replay")
    if not _is_int(block.get("snapshot_count")) or block.get("snapshot_count") <= 0:
        errors.append("snapshot_replay.snapshot_count 必须为正整数")
    if not _positive(block.get("delay_s")):
        errors.append("snapshot_replay.delay_s 必须为正数占位")
    for key in ("radius_design", "damage"):
        if not _positive(block.get(key)):
            errors.append("snapshot_replay.%s 必须为正数占位" % key)


def _validate_refill_protocol(block, errors):
    if block.get("target_role") != "REFILL":
        errors.append("refill_protocol.target_role 必须为 REFILL")
    if block.get("restore_cap") != "target_max_hp":
        errors.append("refill_protocol.restore_cap 必须为 target_max_hp")
    _check_true(block, (
        "once_per_battle", "requires_alive", "requires_link",
        "cancel_on_cut", "auto_trigger",
    ), errors, "skills.refill_protocol")
    for key in ("trigger_hp_at_or_below", "restore_hp", "cast_s"):
        if not _positive(block.get(key)):
            errors.append("refill_protocol.%s 必须为正数占位" % key)


_SKILL_VALIDATORS = {
    "pulse_shot": _validate_pulse,
    "footprint_blast": _validate_footprint,
    "short_volley": _validate_short_volley,
    "reserved_zone": _validate_reserved_zone,
    "reference_pull": _validate_reference_pull,
    "reference_aftershock": _validate_aftershock,
    "boundary_check": _validate_boundary,
    "radial_barrage": _validate_radial,
    "snapshot_replay": _validate_snapshot,
    "refill_protocol": _validate_refill_protocol,
}


def _validate_skills(data, errors):
    skills = data.get("skills")
    if not isinstance(skills, dict) or set(skills) != set(P3_SKILL_ORDER):
        errors.append("skills 必须正好包含十个技能 %r" % (list(P3_SKILL_ORDER),))
        return
    if list(skills) != list(P3_SKILL_ORDER):
        errors.append("skills 的键顺序必须与十技能轮转顺序一致")
    for key in P3_SKILL_ORDER:
        block = skills.get(key)
        label = "skills.%s" % key
        if not isinstance(block, dict):
            errors.append(label + " 必须是对象")
            continue
        missing = [field for field in P3_SKILL_FIELDS[key] if field not in block]
        if missing:
            errors.append("%s 缺少字段: %s" % (label, ", ".join(missing)))
            continue
        if block.get("status") != "placeholder":
            errors.append("%s.status 必须为 placeholder" % label)
        if not str(block.get("display_name", "")).strip():
            errors.append("%s.display_name 不能为空" % label)
        if not str(block.get("type", "")).strip():
            errors.append("%s.type 不能为空" % label)
        _SKILL_VALIDATORS[key](block, errors)


def validate_p3_compact(data):
    """返回 P3 Compact 配置的错误列表；空列表表示可加载。"""
    if not isinstance(data, dict):
        return ["P3 配置必须是对象"]
    errors = []
    if data.get("schema") != 1:
        errors.append("schema 必须为 1")
    if data.get("id") != "final_boss_p3_compact":
        errors.append("id 必须为 final_boss_p3_compact")
    if data.get("phase") != "compact":
        errors.append("phase 必须为 compact")
    if data.get("value_status") != "placeholder":
        errors.append("value_status 必须为 placeholder")

    boss = _validate_boss(data, errors)
    marks_by_id = _validate_marks(data, errors)
    _validate_edges(data, marks_by_id, errors)
    _validate_boss_hp_rules(data, boss, errors)
    _validate_mark_rules(data, errors)
    _validate_buffs(data, errors)
    _validate_ai(data, errors)
    _validate_skills(data, errors)
    if data.get("transitions") != P3_TRANSITIONS:
        errors.append("transitions 必须为 P2 归零进入、四标记全清虚弱、Boss 归零击败")
    return errors


def load_p3_compact_config():
    """读取一份全新的 P3 Compact 配置；配置不合法时抛 ValueError。"""
    path = FINAL_BOSS_DATA_DIR / P3_COMPACT_FILE
    with path.open("r", encoding="utf-8") as stream:
        data = json.load(stream)
    errors = validate_p3_compact(data)
    if errors:
        raise ValueError("P3 Compact 内容配置无效: " + "; ".join(errors))
    return deepcopy(data)
