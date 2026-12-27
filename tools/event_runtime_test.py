# -*- coding: utf-8 -*-
"""人物交互重写版运行时回归：原子结算、升级/插件、奖励、内容池、会话、headless UI。"""
import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pygame  # noqa: E402
from memory_run.run import event_effects as ee  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.run.mapstate import MapState  # noqa: E402
from memory_run.run.runtime_flow import RuntimeSession  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.content import mapgen  # noqa: E402


def snapshot(run):
    return (float(run.hp), float(run.max_hp), float(run.speed), int(run.shards),
            [(c.key, bool(c.up), getattr(c, "anchor", None)) for c in run.deck.cards],
            sorted(run.deck.grid.dead), list(run.plugins), int(run.plugin_capacity),
            copy.deepcopy(getattr(run, "plugin_state", None)),
            copy.deepcopy(run.stats), run.rng.getstate())


def test_engine():
    run = RunState(seed=1, deck_keys=["CUT", "ECC", "ECC"])
    run.hp, run.max_hp, run.shards = 2, 106, 1
    assert ee.apply_effects(run, [{"type": "hp", "delta": -99}])[1] == [] and run.hp == 1.0
    assert ee.apply_effects(run, [{"type": "hp", "delta": 999}])[1] == [] and run.hp == run.max_hp == 106.0
    before = snapshot(run)
    assert not ee.apply_effects(run, [{"type": "shards", "delta": -2}])[0] and snapshot(run) == before
    assert ee.apply_effects(run, [{"type": "shards", "delta": 2}])[1] == [] and run.shards == 3
    # 交出指定牌换插件；无「横扫」失败零变化；有两张只交一张
    run = RunState(seed=10, deck_keys=["CUT", "SWEEP", "SWEEP"])
    opt = cp.get_event("EV_GATE_TWO_LOCKS")["options"][0]
    assert ee.apply_option(run, opt)["ok"] and len(run.deck.cards_of("SWEEP")) == 1 and run.plugins == ["PLG_PARITY_BIT"]
    poor = RunState(seed=2, deck_keys=["CUT"])
    before = snapshot(poor)
    assert not ee.apply_option(poor, opt)["ok"] and snapshot(poor) == before
    # 原子回滚：代价扣血后收益给不存在的牌
    run = RunState(seed=3, deck_keys=["ECC"])
    run.hp, run.shards = 60, 2
    before = snapshot(run)
    bad = {"cost": [{"type": "hp", "delta": -5}, {"type": "shards", "delta": -1}],
           "gain": [{"type": "remove_card", "key": "ECC"}, {"type": "card", "key": "NO_SUCH"}]}
    assert not ee.apply_option(run, bad)["ok"] and snapshot(run) == before
    # 升级牌：++ 标记、存档、无牌空操作
    run = RunState(seed=4, deck_keys=["CUT", "ECC"])
    assert ee.apply_effects(run, [{"type": "upgrade_card"}])[1] == [] and sum(c.up for c in run.deck.cards) == 1
    assert ee.apply_effects(run, [{"type": "upgrade_card", "key": "ECC"}])[1] == [] and run.deck.cards_of("ECC")[0].up
    # 插件授予/重复/满位/扩槽
    run = RunState(seed=5, deck_keys=["CUT"])
    run.hp = 50
    gift = cp.get_event("EV_RETRY_THIRTEEN")["options"][0]
    assert gift["gain"] == [{"type": "grant_plugin", "id": "PLG_CRON_WRITE"}]
    assert ee.apply_option(run, gift)["ok"] and run.plugins == ["PLG_CRON_WRITE"] and run.hp == 44.0
    after = snapshot(run)
    assert not ee.apply_option(run, gift)["ok"] and snapshot(run) == after
    run.plugins = ["PLG_COPY", "PLG_PARITY_BIT", "PLG_MEM_DEFRAG", "PLG_CRON_WRITE"]
    before = snapshot(run)
    assert not ee.apply_option(run, gift)["ok"] and snapshot(run) == before
    assert ee.apply_effects(run, [{"type": "plugin_capacity", "delta": 1}])[1] == [] and run.plugin_capacity == 5
    pool_run = RunState(seed=6, deck_keys=["CUT"])
    assert ee.apply_effects(pool_run, [{"type": "grant_plugin", "pool": "runtime_plugin"}])[1] == []
    assert len(pool_run.plugins) == 1 and pool_run.plugins[0].startswith("PLG_")
    pool_run.plugins = ["PLG_COPY", "PLG_OPTIMIZER"]
    pool_run.plugin_capacity = 5
    restored = RunState(seed=7)
    mapsave.restore_run(restored, mapsave.capture_run(pool_run))
    assert restored.plugins == ["PLG_COPY", "PLG_OPTIMIZER"] and restored.plugin_capacity == 5
    # #258：满容量 grant_plugin 需要替换；取消/非法替换不扣代价并完整回滚，包括套标记。
    run = RunState(seed=11, deck_keys=["CUT"])
    run.hp = 80
    run.plugins = ["PLG_OPTIMIZER", "PLG_FULL_POWER", "PLG_DEBUG_VIEW", "PLG_COPY"]
    plain_opt = {"cost": [{"type": "hp", "delta": -6}],
                 "gain": [{"type": "grant_plugin", "id": "PLG_STATIC_INLINE"}]}
    before = snapshot(run)
    cancelled = ee.apply_option(run, plain_opt)
    assert not cancelled["ok"] and "需要先替换" in cancelled["errors"][0]
    assert snapshot(run) == before, "取消替换必须整项不执行、零代价"
    bad_replace = ee.apply_option(run, plain_opt, replacements=["PLG_NOT_INSTALLED"])
    assert not bad_replace["ok"] and snapshot(run) == before
    replaced = ee.apply_option(run, plain_opt, replacements="PLG_COPY")
    assert replaced["ok"], replaced
    assert run.plugins == ["PLG_OPTIMIZER", "PLG_FULL_POWER", "PLG_DEBUG_VIEW", "PLG_STATIC_INLINE"]
    assert run.hp == 74.0 and run.plugin_capacity == 4
    # #258：热插拔（失去 1 随机已装，获得 2 随机插件），同 seed 完全可复现。
    def _hot_run():
        r = RunState(seed=12, deck_keys=["CUT"])
        r.hp = 80
        assert ee.apply_effects(r, [
            {"type": "grant_plugin", "id": "PLG_OPTIMIZER"},
            {"type": "grant_plugin", "id": "PLG_FULL_POWER"}])[1] == []
        return r
    hot = cp.get_event("EV_HOT_SWAP")
    hot_opt = hot["options"][0]
    r1, r2 = _hot_run(), _hot_run()
    assert ee.check_option(r1, hot_opt) == []
    res1, res2 = ee.apply_option(r1, hot_opt), ee.apply_option(r2, hot_opt)
    assert res1["ok"] and res2["ok"], (res1, res2)
    assert r1.plugins == r2.plugins and len(r1.plugins) == 3
    assert len(set(r1.plugins)) == 3 and r1.plugin_capacity == 4
    assert len(set(r1.plugins) & {"PLG_OPTIMIZER", "PLG_FULL_POWER"}) == 1
    fresh = RunState(seed=12, deck_keys=["CUT"])
    before = snapshot(fresh)
    assert ee.check_option(fresh, hot_opt), "没有已装插件时热插拔不可选"
    assert not ee.apply_option(fresh, hot_opt)["ok"] and snapshot(fresh) == before
    full_hot = _hot_run()
    full_hot.plugins += ["PLG_DEBUG_VIEW", "PLG_COPY"]
    before = snapshot(full_hot)
    assert any("需要先替换" in x for x in ee.check_option(full_hot, hot_opt)), \
        "满容量时净增 1 枚的热插拔不可选，必须先腾出空位"
    assert not ee.apply_option(full_hot, hot_opt)["ok"] and snapshot(full_hot) == before
    narrow = _hot_run()
    narrow.level = dict(narrow.level or {}, plugin_config={
        "pool": ["PLG_OPTIMIZER", "PLG_FULL_POWER"], "capacity": 4})
    assert any("没有足够的插件可授予" in x for x in ee.check_option(narrow, hot_opt)), \
        "失去 1 后候选不足 2 时应判为不可选"
    # 两个授予逐枚走运行时；第三件组件自动合成守护进程（占 1 名额）。
    synth_run = RunState(seed=13, deck_keys=["CUT"])
    assert ee.apply_effects(synth_run, [
        {"type": "grant_plugin", "id": "PLG_INLINE_CACHE"},
        {"type": "grant_plugin", "id": "PLG_REDUNDANT_COPY"},
        {"type": "grant_plugin", "id": "PLG_PARITY_BIT"}])[1] == []
    assert synth_run.plugins == ["PLG_DAEMON"] and synth_run.plugin_state["completed_sets"] == ["SET_DAEMON"]
    # #258：扩容事件以永久基础数值换名额；1 次 +1，容量上限 6，第三次不可选且零变化。
    expand = cp.get_event("EV_PLUGIN_EXPANSION")
    ex = RunState(seed=14, deck_keys=["CUT"])
    assert ex.max_hp == 115 and ex.speed == 268 and ex.plugin_capacity == 4
    assert ee.apply_option(ex, expand["options"][0])["ok"]
    assert ex.max_hp == 105 and ex.plugin_capacity == 5 and ex.hp <= ex.max_hp
    assert ee.apply_option(ex, expand["options"][1])["ok"]
    assert ex.speed == 244 and ex.plugin_capacity == 6
    before = snapshot(ex)
    third = ee.apply_option(ex, expand["options"][0])
    assert not third["ok"] and any("最多 6" in x for x in third["errors"])
    assert snapshot(ex) == before
    # 全量 54 选项 + 奖励全部选项在真实 RunState 可结算
    n = 0
    for e in cp.load_events():
        for o in e["options"]:
            r = RunState(seed=100 + n, deck_keys=["CUT", "SWEEP", "ECC"])
            r.hp, r.shards = 80, 8
            if e["id"] == "EV_HOT_SWAP" and o["id"] == "opt_1":
                assert ee.apply_effects(r, [
                    {"type": "grant_plugin", "id": "PLG_DEBUG_VIEW"},
                    {"type": "grant_plugin", "id": "PLG_OPTIMIZER"}])[1] == []
            res = ee.apply_option(r, o)
            assert res["ok"], (e["id"], o["label"], res)
            assert 1 <= r.hp <= r.max_hp and r.shards >= 0 and r.speed >= 40 and len(r.plugins) <= r.plugin_capacity
            n += 1
    assert n == 54
    resolved_rewards = []
    for raw in cp.load_rewards():
        for seg in cp.reward_segments(raw):
            resolved_rewards.append(cp.get_reward("%s@%d" % (raw["id"], seg)))
    assert len(resolved_rewards) == 5 * 3 + 5
    for rw in resolved_rewards:
        for i in range(len(rw["options"])):
            picks = [i] if rw["pick"] == 1 else [i, (i + 1) % len(rw["options"])]
            r = RunState(seed=200 + i, deck_keys=["CUT", "SWEEP", "ECC"])
            r.hp = 50
            r.map = MapState(mapgen.generate(0))
            res = ee.apply_reward(r, rw, picks)
            assert res["ok"], (rw["id"], picks, res)
            assert 1 <= r.hp <= r.max_hp and len(r.plugins) <= r.plugin_capacity and r.shards >= 0
    backup = cp.get_reward("reward_final_plan@2")
    r = RunState(seed=8)
    before = snapshot(r)
    for bad_pick in ([0], [0, 0], [0, 1, 2], [99], ["no_such"]):
        assert not ee.apply_reward(r, backup, bad_pick)["ok"] and snapshot(r) == before
    print("ENGINE OK：原子回滚、卡牌升级、插件授予/替换/热插拔/扩槽/存档、54 选项与 20 份奖励变体全量结算")


