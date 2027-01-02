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
    assert "archive" in app.ui and "menu" in app.ui
    click(app, app.ui["archive"].center)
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
    # 边缘拖拽回收（星铁货币战争风格）：将仓库第 1 张牌拖至屏幕边缘松手回收
    vault_pos = wh._vault_slots[0][0].center
    wh.click(vault_pos)
    wh.mouse_move((18, 700))
    wh.release((18, 700))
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
    assert len(l2_events) == 6 and all(e.startswith("EV_L2_") for e in l2_events)
    assert len(l2_rewards) == 4 and all(r.startswith("reward_l2_") for r in l2_rewards)
    assert len(l2_puns) == 2 and all(cp.get_punishment(p) is not None for p in l2_puns)
    # 窗口缩放动效推进验证（先设初始态 map，再打开 pause 触发缩放展开）
    wz = WindowZoomer(instant=False, duration=0.2)
    wz.notify("map")
    wz.notify("pause")
    assert wz.active
    wz.update(0.25)
    assert not wz.active
    assert 0.0 < step_progress(0.0, True, 0.09, open_dur=0.18) < 1.0
    print("[ok] 运行层插件钩子实装、第二层专属事件/奖励/惩罚房与窗口缩放动效")


def test_round2_memory_regen_and_tuning():
    from memory_run.run import event_effects as ee, mapsave
    from memory_run.run.runstate import RunState
    from memory_run.run.shop import ShopSession
    # 1. 新开局基础数值：5×4 (20格) 内存 + 9.0s/点 较慢工作内存恢复
    r = RunState(seed=19)
    assert (r.deck.grid.w, r.deck.grid.h) == (5, 4)
    assert abs(float(r.work_regen) - 9.0) < 1e-9
    # 2. _memory_cells 均衡扩容至 7×7 上限，满格后优雅折算不报错
    ok, _msgs = ee.apply_effects(r, [{"type": "memory_cells", "delta": 5}])
    assert ok and (r.deck.grid.w, r.deck.grid.h) == (5, 5)
    for _ in range(8):
        ok, _msgs = ee.apply_effects(r, [{"type": "memory_cells", "delta": 6}])
        assert ok
    assert (r.deck.grid.w, r.deck.grid.h) == (7, 7)
    sh_before = r.shards
    ok, _msgs = ee.apply_effects(r, [{"type": "memory_cells", "delta": 4}])
    assert ok and r.shards == sh_before + 4
    # 3. 商店「系统调优」已并入商店随机商品池，测试通过货架购买 + 存档往返 + 商店直达整备
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=11) and app.start_formal_run()
    app.run.shards = 60
    app.enter_shop("map_shop")
    app.draw()
    assert "open_prep" in app.ui and "expand_shelf" in app.ui
    assert "tuning_open" not in app.ui and "sell_open" not in app.ui and "repair_dead" not in app.ui
    # 把系统调优项放到货架直接购买并验证持久化
    sess = app.shop_session
    sess.items[0] = {"kind": "tuning", "key": "memory", "name": "页框扩容", "price": 5, "desc": "", "preview": ""}
    sess.items[1] = {"kind": "tuning", "key": "max_hp", "name": "进程生命扩容", "price": 4, "desc": "", "preview": ""}
    sess.items[2] = {"kind": "tuning", "key": "work_regen", "name": "总线恢复提速", "price": 5, "desc": "", "preview": ""}
    sess.items[3] = {"kind": "tuning", "key": "write_power", "name": "写入总线超频", "price": 5, "desc": "", "preview": ""}
    app.draw()
    click(app, app.ui[0].center)
    assert (app.run.deck.grid.w, app.run.deck.grid.h) == (5, 5)
    assert app.manual.is_unlocked("MEMORY_EXPANSION")
    click(app, app.ui[1].center)
    assert app.run.max_hp == 96 and app.run.stat_level("max_hp") == 2
    click(app, app.ui[2].center)
    assert app.run.work_regen < 9.0 and app.run.stat_level("work_regen") == 2
    # 满 3 次购买后熟客自动扩容货架：4 -> 5 格
    assert app.run.shop_slot_count == 5 and len(sess.items) == 5
    click(app, app.ui[3].center)
    assert app.run.stat_level("atk") == 2 and app.run.atk_bonus == 4.0
    snap = mapsave.capture_run(app.run)
    r2 = RunState(seed=1, deck_keys=[])
    mapsave.restore_run(r2, snap)
    assert r2.stat_upgrades.get("memory") == 1 and r2.stat_upgrades.get("max_hp") == 1
    assert r2.shop_slot_count == 5 and r2.shop_purchases == 4
    # 4. 从商店点「打开整备界面」进入纯手动拼图整备，再返回商店
    app.draw()
    click(app, app.ui["open_prep"].center)
    assert app.state == "deck" and app.prep_context == "shop"
    app.draw()
    assert "auto" not in app.ui
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert app.state == "shop"
    print("[ok] Round 2：5×4 内存起步、9.0s 工作恢复、商店随机调优池+熟客扩槽、均衡扩容与整备联动")


