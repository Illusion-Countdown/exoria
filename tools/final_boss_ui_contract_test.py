# -*- coding: utf-8 -*-
"""最终BOSS #148/#151/#155 的 A→B 稳定数据契约回归。"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run import events
from memory_run.const import W, H
from memory_run.battle.constants import ws
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.core.final_contract import (
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP,
)
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_battle(seed_debt=False):
    run = RunState(level=load_p1_mark_encounter(), deck_keys=[])
    if seed_debt:
        run.final_debt.record_unvisited("gone_runner", "RUNNER")
        run.final_debt.record_damage_killed("gone_brute", "BRUTE")
        run.final_debt.record_unvisited("gone_elite", "GATE", elite=True)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    return b


def kill_all_hostiles(b):
    for n in list(b.graph.nodes):
        if n.alive and n.hostile:
            b.apply_damage(n, 99999, source="test")


def test_p1_state_timing_contract():
    b = make_battle(seed_debt=True)
    states, marks, cursors, echoes = [], [], [], []
    b.bus.subscribe(events.BATTLE_FINAL_P1_STATE_ENTERED,
                    lambda p: states.append(dict(p)))
    b.bus.subscribe(events.BATTLE_FINAL_MARKS_SPAWNED,
                    lambda p: marks.append(p))
    b.bus.subscribe(events.BATTLE_FINAL_CURSOR_SPAWNED,
                    lambda p: cursors.append(p))
    b.bus.subscribe(events.BATTLE_FINAL_ECHO_SPAWNED,
                    lambda p: echoes.append(p))
    state = b.final_state
    assert state.p1_state == "projection"
    assert state.p1_state_duration == b.FINAL_P1_PROJECTION_S
    assert state.p1_state_next == "summon_marks"
    assert state.p1_state_ends == state.p1_state_started + state.p1_state_duration

    b.final_update(b.FINAL_P1_PROJECTION_S - 0.01)
    assert state.p1_state == "projection" and not marks and not cursors
    b.final_update(0.02)
    assert state.p1_state == "summon_marks"
    assert state.p1_state_duration == b.FINAL_P1_SUMMON_S
    assert state.p1_state_next == "clear_echoes"
    assert states[-1]["state"] == "summon_marks"
    assert states[-1]["ends_at"] == states[-1]["started_at"] + states[-1]["duration"]
    assert len(marks) == 1 and len(cursors) == 0 and len(echoes) == 0

    b.final_update(b.FINAL_P1_SUMMON_S - 0.02)
    assert state.p1_state == "summon_marks"
    b.final_update(0.02)
    assert state.p1_state == "clear_echoes"
    assert state.p1_state_duration == 0.0
    assert state.p1_state_next == ""
    assert states[-1]["ends_at"] is None
    assert len(cursors) == 1 and len(echoes) == 3
    assert state.phase == FINAL_PHASE_MARK
    assert state.debt_count == 3

    kill_all_hostiles(b)
    b.final_update(0.1)
    assert state.phase == FINAL_PHASE_SWEEP
    assert state.p1_state == "cleared"
    assert states[-1]["state"] == "cleared"
    assert state.debt_count == 0


def test_cone_geometry_and_locked_facing():
    def setup(front=True):
        b = make_battle()
        b.final_enter_p2()
        boss = b.final_boss
        b.hp = 100.0
        b.player_node.x = boss.x + (100.0 if front else -100.0)
        b.player_node.y = boss.y
        b.final_p2_start_action(boss, "row_scan")
        return b, boss

    b, boss = setup(front=True)
    warning = b.final_state.warning
    assert warning["skill"] == "row_scan"
    cone = next(s for s in warning["shapes"] if s["kind"] == "cone")
    assert cone["radius"] == ws(250)
    assert cone["half_angle"] == 1.10
    assert math.isclose(cone["facing"], boss.data["final_facing"])
    assert cone["at"] > b.time
    assert boss.data["final_warning"]["shapes"] == warning["shapes"]

    # 起手锁定朝前，命中前绕到背后不应命中。
    b.player_node.x = boss.x - 100.0
    b.player_node.y = boss.y
    boss.data["final_p2_rest_t"] = 0.0
    boss.data["final_action_t"] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert b.hp == 100.0

    b, boss = setup(front=True)
    boss.data["final_p2_rest_t"] = 0.0
    boss.data["final_action_t"] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert b.hp == 92.0


def test_mark_attach_target_is_fixed_at_windup():
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    b.final_p2_start_action(boss, "mark_attach")
    target = boss.data.get("final_attach_target")
    assert target is not None and str(target.uid) == boss.data["final_attach_target_id"]
    warning = b.final_state.warning
    assert warning["target"]["id"] == str(target.uid)
    assert warning["target"]["slot"] == target.data["final_slot"]
    assert b.final_linked_mark_count() == 0

    boss.data["final_p2_rest_t"] = 0.0
    boss.data["final_action_t"] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert b.final_linked_mark_count() == 1
    assert b.graph.between(boss, target, "STRONG")


def test_p3_immediate_skills_have_warning_windup():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    b.projectiles.clear()
    b.final_hazards.clear()

    assert b.final_use_p3_skill("pulse_shot")
    assert not b.projectiles
    hazard = next(h for h in b.final_hazards if h["kind"] == "pulse_shot")
    assert hazard["t"] == b.FINAL_P3_PULSE_WINDUP_S
    assert b.final_state.warning["shapes"][0]["kind"] == "fan"
    b.final_update_hazards(b.FINAL_P3_PULSE_WINDUP_S)
    assert len(b.projectiles) == 1
    b.final_update_hazards(b.FINAL_P3_PULSE_INTERVAL_S * 4)
    assert len(b.projectiles) == 5

    b.final_hazards.clear()
    before = {n.uid for n in b.graph.nodes}
    assert b.final_use_p3_skill("short_volley")
    hazard = next(h for h in b.final_hazards if h["kind"] == "short_volley")
    assert hazard["count"] == b.FINAL_P3_SUMMON_COUNT == 3
    assert {n.uid for n in b.graph.nodes} == before
    assert b.final_state.warning["shapes"][0]["kind"] == "summon"
    b.final_update_hazards(b.FINAL_P3_SHORT_WINDUP_S)
    assert len({n.uid for n in b.graph.nodes} - before) == 3

    b.final_hazards.clear()
    b.projectiles.clear()
    assert b.final_use_p3_skill("radial_barrage")
    hazard = next(h for h in b.final_hazards if h["kind"] == "radial_barrage")
    assert not b.projectiles
    assert hazard["safe_angles"] == [0.0, math.pi]
    assert b.final_state.warning["shapes"][0]["kind"] == "radial"
    b.final_update_hazards(b.FINAL_P3_RADIAL_WINDUP_S)
    assert len(b.projectiles) == 14

    # 十个技能都应生成技能预警契约；无触发目标的 refill_protocol 允许 shapes 为空。
    for key in b.P3_SKILLS:
        b.final_hazards.clear()
        b.final_reserved = None
        boss.data["final_action"] = None
        assert b.final_use_p3_skill(key)
        warning = b.final_state.warning
        assert warning["skill"] == key
        if key != "refill_protocol":
            assert warning["shapes"], key


def test_hud_state_fields_are_synced():
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    assert b.final_state.linked_mark_count == 0
    assert b.final_state.boss_shield_mult == 1.0
    mark = b.final_mark_by_role("WRITE_PROTECT")
    slot = mark.data["final_slot"]
    assert b.final_link_mark(mark)
    b.final_update(0.01)
    assert b.final_state.linked_mark_count == 1
    assert b.final_state.marks[slot].linked is True
    assert math.isclose(b.final_state.boss_shield_mult, 0.55)
    edge = next(e for e in b.graph.incoming(mark, "STRONG")
                if e.src is boss)
    assert b.cut_edge(edge)
    b.final_update(0.01)
    assert b.final_state.marks[slot].linked is False
    assert 9.98 < b.final_state.marks[slot].final_lockout <= 10.0
    dump = b.final_state.to_dict()["marks"][slot]
    assert "final_lockout" in dump and "final_mark_iframe" in dump
    assert "final_refill_protocol" in dump


def test_mark_collision_moves_then_damages():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    hp = boss.hp
    mark = b.final_marks["bottom"]
    damage = boss.max_hp * 0.06
    b.apply_damage(mark, 99999, source="test")
    assert not mark.alive and math.isclose(boss.hp, hp)
    collisions = b.final_state.mark_collisions
    assert len(collisions) == 1
    collision = collisions[0]
    assert collision["slot"] == "bottom"
    assert math.isclose(collision["damage"], damage)
    assert collision["start_x"] == mark.x and collision["start_y"] == mark.y
    assert collision["target_x"] == boss.x and collision["target_y"] == boss.y

    half = b.FINAL_MARK_COLLISION_TIME / 2.0
    b.final_update_mark_collisions(half)
    b.final_sync_ui_state()
    flying = b.final_state.mark_collisions[0]
    assert math.isclose(flying["progress"], 0.5)
    assert math.isclose(flying["x"], (collision["start_x"] + boss.x) / 2.0)
    assert math.isclose(flying["y"], (collision["start_y"] + boss.y) / 2.0)
    assert math.isclose(boss.hp, hp), "碎块还在途中，不能提前扣血"

    b.final_update_mark_collisions(half)
    b.final_sync_ui_state()
    assert not b.final_state.mark_collisions
    assert math.isclose(boss.hp, hp - damage)


def main():
    test_p1_state_timing_contract()
    test_cone_geometry_and_locked_facing()
    test_mark_attach_target_is_fixed_at_windup()
    test_p3_immediate_skills_have_warning_windup()
    test_hud_state_fields_are_synced()
    test_mark_collision_moves_then_damages()
    print("FINAL BOSS UI CONTRACT OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
