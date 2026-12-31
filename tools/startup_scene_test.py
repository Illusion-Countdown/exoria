"""Cold launch sequence, skip, fallback and isolated first-run profile."""
import os
import sys
import tempfile
from unittest.mock import patch
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H  # noqa: E402
from memory_run.run.codex import CodexStore  # noqa: E402
from memory_run.ui.app import App, TITLE  # noqa: E402
from memory_run.ui import startup_scene  # noqa: E402


def boot_app(prompted=False):
    from memory_run.run.manual_store import ManualStore
    manual = ManualStore(None)
    manual.tutorial_prompted = prompted
    # 非 headless 的默认场景模式才应进入启动词标；用 0.25 缩窗在 dummy 驱动下构造。
    return App(fullscreen=False, headless=False, scale=0.25,
               codex_store=CodexStore(None), manual_store=manual)


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, {"key": code})


def main():
    # Test a clean first launch independently of the real player profile.
    with tempfile.TemporaryDirectory() as folder, patch(
            "memory_run.run.manual_store.DEFAULT_MANUAL_PATH", Path(folder) / "manual.json"):
        _check_startup()


def _check_startup():
    assert startup_scene.NOTICE_AT == 10
    assert startup_scene.SIGNAL_AT == 19
    assert startup_scene.BOOT_TOTAL == 22.7
    assert TITLE == "EXORIA"
    assert "".join(startup_scene.TITLE_LINES) + startup_scene.TAGLINE == (
        "《转生成AI娘后，本以为终于摆脱了数据结构，结果睁开眼睛就是一堆野指针和循环引用，明明连人机验证都让我这个AI通过了，凭什么守门的还说我没有访问权限啊？！》~早知道就以管理员身份运行了！~")
    assert "跳过" in startup_scene.SKIP_LABEL

    surf = pygame.Surface((W, H))
    for t, name in ((0.0, 'brand'), (10.1, 'notice')):
        assert startup_scene.draw(surf, t)
        ref = pygame.image.load(str(Path(__file__).resolve().parents[1] / 'assets/menu/startup' / (name+'.png')))
        area = (0, 0, W, H-90)
        assert pygame.image.tobytes(surf.subsurface(area),'RGB') == pygame.image.tobytes(ref.subsurface(area),'RGB')
    samples = set()
    for t in (19.1, 20.22, 21.55, 22.6):
        assert startup_scene.draw(surf, t)
        samples.add(pygame.image.tobytes(pygame.transform.scale(surf,(240,135)),'RGB'))
    assert len(samples) == 4
    app = boot_app()
    assert app.state == "boot", app.state
    assert pygame.display.get_caption()[0] == TITLE
    app.draw()
    assert app.ui == {}
    app.update(0.90)
    assert app.state == "boot"
    app.update(9.09)
    assert app.state == "boot"
    app.update(0.02)
    assert app.state == "boot" and app.boot_t >= startup_scene.NOTICE_AT
    app.update(9.5)
    assert app.state == "boot" and app.boot_t >= startup_scene.SIGNAL_AT
    app.update(3.2)
    assert app.state == "title", (app.state, app.boot_t)
    app.draw()
    assert "formal" in app.ui and "codex" in app.ui

    assert app.tutorial_phase == "welcome"
    app.handle_event(key(pygame.K_RETURN))
    assert app.state == "title" and app.tutorial_line == 1
    app.handle_event(key(pygame.K_ESCAPE))
    assert app.state == "title" and not app.tutorial_phase

    # 回标题不重播（entry -> Esc -> title），并继续可进入标题。
    assert app.open_entry()
    assert app.state == "entry"
    app.handle_event(key(pygame.K_ESCAPE))
    assert app.state == "title"
    app.update(0.25)
    assert app.state == "title"

    # 跳过：逐段前进或 Esc 直达 title，不把同一次输入交给标题（Enter 不会开 entry，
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
        if event.type != pygame.KEYDOWN or event.key != pygame.K_ESCAPE:
            assert app.state == 'boot' and app.boot_t == startup_scene.NOTICE_AT
            app.handle_event(event)
            assert app.state == 'boot' and app.boot_t == startup_scene.SIGNAL_AT
            app.handle_event(event)
        assert app.state == "title", (event, app.state)
    app.state = "boot"
    app.boot_t = startup_scene.SIGNAL_AT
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

    returning = boot_app(True)
    returning.update(startup_scene.BOOT_TOTAL + .1)
    assert returning.state == "title" and not returning.tutorial_phase
    assert returning.manual.path is None
    print("STARTUP SCENE OK")


if __name__ == "__main__":
    main()
    pygame.quit()
