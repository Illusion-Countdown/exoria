# -*- coding: utf-8 -*-
"""#258 插件内容侧回归：22 枚目录/套装、按层加权商店、定价、购买替换与自定义关卡初始化。"""
import copy
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content import plugin_pool  # noqa: E402
from memory_run.content.level_schema import normalize_level  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402


def _run(seed=1, keys=("CUT",), level="__default__"):
    if level == "__default__":
        return RunState(seed=seed, deck_keys=list(keys))
    return RunState(seed=seed, deck_keys=list(keys), level=copy.deepcopy(level))


def _default_level():
    return copy.deepcopy(RunState(seed=1, deck_keys=["CUT"]).level)


def test_catalog():
    data = plugin_pool.load_catalog()
    assert pr.validate_catalog(data) == [], pr.validate_catalog(data)
    plugins = plugin_pool.load_plugins()
    defs = plugin_pool.plugin_map()
    assert data["schema"] == 2 and len(plugins) == len(defs) == 35
    direct = plugin_pool.direct_plugin_ids()
    assert len(direct) == 34 and "PLG_DAEMON" not in direct
    assert set(plugin_pool.pool_ids("runtime_plugin")) == set(direct)
    assert plugin_pool.known_pool_ids() == ["runtime_plugin"]

    types = set()
    effect_types = set()
    for p in plugins:
        assert p["id"].startswith("PLG_") and p["name"] and p["en"] and p["desc"]
        assert p["rarity"] in (0, 1, 2) and p["price"] >= 0
        assert "slots" not in p
        for trigger in p.get("triggers") or []:
            types.add(trigger["type"])
            for eff in trigger["effects"]:
                effect_types.add(eff["type"])
                assert eff["type"] in pr.EFFECT_TYPES
    assert "active" not in types, "战斗插件已全部改为自动触发，不应包含 active 点击插件"
    assert types == set(pr.TRIGGER_TYPES) - {"active"}, types
    assert {"stat", "buff", "damage", "heal", "repair_dead", "add_dead",
            "currency", "currency_percent", "ui_flag", "movement"} <= effect_types

    # 关键数值与设计稿对齐。
    static = defs["PLG_STATIC_INLINE"]
    assert [(e["stat"], e["op"], e["value"]) for e in static["triggers"][0]["effects"]] == [
        ("write_damage", "mul", 1.5), ("crit_rate", "add", 0.12), ("card_damage", "mul", 0.5)]
    parity = defs["PLG_PARITY_BIT"]
    assert parity["set"] == "SET_DAEMON" and parity["set_part"] == "C"
    assert parity["archetype"] == "gc"
    assert parity["triggers"][0]["effects"][0]["filter"] == {"card_archetype": "gc"}
    unattended = defs["PLG_UNATTENDED"]
    assert unattended["rarity"] == 2 and unattended["price"] == 10
    movement = [e for e in unattended["triggers"][0]["effects"] if e["type"] == "movement"][0]
    assert movement == {"type": "movement", "mode": "auto_patrol", "speed_scale": 0.6,
                        "band_design_px": 60, "disable_dash": True}
    daemon = defs["PLG_DAEMON"]
    assert daemon["synthesis_only"] is True
    assert [t["type"] for t in daemon["triggers"]] == ["passive", "battle"]
    assert daemon["triggers"][1]["on"] == "BATTLE_DECK_ONLINE"
    assert defs["PLG_COPY"]["copy"] == "previous" and defs["PLG_COPY"]["price"] == 12
    assert defs["PLG_COMPOUND_INTEREST"]["triggers"][0]["on"] == "RUN_LAYER_STARTED"
    assert defs["PLG_COMPOUND_INTEREST"]["triggers"][0]["effects"][0]["percent"] == 10
    assert defs["PLG_SHOP_MEMBER"]["triggers"][0]["effects"][0]["stat"] == "shop_price"
    assert defs["PLG_DEBUG_VIEW"]["triggers"][0]["effects"][0] == {
        "type": "ui_flag", "key": "enemy_hp_numbers", "value": True}

    assert data["sets"] == [{
        "id": "SET_DAEMON", "name": "守护进程",
        "components": ["PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT"],
        "result": "PLG_DAEMON"}]
    # 定价：显式 price 覆盖公式；缺省按 5 + rarity*2。
    assert plugin_pool.plugin_price_base({"rarity": 0}) == 5
    assert plugin_pool.plugin_price_base({"rarity": 1}) == 7
    assert plugin_pool.plugin_price_base({"rarity": 2}) == 9
    assert plugin_pool.plugin_price_base(defs["PLG_UNATTENDED"]) == 10
    assert plugin_pool.plugin_price_base(defs["PLG_COPY"]) == 12
    # 套装经真实目录安装才自动合成，结果只占 1 名额。
    run = _run(seed=3)
    for pid in data["sets"][0]["components"]:
        assert pr.install_plugin(run, pid)["ok"]
    assert run.plugins == ["PLG_DAEMON"] and len(run.plugins) == 1
    assert run.plugin_state["completed_sets"] == ["SET_DAEMON"]
    # 套装完成后，候选池同时排除组件与结果。
    left = set(pr.available_plugin_ids(run))
    assert not left & set(data["sets"][0]["components"] + ["PLG_DAEMON"])
    print("[ok] 插件目录：22 枚 / 7 类触发 / SET_DAEMON 配方 / 稀有度与定价")


