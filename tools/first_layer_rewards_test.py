# -*- coding: utf-8 -*-
"""第一层奖励关设计回归：数值成长的阶段取值、分段限定、奖励效果与回溯上限。"""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.content import expanded_maps  # noqa: E402
from memory_run.content import mapgen  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.core.cards import CARD_DEFS  # noqa: E402
from memory_run.run import event_effects as ee  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run.mapstate import MapState, REWIND_LIMIT, JUMP_LIMIT  # noqa: E402
from memory_run.run.runstate import RunState, DEFAULT_DECK  # noqa: E402


def _run(seed=11):
    return RunState(seed=seed, deck_keys=list(DEFAULT_DECK))


def _gain(reward_id, option_index, seg=None):
    rid = reward_id if seg is None else "%s@%d" % (reward_id, seg)
    return cp.get_reward(rid)["options"][option_index]["gain"]


def test_content_and_stage_tables():
    rewards = cp.load_rewards()
    numeric = ["reward_echo_origin", "reward_light_leap", "reward_balance_matrix",
               "reward_star_supply", "reward_final_plan"]
    mid_only = ["reward_heaven_forge", "reward_star_ring_workshop", "reward_spirit_sanctum"]
    back_only = ["reward_final_throne", "reward_sky_vault"]
    assert [r["id"] for r in rewards[:5]] == numeric
    assert [r["id"] for r in rewards[5:8]] == mid_only
    assert [r["id"] for r in rewards[8:]] == back_only
    # 前五个数值奖励：三段逐一取值
    hp = [_gain("reward_echo_origin", 1, s)[0]["delta"] for s in (1, 2, 3)]
    repair = [_gain("reward_echo_origin", 2, s)[0]["count"] for s in (1, 2, 3)]
    assert hp == [16, 24, 32] and repair == [2, 3, 4]
    assert [_gain("reward_echo_origin", 0, s)[0]["delta"] for s in (1, 2, 3)] == [10, 15, 20]
    assert [_gain("reward_light_leap", 0, s)[0]["delta"] for s in (1, 2, 3)] == [8, 12, 16]
    assert [_gain("reward_light_leap", 1, s)[0]["delta"] for s in (1, 2, 3)] == [4, 6, 8]
    assert [_gain("reward_light_leap", 2, s)[0]["count"] for s in (1, 2, 3)] == [1, 2, 2]
    assert [_gain("reward_balance_matrix", 0, s)[0]["delta"] for s in (1, 2, 3)] == [8, 12, 16]
    assert [_gain("reward_balance_matrix", 1, s)[0]["delta"] for s in (1, 2, 3)] == [6, 9, 12]
    assert [_gain("reward_balance_matrix", 3, s)[0]["count"] for s in (1, 2, 3)] == [1, 2, 2]
    assert [_gain("reward_star_supply", 0, s)[0]["delta"] for s in (1, 2, 3)] == [20, 30, 40]
    assert [_gain("reward_star_supply", 2, s)[0]["delta"] for s in (1, 2, 3)] == [8, 12, 16]
    assert [_gain("reward_star_supply", 3, s)[0]["count"] for s in (1, 2, 3)] == [1, 2, 2]
    assert [_gain("reward_final_plan", 0, s)[0]["delta"] for s in (1, 2, 3)] == [12, 18, 24]
    assert [_gain("reward_final_plan", 1, s)[0]["delta"] for s in (1, 2, 3)] == [4, 6, 8]
    assert [_gain("reward_final_plan", 2, s)[0]["delta"] for s in (1, 2, 3)] == [2, 2, 2]
    # 中段专属只在中段、后段专属只在后段
    for rid in mid_only:
        assert cp.get_reward(rid + "@2") is not None
        assert cp.get_reward(rid + "@1") is None and cp.get_reward(rid + "@3") is None
    for rid in back_only:
        assert cp.get_reward(rid + "@3") is not None
        assert cp.get_reward(rid + "@1") is None and cp.get_reward(rid + "@2") is None
    # 旧奖励模板已全部退场
    assert not ({"reward_link", "reward_backup", "reward_compile", "reward_last"} & set(cp.reward_ids()))
    print("[ok] 奖励内容：10 模板；前 5 个三段数值正确；中 3 / 后 2 只在对应段出现")


