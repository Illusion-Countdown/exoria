# -*- coding: utf-8 -*-
"""#219 / #265 标题场景：新分层、双人标签、互动与回退。"""
import os
import sys
from contextlib import contextmanager

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui import title_scene  # noqa: E402
from memory_run.ui.screens import draw_title, draw_title_terminal  # noqa: E402


def click(app, point):
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": point, "button": 1}))


def key(app, keycode):
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": keycode}))


@contextmanager
def capture_labels():
    seen = []
    orig = title_scene.blit_text

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    title_scene.blit_text = spy
    try:
        yield seen
    finally:
        title_scene.blit_text = orig


def test_assets_interface_and_buttons():
    assert title_scene._new_assets_ready(), "新标题素材缺失"
    assert title_scene.assets_ready(), "标题场景回退链不可用"
    data = title_scene._load_interface()
    assert data["plate"] == [-96, -64, 2752, 1568]
    assert data["sprites"]["sofa_pair"] == [77, 493, 1254, 706]
    assert data["parallax"]["people"] == 1.16
    assert data["parallax"]["front"] == 1.65
    assert data["labelCenters"]["girl_claude"] == [414, 1325]
    assert data["labelCenters"]["girl_deepseek"] == [994, 1325]
    assert data["labelCenters"]["formal"] == [1925, 909]
    assert data["labelCenters"]["help"] == [1796, 1346]
    assert data["labelCenters"]["custom"] == [2130, 1346]
    for key in ("girl_claude", "girl_deepseek", "formal", "gate", "help",
                "custom", "lamp", "book", "boat", "whale"):
        assert key in data["hotspots"]
    assets = title_scene._load_assets()
    assert assets is not None and assets["whale"] is not None
    assert assets["logo"] is not None, "EXORIA 内联 SVG 词标未载入"

    title_scene.reset_title_state()
    surf = pygame.Surface((W, H))
    with capture_labels() as seen:
        buttons = title_scene.draw_title_scene(
            surf, 0.5, "deepseek", mouse=(W // 2, H // 2))
    for key in ("help", "custom", "formal", "gate", "lamp", "book", "boat",
                "whale", "girl_claude", "girl_deepseek",
                "girl_claude_name", "girl_deepseek_name", "hints", "quit"):
        assert key in buttons, (key, list(buttons))
    order = list(buttons)
    for small in ("lamp", "book", "boat", "whale"):
        assert order.index(small) < order.index("girl_claude"), order
        assert order.index(small) < order.index("girl_deepseek"), order
    assert order.index("help") < order.index("girl_claude")
    assert order.index("custom") < order.index("girl_claude")
    assert "开始远征" in seen, seen
    assert "操作与规则" in seen and "自定义关卡" in seen, seen
    assert "H 互动提示" in seen and "Esc 退出" in seen, seen
    assert any("P 隐藏" in text for text in seen), seen
    assert "内存远征" not in seen and "DANGLING // RUN" not in seen, seen
    print("[ok] 新分层、hotspots.json、14 个热区与五个可见入口")


def test_parallax_limits_and_layer_multiplication():
    surf = pygame.Surface((W, H))
    title_scene.reset_title_state()
    center = title_scene.draw_title_scene(
        surf, 0.5, "deepseek", mouse=(W // 2, H // 2))
    title_scene.reset_title_state()
    corner = title_scene.draw_title_scene(surf, 0.5, "deepseek", mouse=(0, 0))
    # D 的基准最大位移：水平 11、垂直 8；各层再乘 parallax。
    assert abs((corner["formal"].x - center["formal"].x) - 11) <= 1
    assert abs((corner["formal"].y - center["formal"].y) - 8) <= 1
    assert abs((corner["help"].x - center["help"].x) - 18) <= 1
    assert abs((corner["help"].y - center["help"].y) - 13) <= 1
    assert abs((corner["girl_claude"].x - center["girl_claude"].x) - 13) <= 1
    assert abs((corner["girl_claude"].y - center["girl_claude"].y) - 9) <= 1
    # 角色名字固定在屏幕底部，不随图层位移。
    assert corner["girl_claude_name"] == center["girl_claude_name"]
    assert corner["girl_deepseek_name"] == center["girl_deepseek_name"]
    print("[ok] 四角视差：基准 11/8，back/people/front 分层倍率")
    return center, corner


def test_parallax_easing():
    surf = pygame.Surface((W, H))
    title_scene.reset_title_state()
    center = title_scene.draw_title_scene(
        surf, 0.0, "deepseek", mouse=(W // 2, H // 2))
    first = title_scene.draw_title_scene(
        surf, 0.016, "deepseek", mouse=(0, 0))
    moved = first["formal"].x - center["formal"].x
    assert 0 < moved < 11, moved
    last = first
    for i in range(2, 90):
        last = title_scene.draw_title_scene(
            surf, i * 0.016, "deepseek", mouse=(0, 0))
    assert abs((last["formal"].x - center["formal"].x) - 11) <= 1
    print("[ok] 鼠标视差约 140ms 缓动并收敛至 11/8")


def test_small_interactions_priority_and_no_selection():
    title_scene.reset_title_state()
    app = App(fullscreen=False, headless=True)
    app.draw()
    assert app.girl_id == "deepseek"
    assert list(app.ui).index("lamp") < list(app.ui).index("girl_claude")

    # 灯、书、纸船都与 Claude 的点击区重叠；优先命中小互动。
    for key, person in (("lamp", "girl_claude"), ("book", "girl_claude"),
                        ("boat", "girl_deepseek")):
        rect = app.ui[key]
        girl = app.ui[person]
        overlap = rect.clip(girl)
        assert overlap.width > 0 and overlap.height > 0, (key, rect, girl)
        if key == "lamp" and app._hit(overlap.center) != "lamp":
            # 视差会随鼠标位置移动；重画一次后再以当前热区取点。
            app.draw()
            rect = app.ui[key]
            overlap = rect.clip(app.ui[person])
        assert app._hit(overlap.center) == key, (key, overlap.center)
        before = app.girl_id
        click(app, overlap.center)
        assert app.girl_id == before, key
        if key == "lamp":
            assert title_scene._STATE.lamp_dark is True
        elif key == "book":
            assert title_scene._STATE.book_t0 is not None
        elif key == "boat":
            assert title_scene._STATE.boat_west is True

    # 小蓝鲸也是独立互动，不改变选角。
    app.draw()
    r = app.ui["whale"]
    before = app.girl_id
    click(app, r.center)
    assert app.girl_id == before
    assert title_scene._STATE.whale_t0 is not None
    print("[ok] 灯/书/船/鲸优先于人物命中且不改选角")


def test_names_and_selection_flow():
    title_scene.reset_title_state()
    app = App(fullscreen=False, headless=True)
    app.draw()
    # 固定名字也可点击；重复点同一人保持选择。
    click(app, app.ui["girl_claude_name"].center)
    app.draw()
    assert app.girl_id == "claude"
    click(app, app.ui["girl_claude_name"].center)
    app.draw()
    assert app.girl_id == "claude"
    click(app, app.ui["girl_deepseek_name"].center)
    app.draw()
    assert app.girl_id == "deepseek"

    # 键盘左右/Enter/H 操作沿用 D 的预览约定。
    key(app, pygame.K_LEFT)
    assert app.girl_id == "claude"
    key(app, pygame.K_RIGHT)
    assert app.girl_id == "deepseek"
    assert title_scene._STATE.hints is False
    key(app, pygame.K_h)
    assert title_scene._STATE.hints is True
    key(app, pygame.K_h)
    assert title_scene._STATE.hints is False
    key(app, pygame.K_RETURN)
    assert app.state == "entry"

    # 返回标题仍保留当前选择；ESC 在标题页永不直接退出游戏（需点明确退出按钮）。
    app.state = "title"
    app.draw()
    assert app.girl_id == "deepseek"
    old_quit = app.quit
    app.esc_quit = False
    app.quit = lambda: setattr(app, "esc_quit", True)
    try:
        key(app, pygame.K_ESCAPE)
        assert not app.esc_quit
    finally:
        app.quit = old_quit
    print("[ok] 名字点击、左右选人、Enter 进远征、Esc 不误退游戏")


def test_p_hide_ui():
    title_scene.reset_title_state()
    app = App(fullscreen=False, headless=True)
    app.draw()
    key(app, pygame.K_p)
    assert title_scene.is_ui_hidden() is True
    app.draw()
    assert list(app.ui) == ["show_ui"], app.ui
    assert app.girl_id == "deepseek"

    old_quit = app.quit
    app.quit = lambda: setattr(app, "esc_quit", True)
    try:
        key(app, pygame.K_ESCAPE)
        assert not getattr(app, "esc_quit", False), "隐藏态 Esc 只应恢复 UI"
    finally:
        app.quit = old_quit
    assert title_scene.is_ui_hidden() is False
    app.draw()
    assert "girl_claude" in app.ui

    key(app, pygame.K_p)
    assert title_scene.is_ui_hidden() is True
    app.draw()
    click(app, (10, 10))
    assert title_scene.is_ui_hidden() is False
    app.draw()
    assert app.girl_id == "deepseek"
    print("[ok] P 隐藏界面：P/Esc/任意点击恢复，选角不变")


def test_gate_and_hints_buttons():
    title_scene.reset_title_state()
    app = App(fullscreen=False, headless=True)
    app.draw()
    click(app, app.ui["hints"].center)
    assert title_scene._STATE.hints is True
    click(app, app.ui["hints"].center)
    assert title_scene._STATE.hints is False

    click(app, app.ui["gate"].center)
    assert app.state == "entry", app.state

    app = App(fullscreen=False, headless=True)
    app.draw()
    click(app, app.ui["custom"].center)
    assert app.state == "level"
    app = App(fullscreen=False, headless=True)
    app.draw()
    click(app, app.ui["help"].center)
    assert app.state == "help" and app.help_from == "title"
    print("[ok] H 提示、gate→formal、custom、help 路由")


def test_stateful_interactions():
    title_scene.reset_title_state()
    data = title_scene._load_interface()
    surf = pygame.Surface((W, H))
    title_scene.draw_title_scene(surf, 0.0, "deepseek")
    assert title_scene._STATE.boat_west is False
    title_scene.draw_title_scene(surf, 0.1, "claude")
    assert title_scene._STATE.boat_west is True
    assert title_scene._STATE.boat_t0 is not None
    _, _, _, tilt = title_scene._STATE.boat_pose(0.25, data)
    assert abs(tilt) > 0.0

    title_scene._STATE.activate("whale", 0.0, data)
    dx, dy, p, flip = title_scene._STATE.whale_pose(0.6, data)
    assert (abs(dx) > 0 or abs(dy) > 0) and 0.0 < p < 1.0
    end = title_scene._STATE.whale_pose(2.0, data)
    assert end[0] == 0.0 and end[1] == 0.0
    assert title_scene._STATE.whale_t0 is None

    title_scene._STATE.activate("book", 0.0, data)
    assert 0.0 < title_scene._STATE.book_progress(0.2) < 1.0
    assert title_scene._STATE.book_progress(2.0) == 0.0

    title_scene._STATE.activate("lamp", 0.0, data)
    assert title_scene._STATE.lamp_dark is True
    title_scene._STATE.activate("lamp", 0.0, data)
    assert title_scene._STATE.lamp_dark is False
    print("[ok] 纸船跟随选角、鲸鱼绕行、翻页与灯光状态")


def test_legacy_and_terminal_fallback():
    title_scene.reset_title_state()
    orig = title_scene._new_assets_ready
    title_scene._new_assets_ready = lambda: False
    try:
        assert title_scene.assets_ready(), "缺新素材时应回落到旧标题"
        surf = pygame.Surface((W, H))
        old_buttons = draw_title(surf, 0.5, "deepseek")
        assert "girl_claude" in old_buttons and "formal" in old_buttons
        assert len(old_buttons) == 5, old_buttons
        assert sum(1 for p in range(0, W, 160)
                   for q in range(0, H, 120)
                   if surf.get_at((p, q))[:3] != (0, 0, 0)) > 0
    finally:
        title_scene._new_assets_ready = orig

    old = draw_title_terminal(pygame.Surface((W, H)), 0.5, "deepseek")
    assert "formal" in old and "custom" in old
    os.environ["REAI_TITLE_STYLE"] = "terminal"
    try:
        fallback = draw_title(pygame.Surface((W, H)), 0.5, "deepseek")
    finally:
        os.environ.pop("REAI_TITLE_STYLE", None)
    assert "formal" in fallback
    print("[ok] 新素材缺失→旧占位标题；terminal 配置仍可回退")


def main():
    test_assets_interface_and_buttons()
    test_parallax_limits_and_layer_multiplication()
    test_parallax_easing()
    test_small_interactions_priority_and_no_selection()
    test_names_and_selection_flow()
    test_p_hide_ui()
    test_gate_and_hints_buttons()
    test_stateful_interactions()
    test_legacy_and_terminal_fallback()
    print("TITLE SCENE OK")


if __name__ == "__main__":
    main()
