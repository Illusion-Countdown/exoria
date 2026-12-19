# -*- coding: utf-8 -*-
"""#238 REFSTORM B 侧表现：层数 HUD、引用锚、外溢/暴露预警。"""
import os
import sys
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H
from memory_run.core.model import STRONG
from memory_run.battle.constants import AMBER, CYAN, ws
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.render_core import BattleRenderer
from memory_run.ui import refstorm_ui
from memory_run.ui import theme as T


def make_battle():
    level = {
        "code": "refstorm_unit", "title": "REFSTORM", "cn": "引用风暴测试",
        "zone": 0, "danger": 1, "boss": True,
        "nodes": [
            {"id": "scope", "kind": "ROOT", "p": [0.5, 0.08], "name": "SCOPE"},
            {"id": "refstorm", "kind": "REFSTORM", "p": [0.5, 0.52],
             "name": "引用风暴·溢出者"},
        ],
        "edges": [("scope", "refstorm", "STRONG")],
    }
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    boss = next(n for n in b.graph.nodes if n.kind == "REFSTORM")
    return b, boss


def capture_hud(b):
    labels = []
    orig = T.txt

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig(dst, s, *args, **kwargs)

    T.txt = spy
    try:
        r = BattleRenderer()
        surf = pygame.Surface((W, H))
        surf.fill((0, 0, 0))
        r.draw_top(surf, b)
    finally:
        T.txt = orig
    return surf, labels


def capture_world(b, t=1.0):
    labels = []
    orig = refstorm_ui.blit_text

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig(dst, s, *args, **kwargs)

    refstorm_ui.blit_text = spy
    try:
        surf = pygame.Surface((W, H))
        surf.fill((0, 0, 0))
        refstorm_ui.draw_world(surf, b, 0, 0, t)
    finally:
        refstorm_ui.blit_text = orig
    return surf, labels


def test_layer_hud_and_states():
    b, boss = make_battle()
    assert refstorm_ui.layers_of(b, boss) == 3
    assert len(refstorm_ui.anchors_of(b, boss)) == 2
    assert refstorm_ui.hud_label(b, boss) == "引用层数 3/4"

    surf, labels = capture_hud(b)
    assert "引用层数 3/4" in labels, labels
    bx = W // 2 - 448
    # T.seg_bar: 4 段，3 层时前 3 段实心、最后一段空。
    cw = (220 - 3 * 3) / 4.0
    for i in range(3):
        px = int(round(bx + i * (cw + 3) + cw / 2.0))
        assert surf.get_at((px, 208))[:3] == refstorm_ui.BOSS_COLOR, i
    px = int(round(bx + 3 * (cw + 3) + cw / 2.0))
    assert surf.get_at((px, 208))[:3] == T.UI_AMBER_X

    # 剪掉一根引用锚边后层数下降，HUD 同步。
    anchor_edges = [e for e in b.graph.incoming(boss, STRONG)
                    if e.src.data.get("ref_anchor")]
    assert b.cut_edge(anchor_edges[0])
    assert refstorm_ui.layers_of(b, boss) == 2
    assert refstorm_ui.hud_label(b, boss) == "引用层数 2/4"
    _, labels = capture_hud(b)
    assert "引用层数 2/4" in labels, labels

    # 二阶段有独立文本与颜色，不依赖 event 是否已播放。
    boss.data["ref_phase2"] = True
    assert "引用层数 2/4 · 二阶段" == refstorm_ui.hud_label(b, boss)
    _, labels = capture_hud(b)
    assert "引用层数 2/4 · 二阶段" in labels, labels

    # 清掉所有层：进入暴露窗口，显示倍率和剩余时间。
    for e in list(b.graph.incoming(boss, STRONG)):
        if refstorm_ui.layers_of(b, boss) == 0:
            break
        if e.src.alive:
            b.cut_edge(e)
    assert refstorm_ui.layers_of(b, boss) == 0
    assert boss.data.get("ref_exposed_t", 0.0) == 4.0
    assert "溢出中断 · 受伤 ×1.5 · 4.0s" == refstorm_ui.hud_label(b, boss)
    _, labels = capture_hud(b)
    assert "溢出中断 · 受伤 ×1.5 · 4.0s" in labels, labels