def test_round3_and_round4_consistency_fixes():
    from memory_run.run.runstate import RunState
    from memory_run.run.shop import ShopSession
    # 1. Battle work_cap 与 max_work_bonus 同源，HUD 显示不失真
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=13) and app.start_formal_run()
    app.run.max_work_bonus = 4
    app.start_battle()
    assert app.battle.work_cap() == max(8, app.battle.deck.grid.free_count()) + 4
    app.draw()
    # 2. 仓库容量上限 4 张 + 随身道具仓（REF/MERGE/REVERT）+ 边缘拖拽红光回收 + ESC 校验
    app.state = "map"
    app.open_map_prep()
    for _ in range(4):
        app.run.deck.add("HEAL", auto=False)
    app.draw()
    wh = app.editor
    assert app.run.deck.vault_limit() == 4 and app.run.deck.vault_full()
    # 4. 仓库上限 4 张 + 随身道具仓按持有个数逐件展示（开局 1 REF + 1 MERGE = 2 件）
    assert len(wh._vault_slots) == 4 and len(wh._item_slots) == 2
    # 满仓时从网格拖牌进仓库被拦截并保持 4/4
    gcard = app.run.deck.grid.all_cards()[0]
    app.run.deck.grid.remove(gcard)
    wh.held = gcard
    wh._origin = "grid"
    wh.release(wh._warehouse_rect.center)
    assert len(app.run.deck.vault) == 4 and gcard.anchor is not None
    # 商店悬浮插件不崩溃（修复 plugin_tooltip_data 传 str 崩溃）
    from memory_run.ui import shopui, boss_intro
    s_test = ShopSession(app.run, map_state=app.map_state, layer="runtime", name="测试黑市")
    plug_offers = app.run.make_shop_plugin_items(count=1, layer="runtime")
    if plug_offers:
        s_test.items[0] = plug_offers[0]
        raw_s = shopui.draw_shop_v2(app.screen, app.run, s_test, mouse=(10, 10))
        shopui.draw_shop_v2(app.screen, app.run, s_test, mouse=raw_s["items"][0].center)
    # 守卫 Boss 出场 Cut-in 正常渲染
    bi = boss_intro.BossIntroOverlay()
    assert bi.start("twin_cat") and bi.active
    bi.update(0.6)
    bi.draw(app.screen)
    bi.skip()
    assert not bi.active
    # 清空网格后按 ESC 不能绕过校验直接回到地图
    for c in list(app.run.deck.grid.all_cards()):
        app.run.deck.grid.remove(c)
        if c not in app.run.deck.vault:
            app.run.deck.vault.append(c)
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    assert app.state == "deck", "空网格按 ESC 必须与点击返回一致被拦截"
    # 3. 商店购买 PLG_SHOP_MEMBER 后，当前货架剩余商品实时重算折后价
    r = RunState(seed=9)
    r.shards = 40
    s = ShopSession(r, layer="runtime")
    s.items = [
        {"kind": "plugin", "id": "PLG_SHOP_MEMBER", "price": 9, "rarity": 2,
         "name": "商店会员", "desc": "打折", "layer": "runtime"},
        {"kind": "card", "key": "OVERDUE", "price": 7},
        None, None,
    ]
    ok, _msg = s.buy(0)
    assert ok and s.items[1]["price"] == 5, s.items[1]
    print("[ok] Round 3 & 4：WORK 上限同源、仓库分页、ESC 统一校验与商店会员实时折价")


