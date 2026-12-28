# -*- coding: utf-8 -*-
"""C 侧卡牌内容回归（#185）：基础牌定义、卡池、商店/奖励。"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content.card_defs import CARD_DEFS, CARD_USES, SHAPE_NAMES
from memory_run.core.cards import Card
from memory_run.content.level_schema import load_levels
from memory_run.content.pools import CARD_POOL_ZONE
from memory_run.run.runstate import RunState

# 基础牌 19 张：四大构筑流派（断链回收 / 超频写入 / 画质压榨 / 契约控场）
EXPECTED_BASIC = {
    "CUT": ((1, 2), "edge", 2, 2, 0),
    "SWEEP": ((2, 1), "area", 4, 2, 1),
    "SLICE": ((1, 2), "edge", 3, 2, 1),
    "MARK_NULL": ((1, 1), "node", 1, 3, 1),
    "CASCADE_ECHO": ((1, 2), "self", 2, 2, 2),
    "STRIKE": ((1, 1), "node", 2, 2, 0),
    "COMPRESS": ((1, 2), "self", 3, 2, 2),
    "MULTICAST": ((1, 2), "self", 2, 2, 1),
    "OVERDRIVE": ((2, 1), "area", 3, 2, 2),
    "ECC": ((1, 1), "dead", 1, 2, 1),
    "LOSSY": ((1, 2), "area", 2, 1, 2),
    "BITCRUSH": ((1, 1), "area", 1, 2, 1),
    "DEFRAG": ((1, 2), "self", 2, 2, 2),
    "HEAL": ((1, 2), "self", 2, 2, 1),
    "SHIELD": ((1, 1), "self", 2, 2, 0),
    "REGEN": ((1, 2), "self", 2, 1, 1),
    "CORRODE": ((1, 2), "area", 3, 2, 2),
    "AEGIS_BASH": ((1, 2), "area", 2, 2, 1),
    "STASIS_TRAP": ((1, 1), "area", 1, 2, 1),
}
SPECIAL = {"RECHARGE", "BIND", "OVERDUE", "FULL_GC", "TIMESTOP"}
BASIC = set(EXPECTED_BASIC)


def test_basic_card_defs_aligned_with_v011():
    assert len(CARD_DEFS) == 24 and set(CARD_DEFS) == BASIC | SPECIAL, set(CARD_DEFS)
    assert "REWIRE" not in CARD_DEFS
    for key, (shape, target, work, uses, rarity) in EXPECTED_BASIC.items():
        d = CARD_DEFS[key]
        assert d["category"] == "basic", (key, d["category"])
        assert d.get("archetype") in ("gc", "write", "quality", "control"), (key, d.get("archetype"))
        assert d["shape"] == shape, (key, d["shape"])
        assert d["target"] == target, (key, d["target"])
        assert d["work"] == work, (key, d["work"])
        assert d["uses"] == uses == CARD_USES[key], (key, d["uses"], uses)
        assert d["rarity"] == rarity, (key, d["rarity"])
        assert d.get("cn") and d.get("en") and d.get("desc"), key
        assert "up" not in d and "uses_up" not in d, key
    assert CARD_DEFS["STRIKE"]["target"] == "node"
    assert "60 伤" in CARD_DEFS["STRIKE"]["desc"], CARD_DEFS["STRIKE"]["desc"]
    assert Card("STRIKE").d is CARD_DEFS["STRIKE"]
    assert len(BASIC) == 19
    for shape in {(1, 1), (1, 2), (2, 1), (2, 2), (2, 3)}:
        assert SHAPE_NAMES.get(shape), shape
    assert SHAPE_NAMES[(2, 2)] == "2×2"
    # 进阶及以上卡牌最多只占 2 格（1×1 或 1×2 / 2×1）。
    for key, d in CARD_DEFS.items():
        if d["rarity"] >= 1:
            assert d["shape"][0] * d["shape"][1] <= 2, (key, d["shape"])
    print("[ok] 19 张基础牌与四大流派体系定义校验通过")


def test_pools_cover_all_basic_cards():
    assert set(CARD_POOL_ZONE) == {1, 2, 3, 4, 5}, CARD_POOL_ZONE.keys()
    for zone, pool in CARD_POOL_ZONE.items():
        assert len(pool) == len(set(pool)) == 24, (zone, len(pool))
        assert set(pool) == set(CARD_DEFS), zone
        assert BASIC <= set(pool), (zone, BASIC - set(pool))

    run = RunState(level=load_levels()[0], deck_keys=[], seed=1)
    pool, weights = run.card_pool()
    assert BASIC <= set(pool) and len(weights) == len(pool)
    print("[ok] 五区卡池均含全部 19 张基础牌（卡池共 24 张）")


def test_shop_and_rewards_can_roll_basic_cards():
    level = load_levels()[0]
    shop_seen, reward_seen = set(), set()
    for seed in range(120):
        run = RunState(level=level, deck_keys=[], seed=seed)
        items = run.make_shop_items()
        assert len(items) == 3, items
        keys = [item["key"] for item in items]
        assert len(set(keys)) == 3, keys
        for item in items:
            key = item["key"]
            assert item["kind"] == "card" and key in CARD_DEFS, item
            assert item["price"] == 2 + CARD_DEFS[key]["rarity"] * 2, item
        shop_seen.update(keys)

        run = RunState(level=level, deck_keys=[], seed=seed)
        for count in (1, 2, 3):
            picked = run.make_card_rewards(count)
            assert len(picked) == count and len(set(picked)) == count, picked
            assert all(k in CARD_DEFS for k in picked), picked
            reward_seen.update(picked)
    assert BASIC <= shop_seen, sorted(BASIC - shop_seen)
    assert BASIC <= reward_seen, sorted(BASIC - reward_seen)
    print("[ok] 商店与奖励随机池都能产出全部 11 张基础牌（120 个种子）")


def main():
    test_basic_card_defs_aligned_with_v011()
    test_pools_cover_all_basic_cards()
    test_shop_and_rewards_can_roll_basic_cards()
    print("\nCARD CONTENT OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
