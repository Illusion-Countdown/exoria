# -*- coding: utf-8 -*-
"""人物交互重写版内容回归：18 个选择事件、4 个奖励、14 类效果、插件目录（#258）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.run import event_effects  # noqa: E402
from memory_run.run.runstate import CARD_DEFS  # noqa: E402
from memory_run.content import plugin_pool, content_pools  # noqa: E402

EVENTS_FILE = ROOT / "memory_run" / "content" / "events" / "events.json"
REWARDS_FILE = ROOT / "memory_run" / "content" / "rewards" / "rewards.json"
SOLO = {"EV_READONLY_BACKSIDE", "EV_UNSIGNED_PATCH", "EV_LAST_FREE_CELL", "EV_EXPIRED_ROLLBACK",
        "EV_LAST_STACK_FRAME", "EV_RACE_WINDOW", "EV_PAGE_FAULT", "EV_GC_EVE",
        "EV_PLUGIN_EXPANSION"}
ALLOWED_FIXED_CARDS = {"COMPRESS", "SWEEP", "SHIELD", "STRIKE", "RECHARGE", "REGEN", "CUT"}
ALLOWED_EFFECTS = {
    "max_hp", "hp", "speed", "shards", "card", "card_random", "upgrade_card",
    "lose_card", "remove_card", "repair_dead", "grant_plugin", "lose_plugin",
    "plugin_capacity", "necro",
}
PLUGIN_IDS = {
    "PLG_STATIC_INLINE", "PLG_OPTIMIZER", "PLG_MEM_DEFRAG", "PLG_WRITE_THROUGH",
    "PLG_OFFLINE_SYNC", "PLG_RECEIPT", "PLG_CRON_WRITE", "PLG_LOW_MEM_GUARD",
    "PLG_DEBUG_VIEW", "PLG_UNATTENDED", "PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY",
    "PLG_PARITY_BIT", "PLG_DAEMON", "PLG_COPY", "PLG_COMPOUND_INTEREST",
    "PLG_CLEAR_REBATE", "PLG_EVENT_DIVIDEND", "PLG_SHOP_MEMBER", "PLG_FULL_POWER",
    "PLG_MEMORY_COMPRESS", "PLG_CACHE_WARMUP",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def kind_of(eff):
    if eff["type"] == "card":
        return ("card", eff["key"])
    if eff["type"] == "remove_card":
        return ("remove_card", eff["key"])
    if eff["type"] == "grant_plugin":
        return ("grant_plugin", eff.get("id") or eff.get("pool"))
    return (eff["type"],)


def check_list(effects, where, allow_empty=True):
    errors = event_effects.check_effects(effects)
    assert not errors, "%s 效果不合法: %r" % (where, errors)
    if not allow_empty:
        assert effects, "%s 不能为空" % where
    for eff in effects:
        kind = eff["type"]
        assert kind in ALLOWED_EFFECTS
        if kind == "card":
            assert eff["key"] in CARD_DEFS and eff["key"] in ALLOWED_FIXED_CARDS
        if kind == "shards":
            assert 1 <= abs(eff["delta"]) <= 3
        if kind == "grant_plugin":
            assert eff.get("id") in PLUGIN_IDS or eff.get("pool") == "runtime_plugin"
            if eff.get("id"):
                assert plugin_pool.get_plugin(eff["id"]) is not None
                assert eff.get("count", 1) == 1
            else:
                assert eff.get("count", 1) in (1, 2)
        if kind == "lose_plugin":
            assert eff == {"type": "lose_plugin", "random": True, "count": 1}
        if kind == "plugin_capacity":
            assert eff["delta"] == 1


def main():
    # 插件目录：22 枚（21 可直接获取 + 1 合成结果），直接喂给 main 的运行时校验。
    plugins = plugin_pool.load_plugins()
    assert {p["id"] for p in plugins} == PLUGIN_IDS
    assert len(plugins) == 22
    from memory_run.run import plugin_runtime as pr
    catalog = load(ROOT / "memory_run" / "content" / "plugins" / "plugins.json")
    assert pr.validate_catalog(catalog) == []
    direct = [p for p in plugins if not p.get("synthesis_only")]
    assert len(direct) == 21
    for p in plugins:
        assert isinstance(p.get("rarity"), int) and p["rarity"] in (0, 1, 2)
        assert isinstance(p.get("price"), int) and p["price"] >= 0
        assert "slots" not in p
    for p in plugins:
        assert p["id"].startswith("PLG_") and p["name"] and p["desc"]
        if p["id"] == "PLG_COPY":
            assert p.get("copy") == "previous" and not p.get("triggers")
        else:
            assert 1 <= len(p.get("triggers") or []) <= 2
    daemon = next(p for p in plugins if p["id"] == "PLG_DAEMON")
    assert daemon["synthesis_only"] is True
    assert len(catalog["sets"]) == 1 and catalog["sets"][0]["id"] == "SET_DAEMON"
    assert catalog["sets"][0]["components"] == [
        "PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT"]
    assert catalog["sets"][0]["result"] == "PLG_DAEMON"
    assert set(catalog["pools"]["runtime_plugin"]) == {p["id"] for p in direct}
    assert {p["id"] for p in plugins if p.get("set") == "SET_DAEMON"
            and not p.get("synthesis_only")} == set(catalog["sets"][0]["components"])
    assert {p["set_part"] for p in plugins if p.get("set") == "SET_DAEMON"} == {"A", "B", "C"}

    data = load(EVENTS_FILE)
    events = data["events"]
    assert data["schema"] == 3 and data["pool"] == "runtime_event_pool" and len(events) == 18
    assert len({e["id"] for e in events}) == 18 and {e["id"] for e in events} >= SOLO
    assert sum(e["mode"] == "npc" for e in events) == 9
    assert sum(e["mode"] == "solo" for e in events) == 9
    assert {e["id"] for e in events if e["mode"] == "solo"} == SOLO
    used = set()
    empty_n = 0
    for e in events:
        assert e["structure"] == "choice" and e.get("in_pool") is True and e["body"]
        if e["mode"] == "npc":
            assert len(e["characters"]) >= 2 and any(n != "我" for n in e["characters"])
        else:
            assert e["characters"] == ["我"]
        opts = e["options"]
        assert len(opts) == 3, "%s 应为三选项" % e["id"]
        used_cost, used_gain = set(), set()
        for o in opts:
            where = "%s/%s" % (e["id"], o["label"])
            check_list(o["cost"], where + " cost")
            check_list(o["gain"], where + " gain")
            assert o["cost"], where + " 代价不能为空"
            assert o["feedback"].strip() and o["cost"] and o.get("gain") is not None
            if not o["gain"]:
                empty_n += 1
            ck = {kind_of(x) for x in o["cost"]}
            gk = {kind_of(x) for x in o["gain"]} if o["gain"] else {("none",)}
            assert not (ck & used_cost), where + " 代价种类重复"
            repeated = gk & used_gain
            # 扩容事件的两个互斥选项都给 plugin_capacity +1，但代价不同；其余事件不重复。
            assert not repeated or (
                e["id"] == "EV_PLUGIN_EXPANSION"
                and repeated == {("plugin_capacity",)}), where + " 收益种类重复"
            used_cost |= ck
            used_gain |= gk
            for x in o["cost"] + o["gain"]:
                used.add(x["type"])
    assert empty_n == 14
    # 事件侧已覆盖全部 14 类效果；插件扩槽只出现在事件的有代价选项中。
    assert used == ALLOWED_EFFECTS, "事件未覆盖: %r" % (ALLOWED_EFFECTS - used)
    hot = next(e for e in events if e["id"] == "EV_HOT_SWAP")
    assert hot["options"][0]["cost"] == [{"type": "lose_plugin", "random": True, "count": 1}]
    assert hot["options"][0]["gain"] == [
        {"type": "grant_plugin", "pool": "runtime_plugin", "count": 2}]
    expand = next(e for e in events if e["id"] == "EV_PLUGIN_EXPANSION")
    assert [o["gain"] for o in expand["options"][:2]] == [
        [{"type": "plugin_capacity", "delta": 1}],
        [{"type": "plugin_capacity", "delta": 1}]]
    assert [o["cost"][0]["type"] for o in expand["options"][:2]] == ["max_hp", "speed"]
    # 删净值后不应再有 balance/净值/略赚 字段
    text = EVENTS_FILE.read_text(encoding="utf-8")
    assert "balance" not in text and "净值" not in text and "略赚" not in text

    rw = load(REWARDS_FILE)
    rewards = rw["rewards"]
    assert rw["schema"] == 3 and len(rewards) == 10
    assert [r["id"] for r in rewards[:5]] == [
        "reward_echo_origin", "reward_light_leap", "reward_balance_matrix",
        "reward_star_supply", "reward_final_plan"]
    for r in rewards[:5]:
        assert r["segments"] == [1, 2, 3]
        assert any(any("stage_values" in x for x in o["gain"]) for o in r["options"])
    assert [r["segments"] for r in rewards[5:8]] == [[2], [2], [2]]
    assert [r["segments"] for r in rewards[8:10]] == [[3], [3]]
    assert [r["title"] for r in rewards[5:]] == [
        "固件升级 · 算力扩容", "热更新 · 插件调试", "资源分配 · 进程调度",
        "内核调优 · 指令集强化", "版本回溯 · 归档恢复"]
    for r in rewards:
        assert r.get("text") and r["pick"] in (1, 2)
        assert 2 <= len(r["options"]) <= 4 and r["pick"] <= len(r["options"])
        for o in r["options"]:
            assert o.get("cost") == [] and o.get("label")
            assert not event_effects.check_effects(o.get("gain")), (r["id"], o["label"])
            assert o["gain"], r["id"]
    # 前五个数值奖励：中/后段直接落成 150% / 200% 的最终数字（不是唯一按比例，按设计表核对）。
    from memory_run.content.content_pools import get_reward
    hp_mid = get_reward("reward_echo_origin@2")["options"][1]["gain"][0]["delta"]
    hp_back = get_reward("reward_echo_origin@3")["options"][1]["gain"][0]["delta"]
    assert (hp_mid, hp_back) == (24, 32)
    sh_mid = get_reward("reward_light_leap@2")["options"][1]["gain"][0]["delta"]
    sh_back = get_reward("reward_light_leap@3")["options"][1]["gain"][0]["delta"]
    assert (sh_mid, sh_back) == (6, 8)
    cards_mid = get_reward("reward_light_leap@2")["options"][2]["gain"][0]["count"]
    cards_back = get_reward("reward_light_leap@3")["options"][2]["gain"][0]["count"]
    assert (cards_mid, cards_back) == (2, 2)
    assert get_reward("reward_heaven_forge@2") is not None
    assert get_reward("reward_heaven_forge@1") is None and get_reward("reward_heaven_forge@3") is None
    assert get_reward("reward_sky_vault@3") is not None and get_reward("reward_sky_vault@2") is None
    assert "reward_link" not in content_pools.reward_ids()
    print("EVENT CONTENT OK：18 选择事件 / 第一层奖励 10 模板（数值成长 5 + 中段专属 3 + 后段专属 2）")
    print("PLUGIN CONTENT OK：22 枚插件（21 直接获取 + 守护进程合成结果）/ 套装 SET_DAEMON / 商店权重配置")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
