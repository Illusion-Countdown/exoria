# -*- coding: utf-8 -*-
"""Claude「未完待续」战斗机制 / 输入 / 副本回归（#242 正式结算 + #243 UI）。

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
from memory_run.content.card_defs import CARD_DEFS  # noqa: E402
from memory_run.core.cards import Card  # noqa: E402
from memory_run.core.model import Node  # noqa: E402
from memory_run.run.runstate import DEFAULT_DECK, RunState  # noqa: E402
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
    assert b.interval == 0.75 and b.power == 23.0
    assert b.write_range == ws(420)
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
    n1 = add_enemy(b, "TARGET.1", x=b.player_node.x + ws(80),
                   y=b.player_node.y)
    n2 = add_enemy(b, "TARGET.2", x=PLAY.x + ws(600))
    # 验收路径：普攻命中 -> 直击（金） -> 普攻命中。
    b.word = "PCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    b.completed = 0
    b.work_used = 0.0
    b.mouse = (n1.x, n1.y)
    b.write_cd = 0.0
    hp = n1.hp
    assert b.write_attack() is True
    assert b.pos == 1 and b.recorded is None
    assert n1.hp < hp
    idx, strike = _find(b, "STRIKE")
    assert b.use_card(strike, ("slot", idx), target=n1)
    assert b.anim_kind == "shoot"
    assert b.recorded is not None and b.recorded.key == "STRIKE"
    assert b.pos == 2
    b.mouse = (n1.x, n1.y)
    b.write_cd = 0.0
    hp = n1.hp
    assert b.write_attack() is True
    assert n1.hp < hp
    assert b.completed == 1
    assert b.echo is not None and b.echo.key == "STRIKE"
    assert b.pos == 0 and b.word
    assert b.played == 0
    word, pos, completed = b.word, b.pos, b.completed
    hand_before = [id(c) for c in b.hand.slots]
    uses_before = dict(b.card_uses)
    returned_before = b.returned

    b.choose_echo()
    assert b.reading and b.aim["card"] is b.echo
    assert b.aim["where"] == ("echo", 0)
    old_work = b.work_used
    # 无效目标：保留副本、不扣工作内存、不推进连招。
    assert not b.use_card(b.echo, ("echo", 0), target=None)
    assert b.echo is not None
    assert b.work_used == old_work
    assert (b.word, b.pos, b.completed) == (word, pos, completed)

    # 成功施放：消耗副本一次，享 -1 费减免，不占/不用手牌，不推进连招。
    echo = b.echo
    cost = max(0, b.card_work(echo) - 1)
    assert b.use_card(echo, ("echo", 0), target=n2)
    assert b.echo is None and not b.reading
    assert b.played == 1
    assert b.work_used == old_work + cost
    assert b.anim_kind == "reprise"
    assert [id(c) for c in b.hand.slots] == hand_before
    assert b.card_uses == uses_before, "副本不扣原牌次数"
    assert b.returned == returned_before, "副本使用不回收原牌"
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
    assert b.write_cd == 0.75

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
    far = add_enemy(b, "FAR", x=b.player_node.x + ws(500),
                    y=b.player_node.y, hp=200)
    b.word = "PCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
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
    assert b.pos == 0, "空挥不能推进连招"

    # Claude 的射程大幅提高：旧射程 ws(170) 之外、ws(420) 以内的目标可命中。
    mid = add_enemy(b, "MID", x=b.player_node.x + ws(400),
                    y=b.player_node.y, hp=200)
    b.mouse = (mid.x, mid.y)
    b.write_cd = 0.0
    seen.clear()
    assert b.write_attack() is True
    assert seen == ["write", "write_hit"], seen
    assert b.write_cd == b.interval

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


def test_write_hit_advances_and_old_fracture_gone():
    b = make_battle()
    n = add_enemy(b, "WRITE.TARGET", x=b.player_node.x + ws(80),
                  y=b.player_node.y, hp=1000.0)
    b.mouse = (n.x, n.y)
    b.word = "PPPP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    for expected in (1, 2, 3):
        b.write_cd = 0.0
        hp = n.hp
        assert b.write_attack() is True
        assert n.hp < hp and b.pos == expected
    assert n.data.get("fracture", 0) == 0, "旧裂纹不能继续叠加"
    assert n.data.get("vuln_t", 0) == 0, "旧裂纹易伤不能触发"
    assert b.power == 23.0 and b.interval == 0.75

    # 错序：此处需要出牌，右键命中只造成伤害，不推进进度。
    b.word = "PCP"
    b.pos = 1
    b.write_cd = 0.0
    assert b.write_attack() is True
    assert b.pos == 1
    print("[ok] 右键命中推进连招 / 超距空挥不推进 / 旧裂纹移除 / 23,1.0,ws420")


def test_gold_requires_basic_and_empty_release_does_not_advance():
    b = make_battle(deck=("SHIELD",) * 6)
    b.word = "PCP"
    b.pos = 1
    b.recorded = None
    b.echo = None
    special = Card("RECHARGE")
    b.hand.slots = [special, None, None]
    b.work_used = 0.0
    assert b.use_card(special, ("slot", 0)) is True
    assert b.pos == 1 and b.recorded is None and b.echo is None, \
        "金色牌位只接受基础牌，非基础牌按错序处理"

    # 普通出牌位接受任意牌（特殊牌也推进）。
    b = make_battle(deck=("SHIELD",) * 6)
    b.word = "CPCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    special = Card("RECHARGE")
    b.hand.slots = [special, None, None]
    b.work_used = 0.0
    assert b.use_card(special, ("slot", 0)) is True
    assert b.pos == 1 and b.recorded is None

    # “空放”的成功释放消耗卡，但不是成功出牌，不推进。
    b = make_battle(deck=("SHIELD",) * 6)
    b.word = "PPC"
    b.pos = 2
    b.recorded = None
    b.echo = None
    b.hand.slots = [Card("CUT"), None, None]
    b.work_used = 0.0
    assert b.release_without_target(b.hand.slots[0], ("slot", 0)) is True
    assert b.pos == 2 and b.recorded is None
    print("[ok] 金色位非基础牌错序不推进 / 普通位任意牌 / 空放不推进")


def test_empty_hand_can_continue_on_write_and_last_card_finishes():
    b = make_battle(deck=("SHIELD",) * 6)
    b.pile = []
    b.hand.slots = [Card("SHIELD"), None, None]
    b.word = "CPCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    b.work_used = 0.0
    assert b.use_card(b.hand.slots[0], ("slot", 0)) is True
    assert b.pos == 1 and not any(b.hand.slots)
    assert b.active, "手牌为空但下一步是普攻，提示仍应可继续"
    n = add_enemy(b, "WRITE.TARGET", x=b.player_node.x + ws(80),
                  y=b.player_node.y, hp=1000.0)
    b.mouse = (n.x, n.y)
    b.write_cd = 0.0
    assert b.write_attack() is True
    assert b.pos == 2
    assert not b.active, "没有基础牌时金色出牌位不能继续"

    # 最后一张手牌完成整组：立即生成副本并自动选中。
    b = make_battle(deck=("SHIELD",) * 6)
    b.pile = []
    b.hand.slots = [Card("SHIELD"), None, None]
    b.word = "PPC"
    b.pos = 2
    b.recorded = None
    b.echo = None
    b.completed = 0
    b.work_used = 0.0
    assert b.use_card(b.hand.slots[0], ("slot", 0)) is True
    assert b.completed == 1 and b.echo is not None
    assert b.echo.key == "SHIELD" and not any(b.hand.slots)
    assert b.reading and b.aim["where"] == ("echo", 0)
    print("[ok] 最后一张手牌完成连招 / 空手普攻可继续 / 自动选中副本")


def test_write_tuning_and_weak_mark_kill_threshold():
    b = make_battle()
    n = add_enemy(b, "WEAK.24", x=b.player_node.x + ws(80),
                  y=b.player_node.y, hp=24.0)
    n.data["weak_mark"] = True
    b.mouse = (n.x, n.y)
    b.word = "PCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    b.write_cd = 0.0
    assert b.write_attack() is True
    assert not n.alive and n.hp <= 0.0, "弱标记下 23×1.35 可一击击杀 24 HP"

    b = make_battle()
    n = add_enemy(b, "NORMAL.24", x=b.player_node.x + ws(80),
                  y=b.player_node.y, hp=24.0)
    b.mouse = (n.x, n.y)
    b.word = "PCP"
    b.pos = 0
    b.recorded = None
    b.echo = None
    b.write_cd = 0.0
    assert b.write_attack() is True
    assert n.alive and n.hp == 1.0, "无弱标记时 23 伤仍需要两击"
    print("[ok] 23 伤害 / 1.0 秒 / 弱标记 24 HP 击杀阈值 / 射程 ws(420)")


def test_default_and_expanded_decks_can_roll():
    for deck in (DEFAULT_DECK, tuple(CARD_DEFS)):
        b = make_battle(deck=deck)
        assert len(b.word) == 3
        b.completed = 1
        for _ in range(20):
            old = b.word
            b.roll()
            word = b.word
            assert word != old
            assert len(word) in (3, 4)
            assert 1 <= word.count("C") <= 2 and word.count("P") >= 2
            assert "PPP" not in word
            assert all(word[i:i + 3] not in ("PPP", "CCC")
                       for i in range(len(word) - 2))
    print("[ok] 默认牌组与扩充牌组均可生成合法 3/4 步连招")


def test_echo_is_single_use_and_new_battle_clears_it():
    b = make_battle()
    n = add_enemy(b, "ECHO.TARGET", x=b.player_node.x + ws(80),
                  y=b.player_node.y, hp=500.0)
    b.word = "PPC"
    b.pos = 2
    b.recorded = None
    b.echo = Card("STRIKE")
    b.completed = 0
    b.played = 0
    b.work_used = 0.0
    echo = b.echo
    assert b.use_card(echo, ("echo", 0), target=n) is True
    assert b.echo is None and b.played == 1
    assert b.pos == 2 and b.completed == 0, "副本施放不推进连招"
    assert b.use_card(echo, ("echo", 0), target=n) is False, \
        "已消耗的副本不能被重复使用"
    assert b.played == 1

    # 副本也要支付附加代价（LOSSY：坏死格）。
    b = make_battle(deck=("LOSSY",) * 6)
    b.echo = Card("LOSSY")
    b.work_used = 0.0
    dead_before = len(b.deck.grid.dead)
    assert b.use_card(b.echo, ("echo", 0),
                      target=(b.player_node.x + 100, b.player_node.y)) is True
    assert len(b.deck.grid.dead) == dead_before + 1
    assert b.work_used == max(0, b.card_work(Card("LOSSY")) - 1)

    # 新的战斗对象（换房）默认不带旧副本和旧连招记录。
    b2 = make_battle(seed=124)
    assert b2.echo is None and b2.recorded is None
    assert b2.pos == 0 and b2.completed == 0 and b2.played == 0
    print("[ok] 副本单次使用 / 副本不推进连招 / 新战斗清空连招状态")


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
    test_write_hit_advances_and_old_fracture_gone()
    test_gold_requires_basic_and_empty_release_does_not_advance()
    test_empty_hand_can_continue_on_write_and_last_card_finishes()
    test_write_tuning_and_weak_mark_kill_threshold()
    test_default_and_expanded_decks_can_roll()
    test_echo_is_single_use_and_new_battle_clears_it()
    test_app_click_echo_and_panel()
    print("CLAUDE BATTLE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
