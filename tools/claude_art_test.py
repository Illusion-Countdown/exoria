# -*- coding: utf-8 -*-
"""Claude「未完待续」美术、取帧、特效与标题接线回归（#243）。"""
import contextlib
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from memory_run.const import W, H  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import claude_art as art  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render import BattleRenderer, draw_girl  # noqa: E402
from memory_run.ui.screens import draw_title  # noqa: E402


@contextlib.contextmanager
def _patched(obj, name, new):
    old = getattr(obj, name)
    setattr(obj, name, new)
    try:
        yield
    finally:
        setattr(obj, name, old)


def _pixels(surf):
    return pygame.mask.from_surface(surf).count()


def _level():
    return {
        "code": "claude_art_test", "title": "CLAUDE ART",
        "cn": "Claude 美术测试", "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }


def test_assets_and_metadata():
    assert art.available()
    expected = {"idle": 4, "write": 4, "shoot": 4, "side": 8,
                "front": 4, "back": 4, "hurt": 4, "die": 4,
                "reprise": 4, "copy": 4, "spark": 4, "pages": 4}
    assert set(art.meta()) == set(expected)
    for action, count in expected.items():
        spec = art.meta()[action]
        assert art.frame_count(action) == count, action
        assert (art.ASSET_DIR / spec["file"]).is_file(), spec["file"]
        assert art.reference_height(action) > 0
        for frame in spec["frames"]:
            x, y, w, h = frame["rect"]
            px, py = frame["pivot"]
            assert w > 0 and h > 0
            assert 0 <= px <= w and 0 <= py <= h, (action, frame)
            origin = frame.get("origin")
            if origin is not None:
                assert 0 <= origin[0] <= w and 0 <= origin[1] <= h
        # 每一帧都能按 pivot 对齐取出。
        for i in range(count):
            got = art.frame_surface(action, i, 180)
            assert got is not None, (action, i)
            assert _pixels(got[0]) > 0
    assert (art.ASSET_DIR / "portrait.png").is_file()
    assert art.frame_count("nope") == 0
    assert art.frame_for("nope", 0.0, 100) is None

    # 跑动三个方向共用 520ms 时钟。
    for action in ("side", "front", "back"):
        assert abs(art.action_seconds(action) - 0.520) < 1e-6, action
    assert art.durations_ms("copy") == [60.0, 60.0, 0.0, 0.0]
    assert abs(art.action_seconds("spark") - 0.190) < 1e-6
    assert abs(art.action_seconds("pages") - 0.250) < 1e-6
    assert art.is_loop("idle") and art.is_loop("side")
    assert not art.is_loop("write") and not art.is_loop("reprise")
    print("[ok] 12 个动作 / 40 角色帧 + 12 特效帧 / 帧内锚点")


def test_playback_and_mirror():
    # 用 durationsMs 播放，而不是旧的固定帧率。
    assert art.frame_index("idle", 0.0) == 0
    assert art.frame_index("idle", 1.429) == 0
    assert art.frame_index("idle", 1.430) == 1
    assert art.frame_index("idle", 1.810) == 0  # loop
    assert art.frame_index("write", 0.044) == 0
    assert art.frame_index("write", 0.045) == 1
    assert art.frame_index("write", 0.280) == 3
    assert art.frame_index("write", 99.0) == 3
    assert art.frame_index("side", 0.519) == 7
    assert art.frame_index("side", 0.520) == 0
    # 倒塌只播一次并停在末帧；copy 前两帧翻开，后两帧常驻。
    assert art.frame_index("die", 99.0) == 3
    assert art.copy_frame(0.0) == 0
    assert art.copy_frame(0.06) == 1
    assert art.copy_frame(0.12) == 2
    assert art.copy_frame(99.0, selected=True) == 3
    # 镜像时 pivot.x 翻转，像素确实改变。
    for i in range(art.frame_count("side")):
        s0, p0 = art.frame_surface("side", i, 240)
        s1, p1 = art.frame_surface("side", i, 240, flip=True)
        assert s0.get_width() == s1.get_width()
        assert abs(p1[0] - (s0.get_width() - p0[0])) < 1e-6
        assert abs(p1[1] - p0[1]) < 1e-6
        assert pygame.image.tobytes(s0, "RGBA") != pygame.image.tobytes(
            s1, "RGBA")
    # 依次绘制所有动作帧，不应抛异常且输出非空。
    screen = pygame.Surface((320, 320), pygame.SRCALPHA)
    for action in art.meta():
        for i in range(art.frame_count(action)):
            screen.fill((0, 0, 0, 0))
            assert art.draw_frame(screen, action, i, (160, 280), 120)
            assert _pixels(screen) > 0, (action, i)
    print("[ok] durationsMs 播放 / 循环 / 单次停末帧 / 镜像 / copy 状态")


def test_portrait_and_title():
    size = art.portrait_size(300)
    assert size is not None
    assert abs(size[0] / float(size[1]) - 1024.0 / 1536.0) < 0.01
    screen = pygame.Surface((420, 520), pygame.SRCALPHA)
    assert art.draw_portrait(screen, 210, 500, 300)
    assert _pixels(screen) > 0
    # 选角/入口通用的 draw_girl 立绘路径已接入新图。
    calls = []
    orig = art.draw_portrait

    def spy(*args, **kwargs):
        calls.append(1)
        return orig(*args, **kwargs)

    small = pygame.Surface((520, 700), pygame.SRCALPHA)
    with _patched(art, "draw_portrait", spy):
        draw_girl(small, 260, 580, 2.0, portrait=True, gid="claude")
    assert len(calls) == 1, calls
    assert _pixels(small) > 0
    # 标题场景已改用 D 的双人/沙发合绘层，不再运行时叠 Claude 立绘。
    calls.clear()
    title = pygame.Surface((W, H))
    with _patched(art, "draw_portrait", spy):
        draw_title(title, 0.5, "claude")
    assert len(calls) == 0, calls
    assert _pixels(title) > 0
    print("[ok] 选角/入口 Claude 新立绘；标题用双人沙发合绘层")


def test_battle_actor_actions():
    pygame.init()
    pygame.display.set_mode((64, 64))
    run = RunState(level=_level(), deck_keys=["STRIKE"] * 6, girl_id="claude",
                   seed=4)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    seen = []
    orig = art.draw_action

    def spy(screen, action, *args, **kwargs):
        seen.append(action)
        return orig(screen, action, *args, **kwargs)

    with _patched(art, "draw_action", spy):
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "idle", seen

        b.player_node.vx, b.player_node.vy = -300.0, 0.0
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "side", seen

        b.player_node.vx, b.player_node.vy = 0.0, 300.0
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "front", seen

        b.player_node.vx, b.player_node.vy = 0.0, -300.0
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "back", seen

        b.player_node.vx = b.player_node.vy = 0.0
        b.anim_kind, b.anim_start = "write", b.time - 0.08
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert "write" in seen and "spark" in seen, seen

        b.anim_kind, b.anim_start = "shoot", b.time - 0.15
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert "shoot" in seen and "pages" in seen, seen

        b.anim_kind, b.anim_start = "reprise", b.time - 0.15
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert "reprise" in seen and "pages" in seen, seen
        b.anim_kind = "idle"

        b.hurt_flash = 0.9
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "hurt", seen
        b.hurt_flash = 0.0

        b.echo = b.hand.slots[0]
        b.copy_start = b.time
        renderer.draw_player(surf, b, 0, 0)
        assert renderer.claude_copy_rect is not None
        b.echo = None

        b.state = "dead"
        b.hp = 0.0
        seen.clear()
        renderer.draw_player(surf, b, 0, 0)
        assert seen[-1] == "die", seen
    assert _pixels(surf) > 0
    print("[ok] 战斗待机/三向跑动/写攻击/受击/倒地/副本卡")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_assets_and_metadata()
    test_playback_and_mirror()
    test_portrait_and_title()
    test_battle_actor_actions()
    print("CLAUDE ART OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