def test_round5_battle_keys_and_end_screen():
    # 1. 战斗中 4/5 号键与小键盘 KP4/KP5 可正确选中第 4/5 张手牌
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=17) and app.start_formal_run()
    app.run.hand_limit_bonus = 2
    for k in ("HEAL", "SWEEP", "SLICE", "COMPRESS"):
        app.run.deck.add(k, auto=True)
    app.start_battle()
    app.battle.state = "playing"
    app.battle.intro_t = 0.0
    assert app.battle.hand_limit == 5 and app.battle.hand.total() == 5
    app.battle.on_key(pygame.K_4)
    assert app.battle.selected == 3
    app.battle.on_key(pygame.K_5)
    assert app.battle.selected == 4
    app.battle.on_key(pygame.K_KP4)
    assert app.battle.selected == 3
    # 2. 正式远征结束界面按 ESC 回标题，点「再来一局」正确回到正式入口而非空卡自定义关
    app.end_run(False)
    assert app.state == "end"
    app.draw()
    assert "again" in app.ui and "title" in app.ui
    click(app, app.ui["again"].center)
    assert app.state == "entry", app.state
    app.state = "end"
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    assert app.state == "title"
    # 3. 偶遇事件与奖励房绘制（含悬停与多行收益）不报错
    assert app.reroll_entry(seed=19) and app.start_formal_run()
    ev_cid = next(cid for cid in app.map_state.commits
                  if app.map_state.commit(cid).get("type") == "event")
    rw_cid = next(cid for cid in app.map_state.commits
                  if app.map_state.commit(cid).get("type") == "reward")
    app.map_state.head = ev_cid
    assert app.map_enter_node(ev_cid) and app.state == "runtime_room"
    app.draw()
    app.runtime_session = None
    app.map_state.head = rw_cid
    assert app.map_enter_node(rw_cid) and app.state == "runtime_room"
    app.draw()
    print("[ok] Round 5：4/5 号键选牌、正式远征结束页重开/ESC、事件与奖励房完整绘制")


