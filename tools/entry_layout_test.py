# -*- coding: utf-8 -*-
"""正式入口布局回归：自机档案 / 主线简报 / 情报条，不再预览地图路线。"""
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
    for kept in ("正式远征", "第一层 · 运行时层", "法则：无人引用即消失。",
                 "主线剧情 // 本局简报", "自机档案 // PILOT",
                 "战斗特性 // KIT", "现在可以公布的情报:"):
        assert kept in seen, kept
    # 地图路线预览已从正式入口去掉（仍在正式地图 / map_variants_test 里）。
    for removed in ("ROUTE // 第一层路线", "第一层路线", "本局目标",
                    "自机 // PILOT", "COMPOSITION // 本局编成",
                    "25 COMMITS · 3 LANES"):
        assert removed not in seen, removed
    assert not any("ROUTE" in s or "路线" in s for s in seen)
    assert not hasattr(entry, "_draw_route_v2")
    assert not any("mount content/" in s or "generate(" in s for s in seen)
    assert len(seen) < 40, len(seen)

    _surface, ui, seen = draw_and_capture(
        layer, has_save=True, progress={"head": "c1", "gop": 3},
        save_girl={"name": "DeepSeek"})
    assert set(ui) == {"reroll", "enter", "continue", "back"}, ui
    assert_clean_buttons(ui)
    assert "主线剧情 // 本局简报" in seen

    # 占位回退仍有明确提示（入口不再画地图，所以移入种子卡片的注记）。
    _surface, ui, seen = draw_and_capture(layer, placeholder=True)
    assert "占位地图 · 可重掷" in seen
    assert "地图数据回退为占位图" not in seen

    # layer 不再参与本页视觉：无 layer 时也能完整画出同一份入口。
    _surface2, ui2, seen2 = draw_and_capture(None, has_save=False)
    assert set(ui2) == {"reroll", "enter", "back"}
    assert "主线剧情 // 本局简报" in seen2
    assert "自机档案 // PILOT" in seen2
    print("ENTRY LAYOUT OK")


if __name__ == "__main__":
    main()
    pygame.quit()
