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
from memory_run.run.runstate import RunState
from memory_run.ui import final_boss_art as art
from memory_run.ui import final_boss_fx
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
    assert boss.data["final_cd"]["address_rush"] == 10.0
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


def main():
    test_boss_bar_and_rush_cooldown()
    test_p2_action_clips_and_p3_skill_clips()
    test_skill_warning_pixels()
    print("FINAL BOSS FEEDBACK OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
