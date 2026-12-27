# -*- coding: utf-8 -*-
"""敌人 v06 图集：旧敌人占位、新普通 normal/warning、新精英与旧 small 清理。"""
import os
import sys
import math
from pathlib import Path
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.core.model import Node
from memory_run.run.runstate import RunState
from memory_run.ui import enemy_art
from memory_run.ui.app import App
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.battle_fx import BattleFx
from memory_run.ui.fx import FX
from memory_run.ui.render_core import BattleRenderer


class _FxBattle:
    """只读接口替身：展示层只调用 gate_lock_count/player_node。"""

    def __init__(self, locks=2):
        self.locks = locks
        self.player_node = Node("PLAYER", 900, 900, name="PLAYER", r=20)

    def gate_lock_count(self, node):
        return self.locks


def _node(kind, r=32, **data):
    n = Node(kind, 100, 100, name=kind, r=r)
    n.data.update(data)
    return n


def test_assets_and_rects():
    assert not enemy_art.v06_missing_assets(), enemy_art.v06_missing_assets()
    assert enemy_art._v06_sheet("common").get_size() == (1774, 887)
    assert enemy_art._v06_sheet("elite").get_size() == (1254, 1254)
    rects = enemy_art._v06_rects()
    assert len(rects["common"]) == 8 and len(rects["elite"]) == 9


def _legacy_node(kind, atk=99.0):
    n = _node(kind)
    n.timers["atk"] = atk
    return n


def test_legacy_clips():
    """旧 7 种按 D 的近似分组用新图；新 7 种不再走旧敌人映射。"""
    for kind in enemy_art.V06_KINDS:
        assert enemy_art.legacy_v06_clip(_node(kind)) is None, kind

    for kind, base in (("MINION", 3), ("QUANTIZER", 3),
                       ("PYLON", 2), ("ALLOCATOR", 1)):
        assert enemy_art.legacy_v06_clip(
            _legacy_node(kind, atk=99.0)) == ("common", base), kind
        assert enemy_art.legacy_v06_clip(
            _legacy_node(kind, atk=0.2)) == ("common", base + 4), kind
    for kind in ("WARD", "CYCLER"):
        assert enemy_art.legacy_v06_clip(_node(kind)) == ("elite", 3), kind
    assert enemy_art.legacy_v06_clip(_node("GC_CORE")) == ("elite", 6)
    print("[ok] 旧敌人换 v06 图集；新敌人不混用旧敌人映射")


def test_new_elite_clips():
    """新精英正式图在 v09 三精英目录；v06 同索引保留作缺图回退。"""
    for gen in (0, 1, 2):
        n = _node("SPLITTER", split_gen=gen)
        assert enemy_art.v09_elite_clip(n) == ("v09_elite", gen)
        assert enemy_art.v06_elite_clip(n) == ("elite", gen)
    for locks in (2, 1, 0):
        n = _node("GATE")
        assert enemy_art.v09_elite_clip(
            n, _FxBattle(locks)) == ("v09_elite", 5 - locks)
        assert enemy_art.v06_elite_clip(
            n, _FxBattle(locks)) == ("elite", 5 - locks)
    for mode, idx in ((None, 6), ("heavy", 7), ("burst", 8)):
        n = _node("LOH", loh_mode=mode)
        assert enemy_art.v09_elite_clip(n) == ("v09_elite", idx)
        assert enemy_art.v06_elite_clip(n) == ("elite", idx)
    for kind, data in (
            ("SPLITTER", {"split_gen": 1}),
            ("GATE", {}),
            ("LOH", {"loh_mode": "heavy"})):
        n = _node(kind, **data)
        surf = pygame.Surface((240, 240), pygame.SRCALPHA)
        assert enemy_art.draw_v06_new_elite(
            surf, n, 120, 120, battle=_FxBattle()), kind
        assert pygame.mask.from_surface(surf).count() > 0, kind
    print("[ok] 新精英状态索引：v09 正式九帧 / v06 同索引回退")


