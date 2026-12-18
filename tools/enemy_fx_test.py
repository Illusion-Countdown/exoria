# -*- coding: utf-8 -*-
"""#205 敌人技能特效：素材、事件、状态循环与去重回归。"""
import os
import sys
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run import events
from memory_run.battle.constants import ws
from memory_run.core.model import Node
from memory_run.events import EventBus
from memory_run.run.runstate import RunState
from memory_run.ui import enemy_fx
from memory_run.ui.app import App
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.battle_fx import BattleFx
from memory_run.ui.enemy_fx import EnemyFx
from memory_run.ui.fx import FX


class _Battle:
    def __init__(self, locks=2):
        self.time = 1.0
        self.locks = locks
        self.player_node = Node("PLAYER", 900, 900, name="PLAYER", r=20)
        self.hover_edge = None
        self.hover_node = None

    def gate_lock_count(self, node):
        return self.locks


def _node(kind, x=400, y=400, r=32, **data):
    n = Node(kind, x, y, name=kind, r=r)
    n.data.update(data)
    n.alive = True
    return n


def _count(surf):
    return pygame.mask.from_surface(surf).count()


def test_assets():
    clips = enemy_fx._clips()
    assert len(clips) == 16
    assert enemy_fx._clips_ready()
    total = 0
    for cid, clip in clips.items():
        frames = clip["frames"]
        total += len(frames)
        for i in range(len(frames)):
            assert enemy_fx._raw_frame(cid, i) is not None, (cid, i)
        for i in range(len(frames)):
            age = (i + 0.5) * float(clip["durationMs"]) / len(frames)
            surf = pygame.Surface((640, 640), pygame.SRCALPHA)
            if cid == "marksman_beam":
                ok = enemy_fx._draw_clip(surf, cid, age, (40, 320),
                                         sx=350.0 / 352.0, sy=0.5)
            else:
                width = clip.get("width2k")
                if width is None:
                    width = 128
                ok = enemy_fx._draw_clip(surf, cid, age, (320, 320),
                                         width=width)
            assert ok, (cid, i)
    assert total == 117
    print("[ok] 16 clips / 117 帧加载与绘制")


def test_event_effects():
    battle = _Battle()
    fx = FX()
    bus = EventBus(strict=True)
    m = EnemyFx(bus, fx, battle)
    assert m.available and getattr(fx, "enemy_fx", None) is m
    surf = pygame.Surface((960, 640), pygame.SRCALPHA)

    # MARKSMAN 光束 + 落点
    m.effects = []
    n = _node("MARKSMAN", 100, 200, aim_x=400, aim_y=200)
    bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
    assert [e["clip"] for e in m.effects] == ["marksman_beam",
                                              "marksman_end"]
    m.draw_world(surf, battle, 0, 0)
    assert _count(surf) > 0
    surf.fill((0, 0, 0, 0))

    # 超出 ws(900) 不画有效落点
    m.effects = []
    far = _node("MARKSMAN", 100, 200, aim_x=100 + ws(901), aim_y=200)
    bus.emit(events.BATTLE_ENEMY_SHOT, node=far)
    assert [e["clip"] for e in m.effects] == ["marksman_beam"]

    # 普通敌人开火闪光；LOH 专属
    m.effects = []
    bus.emit(events.BATTLE_ENEMY_SHOT, node=_node("MINION", 200, 200))
    assert [e["clip"] for e in m.effects] == ["enemy_shot"]
    m.effects = []
    loh = _node("LOH", 400, 400, loh_mode="heavy")
    battle.player_node.x, battle.player_node.y = 1000, 400
    bus.emit(events.BATTLE_ENEMY_SHOT, node=loh)
    assert [e["clip"] for e in m.effects] == ["loh_heavy"]
    m.effects = []
    loh.data["loh_mode"] = "burst"
    bus.emit(events.BATTLE_ENEMY_SHOT, node=loh)
    assert [e["clip"] for e in m.effects] == ["loh_burst"]

    # 击杀分流：自爆 / 分裂 / 普通 / GC 交给 BattleFx
    m.effects = []
    short = _node("SHORT", 300, 300)
    bus.emit(events.BATTLE_NODE_KILLED, node=short, source="suicide")
    assert [e["clip"] for e in m.effects] == ["short_blast"]
    assert m.handles_kill(short, "suicide")
    m.effects = []
    bus.emit(events.BATTLE_NODE_KILLED, node=_node("SHORT", 300, 300),
             source="write")
    assert [e["clip"] for e in m.effects] == ["enemy_break"]
    m.effects = []
    split = _node("SPLITTER", 300, 300, split_gen=1)
    bus.emit(events.BATTLE_NODE_KILLED, node=split, source="write")
    assert [e["clip"] for e in m.effects] == ["splitter_break"]
    m.effects = []
    assert not m.handles_kill(_node("MINION"), "full_gc")
    bus.emit(events.BATTLE_NODE_KILLED, node=_node("MINION"),
             source="full_gc")
    assert not m.effects
    boss = _node("GC_CORE")
    boss.data["boss"] = True
    assert not m.handles_kill(boss, None)

    # 基础怪扩展：CYCLER / WARD / SPAWN
    m.effects = []
    a, b = _node("CYCLER", 200, 200), _node("CYCLER", 300, 200)
    bus.emit(events.BATTLE_CYCLER_LINK, node=a, other=b)
    assert [e["clip"] for e in m.effects] == ["cycler_link",
                                              "cycler_link"]
    m.effects = []
    target = _node("MINION", 500, 500, r=28)
    bus.emit(events.BATTLE_WARD, target=target)
    assert [e["clip"] for e in m.effects] == ["ward_shield"]
    m.effects = []
    bus.emit(events.BATTLE_MINION_SPAWN, x=510, y=510)
    assert [e["clip"] for e in m.effects] == ["spawn_in"]
    m.effects = []
    bus.emit(events.BATTLE_REINFORCEMENT, x=520, y=520)
    assert [e["clip"] for e in m.effects] == ["spawn_in"]

    # PINNED 被拒：只有能识别到 LOH 目标才闪铆钉
    m.effects = []
    battle.hover_edge = SimpleNamespace(dst=loh, src=_node("PLAYER"))
    bus.emit(events.BATTLE_NOTICE, player=battle.player_node,
             msg="PINNED：大对象引用链不可剪断")
    assert [e["clip"] for e in m.effects] == ["loh_pin"]
    print("[ok] 开火 / 击杀 / 基础扩展 / PINNED 事件接线")


