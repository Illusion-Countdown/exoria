# -*- coding: utf-8 -*-
"""#350 第一层奖励房：模板文案 / 新效果中文 / 自选目标 UI 与回传接口。"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H  # noqa: E402
from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.run import event_effects as ee  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run import reward_targets as rt  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.run.runtime_flow import RuntimeSession  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.ui import reward_gallery, reward_picker  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.runtime_rooms import effect_text, effects_text, _localize_log  # noqa: E402


def snap(run):
    return (
        float(run.hp), float(run.max_hp), float(run.speed), int(run.shards),
        tuple((c.uid, c.key, bool(c.up), int(getattr(c, "work_discount", 0) or 0))
              for c in run.deck.cards),
        tuple(sorted(run.deck.grid.dead)), tuple(run.plugins),
        int(run.plugin_capacity), run.rng.getstate(),
    )


def draw_capture(session, run):
    labels = []
    original = reward_gallery.text

    def spy(screen, value, *args, **kwargs):
        labels.append(str(value))
        return original(screen, value, *args, **kwargs)

    screen = pygame.Surface((W, H))
    reward_gallery.text = spy
    try:
        ui = reward_gallery.draw(screen, session, run, 0.25,
                                 effects_text, _localize_log)
    finally:
        reward_gallery.text = original
    return screen, ui, labels


def test_effect_texts_cover_all_new_effects():
    assert "内存格 +5" in effect_text({"type": "memory_cells", "delta": 5})
    assert "工作上限 +3" in effect_text({"type": "work_cap", "delta": 3})
    assert "工作回充 +25%" in effect_text(
        {"type": "work_regen_pct", "pct": 25})
    assert "WRITE 伤害 +9" in effect_text(
        {"type": "write_power", "delta": 9})
    assert "WRITE +18%" in effect_text(
        {"type": "write_damage_pct", "pct": 18})
    assert "存储 +2 格" in effect_text(
        {"type": "backpack_capacity", "delta": 2})
    assert "手牌" in effect_text(
        {"type": "backpack_capacity", "delta": 2})
    assert "稀有牌 5选2" in effect_text(
        {"type": "card_draft", "show": 5, "count": 2, "rarity": 2})
    assert "3选1" in effect_text(
        {"type": "card_draft", "show": 3, "count": 1, "upgraded": True})
    assert "减费 −1" in effect_text(
        {"type": "card_work_discount", "show": 4, "count": 2})
    assert "套装组件" in effect_text({"type": "grant_set_piece", "count": 1})
    assert "卸下" in effect_text(
        {"type": "uninstall_random_plugin", "count": 1})
    assert "REVERT +4" in effect_text({"type": "rewind", "delta": 4})
    assert "MERGE +1" in effect_text({"type": "jump", "delta": 1})
    assert "×2" in effect_text({"type": "card", "key": "SHIELD", "count": 2})
    assert "自选 1 张牌升级" in effect_text(
        {"type": "upgrade_card", "count": 1})
    assert "洗回次数" in effect_text({"type": "card_uses", "delta": 1})
    assert "内存回复" in effect_text(
        {"type": "stat_level", "stat": "work_regen", "delta": 1})

    raw = json.loads((ROOT / "memory_run" / "content" / "rewards" /
                      "rewards.json").read_text(encoding="utf-8"))
    seen = set()
    for reward in raw["rewards"]:
        for opt in reward["options"]:
            for eff in opt.get("gain") or []:
                seen.add(eff["type"])
                text = effect_text(eff)
                assert text and text != eff["type"], (eff["type"], text)
    # 已接入的 23 种收益效果都应有玩家可读的中文（含洗回次数与等级制属性提升），不能漏回原始 type。
    assert len(seen) == 23, sorted(seen)
    print("[ok] 新效果中文覆盖：内存/工作/写入/洗回/等级提升/背包/选牌/选插件/回溯跳跃等 23 类")


def test_gallery_shows_template_text_and_effect_cards():
    run = RunState(seed=21, deck_keys=["CUT", "CUT", "ECC"])
    content = cp.get_reward("reward_final_throne@3")
    session = RuntimeSession("c350", "reward", content)
    _screen, ui, labels = draw_capture(session, run)
    joined = "\n".join(labels)
    flat = "".join(joined.split())
    assert "".join(str(content["text"]).split()) in flat, joined
    assert len(ui["options"]) == 4
    assert "确认领取" in joined
    assert "插件扩容" in joined and "镜像抽取" in joined
    assert "双卡减费" in joined and "指令强化" in joined
    # 新效果的中文说明直接进奖励卡（非原始字段名/通用随机提示）。
    assert "卡牌3选1（++）" in flat, joined
    assert "自选2张牌减费−1" in flat, joined
    assert "WRITE伤害+9" in flat, joined

    # 另一个模板：背包/恢复/卡牌等纯收益卡片也使用它自己的 text，不回落通用提示。
    content2 = cp.get_reward("reward_balance_matrix@1")
    s2 = RuntimeSession("c350b", "reward", content2)
    _screen, ui2, labels2 = draw_capture(s2, run)
    flat2 = "".join(("\n".join(labels2)).split())
    assert "".join(str(content2["text"]).split()) in flat2
    assert "存储+2格" in flat2
    assert len(ui2["options"]) == 4

    # 全量 10 模板 × 3 段的已解析奖励都能画，选项数不被 new gallery 改丢。
    drawn = 0
    screen = pygame.Surface((W, H))
    for reward in json.loads((ROOT / "memory_run" / "content" / "rewards" /
                              "rewards.json").read_text(encoding="utf-8"))["rewards"]:
        for seg in (1, 2, 3):
            resolved = cp.get_reward("%s@%d" % (reward["id"], seg))
            if resolved is None:
                continue
            ui3 = reward_gallery.draw(
                screen, RuntimeSession("c350x", "reward", resolved), run,
                0.1, effects_text, _localize_log)
            assert len(ui3["options"]) == len(resolved["options"])
            drawn += 1
    assert drawn == 20, drawn
    print("[ok] 奖励房读取模板 text，卡片展示新效果中文与选数")


def test_all_five_target_types_open_and_commit_through_picker():
    cases = [
        ("card_draft", "reward_spirit_sanctum@2", [2], False),
        ("card_work_discount", "reward_star_ring_workshop@2", [3], False),
        ("upgrade_card", "reward_heaven_forge@2", [2, 3], False),
        ("grant_set_piece", "reward_star_ring_workshop@2", [1], False),
        ("uninstall_random_plugin", "reward_star_ring_workshop@2", [2], True),
    ]
    for typ, rid, picks, install_first in cases:
        run = RunState(seed=31, deck_keys=["CUT", "CUT", "ECC", "SWEEP"])
        if install_first:
            cat = pr.load_plugin_catalog()
            pid = next(iter(cat.plugins))
            assert pr.grant_plugin(run, plugin_id=pid, catalog=cat).get("ok")
        session = RuntimeSession("c350_" + typ, "reward", cp.get_reward(rid))
        for index in picks:
            assert session.toggle_reward(index)
        assert session.reward_ready
        rng_before = run.rng.getstate()
        before = snap(run)
        before_deck = len(run.deck.cards)
        assert reward_picker.advance(session, run), (typ, session.error)
        picker = getattr(session, "picker", None)
        assert picker is not None and picker.group is not None, typ
        assert picker.group["type"] == typ, (typ, picker.group["title"])
        assert snap(run) == before, (typ, "preview changed run")
        assert run.rng.getstate() == rng_before, (typ, "prepare consumed RNG")

        screen = pygame.Surface((W, H))
        ui = reward_gallery.draw(screen, session, run, 0.25,
                                 effects_text, _localize_log)
        assert ui["options"], typ
        chosen_groups = []
        for _guard in range(12):
            picker = getattr(session, "picker", None)
            if session.phase == "feedback":
                break
            if picker is None:
                assert reward_picker.advance(session, run), (typ, session.error)
                continue
            if picker.group is not None:
                need = int(picker.group["count"])
                chosen_groups.append([
                    picker.group["items"][i]["id"] for i in range(need)])
                for i in range(need):
                    assert picker.toggle(i) == "", (typ, i, session.error)
                assert picker.ready
                assert reward_picker.advance(session, run), (typ, session.error)
            else:
                assert reward_picker.advance(session, run), (typ, session.error)
        assert session.phase == "feedback" and session.result.get("ok"), (
            typ, session.error, getattr(session, "result", None))
        assert chosen_groups and session.result.get("picked") == [
            session.options[i].get("id") for i in session.selected]
        assert run.rng.getstate() == rng_before, (typ, "commit consumed RNG")
        if typ == "card_draft":
            assert len(run.deck.cards) == before_deck + sum(
                len(group) for group in chosen_groups)
            assert sorted(c.key for c in run.deck.cards[before_deck:]) == \
                sorted(chosen_groups[0])
        elif typ == "card_work_discount":
            changed = [c for c in run.deck.cards if c.work_discount > 0]
            assert len(changed) == len(chosen_groups[0]), typ
        elif typ == "upgrade_card":
            changed = [c for c in run.deck.cards if c.up]
            assert len(changed) == len(chosen_groups[0]), typ
        elif typ == "grant_set_piece":
            assert len(run.plugins) == 1, typ
        elif typ == "uninstall_random_plugin":
            assert run.plugins == [], typ
    print("[ok] 五类自选目标都能从 UI 打开、选择、确认；提交走 prepare/commit，预览不耗 RNG")


def press(app, key):
    app.ev_runtime_room(pygame.event.Event(pygame.KEYDOWN, {"key": key}))


def click_ui(app, key):
    if isinstance(key, tuple):
        key = app.ui[key[0]][key[1]]
    app.ev_runtime_room(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {"pos": key.center, "button": 1}))


def test_app_ui_flow_pointer_keyboard_review_and_back():
    old = mapsave.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        mapsave.SAVE_PATH = Path(folder) / "run.json"
        app = App(fullscreen=False, headless=True)
        app.run = RunState(seed=21, deck_keys=["CUT", "CUT", "ECC"])
        app.state = "runtime_room"
        app.runtime_session = RuntimeSession(
            "c350", "reward", cp.get_reward("reward_final_throne@3"))
        session = app.runtime_session
        app.draw()
        base = snap(app.run)
        rng0 = app.run.rng.getstate()
        assert len(app.ui["options"]) == 4
        assert app.ui["confirm"] is not None

        # 点第一张牌：镜像抽取；点第三张牌：双卡减费。选择不扣任何资源。
        click_ui(app, ("options", 1))
        app.draw()
        click_ui(app, ("options", 2))
        app.draw()
        assert session.selected == [1, 2] and session.reward_ready
        assert snap(app.run) == base and app.run.rng.getstate() == rng0

        press(app, pygame.K_RETURN)
        app.draw()
        pick = getattr(session, "picker", None)
        assert pick is not None and pick.step == 0
        assert session.phase == "choose" and session.error == ""
        assert snap(app.run) == base and app.run.rng.getstate() == rng0
        assert len(app.ui["options"]) == len(pick.group["items"]) == 3

        first_i = pick.group["items"][0]
        click_ui(app, ("options", 0))
        app.draw()
        assert pick.picks[0] == [first_i["id"]]
        press(app, pygame.K_RETURN)
        app.draw()
        assert pick.step == 1 and len(app.ui["options"]) == 3
        second_items = pick.group["items"]
        click_ui(app, ("options", 0))
        app.draw()
        click_ui(app, ("options", 2))
        app.draw()
        assert pick.picks[1] == [second_items[0]["id"], second_items[2]["id"]]
        assert pick.ready

        press(app, pygame.K_RETURN)
        app.draw()
        assert pick.step == 2 and pick.group is None
        assert not session.can_finish and app.ui.get("options") == []
        assert app.ui.get("confirm") is not None and snap(app.run) == base

        press(app, pygame.K_RETURN)
        app.draw()
        assert session.phase == "feedback" and session.result["ok"], session.error
        assert getattr(session, "picker", None) is None
        assert session.can_finish and app.ui.get("continue") is not None
        assert app.run.rng.getstate() == rng0
        # 自选牌精确落地：新牌为 ++；两张被选中的旧牌各减 1 费。
        assert app.run.deck.cards[-1].key == first_i["card_key"]
        assert app.run.deck.cards[-1].up is True
        for item in (second_items[0], second_items[2]):
            chosen = next(c for c in app.run.deck.cards
                          if c.uid == int(item["card_uid"]))
            assert chosen.work_discount == 1

        # 新会话：Esc 取消目标选择回到奖励卡选择，资源零变化。
        app.runtime_session = RuntimeSession(
            "c350b", "reward", cp.get_reward("reward_final_throne@3"))
        session = app.runtime_session
        app.draw()
        click_ui(app, ("options", 1))
        app.draw()
        click_ui(app, ("options", 2))
        app.draw()
        press(app, pygame.K_RETURN)
        app.draw()
        assert getattr(session, "picker", None) is not None
        before_cancel = snap(app.run)
        press(app, pygame.K_ESCAPE)
        app.draw()
        assert getattr(session, "picker", None) is None
        assert session.phase == "choose" and session.reward_ready
        assert len(app.ui["options"]) == 4
        assert snap(app.run) == before_cancel
    mapsave.SAVE_PATH = old
    print("[ok] App 实机：文案→选奖励→选目标→核对→提交→反馈；Esc 返回，运行态未提前变化")


def test_picker_pagination_fields():
    # 当前第一层最多 5 个候选；分页代码仍为第二层共享组件保留并做纯数据回归。
    plan = {"groups": [{
        "title": "8 选 1", "count": 1, "type": "card_draft",
        "items": [{"id": str(i), "name": "候选 %d" % i,
                   "lines": ["x"], "card_key": "CUT"} for i in range(8)],
    }], "selected": [0]}
    p = reward_picker.Picker(plan)
    assert p.pages == 2
    p.page = 1
    assert p.toggle(7) == "" and p.picks[0] == ["7"]
    assert p.ready
    assert p.toggle(7) == "" and p.picks[0] == []
    print("[ok] 选择器分页字段（>5 候选安全）")


def main():
    test_effect_texts_cover_all_new_effects()
    test_gallery_shows_template_text_and_effect_cards()
    test_all_five_target_types_open_and_commit_through_picker()
    test_app_ui_flow_pointer_keyboard_review_and_back()
    test_picker_pagination_fields()
    print("REWARD UI 350 OK")
    pygame.quit()


if __name__ == "__main__":
    main()
