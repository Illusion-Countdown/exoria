# -*- coding: utf-8 -*-
"""梁文峰试玩反馈回归：血条数据、动作 clip、技能预警与突袭冷却。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.core.cards import Card, card_max_uses
from memory_run.run.runstate import RunState
from memory_run.ui import final_boss_art as art
from memory_run.ui import final_boss_fx
from memory_run.ui import theme as T
from memory_run.ui.battle_factory import create_battle


def make_battle():
    b = create_battle(RunState(level=load_p1_mark_encounter(), deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def test_boss_bar_and_rush_cooldown():
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    assert boss.data.get("boss") == "final_boss", "HUD 顶部血条只识别 data['boss']"
    assert boss.name == "梁文峰"
    assert boss.hp == boss.max_hp == 600.0
    b.time = 1.0
    b.final_p2_start_action(boss, "address_rush")
    assert boss.data["final_cd"]["address_rush"] == b.FINAL_P2_RUSH_COOLDOWN
    assert b.cut_edge(b.final_player_edge)
    assert boss.stun >= 1.5
    # CUT 中止动作后仍必须留冷却，不能下一秒重新寻址突袭。
    assert boss.data["final_cd"]["address_rush"] > 0.0


def test_p2_action_clips_and_p3_skill_clips():
    mapping = {
        "contact_combo": "melee_combo",
        "stack_quake": "stack_slam",
        "jmp_dash": "jump_dash",
        "row_scan": "row_scan",
        "address_rush": "address_assault",
        "mark_attach": "mount_mark",
    }
    for action, expected in mapping.items():
        b = make_battle()
        b.final_enter_p2()
        boss = b.final_boss
        b.time = 1.0
        b.final_p2_start_action(boss, action)
        clip, elapsed, loop = art._clip_for_boss(b, boss, 1.08)
        assert clip == expected, (action, clip, expected)
        assert elapsed < 200.0 and loop is None
        assert boss.data.get("final_skill") == action
        assert boss.data.get("final_skill_t") == 1.0

    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    for key in b.P3_SKILLS:
        b.time = 2.0
        assert b.final_use_p3_skill(key), key
        clip, elapsed, loop = art._clip_for_boss(b, boss, 2.08)
        assert clip == key, (key, clip)
        assert elapsed < 200.0
        assert boss.data.get("final_skill_t") == 2.0
        # clip 完整播完后回到默认 cast，而不是永久停在尾帧。
        clip2, _, _ = art._clip_for_boss(b, boss, 2.0 + 2.0)
        assert clip2 in (None, key)


def test_skill_warning_pixels():
    b = make_battle()
    b.final_enter_p2()
    b.time = 1.0
    boss = b.final_boss
    b.final_p2_start_action(boss, "row_scan")
    b.final_hazards = [
        {"kind": "boundary", "side": "left", "t": 0.8, "gap": 0.22,
         "damage": 9.0},
        {"kind": "footprint", "x": b.player_node.x, "y": b.player_node.y,
         "r": 140, "t": 0.6, "damage": 8.0},
        {"kind": "snapshot", "x": boss.x, "y": boss.y,
         "r": 120, "t": 1.2, "damage": 12.0},
    ]
    b.final_reserved = {
        "x": boss.x - 100, "y": boss.y - 80, "w": 200, "h": 160,
        "t": 4.0, "tick": 0.4,
    }
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    final_boss_fx.draw_world(surf, b, 0, 0, 1.0)
    assert pygame.mask.from_surface(surf).count() > 0


def test_final_cut_token_flow():
    b = make_battle()
    b.hand.slots = [None, None, None]
    b.final_enter_p2()
    boss = b.final_boss
    tokens = [c for c in b.hand.slots
              if c is not None and getattr(c, "is_token", False)]
    assert len(tokens) == 1
    token = tokens[0]
    assert token.name == "应急单剪"
    assert token.key == "CUT" and token.anchor is None
    assert token.d["work"] == 0 and token.d["uses"] == 1
    assert token not in b.deck.cards
    assert b.card_work(token) == 0
    assert card_max_uses(token) == 1
    # 卡面走临时牌分支，能渲染。
    surf = pygame.Surface((300, 180), pygame.SRCALPHA)
    T.card_face(surf, pygame.Rect(14, 14, 264, 152), token, selected=True)
    assert pygame.mask.from_surface(surf).count() > 0

    # 最合适的时机之一：寻址突袭的连接刚出现时，用它免费剪断并眩晕 Boss。
    b.final_p2_start_action(boss, "address_rush")
    pe = b.final_player_edge
    assert pe is not None
    work_before = b.work_used
    where = b.hand.find_card(token)
    assert where is not None
    assert b.use_card(token, where, target=pe)
    assert b.work_used == work_before, "应急单剪不能消耗工作内存"
    assert not pe.alive
    assert boss.stun >= 1.5
    assert token not in b.hand.slots
    assert token in b.used and token not in b.pile
    assert b.card_uses[token.uid] == 1

    # 进入 P3 再发一张新的，且同一阶段不会重复发。
    b.hand.slots = [None, None, None]
    b.final_enter_p3()
    tokens2 = [c for c in b.hand.slots
               if c is not None and getattr(c, "is_token", False)]
    assert len(tokens2) == 1 and tokens2[0] is not token
    pending = b.final_cut_pending
    assert b.final_grant_cut_card("compact") is None
    assert b.final_cut_pending == pending


def test_final_cut_token_queues_when_hand_full():
    b = make_battle()
    b.hand.slots = [Card("CUT"), Card("CUT"), Card("CUT")]
    b.final_enter_p2()
    assert b.final_cut_pending == 1
    assert not any(getattr(c, "is_token", False) for c in b.hand.slots if c)
    b.final_grant_cut_card("sweep")
    assert b.final_cut_pending == 1
    b.hand.take_slot(0)
    got = b.draw_one()
    assert got is not None and got.is_token
    assert got.name == "应急单剪"
    assert b.final_cut_pending == 0


def main():
    test_boss_bar_and_rush_cooldown()
    test_p2_action_clips_and_p3_skill_clips()
    test_skill_warning_pixels()
    test_final_cut_token_flow()
    test_final_cut_token_queues_when_hand_full()
    print("FINAL BOSS FEEDBACK OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
