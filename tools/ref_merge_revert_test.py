# -*- coding: utf-8 -*-
"""REF 稀缺免死道具、MERGE 效应池/合并冲突、REVERT 单步撤销回归测试。"""
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.content import expanded_maps as em  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run.mapstate import MERGE_LIMIT, MERGE_START, MapState, REVERT_LIMIT, REVERT_START  # noqa: E402
from memory_run.run.merge_effects import (  # noqa: E402
    CONFLICT_CHANCE, MERGE_BUFF_POOL, MERGE_CONFLICT_POOL,
    apply_merge_outcome, format_outcome_lines, roll_merge_outcome,
)
from memory_run.run.runstate import REF_MAX, REF_START, RunState  # noqa: E402
from memory_run.run.shop import ShopSession  # noqa: E402
from memory_run.ui import app as app_module  # noqa: E402
from memory_run.ui.app import App  # noqa: E402


def test_ref_in_battle_revive_and_hard_death():
    levels = load_levels()
    app = App(fullscreen=False, headless=True)
    app.new_run(levels[0], ["CUT", "STRIKE", "SHIELD"])
    assert app.run.refs == REF_START == 1
    b = app.battle
    assert b.allow_ref_revive is True
    b.state = "playing"
    b.intro_t = 0.0
    b.iframe = 0.0
    b.hp = 10.0

    # 第一次致命伤：触发 REF 原地免死，消耗 1 枚 REF，满额清弹幕 + 2.5s 无敌 + 回复 50% HP
    b.damage_player(999.0, force=True)
    assert b.state == "playing", "持有 REF 时致命伤应在战中原地免死，不应退房"
    assert app.run.refs == 0
    assert b.hp >= 40.0 and b.iframe >= 2.4

    # 第二次致命伤（REF == 0）：直接阵亡并结束本局（不再进 retry）
    b.iframe = 0.0
    b.damage_player(999.0, force=True)
    assert b.state == "dead" and b.ending == "hp"
    app.update(1.8)
    assert app.state == "end" and app.run.victory is False
    print("[ok] REF 开局 1 枚：战中原地免死恢复 50% HP；归零后再倒下直接结束本局")


def test_ref_revive_clears_simultaneous_hits():
    from memory_run.battle.entities import Projectile
    app = App(fullscreen=False, headless=True)
    app.new_run(load_levels()[0], ["CUT", "STRIKE", "SHIELD"])
    b = app.battle
    b.state, b.intro_t, b.iframe, b.hp = "playing", 0.0, 0.0, 1.0
    b.projectiles[:] = [Projectile(b.player_node.x, b.player_node.y, 0, 0,
                                   6, 10, (255, 0, 0)) for _ in range(2)]
    b.update_projectiles(1 / 60)
    assert not b.projectiles and app.run.refs == 0
    assert b.state == "playing" and b.hp >= 40 and b.iframe > 0


def test_shop_scarce_ref_anchor():
    run = RunState(level=load_levels()[0], deck_keys=["CUT"], seed=7)
    run.shards = 25
    session = ShopSession(run, None, "runtime", "黑市")
    ent = session.ref_anchor_entry()
    assert ent["can"] is True and ent["price"] == 10 and run.refs == 1
    ok, msg = session.buy_tuning("ref_anchor")
    assert ok, msg
    assert run.refs == REF_MAX == 2 and run.shards == 15 and run.ref_shop_bought is True
    # 整局限购 1 次：即使后续消耗 1 枚 REF，商店也不能重复购买
    run.refs = 0
    ok2, msg2 = session.buy_tuning("ref_anchor")
    assert not ok2 and "限购" in msg2
    print("[ok] 商店系统调优支持整局限购 1 枚稀缺 REF 免死锚点")