def test_world_warnings_and_phase_art():
    b, boss = make_battle()
    boss.data["ref_overflow_t"] = 0.4
    _, labels = capture_world(b)
    assert "新引用锚 0.4s" in labels, labels

    b.refstorm_spawn_anchor(boss)
    assert refstorm_ui.layers_of(b, boss) == 4
    boss.data["ref_overflow_t"] = 0.4
    surf, labels = capture_world(b)
    assert "引用风暴 0.4s" in labels, labels
    assert "SAFE GAP" in labels, labels
    # 安全缺口方向是 0，预警扇区必须实际画在 Boss 右侧。
    cx, cy = int(round(boss.x)), int(round(boss.y))
    outer = int(round(boss.r + ws(54)))
    assert any(surf.get_at((x, y))[:3] != (0, 0, 0)
               for x in range(cx + outer - 6, cx + outer + 18)
               for y in range(cy - 8, cy + 9))

    boss.data["ref_phase2"] = True
    boss.hp = boss.max_hp * 0.49
    surf.fill((0, 0, 0))
    refstorm_ui.draw_boss(surf, b, boss, boss.x, boss.y, False, 1.0)
    assert any(surf.get_at((x, y))[:3] != (0, 0, 0)
               for x in range(int(boss.x - 80), int(boss.x + 81), 5)
               for y in range(int(boss.y - 80), int(boss.y + 81), 5))

    for e in list(b.graph.incoming(boss, STRONG)):
        if refstorm_ui.layers_of(b, boss) == 0:
            break
        if e.src.alive:
            b.cut_edge(e)
    boss.data["ref_exposed_t"] = 2.4
    _, labels = capture_world(b)
    assert "溢出中断" in labels, labels
    assert "受伤 ×1.5 · 2.4s" in labels, labels


def test_bullet_styles():
    assert refstorm_ui.bullet_style(SimpleNamespace(color=CYAN)) == "pointer"
    assert refstorm_ui.bullet_style(SimpleNamespace(color=AMBER)) == "storm"
    assert refstorm_ui.bullet_style(SimpleNamespace(color=(1, 2, 3))) == ""
    b, boss = make_battle()
    surf = pygame.Surface((W, H))
    for color in (CYAN, AMBER):
        p = SimpleNamespace(color=color, r=8.0, vx=10.0, vy=0.0)
        refstorm_ui.draw_bullet_overlay(surf, b, p, 1400, 700, 1.0,
                                        boss=boss)


def test_full_render_integration():
    """整套渲染器能画出 BOSS、锚、HUD，不依赖 C 的 e7 接入。"""
    b, boss = make_battle()
    r = BattleRenderer()
    screen = pygame.Surface((W, H))
    r.draw(screen, b, b.mouse, 0.016)
    b.projectiles.append(SimpleNamespace(
        x=boss.x + 60, y=boss.y - 20, vx=210.0, vy=0.0,
        r=8.0, color=CYAN, dmg=6.0))
    boss.data["ref_phase2"] = True
    boss.hp = boss.max_hp * 0.49
    b.refstorm_spawn_anchor(boss)
    boss.data["ref_overflow_t"] = 0.5
    r.draw(screen, b, b.mouse, 0.016)
    assert any(screen.get_at((x, y))[:3] != (0, 0, 0)
               for x in range(int(boss.x - 80), int(boss.x + 81), 7)
               for y in range(int(boss.y - 80), int(boss.y + 81), 7))


def main():
    test_layer_hud_and_states()
    test_world_warnings_and_phase_art()
    test_bullet_styles()
    test_full_render_integration()
    print("REFSTORM UI OK")


if __name__ == "__main__":
    main()
