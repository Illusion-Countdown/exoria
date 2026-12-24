# -*- coding: utf-8 -*-
"""正式入口的精简布局回归：保留决策信息，清掉重复的仪表盘/调试读数。"""
import itertools
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.content.mapgen import generate
from memory_run.ui import entry


def draw_and_capture(layer, **kwargs):
    seen = []
    original = entry.blit_text

    def spy(dst, s, *args, **kw):
        seen.append(str(s))
        return original(dst, s, *args, **kw)

    surface = pygame.Surface((W, H))
    entry.blit_text = spy
    try:
        ui = entry.draw_entry(surface, 1.0, seed=42361, layer=layer,
                              **kwargs)
    finally:
        entry.blit_text = original
    return surface, ui, seen


def assert_clean_buttons(ui):
    buttons = list(ui.values())
    for rect in buttons:
        assert pygame.Rect(0, 0, W, H).contains(rect), rect
    for a, b in itertools.combinations(buttons, 2):
        assert not a.colliderect(b), (a, b)


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    layer = generate(42361)

    _surface, ui, seen = draw_and_capture(layer, has_save=False)
    assert set(ui) == {"reroll", "enter", "back"}, ui
    assert_clean_buttons(ui)
    for kept in ("第一层", "运行时层", "法则：无人引用即消失。",
                 "本局目标", "ROUTE // 第一层路线", "自机 // PILOT"):
        assert kept in seen, kept
    # 这些是旧版的重复读数 / 调试日志，不再出现在正式入口。
    for removed in ("CAMPAIGN // FORMAL ENTRY", "RUNTIME LAYER",
                    "COMPOSITION // 本局编成", "STRUCTURE // 结构",
                    "25 COMMITS · 3 LANES", "BOSS A", "第一段 · 3 rank"):
        assert removed not in seen, removed
    assert not any("mount content/" in s or "generate(" in s for s in seen)
    assert len(seen) < 40, len(seen)

    _surface, ui, seen = draw_and_capture(
        layer, has_save=True, progress={"head": "c1", "gop": 3},
        save_girl={"name": "DeepSeek"})
    assert set(ui) == {"reroll", "enter", "continue", "back"}, ui
    assert_clean_buttons(ui)
    assert "本局目标" in seen

    # 占位回退仍有明确提示（不再依赖被删掉的编成卡）。
    _surface, ui, seen = draw_and_capture(layer, placeholder=True)
    assert "地图数据回退为占位图" in seen
    print("ENTRY LAYOUT OK")


if __name__ == "__main__":
    main()
    pygame.quit()
