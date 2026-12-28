# -*- coding: utf-8 -*-
"""战场随机度、5 类普通关特殊玩法（战场异象）与低画质渲染性能回归。"""
import copy
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

pygame.init()
SCREEN = pygame.display.set_mode((2560, 1440))

from memory_run.battle.room_mutators import MUTATOR_KEYS  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402


LEVELS = {lv["code"]: lv for lv in load_levels()}


def _inp():
    return {"mvx": 0, "mvy": 0, "dash": False, "plan": False, "mouse": (960, 540)}


def test_randomness_across_seeds():
    # 同一个中段正式关，不同种子在阵型坐标、敌种或边数上必须产生显著差异
    lvl = LEVELS["l1_05_c7l"]
    sigs = set()
    for seed in range(1, 16):
        b = create_battle(RunState(seed=seed, level=lvl, deck_keys=["CUT", "STRIKE"]))
        sig = (
            tuple(sorted((n.kind, int(round(n.x / 20)), int(round(n.y / 20)))
                         for n in b.graph.hostiles())),
            len(b.graph.edges),
            (b.mutator_state or {}).get("kind"),
        )
        sigs.add(sig)
    assert len(sigs) >= 10, "expected high per-seed variety, got %d" % len(sigs)
    # 入门前两关不开启战场异象，且绝不刷出 unseen 高难怪
    for code in ("l1_01_c1l", "l1_02_c2l"):
        for seed in range(1, 10):
            b = create_battle(RunState(seed=seed, level=LEVELS[code], deck_keys=["CUT"]))
            assert b.mutator_state is None, (code, b.mutator_state)
            for n in b.graph.hostiles():
                assert n.kind not in ("SHORT", "MARKSMAN", "ALLOCATOR", "QUANTIZER")
    print("[ok] 战斗关跨种子高随机度 + 入门关保持纯净")


def test_all_five_mutators():
    base_lvl = copy.deepcopy(LEVELS["l1_06_c8l"])
    renderer = BattleRenderer()
    for mkind in MUTATOR_KEYS:
        lv = copy.deepcopy(base_lvl)
        lv["mutator"] = mkind
        b = create_battle(RunState(seed=42, level=lv, deck_keys=["CUT", "SWEEP", "STRIKE"]))
        b.state = "playing"
        b.intro_t = 0.0
        st = b.mutator_state
        assert st is not None and st["kind"] == mkind
        # 推进到激活态
        for _ in range(160):
            b.update(1 / 60, _inp())
            if st["active"]:
                break
        assert st["active"], mkind

        if mkind == "VERIFY_BEACON":
            b.player_node.x, b.player_node.y = st["x"], st["y"]
            b.work_used = 4.0
            for _ in range(110):
                b.update(1 / 60, _inp())
                if st["triggers"] >= 1:
                    break
            assert st["triggers"] >= 1 and b.overclock_stacks >= 2 and b.work_used < 2.0
        elif mkind == "CACHE_RELAY":
            b.work_used = 3.0
            # 模拟划过中继金链引爆
            cx, cy = st["x"], st["y"]
            assert b.mutator_on_slash([(cx, cy - 120), (cx, cy + 120)]) is True
            assert st["triggers"] >= 1 and b.work_used <= 1.0
        elif mkind == "OVERCLOCK_PULSE":
            assert b.overclock_stacks >= 1 and st["triggers"] >= 1
        elif mkind == "QUALITY_STORM":
            # 圈外微降画质，圈内回血
            b.player_node.x, b.player_node.y = 100.0, 100.0
            for _ in range(30):
                b.update(1 / 60, _inp())
            assert b._mutator_q_pen > 0.0
            b.player_node.x, b.player_node.y = st["x"], st["y"]
            b.hp = b.run.hp = b.max_hp - 10.0
            for _ in range(30):
                b.update(1 / 60, _inp())
            assert b.hp > b.max_hp - 10.0
        elif mkind == "LASER_SWEEP":
            # 推进至扫屏阶段并站在安全缺口
            for _ in range(90):
                b.update(1 / 60, _inp())
                if st["phase"] == "sweep":
                    break
            assert st["phase"] == "sweep"
            if st["axis"] == "h":
                b.player_node.x, b.player_node.y = st["gap_center"], st["pos"]
            else:
                b.player_node.x, b.player_node.y = st["pos"], st["gap_center"]
            b.work_used = 2.0
            b.update(1 / 60, _inp())
            assert st["rewarded"] is True and b.overclock_stacks >= 1

        # 确认渲染器可无报错绘制世界层 + HUD
        st["active"] = True
        renderer.draw(SCREEN, b, (900, 600), 1 / 60)
    print("[ok] 全部 5 类战场异象（校验圈/中继炸弹/超频潮/画质绿洲/缺口激光）机制与渲染通过")


def test_low_quality_render_fast():
    lv = LEVELS["l1_06_c8l"]
    b = create_battle(RunState(seed=7, level=lv, deck_keys=["CUT", "STRIKE", "LOSSY", "BITCRUSH"]))
    b.state = "playing"
    b.intro_t = 0.0
    for i in range(30):
        b.fx.add_parts(900 + i * 8, 600, (90, 220, 255), 2, 160, 1.0, 2.2)
    r = BattleRenderer()
    for _ in range(4):
        r.draw(SCREEN, b, (900, 600), 0.5)
    timings = {}
    for band_name, cap in (("b0", 100), ("b1", 65), ("b2", 35), ("b3", 15)):
        b.deck.rd_cap = cap
        r.draw(SCREEN, b, (900, 600), 1 / 60)
        t0 = time.perf_counter()
        for _ in range(10):
            r.draw(SCREEN, b, (900, 600), 1 / 60)
        timings[band_name] = (time.perf_counter() - t0) * 1000.0 / 10.0
    # 低画质绝不能比满画质翻倍卡顿（原先 band1 达 85ms）
    assert timings["b1"] < timings["b0"] * 1.65 + 10.0, timings
    assert timings["b2"] < timings["b0"] * 1.45 + 10.0, timings
    assert timings["b3"] < timings["b0"] * 1.45 + 10.0, timings
    print("[ok] 各画质档渲染耗时稳定: %s" % {k: round(v, 1) for k, v in timings.items()})


def main():
    test_randomness_across_seeds()
    test_all_five_mutators()
    test_low_quality_render_fast()
    print("MUTATOR AND PERF OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
