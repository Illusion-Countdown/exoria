# -*- coding: utf-8 -*-
"""最终 Boss 图集接入：29 个动作、37 个特效与节点冒烟测试。"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame

from memory_run.core.final_contract import (
    FINAL_BOSS_KIND, FINAL_CURSOR_KIND, FINAL_MARK_KIND,
    FINAL_MARK_LAYOUT, FINAL_BOSS_DEFAULT_POS, FINAL_CURSOR_DEFAULT_POS,
    FINAL_MARK_MAX_HP, FINAL_PHASE_MARK, FINAL_PHASE_SWEEP,
    FINAL_PHASE_COMPACT, FINAL_P1_IDLE,
)
from memory_run.core.model import Node
from memory_run.run.runstate import RunState
from memory_run.ui import final_boss_art as art
from memory_run.ui.app import App
from memory_run.ui.battle_factory import create_battle


def _pixels(surf):
    return pygame.mask.from_surface(surf).count()


def _node_surface(call):
    surf = pygame.Surface((640, 520), pygame.SRCALPHA)
    ok = call(surf)
    assert ok, "draw returned false"
    assert _pixels(surf) > 0, "draw produced no pixels"


def test_assets_and_metadata():
    assert (ROOT / "assets" / "liang" / "frames.json").is_file()
    meta = art._meta()
    assert len(meta["clips"]) == 29
    assert len(meta["effects"]) == 37
    assert len(meta.get("clipIds") or {}) == 29
    assert all(clip.get("id") for clip in meta["clips"].values())
    for clip in meta["clips"].values():
        assert meta["clipIds"][clip["id"]] in meta["clips"]
    for name in ("move", "fight", "cast", "mark", "fx_a", "fx_b",
                 "accent", "hover", "marks", "echo"):
        assert (ROOT / "assets" / "liang" / (name + ".png")).is_file(), name

    for clip_id in meta["clipIds"]:
        _node_surface(lambda s, n=clip_id:
                      art._draw_clip(s, n, 320, 420, 0.0))
    # 中文键也继续兼容
    _node_surface(lambda s: art._draw_clip(s, "抱臂", 320, 420, 0.0))
    for effect_id in range(len(meta["effects"])):
        _node_surface(lambda s, i=effect_id:
                      art.draw_effect(s, i, 320, 260, 0.0,
                                      width=128, height=128))
    for role in ("REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK"):
        _node_surface(lambda s, r=role: art._draw_mark_icon(s, r, 320, 260))


def test_echo_and_nodes():
    class _Graph:
        nodes = []

    class _Battle:
        graph = _Graph()

    nodes = []
    for name, elite in (("n1", False), ("n2", False), ("e1", True)):
        n = Node("FINAL_ECHO", 100, 100, name=name, r=40)
        n.data.update({"final_echo_source": "preview",
                       "final_echo_elite": elite})
        nodes.append(n)
    _Battle.graph.nodes = nodes
    for n in nodes:
        _node_surface(lambda s, nn=n: art.draw_echo(s, _Battle(), nn, 320, 260))

    def _level(phase):
        nodes = [
            {"id": "scope", "kind": "ROOT", "p": [0.5, 0.08], "name": "SCOPE"},
            {"id": "runtime_final", "kind": FINAL_BOSS_KIND,
             "p": list(FINAL_BOSS_DEFAULT_POS), "name": "梁文峰",
             "final_boss": True, "hp": 4000},
            {"id": "final_cursor", "kind": FINAL_CURSOR_KIND,
             "p": list(FINAL_CURSOR_DEFAULT_POS), "name": "游标", "hp": 180},
        ]
        for slot, spec in FINAL_MARK_LAYOUT.items():
            role = spec["role"]
            nodes.append({
                "id": "final_mark_" + slot, "kind": FINAL_MARK_KIND,
                "p": list(spec["p"]), "name": role,
                "final_slot": slot, "final_role": role,
                "final_hp": FINAL_MARK_MAX_HP[role],
                "final_max_hp": FINAL_MARK_MAX_HP[role],
            })
        nodes.append({"id": "echo_1", "kind": "FINAL_ECHO",
                      "p": [0.30, 0.30], "name": "回声 A", "hp": 120,
                      "final_echo_source": "preview",
                      "final_echo_elite": False})
        return {"code": "final_art", "title": "FINAL ART", "cn": "最终BOSS图集",
                "zone": 0, "danger": 1, "boss": True,
                "nodes": nodes, "edges": []}, phase

    for phase in (FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT):
        level, phase = _level(phase)
        run = RunState(level=level, deck_keys=[])
        battle = create_battle(run)
        battle.state = "playing"
        battle.intro_t = 0.0
        battle.final_state.active = True
        battle.final_state.phase = phase
        battle.final_state.p1_state = FINAL_P1_IDLE
        boss = battle.by_id["runtime_final"]
        boss.data["boss"] = "runtime_final"
        if battle.root:
            battle.root.alive = False
        try:
            battle.fx.floaters.clear()
        except Exception:
            pass
        app = App(fullscreen=False, headless=True)
        app.state = "battle"
        app.run = run
        app.battle = battle
        app.renderer.t = 0.4
        app.renderer._bt_obj = battle
        app.renderer._intro_t0 = -999.0
        app.renderer._intro_frames = 999
        app.renderer.draw(app.screen, battle, (0, 0), 0.0)
        assert app.screen.get_size() == (2560, 1440)


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_assets_and_metadata()
    test_echo_and_nodes()
    print("FINAL BOSS ART OK")


if __name__ == "__main__":
    main()