def test_shop_config_and_draw():
    cfg = plugin_pool.load_shop_config()
    assert cfg["pool"] == "runtime_plugin"
    assert cfg["default_slots"] == 1 and cfg["max_slots"] == 2
    assert cfg["price"] == {"base": 5, "per_rarity": 2}
    assert plugin_pool.shop_weights("runtime") == {0: 60.0, 1: 30.0, 2: 10.0}
    assert plugin_pool.shop_weights("application") == {0: 45.0, 1: 35.0, 2: 20.0}
    assert plugin_pool.shop_weights("kernel") == {0: 30.0, 1: 35.0, 2: 35.0}
    assert plugin_pool.shop_weights("unknown") == plugin_pool.shop_weights("runtime")

    def offers(seed, layer="runtime", count=None, setup=None):
        run = _run(seed=seed)
        if setup is not None:
            setup(run)
        return run, run.make_shop_plugin_items(count=count, layer=layer)

    # 默认 1 位；同 seed 同层同结果；返回字段完整。
    for seed in range(6):
        _, a = offers(seed)
        _, b = offers(seed)
        assert a == b and len(a) == 1
        item = a[0]
        assert item["kind"] == "plugin" and item["id"] in plugin_pool.plugin_ids()
        assert item["rarity"] in (0, 1, 2) and item["name"] and item["desc"]
        assert item["price"] == plugin_pool.plugin_price_base(plugin_pool.get_plugin(item["id"]))
        assert item["layer"] == "runtime"
    # 0–2 位可配；默认配置下 >2 夹到 2；同店不重复。
    assert offers(7, count=0)[1] == []
    for seed in range(10):
        items = offers(seed, count=2)[1]
        assert len(items) == 2 and items[0]["id"] != items[1]["id"]
    assert len(offers(8, count=9)[1]) == 2

    # 排除已装：同 seed 下装上前一次抽中的插件后，本次不再出现它。
    _, base = offers(21)
    installed_id = base[0]["id"]
    _, after = offers(21, setup=lambda r: pr.install_plugin(r, installed_id))
    assert installed_id not in [x["id"] for x in after]

    # 合成专用结果不卖；完成套装的组件/结果不再出现。
    for seed in range(40):
        for item in offers(seed, count=2)[1]:
            assert item["id"] != "PLG_DAEMON"
    _, after_set = offers(0, count=2, setup=lambda r: [
        pr.install_plugin(r, pid) for pid in
        ("PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT")])
    assert after_set and not ({x["id"] for x in after_set} & {
        "PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT", "PLG_DAEMON"})
    # 全部已装时没有商品（不显示）。
    _, none = offers(1, count=2, setup=lambda r: setattr(r, "plugin_capacity", len(plugin_pool.direct_plugin_ids()))
                     or [pr.install_plugin(r, pid) for pid in plugin_pool.direct_plugin_ids()])
    assert none == []

    # 按层权重：固定 seed 集合下 kernel 抽到稀有的次数显著多于 runtime。
    def rare_draws(layer):
        total = 0
        for seed in range(90):
            for item in offers(seed, layer=layer, count=2)[1]:
                total += int(item["rarity"] == 2)
        return total
    assert rare_draws("kernel") > rare_draws("runtime")

    # 自定义关卡 pool 限定商店池；initial 装入后自然被排除。
    level = _default_level()
    level["plugin_config"] = {"pool": ["PLG_DEBUG_VIEW", "PLG_OPTIMIZER"],
                              "initial": ["PLG_DEBUG_VIEW"], "capacity": 4,
                              "shop_slots": 2}
    for seed in range(12):
        r = RunState(seed=seed, deck_keys=["CUT"], level=copy.deepcopy(level))
        items = r.make_shop_plugin_items()
        assert [x["id"] for x in items] == ["PLG_OPTIMIZER"]
    level["plugin_config"]["initial"] = []
    r = RunState(seed=5, deck_keys=["CUT"], level=copy.deepcopy(level))
    items = r.make_shop_plugin_items()
    assert len(items) == 2 and {x["id"] for x in items} == {"PLG_DEBUG_VIEW", "PLG_OPTIMIZER"}
    level["plugin_config"]["shop_slots"] = 0
    r = RunState(seed=5, deck_keys=["CUT"], level=copy.deepcopy(level))
    assert r.make_shop_plugin_items() == []
    print("[ok] 商店：按层权重/定价/排除已装与套装件/同 seed 可复现/本关插件池与位数")


