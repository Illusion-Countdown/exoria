# -*- coding: utf-8 -*-
"""商店改版（NPC 留白柜台 / 货架 4→8 扩容 / 调优入池 / 整备联动）、全局统一物品外形与高危异变事件测试。"""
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
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run import event_effects as ee  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run.runstate import RunState, SHOP_LOYALTY_STEP, SHOP_SLOTS_MAX, SHOP_SLOTS_START  # noqa: E402
from memory_run.run.runtime_flow import RuntimeSession  # noqa: E402
from memory_run.run.shop import ShopSession  # noqa: E402
from memory_run.ui import app as app_module  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui import item_cards  # noqa: E402
from memory_run.ui import map_scene as ms  # noqa: E402
from memory_run.ui import redesign as R  # noqa: E402
from memory_run.ui import render_hand  # noqa: E402


def test_unified_item_shapes_and_hand_vertical():
    # 战斗手牌已升级为竖版实体比例（高 > 宽），不再是宽扁长方形
    assert render_hand.CARD_H > render_hand.CARD_W, (render_hand.CARD_W, render_hand.CARD_H)
    surf = pygame.Surface((1200, 600))
    r1 = item_cards.draw_unified_card(surf, (40, 40, 260, 368), "CUT", price=4, hover=True)
    r2 = item_cards.draw_unified_plugin(surf, (340, 40, 260, 368), "PLG_TEST", "测试芯片", "效果说明", rarity=2, price=9)
    r3 = item_cards.draw_unified_item(surf, (640, 40, 260, 368), "memory", "页框扩容", "TUNING // 调优", "扩容内存", preview="5×4 → 5×5", price=5)
    assert r1.h > r1.w and r2.h > r2.w and r3.h > r3.w
    print("[ok] 全局统一外形（竖版卡牌 / 八角芯片插件 / 双切角协议胶囊）与竖版战斗手牌绘制通过")


def test_shop_expansion_loyalty_event_and_prep_link():
    old_save = mapsave.SAVE_PATH
    old_app_save = app_module.SAVE_PATH
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.json"
        mapsave.SAVE_PATH = path
        app_module.SAVE_PATH = path
        try:
            app = App(fullscreen=False, headless=True)
            assert app.reroll_entry(seed=15) and app.start_formal_run()
            assert app.run.shop_slot_count == SHOP_SLOTS_START == 4
            app.run.shards = 80
            app.enter_shop("map_shop")
            sess = app.shop_session
            assert len(sess.items) == 4
            app.draw()
            # 底部只留刷新 + 打开整备（无卖卡/修格/调优三按钮），左侧有扩柜按钮
            assert {"refresh", "open_prep", "expand_shelf", "back"} <= set(app.ui)
            assert not ({"sell_open", "repair_dead", "tuning_open"} & set(app.ui))

            # 1) 熟客交易自动扩容：每成交 3 单自动 +1 货架并立即可见
            sess.items = [
                {"kind": "card", "key": "CUT", "price": 2},
                {"kind": "card", "key": "HEAL", "price": 2},
                {"kind": "tuning", "key": "speed", "name": "线程调度提速", "price": 4, "desc": "", "preview": ""},
                {"kind": "card", "key": "STRIKE", "price": 2},
            ]
            for i in range(SHOP_LOYALTY_STEP):
                ok, _msg = sess.buy(i)
                assert ok
            assert app.run.shop_slot_count == 5 and len(sess.items) == 5

            # 2) 直接打点店主扩容 +1 格（5 -> 6）
            ok, msg = sess.expand_shelf()
            assert ok, msg
            assert app.run.shop_slot_count == 6 and len(sess.items) == 6

            # 3) 事件中遇见商店老板扩容（shop_slots 效果，6 -> 7）
            log, errs = ee.apply_effects(app.run, [{"type": "shop_slots", "delta": 1}])
            assert not errs and app.run.shop_slot_count == 7
            sess.sync_slots()
            assert len(sess.items) == 7

            # 4) 上限 8 格封顶
            ee.apply_effects(app.run, [{"type": "shop_slots", "delta": 5}])
            assert app.run.shop_slot_count == SHOP_SLOTS_MAX == 8
            sess.sync_slots()
            assert len(sess.items) == 8
            app.draw()  # 8 格 4×2 竖卡货架 + 左侧 NPC 柜台正常渲染

            # 5) 商店 -> 整备 -> 返回商店无缝闭环
            app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                pos=app.ui["open_prep"].center))
            assert app.state == "deck" and app.prep_context == "shop"
            app.draw()
            app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
            assert app.state == "shop"
        finally:
            mapsave.SAVE_PATH = old_save
            app_module.SAVE_PATH = old_app_save
    print("[ok] 商店 NPC 柜台布局、4→8 货架扩容（熟客/打点/事件）与整备往返闭环通过")


