# -*- coding: utf-8 -*-
"""2.5D 标题场景菜单的冒烟/接线测试。"""
import os
import sys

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


def main():
    assert title_scene.assets_ready(), "标题场景分层图缺失"
    buttons = draw_title(pygame.Surface((W, H)), 0.5, "deepseek",
                         mouse=(1850, 900))
    for key in ("formal", "custom", "help", "girl_claude", "girl_deepseek"):
        assert key in buttons, "场景标题缺少 %s" % key
    assert len(buttons) == 5, "双人 + 三个场景入口"  # #219
    print("[ok] 场景标题返回五处物件交互 key（双角色同屏）")

    # 悬停标签只对当前物件显示；无鼠标时不显示；双角色都可被悬停。
    shown = []
    orig_label = title_scene._hover_label

    def spy_label(screen, text, sub, pos, t):
        shown.append(text)
        return orig_label(screen, text, sub, pos, t)

    title_scene._hover_label = spy_label
    try:
        surf = pygame.Surface((W, H))
        cases = (
            ("deepseek", (700, 800), ["选择 Claude"]),
            ("deepseek", (1848, 800), ["当前自机"]),
            ("deepseek", (1225, 1000), ["开始游戏"]),
            ("deepseek", (900, 350), ["自定义关卡"]),
            ("deepseek", (300, 700), ["操作与规则"]),
            ("claude", (1848, 800), ["选择 DeepSeek"]),
            ("claude", (700, 800), ["当前自机"]),
            ("deepseek", None, []),
        )
        for gid, mouse, expected in cases:
            shown.clear()
            draw_title(surf, 0.5, gid, mouse=mouse)
            assert shown == expected, (gid, mouse, shown, expected)
    finally:
        title_scene._hover_label = orig_label
    print("[ok] 五处入口悬停标签；已选/未选文案区分")

    # 两个角色始终都绘制；选中标记和电脑名字跟随选择切换。
    drawn, markers, names = [], [], []
    orig_char = title_scene._draw_character
    orig_marker = title_scene._draw_selected_marker
    orig_name = title_scene._draw_computer_name

    def spy_char(screen, t, gid, dx, dy):
        drawn.append(gid)
        return orig_char(screen, t, gid, dx, dy)

    def spy_marker(screen, gid, bx, by, t):
        markers.append(gid)
        return orig_marker(screen, gid, bx, by, t)

    def spy_name(screen, girl, fdx, fdy, hovered):
        names.append((girl["id"], bool(hovered)))
        return orig_name(screen, girl, fdx, fdy, hovered)

    title_scene._draw_character = spy_char
    title_scene._draw_selected_marker = spy_marker
    title_scene._draw_computer_name = spy_name
    try:
        surf = pygame.Surface((W, H))
        draw_title(surf, 0.5, "deepseek")
        assert set(drawn) == {"deepseek", "claude"}, drawn
        assert markers[-1] == "deepseek", markers
        assert names[-1][0] == "deepseek", names
        drawn.clear(); markers.clear(); names.clear()
        draw_title(surf, 0.5, "claude")
        assert set(drawn) == {"deepseek", "claude"}, drawn
        assert markers == ["claude"], markers
        assert names[-1][0] == "claude", names
    finally:
        title_scene._draw_character = orig_char
        title_scene._draw_selected_marker = orig_marker
        title_scene._draw_computer_name = orig_name
    print("[ok] 双人同屏、选中标记与电脑名字同步")

    # 场景里的两个自机可选、点击同一个人不换人；正式远征入口仍接原流程。
    app = App(fullscreen=False, headless=True)
    app.draw()
    assert "girl_claude" in app.ui and "girl_deepseek" in app.ui
    r = app.ui["girl_claude"]
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": r.center, "button": 1}))
    app.draw()
    assert app.girl_id == "claude"
    assert "girl_deepseek" in app.ui and "girl_claude" in app.ui
    # 再点当前已选的 Claude 应保持选择。
    r = app.ui["girl_claude"]
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": r.center, "button": 1}))
    app.draw()
    assert app.girl_id == "claude"
    r = app.ui["girl_deepseek"]
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": r.center, "button": 1}))
    app.draw()
    assert app.girl_id == "deepseek"
    # 返回标题仍保留选择。
    app.girl_id = "claude"
    app.open_entry()
    app.state = "title"
    app.draw()
    assert app.girl_id == "claude"
    old_quit = app.quit
    app.quit = lambda: setattr(app, "esc_quit", True)
    try:
        app.handle_event(pygame.event.Event(
            pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
        assert app.esc_quit
    finally:
        app.quit = old_quit
    r = app.ui["formal"]
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": r.center, "button": 1}))
    assert app.state == "entry"
    print("[ok] 两人均可点选、重复点保持、开始游戏与 Esc 仍接原流程")

    # 旧终端菜单保留为可回退路径。
    old = draw_title_terminal(pygame.Surface((W, H)), 0.5, "deepseek")
    assert "formal" in old and "custom" in old
    os.environ["REAI_TITLE_STYLE"] = "terminal"
    try:
        fallback = draw_title(pygame.Surface((W, H)), 0.5, "deepseek")
    finally:
        os.environ.pop("REAI_TITLE_STYLE", None)
    assert "formal" in fallback
    print("[ok] REAI_TITLE_STYLE=terminal 可回退旧标题")
    print("TITLE SCENE OK")


if __name__ == "__main__":
    main()
