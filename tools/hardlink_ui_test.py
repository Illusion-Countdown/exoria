# -*- coding: utf-8 -*-
"""#294 引用图硬链：几何、强度/hover/选中/剪中状态与无贴图回归。"""
import copy
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H, GOLD, GREEN  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.core.model import STRONG, WEAK  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import application_ui, hardlink_ui, refstorm_ui  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402

LEVELS = {lv["code"]: lv for lv in load_levels()}


def _battle(code="custom_08", deck=None):
    b = create_battle(RunState(level=LEVELS[code], deck_keys=deck or []))
    b.state = "playing"
    b.intro_t = 0.0
    b.banner_t = 0.0
    b.time = 7.5
    return b


def _ink(surface):
    blank = pygame.mask.from_threshold(surface, (0, 0, 0), (1, 1, 1)).count()
    return surface.get_width() * surface.get_height() - blank


def _edge(b, src, dst, kind=STRONG):
    for e in b.graph.edges:
        if (e.alive and e.kind == kind and e.src.name == src
                and e.dst.name == dst):
            return e
    raise AssertionError("edge not found: %s -> %s (%s)" % (src, dst, kind))


def _draw_one(b, e, hover=False):
    r = BattleRenderer()
    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    old = b.hover_edge
    b.hover_edge = e if hover else None
    try:
        r.draw_edge(surf, b, e, 0, 0)
    finally:
        b.hover_edge = old
    return surf


# ------------------------------------------------------------ 1. 几何助手
def test_hardlink_geometry():
    pts = [(20.0, 40.0), (120.0, 40.0), (220.0, 140.0)]
    left = hardlink_ui.offset_polyline(pts, 2.5)
    right = hardlink_ui.offset_polyline(pts, -2.5)
    # 第一段水平向右：两条法线各自落在上下两侧，且关于中心线对称。
    assert abs(left[0][0] - 20.0) < 1e-6 and abs(left[0][1] - 42.5) < 1e-6
    assert abs(right[0][1] - 37.5) < 1e-6
    # 中点与切线都有值，且归一。
    x, y, ux, uy = hardlink_ui.sample_polyline(pts, 0.5)
    assert 100.0 < x < 220.0 and 40.0 < y < 140.0
    assert abs(math.hypot(ux, uy) - 1.0) < 1e-9
    # clamp 两端；无点/单点退化也不绷。
    assert hardlink_ui.sample_polyline(pts, -1.0)[0] == 20.0
    assert hardlink_ui.sample_polyline(pts, 9.0)[0] == 220.0
    assert hardlink_ui.sample_polyline([], 0.5)[:2] == (0.0, 0.0)
    assert hardlink_ui.sample_polyline([(3, 4)], 0.5)[:2] == (3.0, 4.0)

    b = _battle()
    weak = next(e for e in b.graph.edges if e.alive and e.kind == WEAK)
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    pts2 = [(x, y) for x, y in weak.points(20)]
    assert hardlink_ui.draw_hardlink(surf, b, weak, pts2, weak.color) is False


