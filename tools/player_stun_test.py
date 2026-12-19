# -*- coding: utf-8 -*-
"""玩家眩晕时禁止攻击、出牌与冲刺的回归。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import math

import pygame

from memory_run.const import W, H
from memory_run.battle.constants import ws
from memory_run.core.cards import Card
from memory_run.core.model import Node, STRONG
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_battle():
    level = {
        "code": "stun_test", "title": "STUN TEST", "cn": "眩晕测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    n = Node("MINION", b.player_node.x + ws(60), b.player_node.y,
             "STUN.TARGET", hp=100.0)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    b.graph.add_edge(b.root, n, STRONG, unique=False)
    b.mouse = (n.x, n.y)
    b.write_cd = 0.0
    return b, n


def test_stunned_player_cannot_write():
    b, n = make_battle()
    hp = n.hp
    b.player_stun = 1.0
    b.write_attack()
    assert n.hp == hp
    assert b.write_cd == 0.0
    b.player_stun = 0.0
    b.write_cd = 0.0
    b.write_attack()
    assert n.hp < hp


def test_stunned_player_cannot_use_or_release_card():
    b, n = make_battle()
    edge = next(e for e in b.graph.edges if e.src is b.root and e.dst is n)
    card = Card("CUT")
    b.hand.slots = [card, None, None]
    work = b.work_used
    b.player_stun = 1.0
    assert b.use_card(card, ("slot", 0), target=edge) is False
    assert edge.alive and b.work_used == work and b.hand.slots[0] is card
    assert b.release_without_target(card, ("slot", 0)) is False
    assert b.hand.slots[0] is card
    b.player_stun = 0.0
    assert b.use_card(card, ("slot", 0), target=edge) is True
    assert not edge.alive


def test_stunned_player_cannot_dash_and_recovers():
    b, _ = make_battle()
    x0, y0 = b.player_node.x, b.player_node.y
    b.mouse = (x0 + 300.0, y0)
    b.player_stun = 1.0
    b.dash_cd = 0.0
    b.update_player(0.01, {"dash": True, "mvx": 0, "mvy": 0})
    assert math.hypot(b.player_node.x - x0, b.player_node.y - y0) < 0.01
    assert b.dash_cd == 0.0
    b.player_stun = 0.0
    b.dash_cd = 0.0
    b.update_player(0.01, {"dash": True, "mvx": 0, "mvy": 0})
    assert math.hypot(b.player_node.x - x0, b.player_node.y - y0) > 10.0

    b.player_stun = 0.1
    b.update_player(0.2, {"dash": False, "mvx": 0, "mvy": 0})
    assert b.player_stun == 0.0
    assert b.player_is_stunned() is False


def main():
    test_stunned_player_cannot_write()
    test_stunned_player_cannot_use_or_release_card()
    test_stunned_player_cannot_dash_and_recovers()
    print("PLAYER STUN OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
