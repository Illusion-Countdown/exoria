# -*- coding: utf-8 -*-
"""#371 新 Boss 正式素材接入回归：manifest、状态优先级、镜像、立绘与缺图回退。"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.const import W, H  # noqa: E402
from memory_run.content.enemy_codex import entry_for_kind  # noqa: E402
from memory_run.content.level_catalog import (  # noqa: E402
    CAPTCHA_BOSS_CODE, GROK_BOSS_CODE,
)
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import codex_ui, new_bosses_art, new_bosses_ui  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.boss_intro import BossIntroOverlay  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402


ART_DIR = ROOT / "assets" / "enemies" / "new_bosses"
LEVELS = {lv.get("code"): lv for lv in load_levels()}
EXPECTED_FRAMES = {
    "captcha_boss_idle": ("CAPTCHA_BOSS", "idle", 184),
    "captcha_boss_cast": ("CAPTCHA_BOSS", "cast", 184),
    "captcha_boss_exposed": ("CAPTCHA_BOSS", "exposed", 184),
    "grok_boss_idle": ("GROK_BOSS", "idle", 184),
    "grok_boss_dash": ("GROK_BOSS", "dash", 210),
    "grok_boss_overheat": ("GROK_BOSS", "overheat", 184),
    "grok_cache_idle": ("GROK_CACHE", "idle", 48),
    "captcha_boss_portrait": ("CAPTCHA_BOSS", "portrait", None),
    "grok_boss_portrait": ("GROK_BOSS", "portrait", None),
}
PORTRAIT_FILES = {
    "captcha_vault": "captcha_boss_portrait.png",
    "grok_rival": "grok_boss_portrait.png",
}


def _battle(code, seed=11):
    run = RunState(level=LEVELS[code], deck_keys=["CUT", "CUT", "STRIKE"],
                   seed=seed)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    b.time = 1.0
    return b


@contextlib.contextmanager
def _art_dir(folder):
    old = new_bosses_art._ART_DIR
    new_bosses_art._ART_DIR = Path(folder)
    new_bosses_art.reset_art_cache()
    try:
        yield
    finally:
        new_bosses_art._ART_DIR = old
        new_bosses_art.reset_art_cache()


def _copy_art(folder):
    for path in ART_DIR.iterdir():
        if path.is_file():
            shutil.copy2(path, Path(folder) / path.name)


def test_manifest_and_scaled_frames():
    manifest = json.loads((ART_DIR / "manifest.json").read_text(encoding="utf-8"))
    for key, (kind, state, edge) in EXPECTED_FRAMES.items():
        assert key in manifest, key
        entry = manifest[key]
        assert entry["kind"] == kind and entry["state"] == state, key
        assert entry["frames"] == 1 and entry["pivot"] == [0.5, 0.5], key
        assert entry["max_edge_2k"] == edge, key
        path = ART_DIR / entry["file"]
        assert path.is_file(), path
        raw = pygame.image.load(str(path))
        assert list(raw.get_size()) == entry["px"], (key, raw.get_size())
        assert raw.get_masks()[3] != 0, ("素材必须带透明通道", key)
        if edge is None:
            assert new_bosses_art.get_frame(kind, state) is None
            continue
        frame = new_bosses_art.get_frame(kind, state)
        assert frame is not None, key
        assert max(frame.get_size()) == edge, (key, frame.get_size())
        assert frame.get_flags() & pygame.SRCALPHA, key
    assert new_bosses_art.portrait("captcha_vault", target_height=740) is not None
    assert new_bosses_art.portrait("grok_rival", target_height=740) is not None
    print("[ok] manifest 9 项齐全、透明通道与 2K 战斗长边缩放一致")


def test_state_priority_and_rendering():
    b = _battle(CAPTCHA_BOSS_CODE)
    st = b.captcha_state
    boss = st.boss
    st.exposed_t = 0.0
    st.atk_t = 1.2
    boss.stun = 0.0
    assert new_bosses_ui.current_art_state(b, boss) == "idle"
    st.exposed_t = 0.1
    st.atk_t = 0.2
    assert new_bosses_ui.current_art_state(b, boss) == "exposed"
    st.exposed_t = 0.0
    st.atk_t = 0.35
    assert new_bosses_ui.current_art_state(b, boss) == "cast"
    st.atk_t = 0.36
    assert new_bosses_ui.current_art_state(b, boss) == "idle"
    st.atk_t = 0.2
    boss.stun = 0.1
    assert new_bosses_ui.current_art_state(b, boss) == "idle"

    surf = pygame.Surface((W, H))
    renderer = BattleRenderer()
    for exposed, atk, stun, expected in (
            (0.0, 1.2, 0.0, "idle"),
            (0.0, 0.2, 0.0, "cast"),
            (5.0, 0.2, 0.0, "exposed")):
        st.exposed_t, st.atk_t, boss.stun = exposed, atk, stun
        before = (boss.x, boss.y, boss.hp, boss.r,
                  st.exposed_t, st.atk_t, boss.stun)
        renderer.draw_world(surf, b, (0, 0), (0, 0))
        assert new_bosses_ui.current_art_state(b, boss) == expected
        assert new_bosses_ui.art_bounds(b, boss) is not None
        assert new_bosses_ui.draw_battle_body(surf, b, boss, 400, 400)
        after = (boss.x, boss.y, boss.hp, boss.r,
                 st.exposed_t, st.atk_t, boss.stun)
        assert before == after, "渲染必须只读战斗状态"

    b = _battle(GROK_BOSS_CODE, seed=22)
    st = b.grok_state
    boss = st.boss
    assert len(b.grok_caches()) == 2
    radii = (boss.r,) + tuple(c.r for c in b.grok_caches())
    st.overheat_t = 0.0
    st.dash_phase = ""
    assert new_bosses_ui.current_art_state(b, boss) == "idle"
    st.dash_phase = "windup"
    assert new_bosses_ui.current_art_state(b, boss) == "dash"
    st.dash_phase = "dash"
    assert new_bosses_ui.current_art_state(b, boss) == "dash"
    st.overheat_t = 0.1
    assert new_bosses_ui.current_art_state(b, boss) == "overheat"
    for cache in b.grok_caches():
        assert new_bosses_ui.current_art_state(b, cache) == "idle"
        assert new_bosses_ui.art_bounds(b, cache) is not None
        assert new_bosses_ui.draw_battle_body(surf, b, cache, 420, 420)
    assert radii == ((boss.r,) + tuple(c.r for c in b.grok_caches()))
    print("[ok] Captcha exposed>cast>idle（含眩晕/0.35s 判定）与 Grok overheat>dash>idle 通过")
    print("[ok] 战斗帧长边、现状碰撞半径不变、cache 正式帧与只读渲染通过")


def test_grok_mirror_and_frame_choice():
    b = _battle(GROK_BOSS_CODE, seed=33)
    st, boss, p = b.grok_state, b.grok_state.boss, b.player_node
    st.dash_phase = ""
    st.overheat_t = 0.0
    p.x, p.y = boss.x + 260.0, boss.y
    assert new_bosses_ui._grok_faces_right(b, boss) is True
    assert (new_bosses_ui._frame_for(b, boss)
            is new_bosses_art.get_frame("GROK_BOSS", "idle", flip=True))
    p.x, p.y = boss.x - 260.0, boss.y
    assert new_bosses_ui._grok_faces_right(b, boss) is False
    assert (new_bosses_ui._frame_for(b, boss)
            is new_bosses_art.get_frame("GROK_BOSS", "idle", flip=False))

    # 冲刺按锁定落点判断朝向，不因玩家暂时绕到另一侧而反向。
    st.dash_phase = "windup"
    st.dash_tx, st.dash_ty = boss.x + 300.0, boss.y
    assert new_bosses_ui._grok_faces_right(b, boss) is True
    assert (new_bosses_ui._frame_for(b, boss)
            is new_bosses_art.get_frame("GROK_BOSS", "dash", flip=True))
    st.dash_tx = boss.x - 300.0
    assert new_bosses_ui._grok_faces_right(b, boss) is False
    assert (new_bosses_ui._frame_for(b, boss)
            is new_bosses_art.get_frame("GROK_BOSS", "dash", flip=False))

    # 正常帧与镜像帧必须实际不同，避免只改了状态却没翻图。
    normal = new_bosses_art.get_frame("GROK_BOSS", "dash", flip=False)
    flipped = new_bosses_art.get_frame("GROK_BOSS", "dash", flip=True)
    assert pygame.image.tobytes(normal, "RGBA") != pygame.image.tobytes(flipped, "RGBA")
    print("[ok] Grok 原图朝左、目标/冲刺落点在右时水平镜像通过")


def test_formal_portraits_in_intro_and_codex():
    for bid, kind in (("captcha_vault", "CAPTCHA_BOSS"),
                      ("grok_rival", "GROK_BOSS")):
        raw = pygame.image.load(str(ART_DIR / PORTRAIT_FILES[bid]))
        pic = new_bosses_art.portrait(bid, target_height=740)
        assert pic is not None and pic.get_height() == 740
        assert abs(pic.get_width() / pic.get_height()
                   - raw.get_width() / raw.get_height()) < 0.01
        box = new_bosses_art.portrait(bid, max_width=360, max_height=360)
        assert box is not None and max(box.get_size()) == 360
        assert abs(box.get_width() / box.get_height()
                   - raw.get_width() / raw.get_height()) < 0.01

        intro = BossIntroOverlay()
        portraits = intro._load_portraits(bid)
        assert len(portraits) == 1 and portraits[0].get_size() == pic.get_size()
        entry = entry_for_kind(kind)
        assert entry is not None
        surface = pygame.Surface((900, 900))
        old = BossIntroOverlay._procedural_portrait

        def fail(self, boss_id):
            raise AssertionError("正式立绘可用时不应回退程序化占位")

        BossIntroOverlay._procedural_portrait = fail
        try:
            assert codex_ui._draw_art_preview(
                surface, entry, pygame.Rect(40, 40, 800, 800), 0.2)
        finally:
            BossIntroOverlay._procedural_portrait = old
    print("[ok] 两位 Boss 出场 Cut-in 与图鉴均使用正式立绘且保持原比例")


def test_missing_or_broken_assets_fallback():
    surf = pygame.Surface((W, H))
    renderer = BattleRenderer()

    with tempfile.TemporaryDirectory() as folder:
        _copy_art(folder)
        # 只破坏 captcha idle：exposed 仍可用，而当前 idle 必须回退。
        (Path(folder) / "captcha_boss_idle.png").unlink()
        with _art_dir(folder):
            b = _battle(CAPTCHA_BOSS_CODE)
            st, boss = b.captcha_state, b.captcha_state.boss
            st.exposed_t, st.atk_t, boss.stun = 0.0, 1.2, 0.0
            assert new_bosses_art.get_frame("CAPTCHA_BOSS", "idle") is None
            assert new_bosses_ui.art_bounds(b, boss) is None
            assert not new_bosses_ui.draw_battle_body(surf, b, boss, 400, 400)
            surf.fill((0, 0, 0))
            renderer.draw_world(surf, b, (0, 0), (0, 0))
            assert any(surf.get_at((int(boss.x), int(boss.y)))[:3]), "缺图应保留程序化占位"
            assert new_bosses_art.get_frame("CAPTCHA_BOSS", "exposed") is not None

    with tempfile.TemporaryDirectory() as folder:
        _copy_art(folder)
        (Path(folder) / "grok_boss_idle.png").write_bytes(b"not a png")
        with _art_dir(folder):
            b = _battle(GROK_BOSS_CODE, seed=44)
            st, boss = b.grok_state, b.grok_state.boss
            st.overheat_t, st.dash_phase = 0.0, ""
            assert new_bosses_art.get_frame("GROK_BOSS", "idle") is None
            assert new_bosses_ui.art_bounds(b, boss) is None
            assert not new_bosses_ui.draw_battle_body(surf, b, boss, 400, 400)
            surf.fill((0, 0, 0))
            renderer.draw_world(surf, b, (0, 0), (0, 0))
            assert any(surf.get_at((int(boss.x), int(boss.y)))[:3])

    with tempfile.TemporaryDirectory() as folder:
        # 缺 manifest 时整批素材自动退回占位，立绘退回矢量。
        with _art_dir(folder):
            assert new_bosses_art.get_frame("GROK_CACHE", "idle") is None
            assert new_bosses_art.portrait("captcha_vault", target_height=740) is None
            intro = BossIntroOverlay()
            pics = intro._load_portraits("captcha_vault")
            assert len(pics) == 1 and pics[0].get_size() == (640, 640)
            entry = entry_for_kind("CAPTCHA_BOSS")
            s = pygame.Surface((900, 900))
            assert codex_ui._draw_art_preview(
                s, entry, pygame.Rect(40, 40, 800, 800), 0.2)

    with tempfile.TemporaryDirectory() as folder:
        _copy_art(folder)
        (Path(folder) / "manifest.json").write_text("{broken", encoding="utf-8")
        with _art_dir(folder):
            assert new_bosses_art.get_frame("CAPTCHA_BOSS", "idle") is None
            assert new_bosses_art.portrait("grok_rival", target_height=740) is None
    print("[ok] 缺图、坏 PNG、缺/坏 manifest 全部回退程序化战斗占位/立绘/图鉴")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    new_bosses_art.reset_art_cache()
    try:
        test_manifest_and_scaled_frames()
        test_state_priority_and_rendering()
        test_grok_mirror_and_frame_choice()
        test_formal_portraits_in_intro_and_codex()
        test_missing_or_broken_assets_fallback()
    finally:
        new_bosses_art.reset_art_cache()
    print("NEW BOSSES ART OK")
    pygame.quit()


if __name__ == "__main__":
    main()