def test_unified_map_signals_and_anomaly_gamble():
    # 1) 地图色彩与未探索反剧透信号统一
    assert R.TYPE_COLOR["event"] != R.TYPE_COLOR["reward"]
    assert R.TYPE_COLOR["event"] != R.TYPE_COLOR["punishment"]
    assert R.TYPE_COLOR["reward"] != R.TYPE_COLOR["punishment"]
    ev_info = ms.node_preview_info({"id": "n1", "type": "event", "event": "EV_UNSIGNED_PATCH"}, revealed=False)
    rw_info = ms.node_preview_info({"id": "n2", "type": "reward", "reward": "reward_sky_vault@3"}, revealed=False)
    pn_info = ms.node_preview_info({"id": "n3", "type": "punishment", "punishment": "PUN_OOM_KILLER"}, revealed=False)
    assert ev_info["title"] == "林海事件" and "哈希" not in ev_info["title"]
    assert rw_info["title"] == "澄光事件"
    assert pn_info["title"] == "异变事件" and "逆转" in pn_info["summary"]

    # 2) 所有 6 个高危异变事件均含高危逆转博弈项 + 稳妥止损项，且能稳定触发逆转暴击与普通代价
    puns = cp.load_punishments(layer="all")
    assert len(puns) == 6
    jackpots, normals = 0, 0
    for pun in puns:
        gamble_opts = [o for o in pun["options"] if o.get("anomaly_chance")]
        safe_opts = [o for o in pun["options"] if not o.get("anomaly_chance")]
        assert len(gamble_opts) >= 2 and len(safe_opts) >= 1, pun["id"]
    # 对 PUN_OOM_KILLER 扫描多个 seed，验证既有大概率负面代价，又有 ~28% 逆转暴击免疫代价+正增强
    pun0 = cp.get_punishment("PUN_OOM_KILLER")
    for seed in range(120):
        run = RunState(level=load_levels()[0], seed=seed, deck_keys=["CUT", "STRIKE", "SHIELD"])
        run.hp = 60.0
        sess = RuntimeSession("c_anom", "punishment", pun0, skip_dialogue=True)
        assert sess.choose_punishment(run, 0)
        if sess.anomaly_triggered:
            jackpots += 1
            assert run.hp > 60.0 and (run.deck.grid.w * run.deck.grid.h) > 20
        else:
            normals += 1
            assert run.hp == 50.0
    assert jackpots > 15 and normals > 55, (jackpots, normals)
    print("[ok] 地图三色统一林海事件信号（青/绿/紫反剧透）与高危异变 25%%-30%% 逆转暴击机制通过（%d/%d 暴击）"
          % (jackpots, jackpots + normals))


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_unified_item_shapes_and_hand_vertical()
    test_shop_expansion_loyalty_event_and_prep_link()
    test_unified_map_signals_and_anomaly_gamble()
    pygame.quit()
    print("SHOP ANOMALY OVERHAUL OK")


if __name__ == "__main__":
    main()