# ------------------------------------------------------------ 2. STRONG vs WEAK / hover
def test_hardlink_is_bolder_and_hover_is_distinct():
    b = _battle()
    strong = _edge(b, "SCOPE", "CYCLER.01")
    weak = next(e for e in b.graph.edges if e.alive and e.kind == WEAK)
    assert strong.kind == STRONG and weak.kind == WEAK

    surf_strong = _draw_one(b, strong)
    surf_weak = _draw_one(b, weak)
    strong_ink = _ink(surf_strong)
    weak_ink = _ink(surf_weak)
    # 双轨硬链是承重线：应显著粗于稀疏弱引用虚线。
    assert strong_ink > weak_ink * 3, (strong_ink, weak_ink)

    # hover 的柔光/菱形准星必须增加到场像素，不能只变一点色。
    b.hover_edge = strong
    surf_hover = pygame.Surface((W, H))
    surf_hover.fill((0, 0, 0))
    BattleRenderer().draw_edge(surf_hover, b, strong, 0, 0)
    assert _ink(surf_hover) > strong_ink * 1.25, (_ink(surf_hover), strong_ink)

    # 画硬链只读：边、flow、节点、时间全部未被改动。
    b.hover_edge = None
    state_before = ([(e.uid, e.alive, e.kind, e.flow) for e in b.graph.edges],
                    [(n.uid, n.alive, n.x, n.y, n.hp) for n in b.graph.nodes],
                    b.time)
    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    BattleRenderer().draw_edge(surf, b, strong, 0, 0)
    state_after = ([(e.uid, e.alive, e.kind, e.flow) for e in b.graph.edges],
                   [(n.uid, n.alive, n.x, n.y, n.hp) for n in b.graph.nodes],
                   b.time)
    assert state_after == state_before

    # 弱引用 hover 也有细包边，但不能被错画成硬链双轨。
    surf_weak_hover = _draw_one(b, weak, hover=True)
    assert _ink(surf_weak_hover) > weak_ink
    assert _ink(surf_weak_hover) < strong_ink

    # 本模块纯 pygame 程序化绘制，不读贴图。
    import inspect
    src = inspect.getsource(hardlink_ui)
    assert "image.load" not in src and "surface_from_file" not in src
    assert "assets/" not in src


