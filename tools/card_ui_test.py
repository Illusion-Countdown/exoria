# -*- coding: utf-8 -*-
"""#188 基础牌卡面/HUD/目标/状态表现的无头冒烟测试。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run import events
from memory_run.battle.constants import PLAY, ws
from memory_run.content.card_defs import (
    CARD_DEFS, SHAPE_NAMES, world_px,
    SWEEP_RADIUS, LOSSY_RADIUS, CORRODE_RADIUS,
    OVERDRIVE_RADIUS, BITCRUSH_RADIUS, AEGIS_BASH_RADIUS, STASIS_RADIUS,
)
from memory_run.core.cards import Card
from memory_run.core.model import Node
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.battle_fx import BattleFx
from memory_run.ui import card_art, theme as T
from memory_run.ui.render_core import BattleRenderer
from memory_run.ui.render_world import _AREA_RADII
from memory_run.content.level_schema import load_levels
from memory_run.ui.screens import draw_card_select


def make_battle():
    level = {
        "code": "card_ui", "title": "CARD UI", "cn": "卡面测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    run = RunState(level=level, deck_keys=[])
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    n = Node("MINION", PLAY.x + ws(300), PLAY.y + ws(300), "TEST.MINION", hp=100)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    return run, b


def test_card_faces_and_shapes():
    assert set(SHAPE_NAMES) == {(1, 1), (1, 2), (2, 1), (2, 2), (2, 3)}
    assert len(CARD_DEFS) == 24
    surf = pygame.Surface((900, 700))
    surf.fill((10, 9, 8))
    for i, key in enumerate(CARD_DEFS):
        card = Card(key)
        rect = pygame.Rect(20 + (i % 4) * 215, 20 + (i // 4) * 165, 200, 145)
        T.card_face(surf, rect, card)
        T.card_face(surf, rect, card, selected=True)
        T.card_face(surf, rect, card, hover=True)
        T.card_face(surf, rect, Card(key, up=True), dimmed=True)
        img = card_art.emblem_surface(key, 32, Card(key).color)
        assert img.get_width() == 32 and img.get_height() == 32, key
        print("[ok] 卡面 / 徽记", key)


def test_area_aim_radii():
    expected = {
        "SWEEP": world_px(SWEEP_RADIUS),
        "LOSSY": world_px(LOSSY_RADIUS),
        "CORRODE": world_px(CORRODE_RADIUS),
        "OVERDRIVE": world_px(OVERDRIVE_RADIUS),
        "BITCRUSH": world_px(BITCRUSH_RADIUS),
        "AEGIS_BASH": world_px(AEGIS_BASH_RADIUS),
        "STASIS_TRAP": world_px(STASIS_RADIUS),
    }
    assert _AREA_RADII == expected, (_AREA_RADII, expected)
    print("[ok] 目标范围半径与 A 的 2K 结算同源", expected)


def test_status_hud_and_zones():
    _, b = make_battle()
    b.player_shield, b.player_shield_t = 40.0, 4.2
    b.regen_t, b.regen_rate, b.regen_tick = 4.1, 8.0, 0.2
    b.compress_t, b.recharge_t, b.timestop_t = 6.8, 5.0, 2.1
    b.area_zones.append({
        "kind": "corrode", "x": b.player_node.x + 100,
        "y": b.player_node.y - 100, "radius": ws(140), "t": 3.2,
        "tick": 0.2, "dmg": 10.0, "color": (176, 96, 224),
    })
    r = BattleRenderer()
    surf = pygame.Surface((2560, 1440))
    surf.fill((8, 10, 14))
    rows = r._status_rows(b)
    assert [row[0] for row in rows] == [
        "SHIELD", "REGEN", "COMPRESS", "RECHARGE", "TIMESTOP"], rows
    r.draw_status(surf, b)
    r.draw_zones(surf, b, 0, 0, 0.6)
    # 至少画出了一些非背景像素
    assert any(surf.get_at((x, y))[:3] != (8, 10, 14)
               for x in range(20, 500, 11) for y in range(590, 900, 11))
    print("[ok] 护盾 / 持续回血 / 压缩 / 回充 / 时停 HUD 与地面区域绘制")


def test_new_card_effects():
    class StubFx:
        def __init__(self):
            self.calls = []

        def __getattr__(self, name):
            def call(*args, **kwargs):
                self.calls.append((name, args, kwargs))
            return call

    _, b = make_battle()
    for key in ("HEAL", "SHIELD", "REGEN", "STRIKE", "CORRODE", "SLICE",
                "COMPRESS"):
        stub = StubFx()
        bus = events.EventBus()
        BattleFx(bus, stub)
        bus.emit(events.BATTLE_CARD_CAST,
                 card=Card(key), player=b.player_node, work=CARD_DEFS[key]["work"])
        assert stub.calls, key
        print("[ok] 用牌表现", key, len(stub.calls), "calls")


def test_card_select_all_cards():
    counts = {key: 0 for key in CARD_DEFS}
    surf = pygame.Surface((2560, 1440))
    level = load_levels()[0]
    buttons = draw_card_select(surf, counts, level, 0.4)
    assert "start" in buttons and "back" in buttons
    for key in CARD_DEFS:
        assert ("plus_" + key) in buttons and ("minus_" + key) in buttons, key
        assert surf.get_rect().collidepoint(buttons["plus_" + key].center), key
    print("[ok] 自定义选卡界面容纳全部 16 张牌")


if __name__ == "__main__":
    test_card_faces_and_shapes()
    test_area_aim_radii()
    test_status_hud_and_zones()
    test_new_card_effects()
    test_card_select_all_cards()
    print("CARD UI OK")
