# -*- coding: utf-8 -*-
"""C 侧卡牌内容回归（#187）：特殊牌定义、卡池、商店/奖励。"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content.card_defs import CARD_DEFS, CARD_USES, SHAPE_NAMES
from memory_run.content.level_schema import load_levels
from memory_run.content.pools import CARD_POOL_ZONE
from memory_run.run.runstate import RunState

# 特殊牌 5 张：对齐 v0.11 总表 (shape, target, work, uses, rarity)
EXPECTED_SPECIAL = {
    "RECHARGE": ((2, 3), "self", 0, 1, 2),
    "BIND": ((2, 3), "node", 6, 1, 2),
    "OVERDUE": ((2, 2), "node", 5, 1, 2),
    "FULL_GC": ((2, 3), "self", 8, 1, 2),
    "TIMESTOP": ((2, 3), "self", 7, 1, 2),
}
SPECIAL = set(EXPECTED_SPECIAL)
ALL = set(CARD_DEFS)  # 11 基础 + 5 特殊
BASIC = ALL - SPECIAL


def test_special_card_defs_aligned_with_v011():
    assert len(CARD_DEFS) == 16 and len(BASIC) == 11 and SPECIAL <= set(CARD_DEFS)
    assert "REWIRE" not in CARD_DEFS
    for key, (shape, target, work, uses, rarity) in EXPECTED_SPECIAL.items():
        d = CARD_DEFS[key]
        assert d["category"] == "special", (key, d["category"])
        assert d["shape"] == shape, (key, d["shape"])
        assert d["target"] == target, (key, d["target"])
        assert d["work"] == work, (key, d["work"])
        assert d["uses"] == uses == CARD_USES[key], (key, d["uses"], uses)
        assert d["rarity"] == rarity, (key, d["rarity"])
        assert d.get("cn") and d.get("en") and d.get("desc"), key
        assert "up" not in d and "uses_up" not in d, key
    assert SHAPE_NAMES[(2, 2)] == "2×2" and SHAPE_NAMES[(2, 3)] == "2×3"
    assert "FULL_GC" in CARD_DEFS and "FULL GC" not in CARD_DEFS
    print("[ok] 特殊牌 5 张最终定义与 v0.11 对齐，key 为 FULL_GC，无 ++ / REWIRE")


def test_pools_cover_all_special_cards():
    assert set(CARD_POOL_ZONE) == {1, 2, 3, 4, 5}, CARD_POOL_ZONE.keys()
    for zone, pool in CARD_POOL_ZONE.items():
        assert len(pool) == len(set(pool)) == 16, (zone, len(pool))
        assert set(pool) == ALL, zone
        assert SPECIAL <= set(pool), (zone, SPECIAL - set(pool))

    run = RunState(level=load_levels()[0], deck_keys=[], seed=1)
    pool, weights = run.card_pool()
    assert SPECIAL <= set(pool) and len(weights) == len(pool)
    print("[ok] 五区卡池均含全部 5 张特殊牌（卡池共 16 张）")


def test_shop_and_rewards_can_roll_special_cards():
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
    assert SPECIAL <= shop_seen, sorted(SPECIAL - shop_seen)
    assert SPECIAL <= reward_seen, sorted(SPECIAL - reward_seen)
    print("[ok] 商店与奖励随机池都能产出全部 5 张特殊牌（120 个种子）")


def main():
    test_special_card_defs_aligned_with_v011()
    test_pools_cover_all_special_cards()
    test_shop_and_rewards_can_roll_special_cards()
    print("\nSPECIAL CARD CONTENT OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