def test_state_loops_and_gate():
    battle = _Battle()
    fx = FX()
    bus = EventBus(strict=True)
    m = EnemyFx(bus, fx, battle)
    surf = pygame.Surface((800, 600), pygame.SRCALPHA)

    runner = _node("RUNNER", 400, 300, dash_t=0.1,
                   dash_vx=300, dash_vy=0)
    m.draw_under_node(surf, battle, runner, 400, 300)
    assert _count(surf) > 0
    surf.fill((0, 0, 0, 0))

    brute = _node("BRUTE", 400, 300, charge_t=0.2,
                  charge_vx=100, charge_vy=100)
    m.draw_under_node(surf, battle, brute, 400, 300)
    assert _count(surf) > 0
    m.draw_over_node(surf, battle, _node("BRUTE", 400, 300,
                                         charge_stun=0.5), 400, 300)
    assert _count(surf) > 0

    gate = _node("GATE", 400, 300, r=43)
    battle.time = 2.0
    m.effects = []
    battle.locks = 2
    m.draw_under_node(surf, battle, gate, 400, 300)
    assert not m.effects
    battle.time = 2.2
    battle.locks = 1
    m.draw_under_node(surf, battle, gate, 400, 300)
    assert [e["clip"] for e in m.effects] == ["gate_unlock"]
    battle.time = 2.4
    battle.locks = 0
    m.draw_under_node(surf, battle, gate, 400, 300)
    assert [e["clip"] for e in m.effects] == ["gate_unlock", "gate_unlock"]
    print("[ok] RUNNER/BRUTE 状态循环与 GATE 解锁")


def test_battle_fx_suppression():
    fx = FX()
    bus = EventBus(strict=True)
    battle = _Battle()
    BattleFx(bus, fx)
    m = EnemyFx(bus, fx, battle)
    assert m.available
    before = (len(fx.sparks), len(fx.parts), len(fx.rings))
    n = _node("MARKSMAN", 100, 200, aim_x=400, aim_y=200)
    bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
    assert (len(fx.sparks), len(fx.parts), len(fx.rings)) == before
    assert [e["clip"] for e in m.effects] == ["marksman_beam",
                                              "marksman_end"]
    m.effects = []
    n = _node("MINION", 300, 300)
    bus.emit(events.BATTLE_NODE_KILLED, node=n, source="write")
    assert len(fx.parts) == before[1], "D 的死亡特效应接管普通击破"
    assert [e["clip"] for e in m.effects] == ["enemy_break"]
    print("[ok] BattleFx 旧通用光束/击杀特效已让位")


def test_factory_wiring():
    level = {
        "code": "enemy_fx", "title": "enemy_fx", "cn": "enemy_fx",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [
            {"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
             "name": "SCOPE"},
            {"id": "minion", "kind": "MINION", "p": [0.25, 0.45],
             "name": "MINION"},
            {"id": "marksman", "kind": "MARKSMAN", "p": [0.75, 0.45],
             "name": "MARKSMAN"},
        ],
        "edges": [["scope", "minion", "STRONG"],
                  ["scope", "marksman", "STRONG"]],
    }
    run = RunState(level=level, deck_keys=[])
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    manager = getattr(b.fx, "enemy_fx", None)
    assert manager is not None and manager.available
    assert manager.battle is b
    n = next(n for n in b.graph.nodes if n.kind == "MARKSMAN")
    n.data["aim_x"], n.data["aim_y"] = b.player_node.x, b.player_node.y
    b.time = 1.0
    b.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
    app = App(fullscreen=False, headless=True)
    app.state = "battle"
    app.run = run
    app.battle = b
    app.draw_battle()
    assert manager.effects
    print("[ok] create_battle 接线与 App 实机绘制")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_assets()
    test_event_effects()
    test_state_loops_and_gate()
    test_battle_fx_suppression()
    test_factory_wiring()
    pygame.quit()
    print("ENEMY FX OK")


if __name__ == "__main__":
    main()
