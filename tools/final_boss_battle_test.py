# -*- coding: utf-8 -*-
"""最终 BOSS 三阶段 A 侧生产战斗逻辑测试。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.core.final_contract import (
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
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


def test_p1_mark_room_and_transition():
    b = make_battle(seed_debt=True)
    assert b.final_state.active and b.final_state.phase == FINAL_PHASE_MARK
    assert b.final_boss.hostile is False and b.final_boss.targetable is False
    assert len(b.final_marks) == 4
    assert all(not m.hostile and not m.targetable and m.immortal
               for m in b.final_marks.values())
    assert len([n for n in b.graph.nodes if n.kind == "FINAL_CURSOR"]) == 1
    echoes = [n for n in b.graph.nodes if n.data.get("final_echo_source")]
    assert len(echoes) == 3
    assert sum(1 for n in echoes if n.data.get("final_echo_elite")) == 1
    hp = b.final_boss.hp
    b.apply_damage(b.final_boss, 9999, source="test")
    assert b.final_boss.hp == hp, "P1 projection must be untargetable"
    b.gc_dirty = True
    b.resolve_gc()
    assert all(m.alive for m in b.final_marks.values())

    # P1 是分阶段时钟：投影 → 召唤四标记 → 清场回声。
    assert b.final_state.p1_state == "projection"
    b.final_update(b.FINAL_P1_PROJECTION_S)
    assert b.final_state.p1_state == "summon_marks"
    b.final_update(b.FINAL_P1_SUMMON_S - 0.01)
    assert b.final_state.p1_state == "summon_marks"
    b.final_update(0.02)
    assert b.final_state.p1_state == "clear_echoes"
    assert b.final_state.phase == FINAL_PHASE_MARK
    kill_all_hostiles(b)
    b.final_update(0.1)
    assert b.final_state.phase == FINAL_PHASE_SWEEP
    assert b.final_boss.hostile and b.final_boss.targetable
    assert b.final_boss.hp == b.final_boss.max_hp == 850.0

    plain = make_battle(seed_debt=False)
    assert not [n for n in plain.graph.nodes if n.data.get("final_echo_source")]
    plain.final_update(plain.FINAL_P1_PROJECTION_S
                       + plain.FINAL_P1_SUMMON_S + 0.01)
    kill_all_hostiles(plain)
    plain.final_update(0.1)
    assert plain.final_state.phase == FINAL_PHASE_SWEEP


def test_p2_links_address_cut_and_p3_transition():
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    marks = list(b.final_marks.values())
    for mark in marks[:3]:
        assert b.final_link_mark(mark)
    assert b.final_linked_mark_count() == 3
    assert not b.final_link_mark(marks[3]), "P2 maximum is 3 mark links"
    e = next(iter(b.graph.incoming(marks[0], "STRONG")))
    assert b.cut_edge(e)
    assert marks[0].data.get("final_lockout", 0.0) == 10.0
    assert not b.graph.between(boss, marks[0], "STRONG")

    b.final_p2_start_action(boss, "address_rush")
    pe = b.final_player_edge
    assert pe is not None and pe.src is boss
    assert b.cut_edge(pe)
    assert boss.stun >= 1.5
    assert b.final_linked_mark_count() == 0

    b.apply_damage(boss, 99999, source="test")
    assert b.final_state.phase == FINAL_PHASE_COMPACT
    assert abs(boss.hp - boss.max_hp * 0.30) < 1e-6
    assert b.final_linked_mark_count() == 4

    buffs = make_battle()
    buffs.final_enter_p2()
    bboss = buffs.final_boss
    btop = buffs.final_marks["top"]
    bbottom = buffs.final_marks["bottom"]
    assert buffs.final_link_mark(btop)
    assert buffs.final_link_mark(bbottom)
    bboss.hp = 500.0
    buffs.final_update(1.0)
    assert abs(bboss.hp - (500.0 + buffs.FINAL_REFILL_HEAL_RATE)) < 1e-6, \
        "REFILL heals at the tuned rate"
    hp = bboss.hp
    buffs.apply_damage(bboss, 10, source="test")
    assert abs((hp - bboss.hp) - 5.5) < 1e-6, "WRITE_PROTECT reduces damage"


def test_p3_marks_lock_cut_reconnect_and_weak():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    marks = b.final_marks
    assert boss.hp == 255.0 and boss.max_hp == 850.0
    assert marks["top"].max_hp == 400.0
    assert marks["bottom"].max_hp == marks["left"].max_hp == marks["right"].max_hp == 200.0
    b.apply_damage(boss, 9999, source="test")
    assert boss.hp == 255.0, "REFILL keeps the 30% lock"

    top = marks["top"]
    e = next(iter(b.graph.incoming(top, "STRONG")))
    assert b.cut_edge(e)
    assert top.hp == 300.0
    assert top.data.get("final_lockout", 0.0) == 5.0
    b.final_update(5.1)
    assert b.graph.between(boss, top, "STRONG"), "mark should reconnect after 5s"
    b.final_update(0.4)

    b.apply_damage(top, 99999, source="test")
    assert not top.alive
    hp_before_collision = boss.hp
    assert hp_before_collision > 255.0, "回血标记重连后 Boss 回了一些血"
    assert boss.hp == hp_before_collision, "标记碎块飞行中，到达 Boss 前不应扣血"
    b.final_update_mark_collisions(b.FINAL_MARK_COLLISION_TIME)
    assert boss.hp < hp_before_collision
    b.apply_damage(boss, 10, source="test")
    assert boss.hp < 255.0, "lock releases after REFILL mark is recovered"

    for slot in ("bottom", "left", "right"):
        mark = marks[slot]
        if mark.alive:
            mark.data["final_mark_iframe"] = 0.0
            b.apply_damage(mark, 99999, source="test")
    assert not any(m.alive for m in marks.values())
    assert boss.data.get("final_weak") is True


def test_p3_all_skill_states_and_pull_cut():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    for key in b.P3_SKILLS:
        assert b.final_use_p3_skill(key), key
    assert b.final_pull_edge is not None
    assert b.cut_edge(b.final_pull_edge)
    assert b.final_pull_edge is None
    for _ in range(3):
        b.update(0.1, {"mouse": (W // 2, H // 2), "mvx": 0, "mvy": 0})


def test_p1_all_marked_echo_kinds_no_crash():
    """回归：所有可能在 17 关被标记的敌种（含 ALLOCATOR/CYCLER/AD/GATE/SPLITTER）进 P1 均不崩溃。"""
    kinds = (
        "MINION", "RUNNER", "PYLON", "WARD", "MARKSMAN", "CYCLER",
        "ALLOCATOR", "BRUTE", "QUANTIZER", "GATE", "SPLITTER",
        "AD_SERVER", "AD_LOADER",
    )
    for kind in kinds:
        run = RunState(level=load_p1_mark_encounter(), deck_keys=["CUT", "SWEEP", "ECC"])
        run.final_debt.record_unvisited(
            "reg:" + kind, kind, elite=(kind in ("GATE", "SPLITTER", "AD_SERVER")))
        b = create_battle(run)
        b.state = "playing"
        b.intro_t = 0.0
        for _ in range(180):
            b.update(1 / 60, {"mouse": (W // 2, H // 2), "mvx": 0, "mvy": 0})
        kill_all_hostiles(b)
        b.update(0.1, {"mouse": (W // 2, H // 2), "mvx": 0, "mvy": 0})
        assert b.final_state.phase in (FINAL_PHASE_MARK, FINAL_PHASE_SWEEP), (kind, b.final_state.phase)


def test_p3_defeat_with_alive_marks_clears_battle():
    """回归：三阶段击杀梁文峰时，即使场上仍有存活信标与小怪，也会立刻清场并判定战斗胜利。"""
    b = make_battle()
    b.state = "playing"
    b.intro_t = 0.0
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    top = b.final_marks["top"]
    # 只击破回血信标解除锁血，保留其余 3 个存活信标
    b.apply_damage(top, 99999, source="test")
    assert not top.alive
    alive_before = [m for m in b.final_marks.values() if m.alive]
    assert len(alive_before) == 3
    # 击杀梁文峰三阶段
    b.apply_damage(boss, 99999, source="test")
    assert not boss.alive
    assert not b.final_state.active
    assert not any(m.alive for m in b.final_marks.values()), "残留信标必须随三阶段死亡清除"
    assert not any(n.alive and n.hostile for n in b.graph.nodes)
    assert b.state == "clear", f"expected clear, got {b.state}"


def main():
    test_p1_mark_room_and_transition()
    test_p2_links_address_cut_and_p3_transition()
    test_p3_marks_lock_cut_reconnect_and_weak()
    test_p3_all_skill_states_and_pull_cut()
    test_p1_all_marked_echo_kinds_no_crash()
    test_p3_defeat_with_alive_marks_clears_battle()
    print("FINAL BOSS BATTLE OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
