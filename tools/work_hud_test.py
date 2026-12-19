# -*- coding: utf-8 -*-
"""#209 工作内存 HUD：1 点 1 格、已用/可用颜色与恢复显示。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.run.runstate import RunState, DEFAULT_DECK
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.render_core import BattleRenderer
from memory_run.ui import theme as T
from memory_run.ui.render_hud import used_work_cells, draw_work_cells


def make_battle():
    level = {
        "code": "work_hud", "title": "WORK HUD", "cn": "工作内存 HUD",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    b = create_battle(RunState(level=level, deck_keys=list(DEFAULT_DECK)))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def main():
    for used, cells, expected in (
            (0.0, 20, 0), (0.01, 20, 1), (5.0, 20, 5),
            (5.2, 20, 6), (20.0, 20, 20), (25.0, 20, 20),
            (-3.0, 20, 0)):
        assert used_work_cells(used, cells) == expected, (used, cells)

    surf = pygame.Surface((312, 40))
    surf.fill((0, 0, 0))
    draw_work_cells(surf, 0, 0, 312, 10, 5.0, 20)
    cw = (312 - 2 * 19) / 20.0
    for i in range(20):
        got = surf.get_at((int(round(i * (cw + 2) + cw / 2.0)), 5))[:3]
        want = T.UI_AMBER if i < 5 else T.UI_CYAN
        assert got == want, (i, got, want)

    b = make_battle()
    free = b.deck.grid.free_count()
    assert free == 20, free
    r = BattleRenderer()
    full = pygame.Surface((2560, 1440))
    bar_cw = (351 - 39 - 2 * (free - 1)) / float(free)
    top_cw = (224 - (free - 1)) / float(free)
    for used, used_cells in ((0.0, 0), (5.0, 5), (4.2, 5),
                             (4.0, 4), (20.0, 20)):
        b.work_used = used
        full.fill((0, 0, 0))
        r.draw_memory(full, b)
        for i in range(free):
            got = full.get_at((int(round(60 + i * (bar_cw + 2) +
                                          bar_cw / 2.0)), 484))[:3]
            want = T.UI_AMBER if i < used_cells else T.UI_CYAN
            assert got == want, ("left", used, i, got, want)
        full.fill((0, 0, 0))
        r.draw_top(full, b)
        for i in range(free):
            got = full.get_at((int(round(2170 + i * (top_cw + 1) +
                                          top_cw / 2.0)), 54))[:3]
            want = T.UI_AMBER if i < used_cells else T.UI_CYAN
            assert got == want, ("top", used, i, got, want)
    print("WORK HUD OK")


if __name__ == "__main__":
    main()
