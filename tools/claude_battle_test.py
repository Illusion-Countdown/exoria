# -*- coding: utf-8 -*-
"""Claude「未完待续」战斗机制 / 输入 / 副本回归（#242 试玩实现 + #243 UI 接线）。

覆盖：顺序生成约束、普攻/出牌推进、插招保留进度、金色位记牌、
副本保留/消耗/不推进连招、点击/滚轮/Q 选择、其他角色不受影响。
"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from memory_run import events  # noqa: E402
from memory_run.battle.claude import ClaudeBattle  # noqa: E402
from memory_run.battle.constants import PLAY, ws  # noqa: E402
from memory_run.core.cards import Card  # noqa: E402
from memory_run.core.model import Node  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402


def _level():
    return {
        "code": "claude_unit", "title": "CLAUDE UNIT", "cn": "Claude 测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }


def make_battle(deck=("STRIKE",) * 6, girl_id="claude", seed=123):
    run = RunState(level=_level(), deck_keys=list(deck), girl_id=girl_id,
                   seed=seed)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    return b


def add_enemy(b, name="TEST.MINION", x=None, y=None, hp=200.0):
    x = PLAY.x + ws(330) if x is None else x
    y = PLAY.y + ws(360) if y is None else y
    n = Node("MINION", x, y, name, hp=hp)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    return n


def _find(b, key):
    for i, card in enumerate(b.hand.slots):
        if card is not None and card.key == key:
            return i, card
    raise AssertionError("no card " + key)


def test_factory_and_sequence():
    b = make_battle()
    assert isinstance(b, ClaudeBattle)
    assert b.interval == 0.45 and b.power == 18.0
    word = b.word
    assert len(word) == 3, word
    assert 1 <= word.count("C") <= 2 and word.count("P") >= 2, word
    assert "PPP" not in word, word
    assert b.pos == 0 and b.echo is None and b.recorded is None
    assert b.active
    # 相邻两组不同 + 后续只生成 3/4 步。
    for _ in range(30):
        old = b.word
        b.roll()
        assert b.word != old
        assert len(b.word) in (3, 4)
        assert 1 <= b.word.count("C") <= 2
        assert b.word.count("P") >= 2 and "PPP" not in b.word
    # 其他角色不变成 ClaudeBattle。
    other = make_battle(girl_id="deepseek")
    assert not isinstance(other, ClaudeBattle)
    assert not hasattr(other, "word")
    print("[ok] Claude 顺序生成 / 只影响 Claude")


def test_acceptance_combo_and_echo():
    b = make_battle()
    n1 = add_enemy(b, "TARGET.1")
    n2 = add_enemy(b, "TARGET.2", x=PLAY.x + ws(600))
    # 验收路径：普攻命中 -> 直击（金） -> 普攻命中。
    b.word = "PCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    b.completed = 0
    b.work_used = 0.0
    b.advance(None)
    assert b.pos == 1 and b.recorded is None
    idx, strike = _find(b, "STRIKE")
    assert b.use_card(strike, ("slot", idx), target=n1)
    assert b.anim_kind == "shoot"
    assert b.recorded is not None and b.recorded.key == "STRIKE"
    assert b.pos == 2
    b.advance(None)
    assert b.completed == 1
    assert b.echo is not None and b.echo.key == "STRIKE"
    assert b.pos == 0 and b.word
    assert b.played == 0
    word, pos, completed = b.word, b.pos, b.completed
    hand_before = [id(c) for c in b.hand.slots]

    b.choose_echo()
    assert b.reading and b.aim["card"] is b.echo
    assert b.aim["where"] == ("echo", 0)
    old_work = b.work_used
    # 无效目标：保留副本、不扣工作内存、不推进连招。
    assert not b.use_card(b.echo, ("echo", 0), target=None)
    assert b.echo is not None
    assert b.work_used == old_work
    assert (b.word, b.pos, b.completed) == (word, pos, completed)

    # 成功施放：消耗副本一次，不占/不用手牌，不推进连招。
    echo = b.echo
    cost = b.card_work(echo)
    assert b.use_card(echo, ("echo", 0), target=n2)
    assert b.echo is None and not b.reading
    assert b.played == 1
    assert b.work_used == old_work + cost
    assert b.anim_kind == "reprise"
    assert [id(c) for c in b.hand.slots] == hand_before
    assert (b.word, b.pos, b.completed) == (word, pos, completed)
    print("[ok] 普攻 -> 直击（金） -> 普攻；副本选择/保留/消耗/不推进")


def test_insert_progress_and_limits():
    b = make_battle()
    add_enemy(b)
    b.word = "PCP"
    b.pos = 0
    idx, strike = _find(b, "STRIKE")
    # 当前应打普攻，却先打出一张牌：进度保留在 0。
    assert b.use_card(strike, ("slot", idx), target=None) is False
    # STRIKE 需要目标；改用护盾牌验证插招本身成功但不推进。
    b = make_battle(deck=("SHIELD",) * 6)
    b.word = "PCP"
    b.pos = 0
    idx, shield = _find(b, "SHIELD")
    assert b.use_card(shield, ("slot", idx))
    assert b.pos == 0
    assert b.recorded is None

    # 副本替换：旧副本被新完成的一组替换。
    b = make_battle()
    b.word = "PPC"
    b.pos = 2
    b.recorded = None
    b.echo = Card("STRIKE")
    b.advance(Card("SHIELD", up=True))
    assert b.echo is not None and b.echo.key == "SHIELD"
    assert b.echo.up is True
    assert b.echo is not b.recorded

    # 工作内存不足：副本保留，不扣费、不推进。
    b = make_battle(deck=("SHIELD",) * 6)
    add_enemy(b)
    b.word = "PPC"
    b.pos = 2
    b.recorded = None
    b.advance(Card("STRIKE"))
    assert b.echo is not None and b.echo.key == "STRIKE"
    b.choose_echo()
    b.work_used = max(1, b.deck.grid.free_count())
    before = b.work_used
    assert not b.use_card(b.echo, ("echo", 0), target=None)
    assert b.echo is not None
    assert b.work_used == before
    print("[ok] 插招保留进度 / 副本替换 / 内存不足保留")


def test_input_and_animation_hooks():
    b = make_battle()
    # 写攻击意图与 A 的参考间隔/伤害。
    add_enemy(b, x=b.player_node.x + ws(80), y=b.player_node.y, hp=200)
    b.mouse = (b.player_node.x + ws(80), b.player_node.y)
    b.write_cd = 0.0
    b.write_attack()
    assert b.anim_kind == "write"
    assert abs(b.write_cd - b.interval) < 1e-9
    assert b.write_cd == 0.45

    # Q 只是副本选择的快捷方式；滚轮也会把副本纳入选择循环。
    b.echo = Card("STRIKE")
    b.reading = False
    b.selected = 0
    b.on_key(pygame.K_q)
    assert b.reading and b.aim["card"] is b.echo
    b.on_key(pygame.K_q)
    assert not b.reading
    b.reading = False
    b.selected = 0
    b.aim = {"card": b.hand.slots[0], "where": ("slot", 0),
             "stage": 0, "src": None}
    for _ in range(3):
        b.cycle_card(1)
    assert b.reading, "wheel cycle did not reach echo"
    b.reading = False
    b.aim_selected()
    print("[ok] write 动作 / Q / 滚轮选副本")


def test_write_out_of_range_has_no_feedback():
    b = make_battle(deck=("SHIELD",) * 6)
    far = add_enemy(b, "FAR", x=b.player_node.x + ws(400),
                    y=b.player_node.y, hp=200)
    b.mouse = (far.x, far.y)
    b.write_cd = 0.0
    b.fx.pen_aim = None
    seen = []
    b.bus.subscribe(events.BATTLE_WRITE, lambda p: seen.append("write"))
    b.bus.subscribe(events.BATTLE_WRITE_HIT,
                    lambda p: seen.append("write_hit"))
    b.write_attack()
    assert b.anim_kind != "write"
    assert b.fx.pen_aim is None
    # 超出距离：无动作、无音效、无冷却。
    assert b.write_cd == 0.0, b.write_cd
    assert seen == [], seen

    near = add_enemy(b, "NEAR", x=b.player_node.x + ws(80),
                     y=b.player_node.y, hp=200)
    b.mouse = (near.x, near.y)
    b.write_cd = 0.0
    seen.clear()
    b.write_attack()
    assert b.anim_kind == "write"
    assert b.fx.pen_aim == (near.x, near.y)
    assert b.write_cd == b.interval
    assert seen == ["write", "write_hit"], seen
    print("[ok] 超距离普攻无动作/线/粒子/音效/冷却，射程内正常")


def test_app_click_echo_and_panel():
    pygame.init()
    app = App(fullscreen=False, headless=True)
    app.girl_id = "claude"
    app.new_run(app.levels[0], ["STRIKE"] * 5)
    b = app.battle
    b.state = "playing"
    b.intro_t = 0.0
    # 直接在 UI 层构造一个就绪副本，验证点击/滚轮事件接线。
    b.word = "PPC"
    b.pos = 0
    b.recorded = None
    b.echo = Card("STRIKE")
    b.reading = False
    b.copy_start = b.time
    b.completed = 0
    app.draw()
    echo_rects = [rect for rect, where, _card in app.renderer.hand_rects
                  if where[0] == "echo"]
    assert echo_rects, "copy card / panel is not clickable"
    pos = echo_rects[0].center
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": 1}))
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONUP, {"pos": pos, "button": 1}))
    assert b.reading and b.aim is not None
    assert b.aim["card"] is b.echo and b.aim["where"] == ("echo", 0)
    # 选择面板同样可点；先取消再选回来。
    panel = next(rect for rect, where, _card in app.renderer.hand_rects
                 if where[0] == "echo" and rect.width == 340)
    b.reading = False
    app.draw()
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": panel.center, "button": 1}))
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONUP, {"pos": panel.center, "button": 1}))
    assert b.reading and b.aim["card"] is b.echo
    # 鼠标滚轮从手牌循环到副本。
    b.reading = False
    b.selected = 0
    b.aim_selected()
    for _ in range(3):
        app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL,
                                            {"y": -1, "x": 0}))
    assert b.reading
    # 无副本时不出现副本面板。
    b.reading = False
    b.echo = None
    app.draw()
    assert not [rect for rect, where, _card in app.renderer.hand_rects
                if where[0] == "echo"]
    print("[ok] 副本卡/面板点击、滚轮、无副本隐藏")


def main():
    test_factory_and_sequence()
    test_acceptance_combo_and_echo()
    test_insert_progress_and_limits()
    test_input_and_animation_hooks()
    test_write_out_of_range_has_no_feedback()
    test_app_click_echo_and_panel()
    print("CLAUDE BATTLE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