def test_common_clips_and_frames():
    warning_data = {
        "RUNNER": {"dash_windup": 0.24},
        "BRUTE": {"charge_windup": 0.3},
        "MARKSMAN": {"aim_t": 0.5},
        "SHORT": {"fuse": 0.25},
    }
    for kind, base in enemy_art.V06_COMMON_BASE.items():
        assert enemy_art.v06_common_clip(_node(kind)) == ("common", base)
        assert enemy_art.v06_common_clip(
            _node(kind, **warning_data[kind])) == ("common", base + 4)
        for k in enemy_art.V06_COMMON_KINDS:
            assert enemy_art.legacy_v06_clip(_node(k)) is None
    assert enemy_art.v06_common_clip(_node("MINION")) is None
    assert enemy_art.v06_common_clip(_node("SPLITTER")) is None
    assert enemy_art.v06_common_clip(
        _node("RUNNER", dash_windup=0.0)) == ("common", 0)
    assert enemy_art.v06_common_clip(
        _node("BRUTE", charge_windup=0.0)) == ("common", 1)
    assert enemy_art.v06_common_clip(
        _node("MARKSMAN", aim_t=0.0)) == ("common", 2)
    assert enemy_art.v06_common_clip(
        _node("SHORT", fuse=0.0)) == ("common", 7)
    assert enemy_art.v06_common_clip(_node("SHORT", fuse=None)) == ("common", 3)

    for kind, base in enemy_art.V06_COMMON_BASE.items():
        normal = pygame.Surface((240, 240), pygame.SRCALPHA)
        warning = pygame.Surface((240, 240), pygame.SRCALPHA)
        n = _node(kind)
        assert enemy_art.draw_v06_common(normal, n, 120, 120), kind
        assert enemy_art.draw_v06_common(
            warning, _node(kind, **warning_data[kind]), 120, 120), kind
        assert pygame.mask.from_surface(normal).count() > 0, kind
        assert pygame.image.tobytes(normal, "RGBA") != \
            pygame.image.tobytes(warning, "RGBA"), kind + " 预警帧没切换"
        flash = _node(kind)
        flash.hit_flash = 1.0
        lit = pygame.Surface((240, 240), pygame.SRCALPHA)
        enemy_art.draw_v06_common(lit, flash, 120, 120)
        assert pygame.image.tobytes(normal, "RGBA") != \
            pygame.image.tobytes(lit, "RGBA"), kind + " 受击没闪白"
    print("[ok] 新普通 4 怪：common[0..3] 正常 / common[4..7] 预警 / 闪白")


def test_draw_legacy_flash_and_warning_frames():
    for kind, data in (
            ("MINION", {}), ("PYLON", {}), ("WARD", {}),
            ("GC_CORE", {}), ("QUANTIZER", {})):
        n = _node(kind, **data)
        surf = pygame.Surface((240, 240), pygame.SRCALPHA)
        assert enemy_art.draw_v06_legacy(surf, n, 120, 120), kind
        assert pygame.mask.from_surface(surf).count() > 0, kind
        flash = _node(kind, **data)
        flash.hit_flash = 1.0
        lit = pygame.Surface((240, 240), pygame.SRCALPHA)
        enemy_art.draw_v06_legacy(lit, flash, 120, 120)
        assert pygame.image.tobytes(surf, "RGBA") != \
            pygame.image.tobytes(lit, "RGBA"), kind + " 受击没闪白"
    normal = pygame.Surface((240, 240), pygame.SRCALPHA)
    warning = pygame.Surface((240, 240), pygame.SRCALPHA)
    enemy_art.draw_v06_legacy(normal, _legacy_node("MINION"), 120, 120)
    enemy_art.draw_v06_legacy(
        warning, _legacy_node("MINION", atk=0.2), 120, 120)
    assert pygame.image.tobytes(normal, "RGBA") != \
        pygame.image.tobytes(warning, "RGBA"), "旧敌人 atk 预警帧没变"
    print("[ok] 旧敌人新图可画、预警帧变化、受击闪白")


