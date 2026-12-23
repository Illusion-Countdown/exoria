# -*- coding: utf-8 -*-
"""插件背包回归：2 格上限、存包/装回、停用、套装、存档与整备 UI。"""
import copy
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.mapsave import capture_run, restore_run  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402

INSTALLED = ["PLG_STATIC_INLINE", "PLG_OPTIMIZER",
             "PLG_MEM_DEFRAG", "PLG_CACHE_WARMUP"]


def _new_run(seed=123):
    return RunState(seed=seed, level={"code": "test_room"},
                    deck_keys=["CUT"])


def _click(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                        pos=pos))


def test_roundtrip_and_effects():
    run = _new_run()
    assert pr.install_plugin(run, "PLG_STATIC_INLINE")["ok"]
    assert pr.stat_total(run, "write_damage", 10) == 15.0

    assert pr.store_plugin_in_backpack(run, "PLG_STATIC_INLINE")["ok"]
    assert run.plugins == []
    assert run.plugin_backpack == ["PLG_STATIC_INLINE"]
    assert pr.stat_total(run, "write_damage", 10) == 10.0

    entry = pr.resolved_backpack_plugins(run)[0]
    assert entry["stored"] and entry["triggers"] == []
    assert entry["name"] == "静态内联"

    # 同一 ID 在背包中时不能再获得/装入；候选池排除，固定授予也会拒绝。
    assert not pr.install_plugin(run, "PLG_STATIC_INLINE")["ok"]
    assert "PLG_STATIC_INLINE" not in pr.available_plugin_ids(run)
    grant = pr.grant_plugin(run, pool=["PLG_STATIC_INLINE"])
    assert not grant["ok"] and "没有可获得的插件" in grant["reason"]

    assert pr.restore_plugin_from_backpack(run, "PLG_STATIC_INLINE")["ok"]
    assert run.plugins == ["PLG_STATIC_INLINE"]
    assert run.plugin_backpack == []
    assert pr.stat_total(run, "write_damage", 10) == 15.0
    assert not pr.store_plugin_in_backpack(run, "PLG_NOT_INSTALLED")["ok"]


def test_capacity_and_battle_limits():
    run = _new_run()
    for pid in INSTALLED:
        assert pr.install_plugin(run, pid)["ok"]
    for pid in ("PLG_OPTIMIZER", "PLG_STATIC_INLINE"):
        assert pr.store_plugin_in_backpack(run, pid)["ok"]
    assert run.plugins == ["PLG_MEM_DEFRAG", "PLG_CACHE_WARMUP"]
    assert len(run.plugin_backpack) == 2

    full = pr.store_plugin_in_backpack(run, "PLG_MEM_DEFRAG")
    assert not full["ok"] and "背包已满" in full["reason"]

    # 填满插件架后，背包中的插件不能装回；扩容后才行。
    assert pr.install_plugin(run, "PLG_OFFLINE_SYNC")["ok"]
    assert pr.install_plugin(run, "PLG_RECEIPT")["ok"]
    before_plugins = list(run.plugins)
    before_bag = list(run.plugin_backpack)
    denied = pr.restore_plugin_from_backpack(run, before_bag[0])
    assert not denied["ok"] and "插件名额已满" in denied["reason"]
    assert run.plugins == before_plugins and run.plugin_backpack == before_bag

    pr.begin_battle(run)
    assert not pr.store_plugin_in_backpack(run, "PLG_RECEIPT")["ok"]
    assert not pr.restore_plugin_from_backpack(run, before_bag[0])["ok"]
    pr.end_battle(run)

    assert pr.expand_plugin_capacity(run, 1)["ok"]
    restored = pr.restore_plugin_from_backpack(run, before_bag[0])
    assert restored["ok"] and restored["restored"] == before_bag[0]
    assert len(run.plugins) == 5 and len(run.plugin_backpack) == 1


