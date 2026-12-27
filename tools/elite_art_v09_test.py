# -*- coding: utf-8 -*-
"""#298 三精英正式素材接入：状态映射、锚点缩放、受击与回退。"""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.core.model import Node  # noqa: E402
from memory_run.ui import enemy_art  # noqa: E402

ORDER = [
    "SPLITTER_0", "SPLITTER_1", "SPLITTER_2",
    "GATE_2", "GATE_1", "GATE_0",
    "LOH_idle", "LOH_heavy", "LOH_burst",
]
# D 交接表的 r 与透明度>=128的可见宽高（2K 逻辑像素）。
VISIBLE = [
    (43, 82, 84), (32, 58, 51), (23, 30, 37),
    (43, 67, 79), (43, 67, 79), (43, 67, 79),
    (75, 144, 130), (75, 144, 130), (75, 144, 130),
]


class _FxBattle:
    def __init__(self, locks=2):
        self.locks = locks

    def gate_lock_count(self, node):
        return self.locks


def _node(kind, r=32, **data):
    n = Node(kind, 100, 100, name=kind, r=r)
    n.data.update(data)
    return n


def _new_bytes(index, r):
    frame = enemy_art._v09_elite_frame(index, int(r) * 2)
    surf = pygame.Surface((240, 240), pygame.SRCALPHA)
    enemy_art._v06_blit(surf, frame, 120, 120)
    return pygame.image.tobytes(surf, "RGBA")


def _old_bytes(index, r):
    frame = enemy_art._v06_frame("elite", index, int(r) * 2)
    surf = pygame.Surface((240, 240), pygame.SRCALPHA)
    enemy_art._v06_blit(surf, frame, 120, 120)
    return pygame.image.tobytes(surf, "RGBA")


def _draw_fresh(n, battle=None):
    surf = pygame.Surface((240, 240), pygame.SRCALPHA)
    assert enemy_art.draw_v06_new_elite(surf, n, 120, 120, battle=battle)
    return pygame.image.tobytes(surf, "RGBA")