def test_merge_effect_pool_conflict_and_battle_apply():
    # 统计校验：5 种正面效应均可抽到，冲突概率接近 35%
    rng = random.Random(2026)
    seen_buffs, seen_conflicts = set(), set()
    conflicts = 0
    samples = 600
    for _ in range(samples):
        out = roll_merge_outcome(rng)
        seen_buffs.add(out["buff"]["id"])
        if out["conflict"] is not None:
            conflicts += 1
            seen_conflicts.add(out["conflict"]["id"])
    assert len(seen_buffs) == len(MERGE_BUFF_POOL) == 5
    assert len(seen_conflicts) == len(MERGE_CONFLICT_POOL) == 3
    ratio = conflicts / float(samples)
    assert abs(ratio - CONFLICT_CHANCE) < 0.06, ratio

    # 逐项验证即时效应与战斗效应应用
    run = RunState(level=load_levels()[0], deck_keys=["CUT", "STRIKE", "SHIELD"], seed=9)
    run.hp = 50.0
    run.deck.grid.dead.add((0, 0))
    summary = apply_merge_outcome(
        run,
        {
            "buff": next(x for x in MERGE_BUFF_POOL if x["id"] == "PATCH_HEAL"),
            "conflict": next(x for x in MERGE_CONFLICT_POOL if x["id"] == "CONFLICT_LEAK"),
        },
        target_cid="n1",
    )
    assert "热修补丁" in summary and "指针冲突" in summary
    assert len(run.deck.grid.dead) == 0
    assert abs(run.hp - 56.0) < 0.5  # 50 + 12 - 6 = 56

    # 战斗类效应 + 冲突进入战斗后自动生效并清空 pending_merge_buffs
    apply_merge_outcome(
        run,
        {
            "buff": next(x for x in MERGE_BUFF_POOL if x["id"] == "CACHE_SHIELD"),
            "conflict": next(x for x in MERGE_CONFLICT_POOL if x["id"] == "CONFLICT_OVERHEAD"),
        },
        target_cid="n2",
    )
    apply_merge_outcome(
        run,
        {
            "buff": next(x for x in MERGE_BUFF_POOL if x["id"] == "WORK_BURST"),
            "conflict": None,
        },
        target_cid="n3",
    )
    assert len(run.pending_merge_buffs) == 3
    from memory_run.ui.battle_factory import create_battle
    b = create_battle(run)
    assert run.pending_merge_buffs == []
    assert b.player_shield >= 16.0
    assert b.merge_work_cap_bonus == 2
    assert b.work_used >= 2.0
    assert b.active_merge_tags
    print("[ok] MERGE 5 种效应池 + 35% 合并冲突抽取与入战生效正常")


def test_30_node_map_merge_revert_and_save():
    old_save = mapsave.SAVE_PATH
    old_app_save = app_module.SAVE_PATH
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.json"
        mapsave.SAVE_PATH = path
        app_module.SAVE_PATH = path
        try:
            app = App(fullscreen=False, headless=True)
            assert app.reroll_entry(seed=17)
            assert app.start_formal_run()
            ms = app.map_state
            assert ms.merge_left == MERGE_START == 1
            assert ms.revert_left == REVERT_START == 0
            assert app.run.refs == REF_START == 1

            # 在 30 节点图三段里测试 MERGE 分段判定与 UI 渲染
            first = ms.reachable()[0]
            assert ms.arrive(first) and app.map_complete()
            cands = [cid for cid in ms.commits if ms.can_merge(cid)[0]]
            assert cands, "30 节点图第 1 段应存在可 MERGE 的同区段支线节点"
            # 确认不能跨区段合并到 Boss/守卫
            boss_cid = next(cid for cid, c in ms.commits.items() if c["type"] == "boss")
            assert not ms.can_merge(boss_cid)[0]
            assert not ms.can_merge(ms.guardian)[0]

            target = cands[0]
            assert app.map_merge(target)
            assert target in ms.reachable()
            assert ms.merge_left == 0
            outcome = ms.merge_outcome(target)
            assert outcome is not None and format_outcome_lines(outcome)

            # 存档与读档完整保留 merged_nodes / pending_merge_buffs / refs
            app.draw()
            app2 = App(fullscreen=False, headless=True)
            assert app2.load_map_session()
            assert app2.map_state.merge_left == 0
            assert app2.map_state.merge_outcome(target) is not None
            assert app2.run.refs == REF_START

            # 单步 REVERT：撤销 first 退回 start，并同步清除 merged_nodes 与 created_links
            app2.map_state.grant_revert(1)
            assert app2.map_revert(ms.start)
            assert app2.map_state.head == ms.start
            assert app2.map_state.created_links == []
            assert app2.map_state.merged_nodes == {}
            assert app2.map_state.revert_left == 0
        finally:
            mapsave.SAVE_PATH = old_save
            app_module.SAVE_PATH = old_app_save
    print("[ok] 30 节点正式地图 MERGE / REVERT / 存档读档与界面绘制全部通过")


def main():
    test_ref_in_battle_revive_and_hard_death()
    test_ref_revive_clears_simultaneous_hits()
    test_shop_scarce_ref_anchor()
    test_merge_effect_pool_conflict_and_battle_apply()
    test_30_node_map_merge_revert_and_save()
    pygame.quit()
    print("REF MERGE REVERT OK")


if __name__ == "__main__":
    main()
