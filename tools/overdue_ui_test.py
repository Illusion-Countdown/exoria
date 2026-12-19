# -*- coding: utf-8 -*-
"""#221 OVERDUE UI：目标倒计时/狂暴，不再落地面圈。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.battle.constants import PLAY, ws
from memory_run.core.model import Node
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.render_core import BattleRenderer


def make_battle():
    level = {
        "code": "card_ui", "title": "CARD UI", "cn": "卡面测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def main():
    b = make_battle()
    n = Node("MINION", PLAY.x + ws(300), PLAY.y + ws(220),
             "OVERDUE.TARGET", hp=100)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    n.data["enrage_t"] = 4.2
    b.delayed_blasts.append({
        "kind": "overdue", "x": n.x, "y": n.y, "radius": ws(220),
        "t": 4.2, "damage": 120.0, "target": n, "target_uid": n.uid,
    })
    r = BattleRenderer()
    surf = pygame.Surface((2560, 1440))
    surf.fill((0, 0, 0))
    calls = []
    orig_zone = r._draw_zone
    r._draw_zone = lambda *args, **kwargs: calls.append(args)
    try:
        r.draw_zones(surf, b, 0, 0, 0.4)
    finally:
        r._draw_zone = orig_zone
    assert not calls, calls

    from memory_run.ui import render_world as render_world_module
    seen = []
    orig_text = render_world_module.blit_text

    def spy_text(dst, s, pos, size, color, **kwargs):
        seen.append(str(s))
        return orig_text(dst, s, pos, size, color, **kwargs)

    render_world_module.blit_text = spy_text
    try:
        r.draw_overdue_targets(surf, b, 0, 0, 0.4)
    finally:
        render_world_module.blit_text = orig_text
    assert "OVERDUE 4.2s" in seen, seen
    assert "RAGE +20% DMG / +40% SPD" in seen, seen
    assert any(surf.get_at((x, y))[:3] != (0, 0, 0)
               for x in range(int(n.x - n.r - 20), int(n.x + n.r + 21), 7)
               for y in range(int(n.y - n.r - 30), int(n.y + n.r + 21), 7))
    print("OVERDUE UI OK")


if __name__ == "__main__":
    main()
