# -*- coding: utf-8 -*-
"""最终 Boss 试玩难度回归：出招间停顿、前摇/伤害下调与周期应急单剪。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.core.cards import Card
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_battle():
    b = create_battle(RunState(level=load_p1_mark_encounter(), deck_keys=[]))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def tokens_in_hand(b):
    return [c for c in b.hand.slots
            if c is not None and getattr(c, "is_token", False)]


def test_p2_rest_and_windup():
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    assert boss.data["final_p2_rest_t"] == b.FINAL_P2_START_REST
    # 进阶段后先空一拍，不能立刻贴脸连招。
    b.final_p2_boss_ai(boss, 0.01)
    assert boss.data.get("final_action") is None

    boss.data["final_p2_rest_t"] = 0.0
    b.final_p2_start_action(boss, "contact_combo")
    assert 0.85 <= boss.data["final_action_t"] <= 0.98
    # 第一段打完后仍要在 gap 里等，第二段也不能立即重新起手。
    b.player_node.x, b.player_node.y = boss.x + 20.0, boss.y
    b.hp = 106.0
    boss.data["final_action_t"] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert boss.data["final_stage"] == "gap"
    assert abs((106.0 - b.hp) - 4.0 * b.final_overclock_mult()) < 0.01
    boss.data["final_action_t"] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert boss.data.get("final_action") is None
    assert boss.data["final_p2_rest_t"] == b.FINAL_P2_ACTION_REST
    # 冷却归零后仍须先等完 action rest。
    for k in boss.data["final_cd"]:
        boss.data["final_cd"][k] = 0.0
    b.final_p2_boss_ai(boss, 0.01)
    assert boss.data.get("final_action") is None
    b.final_p2_boss_ai(boss, b.FINAL_P2_ACTION_REST)
    assert boss.data.get("final_action") is None
    b.final_p2_boss_ai(boss, 0.01)
    assert boss.data.get("final_action") is not None


def test_p3_rest_blocks_back_to_back_casts():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    assert boss.data["final_p3_rest_t"] == b.FINAL_P3_START_REST
    boss.data["final_p3_cd"] = 0.0
    b.final_update_boss(boss, 0.01)
    assert boss.data.get("final_action") is None
    boss.data["final_p3_rest_t"] = 0.0
    b.final_update_boss(boss, 0.01)
    assert boss.data.get("final_action") == b.P3_SKILLS[0]
    boss.data["final_action_t"] = 0.0
    b.final_update_boss(boss, 0.01)
    assert boss.data.get("final_action") is None
    assert boss.data["final_p3_rest_t"] == b.FINAL_P3_ACTION_REST
    boss.data["final_p3_cd"] = 0.0
    b.final_update_boss(boss, 0.01)
    assert boss.data.get("final_action") is None


def test_p3_damage_and_windups_are_tuned():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    b.projectiles.clear()
    b.final_use_p3_skill("pulse_shot")
    pulse = [h for h in b.final_hazards if h.get("kind") == "pulse_shot"]
    assert len(pulse) == 1 and not b.projectiles
    assert b.final_state.warning["skill"] == "pulse_shot"
    b.final_update_hazards(b.FINAL_P3_PULSE_WINDUP_S)
    assert b.projectiles
    assert abs(b.projectiles[0].dmg - (
        4.0 * b.final_overclock_mult() * b.FINAL_P3_DAMAGE_SCALE)) < 0.01
    b.final_hazards.clear()
    b.final_use_p3_skill("snapshot_replay")
    h = [x for x in b.final_hazards if x.get("kind") == "snapshot"][0]
    assert abs(h["t"] - 1.2 * b.FINAL_P3_WINDUP_SCALE) < 0.001
    assert abs(h["damage"] - (
        12.0 * b.final_overclock_mult() * b.FINAL_P3_DAMAGE_SCALE)) < 0.01


def test_periodic_cut_token_grants():
    b = make_battle()
    b.hand.slots = [None, None, None]
    b.final_enter_p2()
    assert len(tokens_in_hand(b)) == 1
    b.final_update(b.FINAL_CUT_PERIODS["sweep"] - 0.1)
    assert len(tokens_in_hand(b)) == 1
    b.final_update(0.2)
    assert len(tokens_in_hand(b)) == 2
    assert b.final_cut_period_seq == 1
    # 同时拥有上限 2 张：再过一个周期不会超发。
    b.final_update(b.FINAL_CUT_PERIODS["sweep"])
    assert b.final_cut_token_count() == 2
    # 用掉一张后，周期发放可以补回 2 张。
    slot = b.hand.find_card(tokens_in_hand(b)[0])[1]
    b.hand.take_slot(slot)
    assert b.final_cut_token_count() == 1
    b.final_update(b.FINAL_CUT_PERIODS["sweep"])
    assert b.final_cut_token_count() == 2

    # 手牌已满时周期牌也进入待领取队列，不丢失。
    b2 = make_battle()
    b2.hand.slots = [Card("CUT"), Card("CUT"), Card("CUT")]
    b2.final_enter_p2()
    assert b2.final_cut_pending == 1
    b2.final_cut_period_t = 0.01
    b2.final_update(0.02)
    assert b2.final_cut_pending == 2
    b2.final_cut_period_t = 0.01
    b2.final_update(0.02)
    assert b2.final_cut_pending == 2
    assert b2.final_cut_token_count() == 2


def test_p3_expected_skills_are_wired_in_battle_loop():
    b = make_battle()
    b.final_enter_p2()
    b.final_enter_p3()
    boss = b.final_boss
    expected = {"pulse_shot", "footprint_blast", "short_volley",
                "reference_aftershock", "boundary_check"}
    seen = set()
    for _ in range(3600):
        b.final_update_boss(boss, 1.0 / 60.0)
        skill = boss.data.get("final_skill")
        if skill:
            seen.add(skill)
        if expected <= seen:
            break
    assert expected <= seen, sorted(seen)


def main():
    test_p2_rest_and_windup()
    test_p3_rest_blocks_back_to_back_casts()
    test_p3_damage_and_windups_are_tuned()
    test_periodic_cut_token_grants()
    test_p3_expected_skills_are_wired_in_battle_loop()
    print("FINAL BOSS DIFFICULTY OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
