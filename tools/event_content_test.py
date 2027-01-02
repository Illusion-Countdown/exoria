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
EVENTS_L2_FILE = ROOT / "memory_run" / "content" / "events" / "events_layer2.json"
REWARDS_FILE = ROOT / "memory_run" / "content" / "rewards" / "rewards.json"
REWARDS_L2_FILE = ROOT / "memory_run" / "content" / "rewards" / "rewards_layer2.json"
PUNISHMENTS_FILE = ROOT / "memory_run" / "content" / "events" / "punishments.json"
SOLO = {"EV_READONLY_BACKSIDE", "EV_LAST_STACK_FRAME", "EV_GC_EVE",
        "EV_ECNU_RB_TREE", "EV_ROOT_CLOCK_TOWER"}
ALLOWED_FIXED_CARDS = {"COMPRESS", "SWEEP", "SHIELD", "STRIKE", "RECHARGE", "REGEN", "CUT"}
ALLOWED_EFFECTS = set(event_effects.KNOWN_TYPES)
PLUGIN_IDS = {
    "PLG_STATIC_INLINE", "PLG_OPTIMIZER", "PLG_MEM_DEFRAG", "PLG_WRITE_THROUGH",
    "PLG_OFFLINE_SYNC", "PLG_RECEIPT", "PLG_CRON_WRITE", "PLG_LOW_MEM_GUARD",
    "PLG_DEBUG_VIEW", "PLG_UNATTENDED", "PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY",
    "PLG_PARITY_BIT", "PLG_DAEMON", "PLG_COPY", "PLG_COMPOUND_INTEREST",
    "PLG_CLEAR_REBATE", "PLG_EVENT_DIVIDEND", "PLG_SHOP_MEMBER", "PLG_FULL_POWER",
    "PLG_MEMORY_COMPRESS", "PLG_CACHE_WARMUP",
    "PLG_BRANCH_PREDICT", "PLG_WATCHDOG", "PLG_GC_RECLAIM", "PLG_L1_PREFETCH",
    "PLG_ZERO_COPY", "PLG_RING_BUFFER", "PLG_SPECULATIVE",
    "PLG_RARE_RADAR", "PLG_VIP_COUPON", "PLG_FATE_REVERSAL",
    "PLG_CYCLE_ENGINE", "PLG_CRIT_DYNAMO", "PLG_SHARD_OVERLOAD",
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
        if kind == "grant_plugin":
            assert eff.get("id") in PLUGIN_IDS or eff.get("pool") == "runtime_plugin"
            if eff.get("id"):
                assert plugin_pool.get_plugin(eff["id"]) is not None
                assert eff.get("count", 1) == 1
            else:
                assert eff.get("count", 1) in (1, 2)
        if kind == "plugin_capacity":
            assert eff["delta"] == 1


def main():
    # 插件目录：22 枚（21 可直接获取 + 1 合成结果），直接喂给 main 的运行时校验。
    plugins = plugin_pool.load_plugins()
    assert {p["id"] for p in plugins} == PLUGIN_IDS
    assert len(plugins) == 35
    from memory_run.run import plugin_runtime as pr
    catalog = load(ROOT / "memory_run" / "content" / "plugins" / "plugins.json")
    assert pr.validate_catalog(catalog) == []
    direct = [p for p in plugins if not p.get("synthesis_only")]
    assert len(direct) == 34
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
    assert data["schema"] == 3 and data["pool"] == "runtime_event_pool" and len(events) == 23
    assert len({e["id"] for e in events}) == 23 and {e["id"] for e in events} >= SOLO
    assert sum(e["mode"] == "npc" for e in events) == 18
    assert sum(e["mode"] == "solo" for e in events) == 5
    assert {e["id"] for e in events if e["mode"] == "solo"} == SOLO
    # 每个 NPC 事件均遵守「角色主名 + 下方小字概念注释」规范
    for e in events:
        if e["mode"] == "npc":
            assert str(e.get("npc_concept") or "").strip(), "%s 缺少 npc_concept 概念注释" % e["id"]
    # 第一层 18 个事件按前 8 / 中 7 / 后 3 分段
    seg_counts = {1: 0, 2: 0, 3: 0}
    for e in events:
        assert e["structure"] == "choice" and e.get("in_pool") is True and e["body"]
        assert e.get("segments") in ([1], [2], [3]), e["id"]
        seg_counts[e["segments"][0]] += 1
        if e["mode"] == "npc":
            assert len(e["characters"]) >= 2 and any(n != "我" for n in e["characters"])
        else:
            assert e["characters"] == ["我"]
        opts = e["options"]
        assert len(opts) == 3, "%s 应为三选项" % e["id"]
        for o in opts:
            where = "%s/%s" % (e["id"], o["label"])
            assert not event_effects.check_requires_schema(o.get("requires")), where + " requires 非法"
            check_list(o["cost"], where + " cost")
            check_list(o["gain"], where + " gain", allow_empty=False)
            assert (o["cost"] or o.get("requires")), where + " 必须有代价或条件"
            assert o["feedback"].strip(), where + " 缺少反馈"
            # 后段不再奖励碎片
            if e["segments"] == [3]:
                assert all(x["type"] != "shards" for x in o["gain"]), where + " 后段不应给碎片"
    assert seg_counts == {1: 11, 2: 8, 3: 4}, seg_counts
    # 验证第二层独立事件池（21 条）
    data2 = load(EVENTS_L2_FILE)
    events2 = data2["events"]
    assert data2["schema"] == 3 and len(events2) == 21 and len({e["id"] for e in events2}) == 21
    for e in events2:
        if e["mode"] == "npc":
            assert str(e.get("npc_concept") or "").strip(), "%s 缺少 npc_concept 概念注释" % e["id"]
    for e in events2:
        assert e["structure"] == "choice" and len(e["options"]) == 3 and e["body"]
        for o in e["options"]:
            where = "%s/%s" % (e["id"], o["label"])
            assert not event_effects.check_requires_schema(o.get("requires")), where
            check_list(o["cost"], where + " cost")
            check_list(o["gain"], where + " gain", allow_empty=False)
            assert o["cost"] or o.get("requires"), where
    # 验证惩罚房（6 条，每间至少保留一条无条件可执行代价）
    puns = load(PUNISHMENTS_FILE)["punishments"]
    assert len(puns) == 6
    for p in puns:
        assert p.get("title") and p.get("body") and p.get("options")
        for o in p["options"]:
            check_list(o.get("cost") or [], p["id"] + " cost", allow_empty=False)
        assert any(
            all(c["type"] in ("hp", "max_hp", "speed", "necro") for c in o.get("cost") or [])
            for o in p["options"]
        ), "%s 必须至少有一个永不死锁的基础代价选项" % p["id"]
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
    # 验证第二层 8 个奖励模板（#358）
    rw2 = load(REWARDS_L2_FILE)["rewards"]
    assert len(rw2) == 8
    for r in rw2:
        assert r.get("text") and 1 <= int(r.get("pick", 1)) <= len(r["options"]) <= 4
        for o in r["options"]:
            assert o.get("cost") == [] and o.get("label") and o.get("gain")
            assert not event_effects.check_effects(o.get("gain")), (r["id"], o["label"])
    assert get_reward("reward_l2_microarch_clock@2")["options"][0]["gain"][0]["delta"] == 3
    assert get_reward("reward_l2_microarch_clock@3")["options"][1]["gain"][0]["pct"] == 20
    assert get_reward("reward_l2_service_mesh@2") is not None and get_reward("reward_l2_service_mesh@3") is None
    assert get_reward("reward_l2_cold_backup@3") is not None and get_reward("reward_l2_cold_backup@2") is None
    print("EVENT CONTENT OK：第一层 23 事件 + 第二层 21 事件 + 6 惩罚房 / 两层 18 奖励模板")
    print("PLUGIN CONTENT OK：22 枚插件（21 直接获取 + 守护进程合成结果）/ 套装 SET_DAEMON / 商店权重配置")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