def test_round6_tutorial_avg_events_and_prep_layout():
    from memory_run.content import content_pools as cp
    from memory_run.run.runtime_flow import RuntimeSession
    # 1. 独立 DeepSeek 新手教学层 3 课全流程（战前对话 → 实战通关 → 战后对话 → 标记通关）
    app = App(fullscreen=False, headless=True)
    app.state = "title"
    app.draw()
    assert "tutorial" in app.ui
    assert app.start_tutorial_stage(0) and app.state == "tutorial_stage"
    app.draw()
    assert app.tutorial_ui.get("box") is not None
    # 跳过前段对话并进第 1 课战斗
    app.ev_tutorial_stage(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {
        "pos": app.tutorial_ui["skip"].center, "button": 1}))
    app.draw()
    go_rect = next(r for k, r in app.tutorial_ui["choices"] if k == "go_battle")
    app.ev_tutorial_stage(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {
        "pos": go_rect.center, "button": 1}))
    assert app.state == "battle" and app.tutorial_mode and app.tutorial_hud_tip()
    app.draw()
    # 模拟第 1 课通关 → 进入战后 DeepSeek 表扬对话
    app.battle.state = "clear"
    app.battle.result = {"cleared": True}
    app.battle.finished = True
    app.on_battle_finished()
    assert app.state == "tutorial_stage" and app.tutorial_phase == "post"
    # 跳至第 3 课通关验证 tutorial_done 落标
    app.start_tutorial_stage(2)
    app._start_tutorial_lesson_battle()
    app.battle.state = "clear"
    app.battle.result = {"cleared": True}
    app.battle.finished = True
    app.on_battle_finished()
    assert app.manual.tutorial_done
    app.leave_tutorial_stage(to_entry=False)
    assert app.state == "title" and not app.tutorial_mode

    # 2. 事件 AVG 对话先行 → 逐句推进 / 跳过 → 展开 3 张选项卡 → 重看对话
    assert app.reroll_entry(seed=11) and app.start_formal_run()
    sess = RuntimeSession("c01", "event", cp.get_event("EV_LOH_PINNED"), skip_dialogue=False)
    app.runtime_session = sess
    app.state = "runtime_room"
    assert not sess.dialogue_done and sess.dialogue_idx == 0
    app.draw()
    assert app.ui.get("dialogue_next") is not None and app.ui.get("dialogue_skip") is not None
    assert not app.ui.get("options")
    app.ev_runtime_room(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_SPACE}))
    assert sess.dialogue_idx == 1
    click(app, app.ui["dialogue_skip"].center)
    assert sess.dialogue_done
    app.draw()
    assert len(app.ui["options"]) == 3 and app.ui.get("dialogue_replay") is not None
    click(app, app.ui["dialogue_replay"].center)
    assert not sess.dialogue_done and sess.dialogue_idx == 0

    # 3. 新版整备三栏布局（右栏行动坞 + 实时属性）与热区校验
    app.runtime_session = None
    app.state = "map"
    app.open_map_prep()
    app.draw()
    # 返回按钮位于左下角（与地图左下角「整备」同位），修复/合成位于内存网格正下方
    assert app.ui["back"].x < app.editor._char_rect.x
    assert app.ui["merge"].x < app.editor._char_rect.x
    assert app.ui["repair"].x < app.editor._char_rect.x
    print("[ok] Round 6：DeepSeek 独立新手教学层、事件 AVG 对话→选项切换与三栏整备重排")