def test_pool_and_sessions():
    assert cp.content_ready() and len(cp.event_ids()) == 18 and len(cp.pool_event_ids()) == 18
    assert cp.get_exit_event() is None
    data = mapgen.generate(0)
    nodes = [c for c in data["commits"] if c["type"] == "event"]
    assert len(nodes) == 6 and len({c["event"] for c in nodes}) == 6 and all(c.get("status") != "placeholder" for c in nodes)
    assert not data["commits"][-1].get("event")
    assert cp.resolve_node(nodes[0])["id"] == nodes[0]["event"]
    r = RunState(seed=42, deck_keys=["CUT", "SWEEP", "ECC"])
    r.hp, r.shards = 60, 1
    s = RuntimeSession("c1", "event", cp.get_event("EV_RETRY_THIRTEEN"))
    before = snapshot(r)
    assert s.choose(r, 2) and s.phase == "preview" and snapshot(r) == before
    assert s.cancel_preview() and s.choose(r, 2) and s.confirm_event(r) and s.phase == "feedback"
    assert r.hp == 64.0 and r.speed == 260.0 and not s.confirm_event(r)
    poor = RunState(seed=43, deck_keys=["CUT"])
    before = snapshot(poor)
    assert not RuntimeSession("c1", "event", cp.get_event("EV_GATE_TWO_LOCKS")).choose(poor, 0) and snapshot(poor) == before
    assert not RuntimeSession("c2", "event", cp.get_event("EV_PAGE_FAULT")).choose(poor, 0) and snapshot(poor) == before
    reward = RuntimeSession("a1", "reward", cp.get_reward("reward_star_ring_workshop@2"))
    r = RunState(seed=44)
    before = snapshot(r)
    assert reward.toggle_reward(1) and reward.reward_ready
    assert reward.confirm_reward(r) and len(r.plugins) == 1
    assert r.plugins[0] in {"PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT"}
    assert not reward.confirm_reward(r)
    print("POOL/SESSION OK：18 事件进池、《歌词》已取消、预览不扣资源、确认只结算一次")


