# -*- coding: utf-8 -*-
"""事件节点三态 UI 回归：类型级标签、点击预览/切换、确认后交互与反馈。"""
import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.content import expanded_maps  # noqa: E402
from memory_run.const import W, H  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run.mapstate import MapState  # noqa: E402
from memory_run.run.runtime_flow import RuntimeSession  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import event_gallery as eg  # noqa: E402
from memory_run.ui.runtime_rooms import draw_runtime_session  # noqa: E402


def test_rough_labels():
    assert eg.rough_labels([{"type": "shards", "delta": 5}]) == ["碎片"]
    assert eg.rough_labels([{"type": "card_random", "count": 2},
                            {"type": "remove_card", "key": "SWEEP", "count": 1}]) == ["卡牌"]
    assert eg.rough_labels([{"type": "plugin_capacity", "delta": 1},
                            {"type": "grant_plugin", "id": "PLG_COPY"}]) == ["插件容量", "插件"]
    assert eg.rough_labels([{"type": "hp", "delta": -4},
                            {"type": "max_hp", "delta": -5}]) == ["生命", "生命上限"]
    assert eg.rough_labels([{"type": "work_cap", "delta": 2},
                            {"type": "work_regen_pct", "pct": 8}]) == ["工作内存上限", "工作内存恢复"]
    assert eg.rough_labels([]) == []
    for event in cp.load_events():
        for opt in event.get("options") or []:
            for side in ("cost", "gain"):
                labels = eg.rough_labels(opt.get(side) or [])
                assert len(labels) == len(set(labels))
                joined = "".join(labels)
                assert not any(ch.isdigit() for ch in joined), (event["id"], side, labels)
    print("[ok] 选项粗标签：只显示类型、同类去重、不含数值")


def test_session_and_states():
    pygame.init()
    screen = pygame.Surface((W, H))
    event = cp.get_event("EV_GATE_TWO_LOCKS")
    run = RunState(seed=7, deck_keys=["SWEEP", "CUT", "ECC"])
    session = RuntimeSession("c1", "event", event,
                             meta={"stage_label": "第一层 · 中段"})
    ui = draw_runtime_session(screen, session, run, 0.0, mouse=(1200, 450))
    assert session.phase == "choose" and len(ui["options"]) == 3
    assert ui["confirm"] is None and ui["back"] is None
    before = (run.hp, run.max_hp, run.speed, run.shards, [c.key for c in run.deck.cards])
    assert session.choose(run, 0) and session.phase == "preview"
    assert session.switch_choice(run, 1) and session.selected == 1
    assert session.switch_choice(run, 0) and session.selected == 0
    assert (run.hp, run.max_hp, run.speed, run.shards, [c.key for c in run.deck.cards]) == before
    ui = draw_runtime_session(screen, session, run, 0.0)
    assert ui["confirm"] is not None and ui["back"] is not None
    assert len(ui["options"]) == 3
    assert ui["options"][0].collidepoint(ui["confirm"].center)
    assert session.confirm_event(run) and session.phase == "feedback"
    ui = draw_runtime_session(screen, session, run, 0.0)
    assert ui["continue"] is not None and not ui["options"]

    # 非法 / 不可用切换不应改变原预览选项
    poor = RunState(seed=7, deck_keys=["CUT"])
    blocked = RuntimeSession("c2", "event", event)
    assert not blocked.choose(poor, 0) and blocked.phase == "choose"
    assert blocked.choose(poor, 1) and blocked.selected == 1
    assert not blocked.switch_choice(poor, 0) and blocked.selected == 1 and blocked.error
    assert blocked.switch_choice(poor, 2) and blocked.selected == 2 and not blocked.error
    print("[ok] 会话三态：选择→预览（可切换/返回）→确认→反馈，切换与失败不改资源")


def test_all_event_feedback_draw():
    pygame.init()
    screen = pygame.Surface((W, H))
    run = RunState(seed=13, deck_keys=["CUT", "SWEEP", "ECC"])
    count = 0
    for event in cp.load_events():
        for i in range(len(event.get("options") or [])):
            s = RuntimeSession("p-%s-%d" % (event["id"], i), "event", event,
                               meta={"stage_label": "第一层 · 中段"})
            s.selected, s.phase = i, "preview"
            ui = draw_runtime_session(screen, s, run, 0.0)
            assert ui["confirm"] is not None and ui["back"] is not None
            assert len(ui["options"]) == len(event["options"])
            s.phase = "feedback"
            ui = draw_runtime_session(screen, s, run, 0.0)
            assert ui["continue"] is not None and not ui["options"]
            count += 1
    print("[ok] 全事件 54 个选项均可绘制预览态与反馈态")


def test_app_click_flow():
    old = mapsave.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        mapsave.SAVE_PATH = Path(folder) / "run.json"
        base = expanded_maps.generate(0, "runtime")
        cid = MapState(copy.deepcopy(base)).reachable()[0]

        def map_with(kind, **payload):
            data = copy.deepcopy(base)
            node = next(c for c in data["commits"] if c["id"] == cid)
            for k in ("event", "reward", "level", "pool", "status"):
                node.pop(k, None)
            node["type"] = kind
            node.update(payload)
            return data

        def click(app, target):
            rect = app.ui[target] if isinstance(target, str) else target
            app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                                {"pos": rect.center, "button": 1}))

        from memory_run.ui.app import App
        app = App(fullscreen=False, headless=True)
        app.run = RunState(level=app.levels[0], seed=5, deck_keys=["SWEEP", "CUT", "ECC"])
        assert app.start_map(map_with("event", event="EV_GATE_TWO_LOCKS")) and app.map_enter_node(cid)
        assert app.runtime_session is not None
        assert "第一层" in (app.runtime_session.meta or {}).get("stage_label", "")
        app.draw()
        assert len(app.ui["options"]) == 3
        before = (app.run.hp, app.run.max_hp, app.run.speed, app.run.shards,
                  [c.key for c in app.run.deck.cards])
        click(app, app.ui["options"][0])
        assert app.runtime_session.phase == "preview" and app.runtime_session.selected == 0
        app.draw()
        assert app.ui["confirm"] is not None and app.ui["back"] is not None
        click(app, app.ui["options"][1])
        assert app.runtime_session.phase == "preview" and app.runtime_session.selected == 1
        assert (app.run.hp, app.run.max_hp, app.run.speed, app.run.shards,
                [c.key for c in app.run.deck.cards]) == before
        app.draw()
        click(app, app.ui["options"][0])
        assert app.runtime_session.selected == 0
        app.draw()
        click(app, "back")
        assert app.runtime_session.phase == "choose" and app.runtime_session.selected is None
        app.draw()
        click(app, app.ui["options"][0])
        app.draw()
        click(app, "confirm")
        assert app.runtime_session.phase == "feedback"
        after = (app.run.hp, app.run.max_hp, app.run.speed, app.run.shards,
                 [c.key for c in app.run.deck.cards])
        assert "SWEEP" not in after[4], after
        app.draw()
        assert app.ui["continue"] is not None and not app.ui["options"]
        click(app, "continue")
        assert app.state == "map" and cid in app.map_state.cleared
        assert (after[0], after[1], after[2], after[3]) == (
            app.run.hp, app.run.max_hp, app.run.speed, app.run.shards)
    mapsave.SAVE_PATH = old
    print("[ok] App 点击流转：选法→预览→切选项 / 返回→确认→交互→继续；确认按钮在展开卡内可点")


def main():
    test_rough_labels()
    test_session_and_states()
    test_all_event_feedback_draw()
    test_app_click_flow()
    pygame.quit()
    print("\nEVENT UI OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