def test_round7_event_choice_bars_and_hover_previews():
    from memory_run.content import content_pools as cp
    from memory_run.run.runtime_flow import RuntimeSession
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=23) and app.start_formal_run()
    # 1. 卡牌事件（单人）：紧凑居中横向决策条 + 卡牌悬停预览子块
    s_card = RuntimeSession("c01", "event", cp.get_event("EV_GC_EVE"), skip_dialogue=True)
    app.runtime_session = s_card
    app.state = "runtime_room"
    app.draw()
    assert len(app.ui["options"]) == 3
    assert all(r.h <= 190 and r.w >= 1000 for r in app.ui["options"])
    chips = app.ui.get("preview_chips") or []
    assert chips and any(tip["tag"].startswith("CARD") for _, tip in chips)
    app._mouse_pos = lambda: chips[0][0].center
    app.draw()
    # 2. 插件事件（带 NPC 立绘）：插件悬停预览子块 + 居中对称决策条
    s_plg = RuntimeSession("c02", "event", cp.get_event("EV_LOH_PINNED"), skip_dialogue=True)
    app.runtime_session = s_plg
    app._mouse_pos = lambda: (0, 0)
    app.draw()
    chips2 = app.ui.get("preview_chips") or []
    assert chips2 and any(tip["tag"].startswith("PLUGIN") for _, tip in chips2)
    # 居中检查（含 NPC 时选项条严格水平居中于 2560 逻辑画布）
    assert abs(app.ui["options"][0].centerx - 1280) <= 2
    app._mouse_pos = lambda: chips2[0][0].center
    app.draw()
    # 3. 正式入口去除种子显示与重掷按钮，每开新局自动随机新种子
    assert app.open_entry()
    app.draw()
    assert "reroll" not in app.ui and "enter" in app.ui
    assert app.start_formal_run()
    s1 = app.run.seed
    assert app.start_formal_run()
    s2 = app.run.seed
    assert s1 != s2, (s1, s2)
    # 4. 节点事件按地图位置深度动态缩放收益与稀有度档位（早段 vs 后段/二层）
    from memory_run.run.node_scaling import scale_node_content, weighted_card_pick
    from memory_run.core.cards import CARD_DEFS
    base_ev = cp.get_event("EV_RETRY_THIRTEEN")
    early = scale_node_content(base_ev, "event",
                               commit={"id": "c01", "rank": 2, "segment": 1},
                               layer="runtime", seed=101)
    late_l2 = scale_node_content(base_ev, "event",
                                 commit={"id": "c13", "rank": 13, "segment": 3},
                                 layer="application", seed=101)
    sh_early = early["options"][1]["gain"][0]["delta"]
    sh_late = late_l2["options"][1]["gain"][0]["delta"]
    assert sh_late > sh_early, (sh_early, sh_late)
    assert late_l2["_rarity_tier"] > early["_rarity_tier"]
    assert late_l2["options"][1]["gain"][1].get("rarity_tier") == 4
    # 验证高稀有度档位抽卡确实明显偏向高稀有度（200 次独立单抽统计）
    app.run.rng.seed(99)
    all_keys = list(CARD_DEFS.keys())
    low_draws = [int(CARD_DEFS[weighted_card_pick(app.run, all_keys, 1, rarity_tier=1)[0]].get("rarity", 0))
                 for _ in range(200)]
    high_draws = [int(CARD_DEFS[weighted_card_pick(app.run, all_keys, 1, rarity_tier=4)[0]].get("rarity", 0))
                  for _ in range(200)]
    assert sum(high_draws) > sum(low_draws), (sum(low_draws), sum(high_draws))
    print("[ok] Round 7：事件居中紧凑决策条、悬停预览、自动随机种子与节点事件随位置动态缩放/稀有度权重")


def test_prep_interruptions_and_shop_return():
    from memory_run.content.plugin_pool import load_plugins
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=5) and app.start_formal_run()
    app.run.plugins = ["PLG_STATIC_INLINE"]
    app.open_map_prep()
    app.draw()
    wh = app.editor
    for plugin in load_plugins():
        pid = plugin["id"]
        assert wh._plugin_sell_price(pid) == 3 + 2 * plugin["rarity"]
        assert wh._catalog_by_id()[pid]["name"] == plugin["name"]
    slot = wh._plugin_slots[0][0].center
    wh.click(slot)
    app.open_manual()
    app.close_manual()
    assert not app._deck_holding() and app.run.plugins == ["PLG_STATIC_INLINE"]
    wh.click(slot)
    key(app, pygame.K_s)
    assert app.state == "shop" and wh.held_plugin is None
    assert mapsave.capture_run(app.run)["plugins"] == ["PLG_STATIC_INLINE"]
    app.draw()
    click(app, app.ui["open_prep"].center)
    assert app.state == "deck" and app.prep_context == "shop"
    for expected in ("shop", "deck", "map"):
        key(app, pygame.K_ESCAPE)
        assert app.state == expected, (expected, app.state)


def main():
    test_prep_interruptions_and_shop_return()
    test_manual_progressive_unlock_and_persistence()
    test_warehouse_sell_and_5card_fan_hand()
    test_plugin_run_hooks_and_layer2_content()
    test_round2_memory_regen_and_tuning()
    test_round3_and_round4_consistency_fixes()
    test_round5_battle_keys_and_end_screen()
    test_round6_tutorial_avg_events_and_prep_layout()
    test_round7_event_choice_bars_and_hover_previews()
    pygame.quit()
    print("OVERHAUL REGRESSION OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
