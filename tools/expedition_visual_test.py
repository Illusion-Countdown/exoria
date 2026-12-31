"""Exercise atlas regions, plugin coverage and short-lived battle marks."""
import os
from pathlib import Path
import sys

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame as pg

pg.init()
pg.display.set_mode((320,320))
from memory_run.ui import branch_art, showcase, npc_art
from memory_run.ui.signature_fx import Marks
from memory_run.content.plugin_pool import plugin_ids


def fingerprint(surface):
    return pg.image.tobytes(pg.transform.smoothscale(surface,(32,32)), "RGB")


assert set(plugin_ids()) <= showcase.CHIP_INDEX.keys()
assert len({fingerprint(showcase._chip_frame(i,90,False)) for i in range(16)}) == 16
assert len({fingerprint(branch_art.vignette(key)) for key in branch_art.KINDS}) == 8
assert len({fingerprint(branch_art.glyph(key,84)) for key in branch_art.KINDS}) == 8
assert len({fingerprint(branch_art.district(i)) for i in range(8)}) == 8
for npc in ("巴菲","哈希","桑德","阿帕","思奈普"):
    assert npc_art.draw(pg.Surface((380,540)), npc, pg.Rect(0,0,380,540))

frames = set()
for hero in (False,True):
    marks = Marks()
    for i in range(19):
        marks.emit((125,125),hero)
    assert len(marks.active)==12
    marks.update(.11)
    dst = pg.Surface((320,320),pg.SRCALPHA)
    marks.draw(dst,(35,35))
    assert dst.get_bounding_rect().collidepoint(160,160)
    frames.add(fingerprint(dst))
    marks.update(.55)
    assert not marks.active
assert len(frames)==2
print("Expedition visual checks passed")