def test_buy_and_shop_member():
    # 直接购买：成功才扣碎片；重复购买失败不扣；碎片不足不产生任何改动。
    run = _run(seed=1)
    run.shards = 50
    item = copy.deepcopy(run.make_shop_plugin_items()[0])
    price = item["price"]
    assert run.buy_shop_item(item)[0]
    assert run.shards == 50 - price and run.plugins == [item["id"]]
    before = (run.shards, list(run.plugins), copy.deepcopy(run.plugin_state), run.rng.getstate())
    ok, msg = run.buy_shop_item(item)
    assert not ok and (run.shards, list(run.plugins), run.plugin_state, run.rng.getstate()) == before
    poor = _run(seed=1)
    poor.shards = price - 1
    before = (poor.shards, list(poor.plugins), copy.deepcopy(poor.plugin_state), poor.rng.getstate())
    ok, msg = poor.buy_shop_item(copy.deepcopy(item))
    assert not ok and "碎片不足" in msg
    assert (poor.shards, list(poor.plugins), poor.plugin_state, poor.rng.getstate()) == before

    # 满容量：不带 replace_id 拒绝且不扣；非法替换不扣；合法替换保留原位置并扣款。
    full = _run(seed=2)
    full.shards = 50
    for pid in ("PLG_OPTIMIZER", "PLG_FULL_POWER", "PLG_COPY"):
        assert pr.install_plugin(full, pid)["ok"]
    assert len(full.plugins) == full.plugin_capacity == 3
    new_item = {"kind": "plugin", "id": "PLG_STATIC_INLINE", "price": 9,
                "rarity": 2, "name": "普攻狂化芯", "desc": "x", "layer": "runtime"}
    def snap():
        return (full.shards, list(full.plugins), copy.deepcopy(full.plugin_state), full.rng.getstate())
    before = snap()
    ok, msg = full.buy_shop_item(new_item)
    assert not ok and "请选择要替换的插件" in msg and snap() == before
    ok, msg = full.buy_shop_item(new_item, replace_id="PLG_NOT_INSTALLED")
    assert not ok and snap() == before
    ok, msg = full.buy_shop_plugin_item(new_item, replace_id="PLG_OPTIMIZER")
    assert ok, msg
    assert full.plugins == ["PLG_STATIC_INLINE", "PLG_FULL_POWER", "PLG_COPY"]
    assert full.shards == 41

    # 商店会员：插件与手牌价格都 ×0.8 向下取整；购买按折后价扣款。
    member = _run(seed=42)
    assert pr.install_plugin(member, "PLG_SHOP_MEMBER")["ok"]
    member.shards = 100
    plugin_items = member.make_shop_plugin_items(count=2)
    assert len(plugin_items) == 2
    for it in plugin_items:
        base = plugin_pool.plugin_price_base(plugin_pool.get_plugin(it["id"]))
        assert it["price"] == max(0, int(math.floor(base * 0.8 + 1e-9))), (it, base)
    credit = member.shards
    bought = copy.deepcopy(plugin_items[0])
    ok, msg = member.buy_shop_item(bought)
    assert ok, msg
    assert member.shards == credit - bought["price"]
    cards = member.make_shop_items()
    assert len(cards) == 3 and all(x["kind"] == "card" for x in cards)
    from memory_run.run.runstate import CARD_DEFS
    for it in cards:
        base = 2 + CARD_DEFS[it["key"]]["rarity"] * 2
        assert it["price"] == max(0, int(math.floor(base * 0.8 + 1e-9))), (it, base)
    # 没有会员时 5/7/9 等定价不被意外改写。
    plain = _run(seed=42)
    for it in plain.make_shop_plugin_items(count=2):
        assert it["price"] == plugin_pool.plugin_price_base(plugin_pool.get_plugin(it["id"]))
    print("[ok] 购买：成功才扣款/满容量替换/取消零代价/商店会员对卡牌与插件统一打折")


