"""Run with py -3.14 tools/focus_test.py."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame as pg
from memory_run.ui import focus


def main():
    r = pg.Rect(60, 60, 180, 60)
    a = NS(state="pause", ui={}, guardian_prompt=None, codex_intro=None,
           manual_toast_rect=None, inactive_ui=[])
    def check(kind):
        target = focus.resolve(a, r.center)
        assert target.kind == kind, (kind, target)
        if target.rect:
            canvas = pg.Surface((350, 200), pg.SRCALPHA)
            focus.highlight(canvas, target, 1, False)
            assert canvas.get_bounding_rect().w >= r.width
    for key, kind in [("abandon", "danger"), ("resume", "primary"),
                      ("close", "back"), ("mute", "button"), ("options", "card")]:
        a.ui = {key: r}
        check(kind)
    a.ui = {"confirm": r, "_disabled": [(r, "未选满")]}
    check("disabled")
    a.ui = {"rows": [(2, r)]}
    check("button")
    a.state = "battle"
    a.boss_intro = NS(active=False)
    a.renderer = NS(hand_rects=[(r, 1, True)], pause_rect=r)
    a.card_press = None
    check("button")
    a.renderer.pause_rect = None
    check("card")
    a.card_press = True
    check("drag")
    a.ui = {}
    a.codex_intro = object()
    check("idle")
    a.codex_intro = a.card_press = None
    a.renderer.hand_rects = []
    check("aim")
    a.state = "deck"
    a.editor = NS(_grid_card_rects=[(r, 0)])
    check("grab")
    a.editor.held = 0
    check("drag")
    print("Focus checks passed")


if __name__ == "__main__":
    main()