def test_set_synthesis_on_restore():
    run = _new_run()
    assert pr.install_plugin(run, "PLG_INLINE_CACHE")["ok"]
    assert pr.install_plugin(run, "PLG_REDUNDANT_COPY")["ok"]
    assert pr.store_plugin_in_backpack(run, "PLG_REDUNDANT_COPY")["ok"]
    assert pr.install_plugin(run, "PLG_PARITY_BIT")["ok"]
    assert run.plugins == ["PLG_INLINE_CACHE", "PLG_PARITY_BIT"]
    assert run.plugin_backpack == ["PLG_REDUNDANT_COPY"]

    result = pr.restore_plugin_from_backpack(run, "PLG_REDUNDANT_COPY")
    assert result["ok"] and result["synthesized"] == "SET_DAEMON"
    assert run.plugins == ["PLG_DAEMON"]
    assert run.plugin_backpack == []
    assert run.plugin_state["completed_sets"] == ["SET_DAEMON"]


def test_save_restore():
    run = _new_run(seed=7)
    for pid in INSTALLED:
        assert pr.install_plugin(run, pid)["ok"]
    assert pr.store_plugin_in_backpack(run, "PLG_OPTIMIZER")["ok"]
    assert pr.store_plugin_in_backpack(run, "PLG_STATIC_INLINE")["ok"]
    snap = json.loads(json.dumps(capture_run(run)))
    assert snap["plugin_backpack"] == ["PLG_OPTIMIZER", "PLG_STATIC_INLINE"]

    restored = _new_run()
    restore_run(restored, snap)
    assert restored.plugins == run.plugins
    assert restored.plugin_backpack == run.plugin_backpack

    # 旧存档没有该字段时按空背包恢复，不能残留旧数据。
    legacy = copy.deepcopy(snap)
    legacy.pop("plugin_backpack")
    restored.plugin_backpack = ["PLG_STALE"]
    restore_run(restored, legacy)
    assert restored.plugin_backpack == []


def test_ui_store_restore_and_cap():
    app = App(fullscreen=False, headless=True)
    try:
        assert app.reroll_entry(seed=1)
        assert app.start_formal_run()
        run = app.run
        for pid in INSTALLED:
            assert pr.install_plugin(run, pid)["ok"]
        app.open_prep("initial", "插件背包测试")
        app.draw()
        app.update(1.6)
        app.draw()
        editor = app.editor
        assert len(editor.plugin_rects) == 4
        assert editor.backpack_rects == []

        # 点击插件架卡片：存入背包，立即停用并从架上移除。
        first_pid = editor.plugin_rects[0][1]
        _click(app, editor.plugin_rects[0][0].center)
        assert run.plugin_backpack == [first_pid]
        assert "已存入背包" in editor.msg
        app.draw()
        editor = app.editor
        assert len(editor.backpack_rects) == 1
        assert editor.plugin_backpack_entries()[0]["id"] == first_pid

        # 存满 2 格后，第三张存入失败。
        second_pid = editor.plugin_rects[0][1]
        _click(app, editor.plugin_rects[0][0].center)
        assert len(run.plugin_backpack) == 2
        app.draw()
        editor = app.editor
        third_pid = editor.plugin_rects[0][1]
        _click(app, editor.plugin_rects[0][0].center)
        assert len(run.plugin_backpack) == 2
        assert third_pid not in run.plugin_backpack
        assert "背包已满" in editor.msg

        # 点击背包卡装回插件架。
        app.draw()
        editor = app.editor
        bag_pid = editor.backpack_rects[0][1]
        _click(app, editor.backpack_rects[0][0].center)
        assert bag_pid in run.plugins
        assert len(run.plugin_backpack) == 1
        assert "已装回插件架" in editor.msg
        app.draw()
        assert len(app.editor.backpack_rects) == 1
    finally:
        pygame.quit()


def main():
    test_roundtrip_and_effects()
    test_capacity_and_battle_limits()
    test_set_synthesis_on_restore()
    test_save_restore()
    test_ui_store_restore_and_cap()
    print("PLUGIN BACKPACK OK")


if __name__ == "__main__":
    main()
