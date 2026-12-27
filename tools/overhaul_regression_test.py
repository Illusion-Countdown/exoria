# -*- coding: utf-8 -*-
"""综合升级回归测试：教学手册按遇收录、全场景暂停、整备卖卡/旋转、弧形手牌(1-5张)、
运行层插件钩子、二层奖励/事件/惩罚房与窗口缩放动效。"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.content import expanded_maps  # noqa: E402
from memory_run.run import event_effects as ee  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.manual_store import ManualStore  # noqa: E402
from memory_run.run.mapstate import MapState  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui import manual_ui  # noqa: E402
from memory_run.ui.window_fx import WindowZoomer, step_progress  # noqa: E402


def click(app, pos, button=1):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": button}))


def release(app, pos, button=1):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": pos, "button": button}))


def key(app, code):
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": code}))


def test_manual_progressive_unlock_and_persistence():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "manual.json"
        store = ManualStore(path)
        assert len(store) == 0 and store.unlocked_entries() == []
        assert store.unlock("MAP_GIT_NAV") is True
        assert store.unlock("MAP_GIT_NAV") is False
        assert store.is_unread("MAP_GIT_NAV") is True
        assert [e.id for e in store.unlocked_entries()] == ["MAP_GIT_NAV"]
        store.mark_read("MAP_GIT_NAV")
        assert store.is_unread("MAP_GIT_NAV") is False
        reloaded = ManualStore(path)
        assert [e.id for e in reloaded.unlocked_entries()] == ["MAP_GIT_NAV"]
        assert reloaded.is_unread("MAP_GIT_NAV") is False

    app = App(fullscreen=False, headless=True)
    assert len(app.manual) == 0, "未进入玩法前不提前收录任何词条"
    assert app.reroll_entry(seed=3) and app.start_formal_run()
    assert app.manual.is_unlocked("MAP_GIT_NAV")
    assert not app.manual.is_unlocked("APP_LAYER"), "未进入第二层前不得剧透应用层词条"
    # 打开地图整备后收录整备词条
    app.draw()
    click(app, app.ui["map_prep"].center)
    assert app.state == "deck" and app.manual.is_unlocked("DECK_LOADOUT")
    # 暂停菜单 -> 打开教学手册 -> 返回暂停 -> 返回整备
    app.draw()
    assert "global_pause" in app.ui
    click(app, app.ui["global_pause"].center)
    assert app.state == "pause" and app.pause_from == "deck"
    app.draw()
    assert "manual" in app.ui and "menu" in app.ui
    click(app, app.ui["manual"].center)
    assert app.state == "manual"
    app.draw()
    assert app.ui.get("close") is not None and len(app.ui.get("rows") or []) >= 2
    click(app, app.ui["close"].center)
    assert app.state == "pause"
    app.draw()
    click(app, app.ui["resume"].center)
    assert app.state == "deck"
    # 从暂停菜单保存并返回主菜单
    old_save = mapsave.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        mapsave.SAVE_PATH = Path(folder) / "run.json"
        app.draw()
        click(app, app.ui["global_pause"].center)
        app.draw()
        click(app, app.ui["menu"].center)
        assert app.state == "title"
        assert mapsave.SAVE_PATH.exists(), "返回主菜单应自动保存当前远征进度"
    mapsave.SAVE_PATH = old_save
    print("[ok] 渐进式教学手册按遇收录、持久化、全场景暂停与保存返回主菜单")


def test_warehouse_sell_and_5card_fan_hand():
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=5) and app.start_formal_run()
    app.run.deck.add("HEAL", auto=False)
    app.draw()
    click(app, app.ui["map_prep"].center)
    assert app.state == "deck"
    app.draw()
    wh = app.editor
    before_n = len(app.run.deck.cards)
    before_sh = app.run.shards
    click(app, wh._sell_rect.center)
    assert len(app.run.deck.cards) == before_n - 1
    assert app.run.shards > before_sh
    # 5 张手牌弧形叠放渲染与命中测试 + 战斗暂停按钮
    app.run.hand_limit_bonus = 2
    for k in ("HEAL", "SWEEP", "SLICE", "COMPRESS"):
        app.run.deck.add(k, auto=True)
    app.new_run(app.levels[0], [c.key for c in app.run.deck.cards])
    app.run.hand_limit_bonus = 2
    app.start_battle()
    assert app.battle.hand_limit == 5
    app.draw()
    assert len(app.renderer.hand_rects) == 5, "5 张手牌必须全部绘制并注册命中区"
    assert getattr(app.renderer, "pause_rect", None) is not None
    click(app, app.renderer.pause_rect.center)
    assert app.state == "pause" and app.pause_from == "battle"
    print("[ok] 整备卖卡、5 张弧形叠放手牌渲染与战斗右上角暂停按钮")


def test_plugin_run_hooks_and_layer2_content():
    # 验证运行层插件钩子在真实流程中触发（离线同步回血、清场返现、事件回执、新层复利）
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=7) and app.start_formal_run()
    assert pr.install_plugin(app.run, "PLG_OFFLINE_SYNC")["ok"]
    assert pr.install_plugin(app.run, "PLG_CLEAR_REBATE")["ok"]
    assert pr.install_plugin(app.run, "PLG_COMPOUND_INTEREST")["ok"]
    app.run.hp = 50
    app.run.shards = 20
    # 模拟一场战斗胜利结算
    battle_cid = next(cid for cid in app.map_state.reachable()
                      if app.map_state.commit(cid)["type"] == "battle")
    assert app.map_enter_node(battle_cid) and app.state == "battle"
    app.battle.hp = 50.0
    app.battle.result = {"cleared": True, "objective_mode": "ANNIHILATE", "hp_spent": 10.0}
    app.battle.finished = True
    app.on_battle_finished()
    assert app.run.hp >= 54, ("PLG_OFFLINE_SYNC 应在战后回复 4 HP", app.run.hp)
    assert app.run.shards >= 21, ("PLG_CLEAR_REBATE 应在战后返现碎片", app.run.shards)
    # 切入第二层触发 PLG_COMPOUND_INTEREST（10% 复利）并解锁 APP_LAYER 手册
    sh_before = app.run.shards
    assert app._start_next_formal_layer()
    assert app.run.shards == sh_before + (sh_before // 10)
    assert app.manual.is_unlocked("APP_LAYER")
    # 第二层地图配额：含惩罚房、二层专属事件池、二层 8 奖励中2后2
    l2_map = expanded_maps.generate(42, "application")
    l2_events = [c["event"] for c in l2_map["commits"] if c["type"] == "event"]
    l2_rewards = [c["reward"] for c in l2_map["commits"] if c["type"] == "reward"]
    l2_puns = [c["punishment"] for c in l2_map["commits"] if c["type"] == "punishment"]
    assert len(l2_events) == 7 and all(e.startswith("EV_L2_") for e in l2_events)
    assert len(l2_rewards) == 4 and all(r.startswith("reward_l2_") for r in l2_rewards)
    assert len(l2_puns) == 2 and all(cp.get_punishment(p) is not None for p in l2_puns)
    # 窗口缩放动效推进验证
    wz = WindowZoomer(instant=False, duration=0.2)
    wz.notify("pause")
    assert wz.active
    wz.update(0.25)
    assert not wz.active
    assert 0.0 < step_progress(0.0, True, 0.09, open_dur=0.18) < 1.0
    print("[ok] 运行层插件钩子实装、第二层专属事件/奖励/惩罚房与窗口缩放动效")


def main():
    test_manual_progressive_unlock_and_persistence()
    test_warehouse_sell_and_5card_fan_hand()
    test_plugin_run_hooks_and_layer2_content()
    pygame.quit()
    print("OVERHAUL REGRESSION OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