def test_assets_rects_and_anchor_scale():
    assert enemy_art.v09_elite_missing_assets() == []
    sheet = enemy_art._v09_elite_sheet()
    assert sheet.get_size() == (1536, 1536)
    assert sheet.get_at((0, 0)).a == 0
    data = enemy_art._v09_elite_rects()
    assert data.get("order") == ORDER
    assert data.get("pivot") == [256, 256]
    rects = data.get("elite")
    assert isinstance(rects, list) and len(rects) == 9
    for i, rect in enumerate(rects):
        assert rect == [(i % 3) * 512, (i // 3) * 512, 512, 512], (i, rect)
        r, bw, bh = VISIBLE[i]
        frame = enemy_art._v09_elite_frame(i, r * 2)
        # 整格长边 2r，中心 (256,256) 对齐节点中心；透明边保留。
        assert frame.get_size() == (r * 2, r * 2), (i, frame.get_size())
        assert frame.get_bounding_rect(min_alpha=128).size == (bw, bh), i
        # 新正式图不能与旧 v06 占位帧是同一张。
        assert (pygame.image.tobytes(frame, "RGBA")
                != pygame.image.tobytes(
                    enemy_art._v06_frame("elite", i, r * 2), "RGBA")), i
    # WARD/CYCLER/GC_CORE 仍只走原 v06 图集，不能被新目录替换。
    assert enemy_art._v06_sheet("elite").get_size() == (1254, 1254)
    print("[ok] v09 图集 1536² RGBA / 九帧 rect / 2r 与中心锚点 / v06 未替换")


def test_state_index_mapping_shared_with_v06_fallback():
    for gen in (0, 1, 2):
        n = _node("SPLITTER", split_gen=gen)
        assert enemy_art.v09_elite_clip(n) == ("v09_elite", gen)
        assert enemy_art.v06_elite_clip(n) == ("elite", gen)
    for locks in (2, 1, 0):
        n = _node("GATE")
        b = _FxBattle(locks)
        assert enemy_art.v09_elite_clip(n, b) == ("v09_elite", 5 - locks)
        assert enemy_art.v06_elite_clip(n, b) == ("elite", 5 - locks)
    for mode, idx in ((None, 6), ("heavy", 7), ("burst", 8)):
        n = _node("LOH", loh_mode=mode)
        assert enemy_art.v09_elite_clip(n) == ("v09_elite", idx)
        assert enemy_art.v06_elite_clip(n) == ("elite", idx)
    for kind in ("WARD", "CYCLER", "GC_CORE", "RUNNER", "MINION"):
        assert enemy_art.v09_elite_clip(_node(kind)) is None, kind
    assert enemy_art.legacy_v06_clip(_node("WARD")) == ("elite", 3)
    assert enemy_art.legacy_v06_clip(_node("GC_CORE")) == ("elite", 6)
    print("[ok] 状态索引共用：SPLITTER 代数 / GATE 真实锁数 / LOH 弹仓；旧精英仍走 v06")


def test_draw_uses_v09_flash_and_all_nine_unique():
    cases = [
        ("SPLITTER", 43, {"split_gen": 0}, None, 0),
        ("SPLITTER", 32, {"split_gen": 1}, None, 1),
        ("SPLITTER", 23, {"split_gen": 2}, None, 2),
        ("GATE", 43, {}, _FxBattle(2), 3),
        ("GATE", 43, {}, _FxBattle(1), 4),
        ("GATE", 43, {}, _FxBattle(0), 5),
        ("LOH", 75, {"loh_mode": None}, None, 6),
        ("LOH", 75, {"loh_mode": "heavy"}, None, 7),
        ("LOH", 75, {"loh_mode": "burst"}, None, 8),
    ]
    seen = []
    for kind, r, data, b, idx in cases:
        n = _node(kind, r=r, **data)
        got = _draw_fresh(n, b)
        assert got == _new_bytes(idx, r), (kind, idx)
        assert got != _old_bytes(idx, r), (kind, idx)
        seen.append(got)
        # 受击闪白仍由原 _v06_blit 统一处理，不能改 A 的节点字段。
        n.hit_flash = 1.0
        assert _draw_fresh(n, b) != got, (kind, idx, "flash")
    assert len(set(seen)) == 9, "九帧状态应各自可辨"
    print("[ok] 实画走 v09 九帧（不能与 v06 旧帧混淆）、受击闪白保留")
    print("[ok] 九帧透明度边界与 D 交接表一致")


def test_fallback_chain_and_cache_isolation():
    n = _node("SPLITTER", r=32, split_gen=1)
    base = _draw_fresh(n)
    old = _old_bytes(1, 32)
    old_sheet_frames = dict(enemy_art._V06_FRAMES)
    old_sheet_cache = dict(enemy_art._V06_SHEETS)
    old_dir = enemy_art._V09_ELITE_DIR
    old_rects = enemy_art._V09_ELITE_RECTS
    old_sheet = enemy_art._V09_ELITE_SHEET
    try:
        # 1) 整个 v09 目录缺失 → 回到 v06 同索引「elite」帧，但仍正常出画。
        enemy_art._V09_ELITE_DIR = old_dir / "__missing_v09_for_test__"
        enemy_art.reset_v09_elite_cache()
        assert enemy_art.v09_elite_missing_assets()
        got = _draw_fresh(n)
        assert got == old and got != base

        # 2) 恢复目录后缓存必须能重新命中新图，不能把旧的 None 永久卡死。
        enemy_art._V09_ELITE_DIR = old_dir
        enemy_art.reset_v09_elite_cache()
        assert not enemy_art.v09_elite_missing_assets()
        assert _draw_fresh(n) == base

        # 3) 坏帧（越界 rect）与索引越界 → 帧取不到就回退 v06，不抛异常。
        enemy_art._V09_ELITE_RECTS = {
            "elite": [[9999, 9999, 512, 512]] * 9}
        enemy_art._V09_ELITE_FRAMES.clear()
        assert enemy_art._v09_elite_frame(1, 64) is None
        assert enemy_art._v09_elite_frame(99, 64) is None
        assert _draw_fresh(n) == old

        # 4) v09 缺失且 v06 也缺失：返回 False，交给旧几何兜底而不是崩。
        enemy_art._V09_ELITE_DIR = old_dir / "__missing_v09_for_test__"
        enemy_art.reset_v09_elite_cache()
        enemy_art._V06_SHEETS["elite"] = None
        enemy_art._V06_FRAMES.clear()
        surf = pygame.Surface((240, 240), pygame.SRCALPHA)
        assert enemy_art.draw_v06_new_elite(surf, n, 120, 120) is False
    finally:
        enemy_art._V09_ELITE_DIR = old_dir
        enemy_art._V09_ELITE_RECTS = old_rects
        enemy_art._V09_ELITE_SHEET = old_sheet
        enemy_art._V09_ELITE_FRAMES.clear()
        enemy_art._V06_SHEETS.clear()
        enemy_art._V06_SHEETS.update(old_sheet_cache)
        enemy_art._V06_FRAMES.clear()
        enemy_art._V06_FRAMES.update(old_sheet_frames)
    # 恢复后仍是可用的新正式图。
    assert _draw_fresh(n) == base
    print("[ok] 缺图 / 越界 rect / 坏索引 → 回退 v06；v06 也坏 → False；缓存不串")


def main():
    test_assets_rects_and_anchor_scale()
    test_state_index_mapping_shared_with_v06_fallback()
    test_draw_uses_v09_flash_and_all_nine_unique()
    test_fallback_chain_and_cache_isolation()
    print("ELITE ART V09 OK")


if __name__ == "__main__":
    main()
    pygame.quit()
