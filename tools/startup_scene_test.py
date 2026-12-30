# -*- coding: utf-8 -*-
"""#307 冷启动词标：1.8 秒时间轴、跳过不穿透、一次播放与各回退路径。"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H  # noqa: E402
from memory_run.run.codex import CodexStore  # noqa: E402
from memory_run.run.manual_store import ManualStore  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui import startup_scene  # noqa: E402


def boot_app(first_run_welcome=False):
    # 非 headless 的默认场景模式才应进入启动词标；用 0.25 缩窗在 dummy 驱动下构造。
    # #368 的欢迎对话默认持久化在 save/manual.json；词标回归用内存 ManualStore
    # 并显式设定是否已提示，避免受开发机存档/CI 全新环境差异影响。
    manual = ManualStore(None)
    manual.tutorial_prompted = not first_run_welcome
    return App(fullscreen=False, headless=False, scale=0.25,
               codex_store=CodexStore(None), manual_store=manual)


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, {"key": code})


def main():
    # 时间轴：0.18s 淡入 + 1.40s 停留 + 0.22s 淡出 = 1.80s
    assert abs(startup_scene.FADE_IN + startup_scene.HOLD
               + startup_scene.FADE_OUT - startup_scene.BOOT_TOTAL) < 1e-9
    assert startup_scene.BOOT_TOTAL == 1.8
    assert startup_scene.alpha_at(0.0) == 0.0
    assert 0.0 < startup_scene.alpha_at(0.09) < 1.0
    assert startup_scene.alpha_at(0.18) == 1.0
    assert startup_scene.alpha_at(1.50) == 1.0
    assert 0.0 < startup_scene.alpha_at(1.69) < 1.0
    assert startup_scene.alpha_at(1.8) == 0.0
    assert startup_scene.RUNTIME_CAPTION.replace(" ", "").replace("　", "") == "RUNTIME/01"
    assert startup_scene.SUBTITLE == "内 存 远 征"
    assert "跳过" in startup_scene.SKIP_LABEL

    # 静态画面真的画出 EXORIA / 暗底 / 星芒/线，且开始与结束是黑场。
    surf = pygame.Surface((W, H))
    startup_scene.draw(surf, 0.0)
    assert surf.get_at((W // 2, H // 2))[:3] == (0, 0, 0)
    startup_scene.draw(surf, 0.65)
    mid = surf.get_at((W // 2, 640))
    assert mid[:3] != (0, 0, 0) and mid.b > mid.g, mid
    assert surf.get_at((1280, 625))[:3] != (0, 0, 0)  # 词标星芒中轴
    baseline = sum(surf.get_at((x, 720))[0] for x in range(0, W, 120))
    assert baseline > 0
    startup_scene.draw(surf, startup_scene.BOOT_TOTAL)
    assert surf.get_at((W // 2, H // 2))[:3] == (0, 0, 0)

    # 默认非 headless 场景模式：启动即词标，不阻塞；1.8s 自动进标题。
    app = boot_app()
    assert app.state == "boot", app.state
    app.draw()
    assert app.ui == {}
    app.update(0.90)
    assert app.state == "boot"
    app.update(0.89)
    assert app.state == "boot"
    app.update(0.02)
    assert app.state == "title", (app.state, app.boot_t)
    app.draw()
    assert "formal" in app.ui and "codex" in app.ui

    # 回标题不重播（entry -> Esc -> title），并继续可进入标题。
    assert app.open_entry()
    assert app.state == "entry"
    app.handle_event(key(pygame.K_ESCAPE))
    assert app.state == "title"
    app.update(0.25)
    assert app.state == "title"

    # 跳过：四种输入只切到 title，不把同一次输入交给标题（Enter 不会开 entry，
    # Esc 不会退出）；无关按键在词标期间不抢跑。
    skip_events = [
        key(pygame.K_RETURN), key(pygame.K_SPACE), key(pygame.K_ESCAPE),
        pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                           {"button": 1, "pos": (1200, 700)}),
    ]
    for event in skip_events:
        app.state = "boot"
        app.boot_t = 0.2
        app.girl_id = "deepseek"
        app.handle_event(event)
        assert app.state == "title", (event, app.state)
    app.state = "boot"
    app.boot_t = 0.2
    app.handle_event(key(pygame.K_a))
    assert app.state == "boot" and app.girl_id == "deepseek"
    app.state = "boot"
    app.handle_event(key(pygame.K_RETURN))
    app.handle_event(pygame.event.Event(pygame.KEYUP, {"key": pygame.K_RETURN}))
    app.handle_event(key(pygame.K_RETURN))
    assert app.state == "entry"  # 跳过之后新的一次 Enter 正常生效

    # 无头路径沿用原流程。
    assert App(headless=True).state == "title"

    # terminal 标题样式沿用原流程。
    os.environ["REAI_TITLE_STYLE"] = "terminal"
    try:
        fallback = boot_app()
        assert fallback.state == "title"
        fallback.draw()
        assert "codex" in fallback.ui, "终端标题应保留图鉴入口"
    finally:
        os.environ.pop("REAI_TITLE_STYLE", None)

    # 词标缺失时回退原流程，不抛异常。
    old_logo = startup_scene.LOGO_PATH
    startup_scene.LOGO_PATH = Path(tempfile.gettempdir()) / "missing-exoria-logo.png"
    try:
        assert not startup_scene.assets_ready()
        fallback = boot_app()
        assert fallback.state == "title"
        fallback.draw()
        assert "codex" in fallback.ui, "词标缺失回退时仍保留图鉴入口"
    finally:
        startup_scene.LOGO_PATH = old_logo
        startup_scene.reset_cache()

    # 首次欢迎对话仍是正常行为：#307 的词标只负责把玩家交到 title；
    # 全新存档下接着由 #368 的欢迎浮窗接待，而不是直接进入 entry。
    fresh = boot_app(first_run_welcome=True)
    assert fresh.state == "boot" and not fresh.manual.tutorial_prompted
    fresh.update(startup_scene.BOOT_TOTAL + 0.01)
    assert fresh.state == "title" and fresh.tutorial_phase == "welcome"
    assert fresh.manual.tutorial_prompted and fresh.manual.path is None
    fresh.handle_event(key(pygame.K_RETURN))
    assert fresh.state == "title" and fresh.tutorial_phase == "welcome"

    print("STARTUP SCENE OK")


if __name__ == "__main__":
    main()
    pygame.quit()
