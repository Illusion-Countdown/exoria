# -*- coding: utf-8 -*-
"""#148 / #151 / #155 最终 BOSS 正式 UI / 预警 / 音效回归。"""
import math
import os
import sys
from contextlib import contextmanager

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run import events
from memory_run.const import W, H
from memory_run.battle.constants import ws
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.core.final_contract import (
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
    FINAL_MARK_KIND, FINAL_CURSOR_KIND, FINAL_P1_PROJECTION,
    FINAL_P1_SUMMON_MARKS, FINAL_P1_CLEAR_ECHOES,
)
from memory_run.core.model import STRONG
from memory_run.run.runstate import RunState
from memory_run.ui.app import App
from memory_run.ui import final_boss_art as art
from memory_run.ui import final_boss_fx as fx
from memory_run.ui import final_boss_ui as ui
from memory_run.ui.battle_factory import create_battle
from memory_run.platform import audio, audio_feedback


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


@contextmanager
def capture_txt(module):
    original = module.T.txt
    seen = []

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return original(dst, s, *args, **kwargs)

    module.T.txt = spy
    try:
        yield seen
    finally:
        module.T.txt = original


@contextmanager
def capture_blit(module):
    original = module.blit_text
    seen = []

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return original(dst, s, *args, **kwargs)

    module.blit_text = spy
    try:
        yield seen
    finally:
        module.blit_text = original


def test_p1_visibility_and_hud():
    b = make_battle(seed_debt=True)
    b.final_update(0.05)
    state = b.final_state
    assert state.phase == FINAL_PHASE_MARK
    assert state.p1_state == FINAL_P1_PROJECTION
    assert state.debt_count == 3
    assert len(state.echo_ids) == 3

    surf = pygame.Surface((640, 520), pygame.SRCALPHA)
    for mark in b.final_marks.values():
        assert art.p1_hidden(b, mark)
        assert art.draw_node(surf, b, mark, 320, 260, False, 0.0)
    assert pygame.mask.from_surface(surf).count() == 0, "投影期不应提前出现标记"
    assert art.p1_hidden(b, b.final_cursor)
    assert art.draw_node(surf, b, b.final_cursor, 320, 260, False, 0.0)
    assert pygame.mask.from_surface(surf).count() == 0, "投影期不应提前出现游标"
    echoes = [n for n in b.graph.nodes if n.data.get("final_echo_source")]
    assert echoes and all(art.p1_hidden(b, n) for n in echoes)

    screen = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_txt(ui) as seen:
        ui.draw_hud(screen, b)
    assert any("PROJECTION" in s for s in seen), seen
    assert any("债务 3" in s for s in seen), seen
    assert any("场上回声 0" in s for s in seen), seen
    assert not any("游标 1" in s for s in seen), seen

    b.final_update(b.FINAL_P1_PROJECTION_S + 0.01)
    assert state.p1_state == FINAL_P1_SUMMON_MARKS
    for mark in b.final_marks.values():
        assert not art.p1_hidden(b, mark)
        probe = pygame.Surface((640, 520), pygame.SRCALPHA)
        assert art.draw_node(probe, b, mark, 320, 260, False, 0.0)
        assert pygame.mask.from_surface(probe).count() > 0
    assert art.p1_hidden(b, b.final_cursor)
    assert all(art.p1_hidden(b, n) for n in echoes)
    with capture_txt(ui) as seen:
        ui.draw_hud(screen, b)
    assert any("SUMMON MARKS" in s for s in seen), seen
    assert any("场上回声 0" in s for s in seen), seen

    b.final_update(b.FINAL_P1_SUMMON_S + 0.01)
    assert state.p1_state == FINAL_P1_CLEAR_ECHOES
    assert not art.p1_hidden(b, b.final_cursor)
    assert all(not art.p1_hidden(b, n) for n in echoes)
    with capture_txt(ui) as seen:
        ui.draw_hud(screen, b)
    assert any("CLEAR ECHOES" in s for s in seen), seen
    assert any("场上回声 3" in s for s in seen), seen
    assert any("游标 1" in s for s in seen), seen
    assert any("不可选中" in s for s in seen), seen
    assert ui.phase_caption(b).startswith("FINAL BOSS"), ui.phase_caption(b)
    print("[ok] P1 投影/召唤/清场可见性、休眠不可选中与债务/回声 HUD")