def test_overlays_and_split_chains():
    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    for kind, data in (
            ("RUNNER", {"dash_windup": 0.2, "dash_t": 0.05}),
            ("BRUTE", {"charge_windup": 0.3, "charge_t": 0.1}),
            ("MARKSMAN", {"aim_t": 0.5, "aim_x": 900, "aim_y": 900}),
            ("SHORT", {"fuse": 0.12}),
            ("GATE", {}), ("LOH", {"heavy_windup": 0.4,
                                   "loh_mode": "heavy"}),
            ("SPLITTER", {"split_gen": 1})):
        n = _node(kind, **data)
        renderer._draw_v06_overlay(surf, _FxBattle(), n, 500, 500,
                                   (255, 200, 80), 0, 0)
    # SPLITTER 展示链：存活子代蓝线 + 父代→死亡子代灰线
    parent = Node("ROOT", 500, 200, name="ROOT", r=20)
    child = _node("SPLITTER", 24, split_gen=1,
                  split_parent_x=500, split_parent_y=300)
    child.alive = True
    fake_b = SimpleNamespace(
        graph=SimpleNamespace(nodes=[child]),
        split_debris=[
            {"gen": 0, "x": 500, "y": 300,
             "parent_x": parent.x, "parent_y": parent.y, "t": 2.0},
            {"gen": 1, "x": 500, "y": 650,
             "parent_x": 500, "parent_y": 300, "t": 2.0},
        ],
    )
    chain_surf = pygame.Surface((W, H), pygame.SRCALPHA)
    renderer._draw_split_chains(chain_surf, fake_b, 0, 0)
    assert pygame.mask.from_surface(chain_surf).count() > 0, "展示链没画"
    print("[ok] 预警叠层与分裂展示链")


def test_marksman_beam():
    calls = []

    class _Bus:
        def subscribe(self, name, handler):
            pass

    class _Fx(FX):
        def add_spark(self, a, b, color, life=0.26, width=3):
            calls.append(("spark", a, b))
        def add_ring(self, x, y, r0, r1, color, life=0.45, width=3,
                     fill=False):
            calls.append(("ring", x, y))
        def add_parts(self, x, y, color, n=12, speed=220, life=0.5,
                      size=2.4, spread=None, drag=2.4, grav=0.0, add=True):
            calls.append(("parts", x, y))

    fx = _Fx()
    bfx = BattleFx(_Bus(), fx)
    n = _node("MARKSMAN", aim_x=400, aim_y=100)
    n.x, n.y = 100, 100
    bfx._enemy_shot({"node": n})
    assert [c[0] for c in calls] == ["spark", "ring", "parts"]
    far = _node("MARKSMAN", aim_x=5000, aim_y=100)
    far.x, far.y = 100, 100
    calls.clear()
    bfx._enemy_shot({"node": far})
    assert calls == [], "超距 MARKSMAN 光束不该画"
    print("[ok] MARKSMAN 光束 / 落点")


def test_level_select_preview():
    """选关页敌人预览也已恢复；旧/新敌人共用当前形象映射。"""
    from memory_run.ui import screens

    nodes = [{"kind": kind} for kind in (
        "MINION", "PYLON", "WARD", "CYCLER", "ALLOCATOR", "QUANTIZER",
        "GC_CORE", "RUNNER", "BRUTE", "MARKSMAN", "SHORT", "SPLITTER",
        "GATE", "LOH")]
    level = {"nodes": nodes, "type": "battle"}
    screen = pygame.Surface((W, H), pygame.SRCALPHA)
    calls = []
    original_elite = enemy_art.draw_v06_new_elite
    original_common = enemy_art.draw_v06_common

    def spy_elite(surf, n, x, y, battle=None):
        calls.append(n.kind)
        return original_elite(surf, n, x, y, battle=battle)

    common_calls = []

    def spy_common(surf, n, x, y):
        common_calls.append(n.kind)
        return original_common(surf, n, x, y)

    enemy_art.draw_v06_new_elite = spy_elite
    enemy_art.draw_v06_common = spy_common
    try:
        buttons = screens.draw_level_select(screen, [level], 0)
    finally:
        enemy_art.draw_v06_new_elite = original_elite
        enemy_art.draw_v06_common = original_common
    assert "start" in buttons and "back" in buttons
    assert pygame.mask.from_surface(screen).count() > 0
    assert {"SPLITTER", "GATE", "LOH"} <= set(calls), calls
    assert {"RUNNER", "BRUTE", "MARKSMAN", "SHORT"} <= set(common_calls), \
        common_calls
    print("[ok] 选关页敌人预览（旧敌人/新普通走 v06，新精英走 v09）")