def test_custom_level_runtime_init():
    level = _default_level()
    level["plugin_config"] = {"pool": "runtime_plugin", "initial": ["PLG_OPTIMIZER", "PLG_COPY"],
                              "capacity": 5}
    normalized = normalize_level(level)
    run = RunState(seed=17, deck_keys=["CUT"], level=normalized)
    assert run.plugins == ["PLG_OPTIMIZER", "PLG_COPY"] and run.plugin_capacity == 5
    # 商店型自定义关卡也走同一个 RunState 初始化入口。
    shop_level = normalize_level(dict(copy.deepcopy(level), type="shop", shards=12))
    shop_run = RunState(seed=18, deck_keys=[], level=shop_level)
    assert shop_run.plugins == ["PLG_OPTIMIZER", "PLG_COPY"] and shop_run.plugin_capacity == 5
    shop_run.shards = 40
    offers = shop_run.make_shop_plugin_items()
    assert offers and all(x["id"] not in shop_run.plugins for x in offers)
    # initial 三件套按运行时规则自动合成，只占 1 名额。
    set_level = _default_level()
    set_level["plugin_config"] = {"initial": ["PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY",
                                               "PLG_PARITY_BIT"], "capacity": 4}
    set_run = RunState(seed=19, deck_keys=["CUT"], level=normalize_level(set_level))
    assert set_run.plugins == ["PLG_DAEMON"] and len(set_run.plugins) <= set_run.plugin_capacity
    # 未配置时保持正式流程默认值：0 已装、容量 3。
    plain = _run(seed=20)
    assert plain.plugins == [] and plain.plugin_capacity == 3
    print("[ok] 自定义关卡 RunState：battle/shop 均可初始装插件、可变容量、套装自动合成")


def main():
    test_catalog()
    test_shop_config_and_draw()
    test_buy_and_shop_member()
    test_custom_level_runtime_init()
    print("\nPLUGIN CONTENT OK")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    raise SystemExit(main())
