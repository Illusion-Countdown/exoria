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
    for key in ("formal", "custom", "help", "girl_claude"):
        assert key in buttons, "场景标题缺少 %s" % key
    assert "girl_deepseek" not in buttons, "切角 key 应该是动态的"
    print("[ok] 场景标题返回物件交互 key")

    # 悬停标签只对当前物件显示；无鼠标时不显示。
    shown = []
    orig_label = title_scene._hover_label

    def spy_label(screen, text, sub, pos, t):
        shown.append(text)
        return orig_label(screen, text, sub, pos, t)

    title_scene._hover_label = spy_label
    try:
        surf = pygame.Surface((W, H))
        draw_title(surf, 0.5, "deepseek", mouse=(1850, 900))
        assert shown == ["切换角色"], shown
        shown.clear()
        draw_title(surf, 0.5, "deepseek", mouse=(1225, 1000))
        assert shown == ["开始游戏"], shown
        shown.clear()
        draw_title(surf, 0.5, "deepseek", mouse=None)
        assert shown == [], shown
    finally:
        title_scene._hover_label = orig_label
    print("[ok] 只在悬停人物/电脑时出现对应标签")

    # 场景里的自机切换/正式远征入口仍然接入原流程。
    app = App(fullscreen=False, headless=True)
    app.draw()
    assert "girl_claude" in app.ui and "girl_deepseek" not in app.ui
    r = app.ui["girl_claude"]
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": r.center, "button": 1}))
    app.draw()
    assert app.girl_id == "claude"
    assert "girl_deepseek" in app.ui and "girl_claude" not in app.ui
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
    print("[ok] 物件点击切换自机/开始游戏、Esc 退出仍接原流程")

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
