# -*- coding: utf-8 -*-
"""弃牌操作回归：G 弃当前手牌、消耗次数、无工作内存/效果、先重抽再回牌堆。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run import events
from memory_run.const import W, H
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_battle(keys=("CUT", "SWEEP", "ECC", "LOSSY", "STRIKE")):
    level = {
        "code": "discard_unit", "title": "DISCARD", "cn": "弃牌测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    run = RunState(level=level, deck_keys=list(keys))
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return battle


def select_key(b, key):
    for i, card in enumerate(b.hand.slots):
        if card is not None and card.key == key:
            b.selected = i
            b.aim_selected()
            return card
    return None


def select_first(b, allowed=None):
    for i, card in enumerate(b.hand.slots):
        if card is not None and (allowed is None or card.key in allowed):
            b.selected = i
            b.aim_selected()
            return card
    return None


def test_discard_returns_after_draw():
    b = make_battle()
    card = select_first(b, ("CUT", "SWEEP", "ECC"))
    assert card is not None
    other = b.pile[-1] if b.pile else None
    assert other is not None
    b.work_used = 6.0
    b.stats["cards"] = 0
    b.deepseek_ready = True
    b.deepseek_t = 0.0
    casts, strikes, discards = [], [], []
    b.bus.subscribe(events.BATTLE_CARD_CAST, lambda p: casts.append(p))
    b.bus.subscribe(events.BATTLE_DEEPSEEK_STRIKE, lambda p: strikes.append(p))
    b.bus.subscribe(events.BATTLE_CARD_DISCARD, lambda p: discards.append(p))

    assert b.on_key(pygame.K_g) is None
    assert b.work_used == 6.0, b.work_used
    assert b.stats["cards"] == 0
    assert not casts and not strikes
    assert b.deepseek_ready is True
    assert b.card_uses[card.uid] == 1
    assert b.used == []
    assert card not in b.hand.slots
    # 先重抽，弃牌随后回堆；不会立刻抽回同一张
    assert other not in b.pile
    assert card in b.pile
    assert len(discards) == 1
    payload = discards[0]
    assert payload["card"] is card
    assert payload["returned"] is True
    assert payload["uses_left"] == 1
    assert payload["drawn"] is not None
    assert payload["drawn"] is not card


def test_last_use_and_redraw():
    b = make_battle(("LOSSY", "LOSSY", "LOSSY", "LOSSY", "LOSSY"))
    card = select_key(b, "LOSSY")
    assert card is not None
    discards = []
    b.bus.subscribe(events.BATTLE_CARD_DISCARD, lambda p: discards.append(p))
    before_hand = b.hand.total()
    assert b.on_key(pygame.K_g) is None
    assert b.card_uses[card.uid] == 1
    assert card in b.used
    assert card not in b.pile
    assert card not in b.hand.slots
    assert b.hand.total() == before_hand
    assert len(discards) == 1
    assert discards[0]["returned"] is False
    assert discards[0]["uses_left"] == 0


def test_work_memory_untouched_and_no_effect():
    b = make_battle()
    card = select_first(b)
    assert card is not None
    b.work_used = 9.0
    b.stats["cuts"] = 3
    b.stats["cards"] = 2
    before_work, before_cuts, before_cards = b.work_used, b.stats["cuts"], b.stats["cards"]
    assert b.on_key(pygame.K_g) is None
    assert b.work_used == before_work
    assert b.stats["cuts"] == before_cuts
    assert b.stats["cards"] == before_cards
    assert b.card_uses.get(card.uid) == 1


def test_empty_pile_and_empty_hand():
    b = make_battle(("CUT", "CUT", "SWEEP"))
    card = select_key(b, "CUT")
    assert card is not None
    assert not b.pile
    discards = []
    b.bus.subscribe(events.BATTLE_CARD_DISCARD, lambda p: discards.append(p))
    assert b.on_key(pygame.K_g) is None
    # 牌堆为空时不重抽；牌仍回堆，手牌少一张
    assert card in b.pile
    assert b.hand.total() == 2
    assert discards and discards[0]["drawn"] is None
    assert discards[0]["returned"] is True

    b.hand.discard_all()
    b.selected = 1
    before = len(discards)
    assert b.on_key(pygame.K_g) is None
    assert len(discards) == before


def test_free_gc_removed_and_g_is_discard():
    b = make_battle()
    assert not hasattr(b, "free_gc")
    assert not hasattr(b, "free_gc_used")
    assert not hasattr(events, "BATTLE_FREE_GC")
    card = select_first(b)
    assert card is not None
    assert b.on_key(pygame.K_g) is None
    assert card not in b.hand.slots
    assert b.card_uses[card.uid] == 1


def test_no_deepseek_trigger():
    b = make_battle()
    card = select_first(b)
    assert card is not None
    b.deepseek_ready = True
    b.deepseek_t = 0.0
    before_t = b.deepseek_t
    strikes = []
    b.bus.subscribe(events.BATTLE_DEEPSEEK_STRIKE, lambda p: strikes.append(p))
    assert b.on_key(pygame.K_g) is None
    assert b.deepseek_ready is True
    assert b.deepseek_t == before_t
    assert not strikes


def main():
    test_discard_returns_after_draw()
    test_last_use_and_redraw()
    test_work_memory_untouched_and_no_effect()
    test_empty_pile_and_empty_hand()
    test_free_gc_removed_and_g_is_discard()
    test_no_deepseek_trigger()
    print("DISCARD OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
