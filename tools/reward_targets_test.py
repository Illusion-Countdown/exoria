# -*- coding: utf-8 -*-
"""#351 第一层奖励关规则收尾回归：背包扩容、自选目标原子接口与升级牌联动。"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.content import content_pools as cp
from memory_run.content.card_defs import card_effective_work
from memory_run.content.level_schema import load_levels
from memory_run.run import event_effects as ee
from memory_run.run import plugin_runtime as pr
from memory_run.run import reward_targets as rt
from memory_run.run.runstate import RunState, DEFAULT_DECK
from memory_run.run.runtime_flow import RuntimeSession
from memory_run.ui.battle_factory import create_battle


def _run(seed=17, deck_keys=None):
    return RunState(seed=seed, deck_keys=list(DEFAULT_DECK if deck_keys is None else deck_keys))


def test_backpack_capacity_battle_and_quality():
    levels = load_levels()
    r0 = RunState(level=levels[0], seed=5, deck_keys=["CUT", "CUT", "SWEEP", "ECC", "STRIKE"])
    r0.deck.grid.dead.add((4, 4))
    q0 = r0.quality(work_used=4.0)
    b0 = create_battle(r0)
    assert b0.hand_limit == 3

    r1 = RunState(level=levels[0], seed=5, deck_keys=["CUT", "CUT", "SWEEP", "ECC", "STRIKE"])
    r1.deck.grid.dead.add((4, 4))
    assert ee.apply_effects(r1, [{"type": "backpack_capacity", "delta": 2}])[1] == []
    assert r1.backpack_capacity == 2
    assert r1.quality(work_used=4.0) > q0, (q0, r1.quality(work_used=4.0))
    b1 = create_battle(r1)
    assert b1.hand_limit == 4 and len(b1.hand.slots) == 4

    # 多次扩容上限 +2 槽（总 5 槽）
    assert ee.apply_effects(r1, [{"type": "backpack_capacity", "delta": 6}])[1] == []
    b2 = create_battle(r1)
    assert b2.hand_limit == 5
    print("[ok] backpack_capacity 实装：每 +2 格提供 +1 手牌上限（上限 5 槽）与外置画质缓存")


def test_prepare_pure_and_all_five_target_types():
    # 1. card_draft（含 upgraded=True 与 rarity=2）+ 预览不推进 run.rng
    r = _run(seed=21)
    reward = cp.get_reward("reward_final_throne@3")  # pick=2: opt_2 镜像抽取(upgraded) + opt_3 双卡减费
    session = RuntimeSession("c9", "reward", reward)
    session.toggle_reward(1)  # opt_2: card_draft upgraded
    session.toggle_reward(2)  # opt_3: card_work_discount count=2 show=4
    rng_before = r.rng.getstate()
    plan1 = rt.prepare(r, session)
    plan2 = rt.prepare(r, session)
    assert r.rng.getstate() == rng_before, "prepare 不得推进 run.rng"
    assert plan1 == plan2, "重复预览应返回一致候选"
    assert len(plan1["groups"]) == 2
    g_draft, g_disc = plan1["groups"]
    assert g_draft["source"] == ("opt_2", 0) and g_draft["count"] == 1
    assert g_disc["source"] == ("opt_3", 0) and g_disc["count"] == 2
    assert all(item.get("card_key") and item.get("lines") for item in g_draft["items"])
    assert all(item["id"].startswith("uid:") for item in g_disc["items"])

    pick_draft = [g_draft["items"][0]["id"]]
    pick_disc = [g_disc["items"][0]["id"], g_disc["items"][1]["id"]]
    res = rt.commit(r, session, plan1, [pick_draft, pick_disc])
    assert res["ok"] is True and res["picked"] == ["opt_2", "opt_3"], res
    # 新抽的牌是升级形态 ++
    added = r.deck.cards[-1]
    assert added.key == pick_draft[0] and added.up is True
    # 选中的 2 张旧牌精确减费 1
    uid_set = {int(tok.split(":")[1]) for tok in pick_disc}
    assert {c.uid for c in r.deck.cards if c.work_discount == 1} == uid_set

    # 2. 过期 plan 拒绝并返回 stale=True
    stale_res = rt.commit(r, session, plan1, [pick_draft, pick_disc])
    assert stale_res["ok"] is False and stale_res.get("stale") is True

    # 3. upgrade_card 自选目标 + 与统一 ++ 升级牌联动（含同名实例 uid 区分）
    r2 = _run(seed=33, deck_keys=["CUT", "CUT", "ECC"])
    rew_up = cp.get_reward("reward_heaven_forge@2")  # pick=2: opt_3 compile upgrade + opt_4 work_cap
    sess2 = RuntimeSession("c6", "reward", rew_up)
    sess2.toggle_reward(2)  # upgrade_card
    sess2.toggle_reward(3)  # work_cap +2
    plan_up = rt.prepare(r2, sess2)
    assert len(plan_up["groups"]) == 1
    g_up = plan_up["groups"][0]
    assert g_up["source"] == ("opt_3", 0) and len(g_up["items"]) == 3
    # 两张同名 CUT 必须通过 #1 / #2 与不同 uid 区分
    cut_items = [it for it in g_up["items"] if it["card_key"] == "CUT"]
    assert len(cut_items) == 2 and cut_items[0]["id"] != cut_items[1]["id"]
    assert "#1" in cut_items[0]["name"] and "#2" in cut_items[1]["name"]
    # 选择第 2 张 CUT 升级，同时领取 work_cap +2
    res2 = rt.commit(r2, sess2, plan_up, [[cut_items[1]["id"]]])
    assert res2["ok"] is True and r2.max_work_bonus == 2
    target_uid = cut_items[1]["card_uid"]
    upgraded_cut = next(c for c in r2.deck.cards if c.uid == target_uid)
    assert upgraded_cut.up is True and card_effective_work(upgraded_cut) == 1
    other_cut = next(c for c in r2.deck.cards if c.key == "CUT" and c.uid != target_uid)
    assert other_cut.up is False

    # 4. ECC++（0 费）不应出现在 card_work_discount 候选中
    r_ecc = _run(seed=7, deck_keys=["ECC", "CUT"])
    r_ecc.deck.cards[0].up = True  # ECC++ 实际费用已为 0
    rew_disc = cp.get_reward("reward_star_ring_workshop@2")
    sess_d = RuntimeSession("c7", "reward", rew_disc)
    sess_d.toggle_reward(3)  # opt_4: card_work_discount count=1
    plan_d = rt.prepare(r_ecc, sess_d)
    assert [it["card_key"] for it in plan_d["groups"][0]["items"]] == ["CUT"]

    # 5. grant_set_piece & uninstall_random_plugin 自选目标 + 原子回滚
    r3 = _run(seed=41)
    rew_ws = cp.get_reward("reward_star_ring_workshop@2")
    sess_set = RuntimeSession("c8", "reward", rew_ws)
    sess_set.toggle_reward(1)  # opt_2: grant_set_piece
    plan_set = rt.prepare(r3, sess_set)
    chosen_pid = plan_set["groups"][0]["items"][0]["id"]
    res_set = rt.commit(r3, sess_set, plan_set, [[chosen_pid]])
    assert res_set["ok"] is True and chosen_pid in r3.plugins

    sess_un = RuntimeSession("c8b", "reward", rew_ws)
    sess_un.toggle_reward(2)  # opt_3: uninstall_random_plugin + shards +7
    plan_un = rt.prepare(r3, sess_un)
    assert [it["id"] for it in plan_un["groups"][0]["items"]] == [chosen_pid]
    shards_before = r3.shards
    # 非法目标触发拒绝且完全不修改 shards
    bad_res = rt.commit(r3, sess_un, plan_un, [["PLG_NON_EXISTENT"]])
    assert bad_res["ok"] is False and r3.shards == shards_before and chosen_pid in r3.plugins
    # 合法提交同时卸下指定插件并发 7 碎片
    ok_un = rt.commit(r3, sess_un, plan_un, [[chosen_pid]])
    assert ok_un["ok"] is True and chosen_pid not in r3.plugins and r3.shards == shards_before + 7
    print("[ok] reward_targets.prepare / commit 五类自选目标、无 RNG 污染、过期检测与原子回滚通过")


def test_reward_work_regen_floor_and_upgrade_discount_stack():
    r = _run(seed=9, deck_keys=["CUT"])
    for _ in range(20):
        assert ee.apply_effects(r, [{"type": "work_regen_pct", "pct": 15}])[1] == []
    assert r.work_regen >= 1.2 - 1e-9, r.work_regen
    # CUT++ (1 费) + work_discount=1 -> 战斗内 0 费，不会变负
    levels = load_levels()
    r.level = levels[0]
    r.deck.cards[0].up = True
    r.deck.cards[0].work_discount = 1
    b = create_battle(r)
    c = next(x for x in b.hand.slots if x is not None and x.key == "CUT")
    assert b.card_work(c) == 0
    print("[ok] work_regen 安全下限与 ++ 牌叠加永久减费校验通过")


def main():
    test_backpack_capacity_battle_and_quality()
    test_prepare_pure_and_all_five_target_types()
    test_reward_work_regen_floor_and_upgrade_discount_stack()
    print("REWARD TARGETS OK")
    pygame.quit()


if __name__ == "__main__":
    main()
