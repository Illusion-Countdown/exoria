# -*- coding: utf-8 -*-
"""C 侧卡牌内容回归（#187）：特殊牌定义、卡池、商店/奖励。"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content.card_defs import (
    CARD_DEFS, CARD_USES, OVERDUE_RADIUS, SHAPE_NAMES, world_px,
)
from memory_run.core.cards import Card
from memory_run.content.level_schema import load_levels
from memory_run.content.pools import CARD_POOL_ZONE
from memory_run.run.runstate import RunState

# 特殊牌 5 张：对齐 v0.11 总表 + #222 修订 (shape, target, work, uses, rarity)
EXPECTED_SPECIAL = {
    "RECHARGE": ((1, 2), "self", 0, 1, 2),
    "BIND": ((1, 2), "node", 5, 1, 2),
    "OVERDUE": ((1, 2), "node", 4, 1, 2),
    "FULL_GC": ((1, 2), "self", 6, 1, 2),
    "TIMESTOP": ((1, 2), "self", 5, 1, 2),
}
SPECIAL = set(EXPECTED_SPECIAL)
ALL = set(CARD_DEFS)  # 11 基础 + 5 特殊
BASIC = ALL - SPECIAL
OVERDUE_DESC = (
    "选择一名敌对单位，3.5 秒倒计时；期间仅该目标狂暴（伤害 +20%%、"
    "移速 +40%%；Boss 不狂暴）；倒计时结束或目标提前死亡时立刻以目标"
    "位置为中心造成范围爆炸（半径约 %dpx、150 伤害）。" % world_px(OVERDUE_RADIUS)
)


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
    # #222：OVERDUE 改为单体目标；只有目标狂暴，爆炸中心跟随目标位置。
    assert CARD_DEFS["OVERDUE"]["target"] == "node"
    assert world_px(OVERDUE_RADIUS) == 293
    assert CARD_DEFS["OVERDUE"]["desc"] == OVERDUE_DESC, CARD_DEFS["OVERDUE"]["desc"]
    for token in ("敌对单位", "仅该目标狂暴", "+20%", "+40%", "Boss 不狂暴",
                  "目标位置", "293px", "150 伤害"):
        assert token in CARD_DEFS["OVERDUE"]["desc"], token
    assert "区域内敌人狂暴" not in CARD_DEFS["OVERDUE"]["desc"]
    # 运行时卡牌、自定义选卡/牌面都直接读取 CARD_DEFS，不保留旧文案副本。
    assert Card("OVERDUE").d is CARD_DEFS["OVERDUE"]
    assert SHAPE_NAMES[(2, 2)] == "2×2" and SHAPE_NAMES[(2, 3)] == "2×3"
    assert "FULL_GC" in CARD_DEFS and "FULL GC" not in CARD_DEFS
    print("[ok] 特殊牌 5 张最终定义与 v0.11/#222 对齐，OVERDUE 为单体目标，key 为 FULL_GC，无 ++ / REWIRE")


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
