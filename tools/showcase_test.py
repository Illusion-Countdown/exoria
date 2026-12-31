"""Art coverage, active UI, fallback and six timed intros. No player saves."""
import os
from pathlib import Path
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame as pg

pg.init()
screen = pg.display.set_mode((2560, 1440))
from memory_run.core.cards import CARD_DEFS
from memory_run.ui import showcase, entry, starter_draft_scene
from memory_run.ui.boss_intro import BossIntroOverlay, BOSS_PROFILES


def pixels():
    return pg.image.tobytes(pg.transform.smoothscale(screen, (256,144)), "RGB")


assert set(CARD_DEFS) == set(showcase.INDEX)
assert showcase.illustration("UNKNOWN", (120, 84), False) is None
for size in ((120, 84), (412, 242)):
    images = set()
    for key in CARD_DEFS:
        art = showcase.illustration(key, size, False)
        assert art is showcase.illustration(key, size, False)
        assert not art.get_at((0, 0)).a
        assert art.get_at(art.get_rect().center).a == 255
        images.add(pg.image.tobytes(art, "RGB"))
    assert len(images) == len(CARD_DEFS)
for gid in ("claude", "deepseek"):
    assert showcase.stage(gid, 2560, 1440)
    assert "continue" in entry.draw_entry(screen, 0, gid, has_save=True)
    first = pixels()
    assert "continue" not in entry.draw_entry(screen, 0, gid)
    assert first != pixels()
for picked in ([], [2], [1, 2]):
    ui = starter_draft_scene.draw_starter_draft(screen, ["CUT","SHIELD","SWEEP"], picked)
    assert bool(ui["confirm"]) == (len(picked) == 2)
    assert len(ui["cards"]) == 3
overlay = BossIntroOverlay()
for key in BOSS_PROFILES:
    overlay.start(key)
    frames = set()
    for t in (.1, .8, 1.5, 2.5):
        screen.fill((5, 9, 14))
        overlay.t = t
        overlay.draw(screen)
        frames.add(pixels())
    assert len(frames) == 4
    overlay.skip()
    assert not overlay.active
print("SHOWCASE OK", len(CARD_DEFS), "cards,", len(BOSS_PROFILES), "intros")