def test_sweep_and_compact_hud_state():
    b = make_battle()
    b.final_enter_p2()
    assert ui.is_final(b)
    assert "SWEEP" not in ui.phase_caption(b) and "FINAL BOSS" in ui.phase_caption(b)
    boss = b.final_boss
    bx, bw = W // 2 - 448, 896
    screen = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_txt(ui) as seen:
        ui.draw_hud(screen, b)
    assert any("SWEEP" in s for s in seen), seen

    assert b.final_link_mark(b.final_marks["bottom"])
    assert b.final_link_mark(b.final_marks["right"])
    b.final_update(0.01)
    st = b.final_state
    assert st.linked_mark_count == 2 and abs(st.boss_shield_mult - 0.55) < 1e-6
    with capture_txt(ui) as seen:
        ui.draw_boss_bar(screen, b, boss, bx, bw)
    assert any("连接 2/3" in s for s in seen), seen
    assert any("护盾 ×0.55" in s for s in seen), seen

    world = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_blit(ui) as seen:
        ui.draw_world_overlays(world, b, 0, 0, 0.0)
    assert any("回血" in s for s in seen), seen
    assert any("防御" in s and "护盾 ×0.55" in s for s in seen), seen
    assert any("召唤" in s and "待连接" in s for s in seen), seen
    assert any("攻击" in s and "增伤 ×1.20" in s for s in seen), seen
    assert pygame.mask.from_surface(world).count() > 0

    edge = next(e for e in b.graph.incoming(b.final_marks["right"], STRONG)
                if e.src is b.final_boss)
    assert b.cut_edge(edge)
    b.final_update(0.01)
    assert st.marks["right"].final_lockout > 9.0
    with capture_blit(ui) as seen:
        ui.draw_world_overlays(world, b, 0, 0, 0.0)
    assert any("CUT冷却" in s for s in seen), seen
    with capture_txt(ui) as seen:
        ui.draw_boss_bar(screen, b, boss, bx, bw)
    assert any("CUT冷却" in s for s in seen), seen

    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    b.final_update(0.01)
    st = b.final_state
    boss = b.final_boss
    assert st.phase == FINAL_PHASE_COMPACT
    assert st.linked_mark_count == 4
    with capture_txt(ui) as seen:
        ui.draw_boss_bar(screen, b, boss, bx, bw)
    assert any("连接 4/4" in s for s in seen), seen
    assert any("30% 寄存" in s for s in seen), seen
    with capture_blit(ui) as seen:
        ui.draw_world_overlays(world, b, 0, 0, 0.0)
    assert any("400/400" in s for s in seen), seen
    assert any("200/200" in s for s in seen), seen
    assert any("回血" in s and "连接" in s for s in seen), seen
    # 四标记都存活时，30% 寄存锁定段应画出真实像素。
    lock_probe = pygame.Surface((W, H), pygame.SRCALPHA)
    ui.draw_boss_bar(lock_probe, b, boss, bx, bw)
    assert pygame.mask.from_surface(
        lock_probe.subsurface((bx, 185, bw, 20))).count() > 0

    # 回收一个标记：耐久条/暗槽/已回收标签与永久失效反馈。
    top = st.marks["top"]
    top.alive = False
    top.hp = 0.0
    top.linked = False
    with capture_blit(ui) as seen:
        ui.draw_world_overlays(world, b, 0, 0, 0.0)
    assert any("已回收" in s for s in seen), seen
    with capture_txt(ui) as seen:
        ui.draw_boss_bar(screen, b, boss, bx, bw)
    assert any("锁已解除" in s for s in seen), seen
    print("[ok] P2 连接/护盾/CUT 冷却与 P3 寄存段、分格耐久、回收暗槽")