def test_render_world_mapping():
    """App 实机：旧敌人/新普通走 v06，新精英走 v09；RUNNER 随朝向。"""
    old = [
        ("minion", "MINION", 0.12, 0.22),
        ("pylon", "PYLON", 0.24, 0.22),
        ("ward", "WARD", 0.36, 0.22),
        ("cycler", "CYCLER", 0.48, 0.22),
        ("allocator", "ALLOCATOR", 0.60, 0.22),
        ("quantizer", "QUANTIZER", 0.72, 0.22),
        ("gc_core", "GC_CORE", 0.84, 0.22),
    ]
    new = [
        ("runner", "RUNNER", 0.28, 0.47),
        ("brute", "BRUTE", 0.44, 0.47),
        ("marksman", "MARKSMAN", 0.60, 0.47),
        ("short", "SHORT", 0.76, 0.47),
        ("split", "SPLITTER", 0.30, 0.72),
        ("gate", "GATE", 0.50, 0.72),
        ("loh", "LOH", 0.72, 0.72),
    ]
    enemies = old + new
    nodes = [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
              "name": "SCOPE"}]
    for sid, kind, px, py in enemies:
        nodes.append({"id": sid, "kind": kind, "p": [px, py],
                      "name": kind + ".01"})
    level = {
        "code": "art_v06", "title": "art_v06", "cn": "art_v06",
        "zone": 0, "danger": 1, "boss": False, "nodes": nodes,
        "edges": [("scope", sid, "STRONG") for sid, _, _, _ in enemies],
    }
    run = RunState(level=level, deck_keys=[])
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0

    legacy_calls, common_calls, elite_calls, overlay_calls = [], [], [], []
    runner_angles = []
    angled_kinds = []
    original_legacy = enemy_art.draw_v06_legacy
    original_common = enemy_art.draw_v06_common
    original_elite = enemy_art.draw_v06_new_elite
    original_overlay = BattleRenderer._draw_v06_overlay

    # 同一图集帧绕中心转向：0 与 π 的输出必须不同，尺寸仍由 2r 决定。
    right = pygame.Surface((160, 160), pygame.SRCALPHA)
    left = pygame.Surface((160, 160), pygame.SRCALPHA)
    runner = _node("RUNNER", r=27)
    assert enemy_art.draw_v06_common(right, runner, 80, 80, angle=0.0)
    assert enemy_art.draw_v06_common(left, runner, 80, 80, angle=math.pi)
    assert (pygame.image.tobytes(right, "RGBA")
            != pygame.image.tobytes(left, "RGBA")), "RUNNER 未按朝向旋转"

    def spy_legacy(surf, n, x, y):
        legacy_calls.append(n.kind)
        return original_legacy(surf, n, x, y)

    def spy_common(surf, n, x, y, angle=None):
        common_calls.append(n.kind)
        if angle is not None:
            angled_kinds.append(n.kind)
            if n.kind == "RUNNER":
                runner_angles.append(angle)
        return original_common(surf, n, x, y, angle=angle)

    def spy_elite(surf, n, x, y, battle=None):
        elite_calls.append(n.kind)
        return original_elite(surf, n, x, y, battle=battle)

    def spy_overlay(renderer, surf, b, n, x, y, col, ox, oy):
        overlay_calls.append(n.kind)
        return original_overlay(renderer, surf, b, n, x, y, col, ox, oy)

    enemy_art.draw_v06_legacy = spy_legacy
    enemy_art.draw_v06_common = spy_common
    enemy_art.draw_v06_new_elite = spy_elite
    BattleRenderer._draw_v06_overlay = spy_overlay
    try:
        app = App(fullscreen=False, headless=True)
        app.state = "battle"
        app.run = run
        app.battle = battle
        runner_node = next(n for n in battle.graph.nodes
                           if n.kind == "RUNNER")
        want_angle = app.renderer._runner_facing(runner_node, battle)
        app.draw_battle()
    finally:
        enemy_art.draw_v06_legacy = original_legacy
        enemy_art.draw_v06_common = original_common
        enemy_art.draw_v06_new_elite = original_elite
        BattleRenderer._draw_v06_overlay = original_overlay
    old_kinds = {kind for _, kind, _, _ in old}
    new_kinds = {kind for _, kind, _, _ in new}
    assert old_kinds <= set(legacy_calls), legacy_calls
    assert not (new_kinds & set(legacy_calls)), legacy_calls
    common_kinds = {"RUNNER", "BRUTE", "MARKSMAN", "SHORT"}
    elite_kinds = {"SPLITTER", "GATE", "LOH"}
    for kind in ("RUNNER", "BRUTE", "MARKSMAN", "SHORT"):
        assert kind in common_calls, common_calls
        assert kind in overlay_calls, overlay_calls
    for kind in ("SPLITTER", "GATE", "LOH"):
        assert kind not in legacy_calls, legacy_calls
        assert kind in elite_calls, elite_calls
        assert kind in overlay_calls, overlay_calls
    assert common_kinds <= set(common_calls), common_calls
    assert elite_kinds <= set(elite_calls), elite_calls
    assert not (common_kinds & set(elite_calls)), elite_calls
    assert not (elite_kinds & set(common_calls)), common_calls
    assert not (old_kinds & set(common_calls)), common_calls
    assert not (old_kinds & set(elite_calls)), elite_calls
    assert set(angled_kinds) == {"RUNNER"}, angled_kinds
    assert runner_angles and all(
        abs(a - want_angle) < 1e-6 for a in runner_angles), (
            runner_angles, want_angle)
    print("[ok] App 实机：旧敌人/新普通走 v06、新精英走 v09；RUNNER 朝向与瞄准一致")


