# -*- coding: utf-8 -*-
"""正式地图 → 整备入口 → 插件架显示 → 返回地图的交互回归。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.ui.app import App  # noqa: E402


def click(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                        pos=pos))


def key(app, code):
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code))


def main():
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    assert app.state == "map" and app.map_state is not None
    app.update(0.05)
    app.draw()
    assert "map_prep" in app.ui, "正式地图缺少整备入口"
    prep_rect = app.ui["map_prep"]
    scene = app.map_scene
    state = app.map_state
    run = app.run
    head = state.head
    assert not run.plugins

    # 鼠标点击地图上的「整备」→ 进入整备，地图/运行状态原样保留
    click(app, prep_rect.center)
    assert app.state == "deck", "点击地图整备按钮没有打开整备界面"
    assert app.prep_context == "map"
    assert app.map_state is state and app.run is run and app.map_scene is scene
    assert state.head == head and app.battle is None
    assert app.editor.start_label == "返回地图"
    assert "正式远征" in app.editor.context_text
    assert app.editor.plugin_entries() == []
    app.update(1.5)
    app.draw()
    for k in ("start", "auto", "repair", "shop", "back"):
        assert k in app.editor.buttons, "整备缺少按钮 %s" % k

    # ESC 返回地图，不进入战斗、不改 HEAD
    key(app, pygame.K_ESCAPE)
    assert app.state == "map" and app.prep_context == "initial"
    assert state.head == head and app.battle is None

    # 地图上只有「整备」按钮入口，不再绑定 B 键
    key(app, pygame.K_b)
    assert app.state == "map" and app.prep_context == "initial"
    click(app, prep_rect.center)
    assert app.state == "deck" and app.prep_context == "map"

    # 装入插件：整备右侧插件架应能读到顺序、名称、说明
    installed = ["PLG_STATIC_INLINE", "PLG_OPTIMIZER",
                 "PLG_MEM_DEFRAG", "PLG_CACHE_WARMUP"]
    for i, pid in enumerate(installed):
        result = pr.install_plugin(app.run, pid)
        assert result.get("ok"), result
        assert len(app.run.plugins) == i + 1
    entries = app.editor.plugin_entries()
    assert [e["id"] for e in entries] == installed
    assert [e["name"] for e in entries] == [
        "静态内联", "编译器优化", "内存整理", "缓存预热"]
    assert all(e["desc"] for e in entries)
    app.update(0.05)
    app.draw()
    assert "start" in app.editor.buttons

    # 整备里的商店往返不应丢掉整备来源
    click(app, app.editor.buttons["shop"].center)
    assert app.state == "shop" and app.shop_from == "deck"
    key(app, pygame.K_ESCAPE)
    assert app.state == "deck" and app.prep_context == "map"

    # 点「返回地图」：回到同一地图状态；插件保留，不进战斗
    app.update(0.05)
    app.draw()
    click(app, app.editor.buttons["start"].center)
    assert app.state == "map" and app.prep_context == "initial"
    assert state.head == head and app.battle is None
    assert app.run.plugins == installed
    app.draw()
    assert "map_prep" in app.ui

    # 老流程的「初始整备」仍保留原来的开始战斗语义与按钮名
    app2 = App(fullscreen=False, headless=True)
    app2.run = run
    app2.open_prep("initial", "旧初始整备")
    assert app2.editor.start_label == "开始战斗"
    assert app2.prep_context == "initial" and app2.state == "deck"

    print("FORMAL PREP ENTRY OK")
    pygame.quit()


if __name__ == "__main__":
    main()