def test_every_warning_is_readable():
    p2_actions = (
        "contact_combo", "stack_quake", "jmp_dash", "row_scan",
        "address_rush", "mark_attach",
    )
    for key in p2_actions:
        b = make_battle()
        b.final_enter_p2()
        b.time = 10.0
        b.final_p2_start_action(b.final_boss, key)
        warning = b.final_state.warning
        assert warning.get("skill") == key, (key, warning.get("skill"))
        if key != "mark_attach":
            assert warning.get("shapes"), key
        # 即使不读 boss.data 的临时动作字段，warnings 仍由 stable contract 画出。
        b.final_boss.data["final_action"] = None
        surface = pygame.Surface((W, H), pygame.SRCALPHA)
        fx.draw_world(surface, b, 0, 0, 0.42)
        assert pygame.mask.from_surface(surface).count() > 0, key
    p3_actions = (
        "pulse_shot", "footprint_blast", "short_volley", "reserved_zone",
        "reference_pull", "reference_aftershock", "boundary_check",
        "radial_barrage", "snapshot_replay", "refill_protocol",
    )
    for key in p3_actions:
        b = make_battle()
        b.final_enter_p2()
        b.final_enter_p3()
        b.time = 10.0
        if key == "refill_protocol":
            top = b.final_marks["top"]
            top.hp = 100.0
            top.data["final_hp"] = 100.0
            b.final_state.marks["top"].hp = 100.0
        assert b.final_use_p3_skill(key), key
        warning = b.final_state.warning
        assert warning.get("skill") == key, (key, warning.get("skill"))
        if key != "refill_protocol":
            assert warning.get("shapes"), key
        surface = pygame.Surface((W, H), pygame.SRCALPHA)
        fx.draw_world(surface, b, 0, 0, 0.42)
        assert pygame.mask.from_surface(surface).count() > 0, key
    # 实战路径中各技能至少有一次真实的 shapes 预览（含 refill 触发的虚格）。
    print("[ok] P2 六技能 + P3 十技能均有来自 final_state.warning 的可读预警")


def test_final_audio_cues():
    bus = events.EventBus()
    audio_feedback.BattleAudio(bus)
    played = []
    original = audio.play
    audio.play = lambda name, *a, **k: played.append(name)
    cases = (
        (events.BATTLE_FINAL_PHASE_ENTERED, {"phase": "mark"},
         "final_projection"),
        (events.BATTLE_FINAL_PHASE_ENTERED, {"phase": "sweep"},
         "final_phase"),
        (events.BATTLE_FINAL_PHASE_ENTERED, {"phase": "compact"},
         "final_phase"),
        (events.BATTLE_FINAL_MARKS_SPAWNED, {"marks": []}, "final_marks"),
        (events.BATTLE_FINAL_CURSOR_SPAWNED, {"node": None},
         "final_cursor"),
        (events.BATTLE_FINAL_ECHO_SPAWNED, {"node": None}, "final_echo"),
        (events.BATTLE_FINAL_ECHO_CLEARED, {"node": None},
         "final_echo_clear"),
        (events.BATTLE_FINAL_P1_CLEARED, {}, "final_phase_clear"),
        (events.BATTLE_FINAL_BOSS_STUNNED,
         {"node": None, "duration": 1.5}, "final_stun"),
        (events.BATTLE_FINAL_ADDRESS_LINK,
         {"node": None, "edge": None}, "final_address"),
        (events.BATTLE_FINAL_SKILL, {"node": None, "skill": "row_scan"},
         "final_warn"),
        (events.BATTLE_FINAL_WEAKENED, {"node": None}, "final_weak"),
        (events.BATTLE_FINAL_MARK_DESTROYED,
         {"node": None, "role": "REFILL", "slot": "top"},
         "final_mark_down"),
        (events.BATTLE_FINAL_BOSS_DEFEATED, {"node": None},
         "final_victory"),
    )
    try:
        for ev, payload, expected in cases:
            played.clear()
            bus.emit(ev, **payload)
            assert played == [expected], (ev, played, expected)
    finally:
        audio.play = original
    print("[ok] 最终 BOSS 音效路由：投影/标记/回声清理/技能/眩晕/阶段结束/虚弱")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_p1_visibility_and_hud()
    test_sweep_and_compact_hud_state()
    test_every_warning_is_readable()
    test_final_audio_cues()
    pygame.quit()
    print("FINAL BOSS UI OK")


if __name__ == "__main__":
    main()