def test_old_small_assets_removed():
    root = Path(enemy_art.__file__).resolve().parents[2]
    old = root / "memory_run" / "assets" / "enemies" / "small"
    assert not old.exists() or not any(old.iterdir()), "旧 small 图未清理"
    assert not hasattr(enemy_art, "KIND_ART"), "KIND_ART 旧映射仍在"
    assert not hasattr(enemy_art, "draw_small_enemy"), "draw_small_enemy 旧路径仍在"
    print("[ok] 旧 10 张 small 图与 KIND_ART/draw_small_enemy 已移除")


def test_editor_gate_preview_locks():
    """编辑器 GATE 预览使用节点初始锁数，不再固定双锁。"""
    from memory_run.content.level_schema import new_level
    from memory_run.ui import level_editor_scene as editor_mod

    previews = []
    for locks in (2, 1, 0):
        surf = pygame.Surface((160, 160), pygame.SRCALPHA)
        assert enemy_art.draw_preview(
            surf, "GATE", 80, 80, 86, gate_locks=locks)
        previews.append(pygame.image.tobytes(surf, "RGBA"))
    assert len(set(previews)) == 3, "GATE 预览没有按 2/1/0 锁切帧"

    level = new_level("unit_gate_preview", "GATE PREVIEW", "GATE PREVIEW")
    level["nodes"] = [{
        "id": "gate", "kind": "GATE", "p": [0.5, 0.5],
        "name": "GATE", "gate_locks": ["lock_a"],
    }]
    level["edges"] = []
    scene = editor_mod.LevelEditorScene(level)
    seen = []
    original = enemy_art.draw_preview

    def spy(s, kind, x, y, size, facing=None, gate_locks=2):
        if kind == "GATE":
            seen.append(gate_locks)
        return original(s, kind, x, y, size, facing=facing,
                        gate_locks=gate_locks)

    enemy_art.draw_preview = spy
    try:
        scene._draw_canvas(pygame.Surface((W, H), pygame.SRCALPHA))
    finally:
        enemy_art.draw_preview = original
    assert seen and seen[-1] == 1, seen

    from tools.level_editor import LevelEditor
    tool = object.__new__(LevelEditor)
    tool.level = {
        "type": "battle", "code": "unit_gate_preview",
        "nodes": [{
            "id": "gate", "kind": "GATE", "p": [0.5, 0.5],
            "name": "GATE", "gate_locks": [],
        }],
        "edges": [],
    }
    tool.wave_index = -1
    tool.selected = None
    tool.edge_start = None
    tool.edge_mode = False
    seen.clear()
    enemy_art.draw_preview = spy
    try:
        tool._draw_canvas(pygame.Surface((W, H), pygame.SRCALPHA))
    finally:
        enemy_art.draw_preview = original
    assert seen and seen[-1] == 0, seen
    print("[ok] 编辑器 GATE 预览按节点初始锁数取帧")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_assets_and_rects()
    test_legacy_clips()
    test_new_elite_clips()
    test_common_clips_and_frames()
    test_draw_legacy_flash_and_warning_frames()
    test_overlays_and_split_chains()
    test_marksman_beam()
    test_level_select_preview()
    test_render_world_mapping()
    test_old_small_assets_removed()
    test_editor_gate_preview_locks()
    pygame.quit()
    print("ENEMY ART V06 OK")


if __name__ == "__main__":
    main()