def test_ui():
    from memory_run.ui.app import App
    old = mapsave.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        mapsave.SAVE_PATH = Path(folder) / "run.json"
        base = mapgen.generate(0)
        cid = MapState(copy.deepcopy(base)).reachable()[0]

        def map_with(kind, **payload):
            d = copy.deepcopy(base)
            n = next(c for c in d["commits"] if c["id"] == cid)
            for k in ("event", "reward", "level", "pool", "status"):
                n.pop(k, None)
            n["type"] = kind
            n.update(payload)
            return d

        def click(app, target):
            rect = app.ui[target] if isinstance(target, str) else target
            app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": rect.center, "button": 1}))

        app = App(fullscreen=False, headless=True)
        app.run = RunState(level=app.levels[0], seed=5, deck_keys=["CUT", "SWEEP", "ECC"])
        app.run.hp, app.run.shards = 50, 2
        assert app.start_map(map_with("event", event="EV_RETRY_THIRTEEN")) and app.map_enter_node(cid)
        assert app.state == "runtime_room" and app.runtime_session.phase == "choose"
        app.draw()
        assert len(app.ui["options"]) == 3
        before = snapshot(app.run)
        click(app, app.ui["options"][2])
        assert app.runtime_session.phase == "preview" and snapshot(app.run) == before
        app.draw()
        assert app.ui["confirm"] is not None and app.ui["back"] is not None
        click(app, "confirm")
        assert app.runtime_session.phase == "feedback" and app.run.hp == 54.0 and app.run.speed == 260.0
        after = snapshot(app.run)
        app.draw()
        assert app.ui.get("continue") is not None and not app.ui.get("options")
        click(app, "continue")
        assert app.state == "map" and cid in app.map_state.cleared and snapshot(app.run) == after
        assert not app.map_enter_node(cid) and snapshot(app.run) == after

        app2 = App(fullscreen=False, headless=True)
        app2.run = RunState(level=app2.levels[0], seed=6, deck_keys=["CUT"])
        app2.run.hp, app2.run.shards = 60, 0
        assert app2.start_map(map_with("event", event="EV_GATE_TWO_LOCKS")) and app2.map_enter_node(cid)
        app2.draw()
        before = snapshot(app2.run)
        click(app2, app2.ui["options"][0])
        assert app2.runtime_session.phase == "choose" and app2.runtime_session.error and snapshot(app2.run) == before

        app3 = App(fullscreen=False, headless=True)
        app3.run = RunState(level=app3.levels[0], seed=7, deck_keys=["CUT"])
        app3.run.hp = 40
        assert app3.start_map(map_with("reward", reward="reward_echo_origin@2")) and app3.map_enter_node(cid)
        app3.draw()
        before = snapshot(app3.run)
        click(app3, app3.ui["options"][1])
        assert app3.runtime_session.reward_ready and snapshot(app3.run) == before
        app3.draw()
        click(app3, "confirm")
        assert app3.runtime_session.phase == "feedback" and app3.run.hp == 64.0
        after3 = snapshot(app3.run)
        app3.draw()
        click(app3, "continue")
        assert app3.state == "map" and cid in app3.map_state.cleared and snapshot(app3.run) == after3
    mapsave.SAVE_PATH = old
    pygame.quit()
    print("UI OK：人物事件预览/确认/反馈/完成、不可支付零变化、插件奖励领取并保存")


def main():
    test_engine()
    test_pool_and_sessions()
    test_ui()
    print("\nEVENT RUNTIME OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