def test_assignment_by_segment():
    # 骨架/生成器：第一层奖励槽固定 中 3 + 后 2，不出现前段奖励
    for key in expanded_maps.LAYERS["runtime"]["keys"]:
        for seed in (0, 42):
            types = expanded_maps.assign_types("runtime", key, seed)
            sk = expanded_maps.load_skeleton("runtime", key)
            seg_of = {c["id"]: c.get("segment") for c in sk["commits"] if c.get("role") == "slot"}
            reward_slots = [sid for sid, t in types.items() if t == "reward"]
            got = sorted(seg_of[sid] for sid in reward_slots)
            assert got == [2, 2, 2, 3, 3], (key, seed, got)
    # 单张地图的抽内容：中/后各用各自池、同段不重复、合法解析
    data = expanded_maps.generate(42, "runtime")
    slots = [{"id": c["id"], "type": "reward", "segment": c["segment"]}
             for c in data["commits"] if c["type"] == "reward"]
    assert len([s for s in slots if s["segment"] == 2]) == 3
    assert len([s for s in slots if s["segment"] == 3]) == 2
    picked = {}
    for seed in range(20):
        rng = __import__("random").Random(seed)
        out = cp.draw_layer_slots(slots, rng)
        mid = [out[s["id"]]["reward"] for s in slots if s["segment"] == 2]
        back = [out[s["id"]]["reward"] for s in slots if s["segment"] == 3]
        assert len(set(mid)) == 3 and len(set(back)) == 2
        for ref in mid:
            base, seg = cp.parse_reward_ref(ref)
            assert seg == 2 and base in cp.reward_ids(2)
            assert cp.get_reward(ref)["segment"] == 2
        for ref in back:
            base, seg = cp.parse_reward_ref(ref)
            assert seg == 3 and base in cp.reward_ids(3)
            assert cp.get_reward(ref)["segment"] == 3
        picked[seed] = (tuple(sorted(mid)), tuple(sorted(back)))
    assert len(set(picked.values())) > 1, "抽样应当出现不同组合"
    print("[ok] 奖励落位：五图均中 3 后 2；中/后池独立抽取且同段不重复")


def test_effects_and_rules():
    # 提高上限不回当前生命；带 hp 的生命增幅才回血
    r = _run()
    base_max = r.max_hp
    r.hp = 50.0
    assert ee.apply_effects(r, [{"type": "max_hp", "delta": 8}])[1] == []
    assert r.max_hp == base_max + 8 and r.hp == 50.0
    r = _run(); r.hp = 50.0
    assert ee.apply_reward(r, cp.get_reward("reward_heaven_forge@2"), [1, 3])["ok"]
    assert r.max_hp == base_max + 12 and r.hp == 62.0 and r.max_work_bonus == 3
    # 回复不溢出
    r = _run(); r.hp = r.max_hp
    assert ee.apply_effects(r, [{"type": "hp", "delta": 999}])[1] == []
    assert r.hp == r.max_hp
    # 内存 +5（5×4 → 5×5）、插件容量、work 回复、WRITE 加成
    r = _run()
    assert ee.apply_reward(r, cp.get_reward("reward_heaven_forge@2"), [0, 2])["ok"]
    assert r.deck.grid.w * r.deck.grid.h >= 20 + 5
    assert r.plugin_base_grid == (r.deck.grid.w, r.deck.grid.h) and any(c.up for c in r.deck.cards)
    r = _run()
    assert ee.apply_reward(r, cp.get_reward("reward_star_ring_workshop@2"), [0])["ok"]
    assert r.write_damage_pct == 18.0
    r = _run()
    assert ee.apply_reward(r, cp.get_reward("reward_final_throne@3"), [3, 0])["ok"]
    assert r.write_power_bonus == 9.0 and r.plugin_capacity == 5
    r = _run()
    assert ee.apply_reward(r, cp.get_reward("reward_spirit_sanctum@2"), [3])["ok"]
    assert abs(r.work_regen - 9.0 / 1.25) < 1e-9
    # 插件 / 卡牌 / 回溯 / 跳跃
    r = _run()
    assert ee.apply_reward(r, cp.get_reward("reward_star_ring_workshop@2"), [1])["ok"]
    assert len(r.plugins) == 1 and r.plugins[0] in {
        "PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT"}
    r = _run()
    r.map = MapState(expanded_maps.generate(42, "runtime"))
    assert ee.apply_reward(r, cp.get_reward("reward_sky_vault@3"), [1])["ok"]
    assert r.map.revert_left == 4 == REWIND_LIMIT and r.map.merge_left == 2 <= JUMP_LIMIT
    # 卡牌 work 永久减费 + 存档往返
    r = _run()
    before_work = {c.uid: c.d["work"] for c in r.deck.cards}
    assert ee.apply_reward(r, cp.get_reward("reward_star_ring_workshop@2"), [3])["ok"]
    discounted = [c for c in r.deck.cards if c.work_discount == 1]
    assert len(discounted) == 1 and discounted[0].d["work"] == before_work[discounted[0].uid]
    data = mapsave.capture_run(r)
    r2 = RunState(seed=1, deck_keys=[])
    mapsave.restore_run(r2, data)
    assert [(c.key, c.up, c.work_discount) for c in r2.deck.cards] == [
        (c.key, c.up, c.work_discount) for c in r.deck.cards]
    # 原子回滚：后面的效果失败，前面的 work 上限等也不能留下
    r = _run(); before = (r.max_work_bonus, r.shards, r.write_damage_pct)
    assert not ee.apply_effects(r, [{"type": "work_cap", "delta": 2},
                                    {"type": "write_damage_pct", "pct": 7},
                                    {"type": "shards", "delta": -9999}])[0]
    assert (r.max_work_bonus, r.shards, r.write_damage_pct) == before
    print("[ok] 奖励效果：生命上限不回血 / 生命增幅回等量血 / 内存+5 / 工作/写入/回溯等全部可结算且可回滚")


