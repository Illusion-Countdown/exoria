# -*- coding: utf-8 -*-
"""#189 五张特殊牌的卡面/状态/音效与 BIND / FULL_GC / TIMESTOP 表现。"""
import os
import sys
from contextlib import contextmanager

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run import events
from memory_run.battle.constants import PLAY, ws
from memory_run.battle.entities import Projectile
from memory_run.const import W, H
from memory_run.content.card_defs import CARD_DEFS, SHAPE_NAMES
from memory_run.core.cards import Card
from memory_run.core.model import Node, STRONG
from memory_run.run.runstate import RunState
from memory_run.ui import theme as T
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.battle_fx import BattleFx
from memory_run.ui.render_core import BattleRenderer
from memory_run.ui import render_world as rw


SPECIALS = ("RECHARGE", "BIND", "OVERDUE", "FULL_GC", "TIMESTOP")


def make_battle():
    level = {
        "code": "special_ui", "title": "SPECIAL UI", "cn": "特殊牌测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    b.time = 1.0
    return b


def add_enemy(b, kind="MINION", x=None, y=None, hp=100.0, link_root=True):
    x = PLAY.x + ws(300) if x is None else x
    y = PLAY.y + ws(300) if y is None else y
    n = Node(kind, x, y, "TEST." + kind, hp=hp)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    if link_root and b.root is not None:
        b.graph.add_edge(b.root, n, STRONG, unique=False)
    return n


@contextmanager
def capture_text(module):
    seen = []
    orig_txt = module.txt
    orig_txt_px = module.txt_px

    def capture_txt(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig_txt(dst, s, *args, **kwargs)

    def capture_txt_px(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig_txt_px(dst, s, *args, **kwargs)

    module.txt = capture_txt
    module.txt_px = capture_txt_px
    try:
        yield seen
    finally:
        module.txt = orig_txt
        module.txt_px = orig_txt_px


class StubFx:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return call


def test_card_faces_and_rarity():
    expected = {
        "RECHARGE": ((1, 2), 0, 2, 1),
        "BIND": ((1, 2), 5, 2, 1),
        "OVERDUE": ((1, 2), 4, 2, 1),
        "FULL_GC": ((1, 2), 6, 2, 1),
        "TIMESTOP": ((1, 2), 5, 2, 1),
    }
    surf = pygame.Surface((900, 500))
    surf.fill((10, 9, 8))
    with capture_text(T) as labels:
        for key in SPECIALS:
            d = CARD_DEFS[key]
            shape, work, rarity, uses = expected[key]
            assert tuple(d["shape"]) == shape, (key, d["shape"])
            assert d["work"] == work and d["rarity"] == rarity
            assert d.get("uses", 2) == uses
            assert SHAPE_NAMES[d["shape"]] == "1×2"
            T.card_face(surf, pygame.Rect(20, 20, 264, 152), Card(key),
                        selected=True)
    assert sum("稀有" in label for label in labels) >= len(SPECIALS), labels
    assert len({CARD_DEFS[k]["shape"] for k in SPECIALS}) == 1
    renderer = BattleRenderer()
    with capture_text(T) as detail_labels:
        renderer.draw_card_detail(surf, Card("BIND"),
                                  pygame.Rect(20, 20, 595, 377))
    assert any("稀有" in label for label in detail_labels), detail_labels
    print("[ok] 五张特殊牌卡面：形状、稀有度、工作内存与次数")


def test_special_cast_fx():
    player = Node("PLAYER", PLAY.centerx, PLAY.bottom - ws(120),
                  "PLAYER", hp=100)
    player.r = 20
    for key in SPECIALS:
        stub = StubFx()
        bus = events.EventBus()
        fx = BattleFx(bus, stub)
        bus.emit(events.BATTLE_CARD_CAST, card=Card(key), player=player,
                 work=CARD_DEFS[key]["work"])
        assert stub.calls, key
        assert stub.last_cast_card.key == key
        assert any(name == "add_text" for name, _a, _k in stub.calls), key
        assert fx is not None
    print("[ok] 五张特殊牌均有专属用牌表现")


def test_bind_link_timer_and_expire():
    b = make_battle()
    n = add_enemy(b, "MINION")
    t0 = 8.0
    assert b.apply_card(Card("BIND"), n)
    assert n.data.get("bind_active") is True
    assert b.graph.between(b.player_node, n, STRONG) is not None
    t_before = float(n.data["bind_t"])
    b.update_allies(0.5)
    assert float(n.data["bind_t"]) < t_before

    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    seen = []
    orig = rw.blit_text

    def capture(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    rw.blit_text = capture
    try:
        renderer.draw_world(surf, b, (0, 0), (0, 0))
    finally:
        rw.blit_text = orig
    assert "BIND" in seen, seen
    assert any(s.startswith("BIND ") for s in seen), seen
    assert any(s.endswith("s") and s.startswith("BIND ") for s in seen)
    assert t0 > 0

    # 到期/断链后的统一回收文案
    stub = StubFx()
    bus = events.EventBus()
    BattleFx(bus, stub)
    bus.emit(events.BATTLE_NODE_KILLED, node=n, source="bind")
    assert any(name == "add_text" and "BIND EXPIRED" in args[2]
               for name, args, _kwargs in stub.calls), stub.calls
    print("[ok] BIND 连接、剩余时限、到期回收文案")


def test_bind_boss_resist():
    b = make_battle()
    boss = Node("GC_CORE", PLAY.x + ws(400), PLAY.y + ws(300), "BOSS",
                hp=500.0)
    boss.data["boss"] = "gc"
    boss.hostile = True
    b.graph.add_node(boss)
    b.graph.add_edge(b.root, boss, STRONG, unique=False)
    child = add_enemy(b, "MINION", x=boss.x + ws(80), y=boss.y)
    out_edge = b.graph.add_edge(boss, child, STRONG, unique=False)
    assert b.apply_card(Card("BIND"), boss)
    assert not out_edge.alive
    assert boss.stun >= 3.0
    assert "Boss 断链" in b.toast_msg or "Boss 不转化" in b.toast_msg
    b.bus.emit(events.BATTLE_CARD_CAST, card=Card("BIND"),
               player=b.player_node, work=CARD_DEFS["BIND"]["work"])

    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    seen = []
    orig = rw.blit_text

    def capture(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    rw.blit_text = capture
    try:
        renderer.draw_world(surf, b, (0, 0), (0, 0))
    finally:
        rw.blit_text = orig
    assert "BIND RESIST" in seen, seen
    print("[ok] BIND 命中 Boss：不转化 + 断链抗性表现")


def test_full_gc_overlay():
    b = make_battle()
    boss = Node("GC_CORE", PLAY.x + ws(400), PLAY.y + ws(300), "BOSS",
                hp=500.0)
    boss.data["boss"] = "gc"
    boss.hostile = True
    b.graph.add_node(boss)
    b.graph.add_edge(b.root, boss, STRONG, unique=False)
    low1 = add_enemy(b, "MINION", x=PLAY.x + ws(280), y=PLAY.y + ws(280))
    low2 = add_enemy(b, "MINION", x=PLAY.x + ws(360), y=PLAY.y + ws(280))
    assert b.apply_card(Card("FULL_GC"), None)
    assert not low1.alive and not low2.alive
    b.bus.emit(events.BATTLE_CARD_CAST, card=Card("FULL_GC"),
               player=b.player_node, work=CARD_DEFS["FULL_GC"]["work"])
    assert b.state == "playing"
    assert getattr(b.fx, "full_gc_count", 0) >= 2
    assert getattr(b.fx, "full_gc_ms", None) is not None

    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    with capture_text(T) as labels:
        renderer.draw_special_overlay(surf, b)
    assert any("FULL_GC" == label for label in labels), labels
    print("[ok] FULL_GC 清场提示与低引用清场计数")


def test_timestop_overlay_and_frozen_projectiles():
    b = make_battle()
    boss = Node("GC_CORE", PLAY.x + ws(400), PLAY.y + ws(300), "BOSS",
                hp=500.0)
    boss.data["boss"] = "gc"
    boss.hostile = True
    b.graph.add_node(boss)
    n = add_enemy(b, "MINION", x=PLAY.x + ws(250), y=PLAY.y + ws(330))
    p = Projectile(n.x, n.y, 100.0, 0.0, ws(5), 5.0, (255, 0, 0))
    b.projectiles.append(p)
    assert b.apply_card(Card("TIMESTOP"), None)
    assert b.timestop_t == 3.5
    b.update_enemies(1.0)
    assert abs(n.x - (PLAY.x + ws(250))) < 1e-6
    b.update_projectiles(1.0)
    assert p in b.projectiles
    b.timestop_t = 1.0

    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    seen = []
    orig = rw.blit_text

    def capture(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    rw.blit_text = capture
    try:
        renderer.draw_world(surf, b, (0, 0), (0, 0))
    finally:
        rw.blit_text = orig
    assert any("BOSS RESIST" in s for s in seen), seen
    with capture_text(T) as labels:
        renderer.draw_special_overlay(surf, b)
    assert any("TIMESTOP" in s for s in labels), labels
    assert any("BOSS RESIST" in s for s in labels), labels
    print("[ok] TIMESTOP 全屏层、Boss 1.5 秒抗性、弹幕冻结")


def test_recharge_hud():
    b = make_battle()
    assert b.apply_card(Card("RECHARGE"), None)
    assert b.recharge_t == 6.0
    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 255))
    rows = renderer._status_rows(b)
    assert any(row[0] == "RECHARGE" for row in rows), rows
    with capture_text(T) as labels:
        renderer.draw_memory(surf, b)
    assert any("×4" in s for s in labels), labels
    print("[ok] RECHARGE 持续状态与工作内存 ×4 提示")


def main():
    test_card_faces_and_rarity()
    test_special_cast_fx()
    test_bind_link_timer_and_expire()
    test_bind_boss_resist()
    test_full_gc_overlay()
    test_timestop_overlay_and_frozen_projectiles()
    test_recharge_hud()
    print("SPECIAL CARD UI OK")
    pygame.quit()


if __name__ == "__main__":
    main()
