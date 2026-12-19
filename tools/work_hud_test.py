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
from memory_run.const import dim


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


def assert_seg_bar(surface, x, y, w, segs, gap, frac, color, empty):
    """采样每段 25% 位置，确认是 STATUS 同款分段进度条。"""
    cw = (w - gap * (segs - 1)) / float(segs)
    filled = frac * segs
    for i in range(segs):
        px = int(round(x + i * (cw + gap) + cw * 0.25))
        got = surface.get_at((px, y + 2))[:3]
        want = color if i + 0.25 < filled else empty
        assert got == want, (i, got, want, x, y)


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
    grid_rect = pygame.Rect(60, 246, 312, 189)
    cw = grid_rect.w / b.deck.grid.w
    ch = grid_rect.h / b.deck.grid.h
    free_cells = b.deck.grid.free_cells()
    used_fill = dim(T.UI_AMBER, 0.46)
    free_fill = dim(T.UI_CYAN, 0.16)
    for used, used_cells in ((0.0, 0), (5.0, 5), (4.2, 5),
                             (4.0, 4), (20.0, 20)):
        b.work_used = used
        full.fill((0, 0, 0))
        r.draw_memory(full, b)
        # 左侧 5×5：空闲格按行序，前 used_cells 个是已用/恢复中的琥珀格，
        # 其余是可用青色格。
        for i, (rr, cc) in enumerate(free_cells):
            px = int(round(grid_rect.x + cc * cw + cw / 2.0))
            py = int(round(grid_rect.y + rr * ch + ch / 2.0))
            got = full.get_at((px, py))[:3]
            want = used_fill if i < used_cells else free_fill
            assert got == want, ("left", used, i, (rr, cc), got, want)
        # WORK 下方仍是 STATUS 同款分段横条（不是被删掉，也不是按点变色）。
        frac = 1 - used / float(free)
        assert_seg_bar(full, 60, 480, 312, 10, 3, frac,
                       T.UI_CYAN, T.UI_AMBER_X)
        full.fill((0, 0, 0))
        r.draw_top(full, b)
        assert_seg_bar(full, 2170, 48, 224, 10, 3, frac,
                       T.UI_CYAN, T.UI_AMBER_X)
    print("WORK HUD OK")


if __name__ == "__main__":
    main()