def test_battle_hooks():
    from memory_run.ui.battle_factory import create_battle
    levels = load_levels()
    open_level = next(l for l in levels if l.get("code") == "custom_02")
    # work 上限 +2、单卡减费在战斗出牌里生效
    r = RunState(level=levels[0], seed=3, deck_keys=["CUT"])
    r.max_work_bonus = 2
    b = create_battle(r)
    card = next(c for c in b.hand.slots if c is not None)
    cap = max(8, b.deck.grid.free_count()) + 2
    b.work_used = cap
    assert b.spend_work(card) is False       # 超出上限被拒
    b.work_used = cap - b.card_work(card)
    assert b.spend_work(card) is True        # 用加成后的上限刚好够付
    assert b.work_used == cap
    r2 = RunState(level=levels[0], seed=3, deck_keys=["CUT"])
    card2 = next(c for c in r2.deck.cards if c.key == "CUT")
    card2.work_discount = 1
    b2 = create_battle(r2)
    c2 = next(c for c in b2.hand.slots if c is not None and c.key == "CUT")
    base_cost = int(CARD_DEFS["CUT"]["work"])
    assert b2.card_work(c2) == max(0, base_cost - 1)
    # WRITE 伤害加成进入普攻结算
    def first_write_damage(run):
        b = create_battle(run)
        b.state = "playing"
        target = next(n for n in b.graph.hostiles()
                      if n.alive and not n.data.get("boss"))
        for n in b.graph.hostiles():
            n.hp = 9999.0
        b.mouse = (target.x, target.y)
        b.write_range = 99999
        b.write_cd = 0.0
        before = sum(n.hp for n in b.graph.hostiles())
        assert b.write_attack()
        return before - sum(n.hp for n in b.graph.hostiles())
    base_run = RunState(level=open_level, seed=5, deck_keys=["CUT"])
    base_dmg = first_write_damage(base_run)
    buff_run = RunState(level=open_level, seed=5, deck_keys=["CUT"])
    buff_run.write_power_bonus = 6.0
    buff_run.write_damage_pct = 7.0
    buff_dmg = first_write_damage(buff_run)
    assert buff_dmg > base_dmg, (base_dmg, buff_dmg)
    print("[ok] 战斗接线：work 上限 +2 生效、单卡 work −1 生效、WRITE 基础与百分比加成都进入普攻")


def main():
    test_content_and_stage_tables()
    test_assignment_by_segment()
    test_effects_and_rules()
    test_battle_hooks()
    print("FIRST LAYER REWARDS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