# ------------------------------------------------------------ 3. 选中/CUT 预览
def test_cut_target_overlay_integration():
    b = _battle(deck=["CUT"])
    r = BattleRenderer()
    e = _edge(b, "SCOPE", "CYCLER.01")
    pts = e.points(20)
    x, y = pts[len(pts) // 2]
    x2, y2 = pts[len(pts) // 2 + 1]
    dx, dy = x2 - x, y2 - y
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    b.edge_drag = (x - nx * 28, y - ny * 28)
    b.slash = [b.edge_drag]
    b.mouse = (x + nx * 28, y + ny * 28)
    hits = b.edges_on_path([b.edge_drag, b.mouse])[:1]
    assert hits == [e], hits
    assert b.aim and b.aim["card"].key == "CUT"

    calls = []
    orig = hardlink_ui.draw_target_overlay

    def spy(surf, edge, *args, **kwargs):
        calls.append(edge.uid)
        return orig(surf, edge, *args, **kwargs)

    hardlink_ui.draw_target_overlay = spy
    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    try:
        r.draw_aim(surf, b, 0, 0, b.mouse)
    finally:
        hardlink_ui.draw_target_overlay = orig
    assert calls == [e.uid]
    # 目标金色覆盖被实际画出，不是只调用空函数。
    assert _ink(surf) > 0
    assert b.edge_drag and b.slash  # 预览绘制不改输入状态

    # 目标 overlay 自身对删掉的边返回 False。
    e.alive = False
    assert hardlink_ui.draw_target_overlay(surf, e) is False
    e.alive = True


# ------------------------------------------------------------ 4. 状态色/标志接线
def test_gate_lock_bind_ref_layer_and_flag_routing():
    calls = []
    orig = hardlink_ui.draw_hardlink

    def spy(surf, b, e, pts, col, **kwargs):
        calls.append((e, col, dict(kwargs)))
        return orig(surf, b, e, pts, col, **kwargs)

    hardlink_ui.draw_hardlink = spy
    try:
        # GATE 锁边：传给硬链绘制的是 GOLD，并带 gate_locked 标志。
        b = _battle("l1_08_c11l")
        lock = next(e for e in b.graph.edges
                    if e.alive and e.kind == STRONG and e.gate_lock)
        b.hover_edge = lock
        surf = pygame.Surface((W, H))
        BattleRenderer().draw_edge(surf, b, lock, 0, 0)
        hit = [row for row in calls if row[0] is lock][-1]
        assert hit[1] == GOLD and hit[2]["gate_locked"] is True
        assert hit[2]["hovered"] is True

        # BIND / 玩家持有的 STRONG 边分别标记 binding / held，颜色转绿。
        b2 = _battle("l1_04_c5u")
        dst = next(n for n in b2.graph.nodes
                   if n.alive and n.hostile and n not in (b2.player_node,))
        e = b2.graph.add_edge(b2.player_node, dst, STRONG)
        assert e is not None
        calls.clear()
        BattleRenderer().draw_edge(surf, b2, e, 0, 0)
        hit = [row for row in calls if row[0] is e][-1]
        assert hit[2]["held"] is True and hit[2]["binding"] is False
        assert hit[1] == e.color
        dst.data["bind_active"] = True
        calls.clear()
        BattleRenderer().draw_edge(surf, b2, e, 0, 0)
        hit = [row for row in calls if row[0] is e][-1]
        assert hit[2]["binding"] is True and hit[1] == GREEN

        # REFSTORM 引用层：仍使用专属橙色，不吞回普通硬链的 CYAN。
        b3 = _battle("rt_08_refstorm")
        ref_edges = [e for e in b3.graph.edges
                     if e.alive and e.kind == STRONG
                     and e.dst.data.get("boss") == "refstorm"
                     and e.src is not b3.player_node]
        assert ref_edges
        calls.clear()
        BattleRenderer().draw_edge(surf, b3, ref_edges[0], 0, 0)
        hit = [row for row in calls if row[0] is ref_edges[0]][-1]
        assert hit[1] == refstorm_ui.LINK_COLOR

        # 功能边走原来的低对比分支，不在硬链 calls 中。
        b4 = _battle("l2_06_c10u")
        functional = [e for e in b4.graph.edges
                      if e.alive and application_ui.edge_style(e) is not None]
        assert functional
        calls.clear()
        for edge in functional:
            BattleRenderer().draw_edge(surf, b4, edge, 0, 0)
        assert not calls
    finally:
        hardlink_ui.draw_hardlink = orig


# ------------------------------------------------------------ 5. 剪中反馈
def test_cut_hit_feedback_is_small_and_readonly():
    b = _battle()
    e = _edge(b, "SCOPE", "CYCLER.01")
    before_edges = sum(1 for x in b.graph.edges if x.alive)
    before_rings = len(b.fx.rings)
    assert b.cut_edge(e) is True
    assert not e.alive and sum(1 for x in b.graph.edges if x.alive) == before_edges - 1
    assert len(b.fx.rings) == before_rings + 1
    ring = b.fx.rings[-1]
    pts = e.points(16)
    mx, my = pts[len(pts) // 2]
    assert math.isclose(ring.x, mx, abs_tol=1e-6)
    assert math.isclose(ring.y, my, abs_tol=1e-6)
    assert ring.color == e.color
    # 剪击本身仍由 A 的规则决定（此处只观察已有 cut_edge 的副作用）。
    assert any(s.color == e.color for s in b.fx.sparks) or b.fx.sparks


# ------------------------------------------------------------ 6. 全套正式关不报错
def test_all_level_hardlink_draws():
    r = BattleRenderer()
    surf = pygame.Surface((W, H))
    seen_strong = 0
    for lv in load_levels():
        b = create_battle(RunState(level=lv, deck_keys=[]))
        b.state = "playing"
        b.intro_t = 0.0
        b.banner_t = 0.0
        b.time = 7.5
        before = [(e.uid, e.alive, e.kind) for e in b.graph.edges]
        r.draw(surf, b, b.mouse, 0.016)
        after = [(e.uid, e.alive, e.kind) for e in b.graph.edges]
        assert after == before, lv["code"]
        seen_strong += sum(1 for e in b.graph.edges if e.alive and e.kind == STRONG)
    assert seen_strong > 0
    print("hardlink strong edges rendered:", seen_strong)


def main():
    test_hardlink_geometry()
    test_hardlink_is_bolder_and_hover_is_distinct()
    test_cut_target_overlay_integration()
    test_gate_lock_bind_ref_layer_and_flag_routing()
    test_cut_hit_feedback_is_small_and_readonly()
    test_all_level_hardlink_draws()
    print("HARDLINK UI OK")


if __name__ == "__main__":
    main()
