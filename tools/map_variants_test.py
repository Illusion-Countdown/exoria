# -*- coding: utf-8 -*-
"""五种地图布局：seed 选图、形状差异、入口预览与正式地图坐标同源。"""
import copy
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.content import mapgen  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.map_layouts import (  # noqa: E402
    normalized_layout, variant_for_map, variants_for,
)
from memory_run.run.mapstate import MapState  # noqa: E402
from memory_run.ui.map_redesign import MapSceneRedesign  # noqa: E402


def main():
    base = mapgen.generate(1)
    for layer in ("runtime", "application"):
        variants = variants_for(layer)
        assert len(variants) == 5
        assert len({v["key"] for v in variants}) == 5
        assert len({v["name"] for v in variants}) == 5
        signatures = set()
        for i, v in enumerate(variants):
            data = copy.deepcopy(base)
            data["layer"] = layer
            data["map_variant"] = i
            assert variant_for_map(data)["key"] == v["key"]
            norm = normalized_layout(data)
            assert set(norm) == {c["id"] for c in data["commits"]}
            for nx, ny in norm.values():
                assert 0.02 <= nx <= 0.98 and 0.05 <= ny <= 0.95
            # 按 rank/lane 的 y 序列必须互不相同（不是同一个折线换皮）。
            commits = sorted(data["commits"], key=lambda c: (c.get("rank", 0),
                                                               c.get("lane", "")))
            sig = tuple(round(norm[c["id"]][1], 3) for c in commits)
            signatures.add(sig)
            st = MapState(data)
            sc = MapSceneRedesign(st, run=None)
            assert sc._norm == norm and sc.variant["key"] == v["key"]
        assert len(signatures) == 5
    # seed 稳定选图：seed%5；显式 variant 覆盖；入口和地图用同一份数据/函数。
    for seed in range(5):
        data = copy.deepcopy(base)
        data["layer"] = "runtime"
        data["seed"] = seed
        data.pop("map_variant", None)
        assert variant_for_map(data)["key"] == variants_for("runtime")[seed]["key"]
    app = App(headless=True)
    for layer in ("runtime", "application"):
        for i, v in enumerate(variants_for(layer)):
            data = copy.deepcopy(base)
            data["layer"] = layer
            data["map_variant"] = i
            # 入口仍能完整打开（现在只展示自机/主线，不再展示地图预览）。
            app.entry_seed = int(data.get("seed") or 1)
            app.entry_layer = data
            app.open_entry()
            app.draw()
            # 正式地图：同一个 variant，同源 normalized_layout。
            app.entry_layer = data
            assert app.start_formal_run()
            app.notice = ""
            app.notice_t = 0.0
            app.draw()
            assert app.map_scene.variant["key"] == v["key"]
            assert app.map_scene._norm == normalized_layout(data)
    print("MAP VARIANTS OK")
    pygame.quit()


if __name__ == "__main__":
    main()
