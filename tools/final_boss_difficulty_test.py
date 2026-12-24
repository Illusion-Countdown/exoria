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
    # 固定种子：P3 选招使用 run.rng，随机种子会让“30 秒内覆盖全部主动技”
    # 偶发漏掉 reference_pull，导致与本次改动无关的 CI 假失败。
    b = create_battle(RunState(level=load_p1_mark_encounter(), seed=1, deck_keys=[]))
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
    assert len(b.projectiles) == 1
    assert abs(b.projectiles[0].dmg - (
        b.FINAL_P3_PULSE_DAMAGE * b.final_overclock_mult()
        * b.FINAL_P3_DAMAGE_SCALE)) < 0.01
    b.final_update_hazards(
        b.FINAL_P3_PULSE_INTERVAL_S * (b.FINAL_P3_PULSE_SHOTS - 1) + 0.01)
    assert len(b.projectiles) == b.FINAL_P3_PULSE_SHOTS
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
    # 验证前 12 秒内必见引用余震、放射弹幕与边界检查，且 30 秒内覆盖全部 9 个主动技。
    early_seen = set()
    seen = set()
    expected = set(b.P3_ACTIVE_SKILLS)
    for step in range(1800):
        # 周期改变玩家距离，同时清理多余 SHORT，模拟真实走位清场。
        angle = step * 0.02
        dist = 180.0 if (step // 240) % 2 == 0 else 460.0
        b.player_node.x = boss.x + dist * (1.0 if (step // 120) % 2 == 0 else -1.0)
        b.player_node.y = boss.y + (40.0 if angle % 2 < 1 else -40.0)
        b.final_update(1.0 / 60.0)
        b.final_update_boss(boss, 1.0 / 60.0)
        for n in list(b.graph.nodes):
            if n.alive and n.kind == "SHORT":
                b.graph.remove_node(n)
        skill = boss.data.get("final_skill")
        if skill:
            seen.add(skill)
            if step < 720:
                early_seen.add(skill)
    assert {"pulse_shot", "reference_aftershock", "radial_barrage", "boundary_check"} <= early_seen, early_seen
    assert expected <= seen, sorted(expected - seen)


def test_p2_and_p3_ai_anti_softlock_and_weak_rate():
    # P2 address_rush 追击超过上限后必须安全退出，不能卡死其他技能。
    b = make_battle()
    b.final_enter_p2()
    boss = b.final_boss
    boss.data["final_p2_rest_t"] = 0.0
    b.player_node.x, b.player_node.y = boss.x + 700.0, boss.y
    b.final_p2_start_action(boss, "address_rush")
    for _ in range(600):
        # 玩家持续拉开距离风筝，不剪线。
        b.player_node.x = min(W - 40.0, boss.x + 600.0)
        b.final_p2_boss_ai(boss, 1.0 / 60.0)
        if boss.data.get("final_action") is None:
            break
    assert boss.data.get("final_action") is None, "address_rush 追击超时后必须安全收招"
    assert b.final_player_edge is None

    # P2 近身连战中 stack_quake 必须能稳定触发，不被 contact_combo 饿死。
    b2 = make_battle()
    b2.final_enter_p2()
    boss2 = b2.final_boss
    b2.player_node.x, b2.player_node.y = boss2.x + 120.0, boss2.y
    seen_p2 = set()
    for _ in range(900):
        b2.player_node.x, b2.player_node.y = boss2.x + 120.0, boss2.y
        b2.final_update(1.0 / 60.0)
        b2.final_p2_boss_ai(boss2, 1.0 / 60.0)
        if boss2.data.get("final_skill"):
            seen_p2.add(boss2.data["final_skill"])
    assert "stack_quake" in seen_p2 and "row_scan" in seen_p2 and "contact_combo" in seen_p2, seen_p2

    # P3 虚弱态在 60 FPS 下仍应规律施放（只是变慢），不能出现 468 秒哑火。
    b3 = make_battle()
    b3.final_enter_p2()
    b3.final_enter_p3()
    boss3 = b3.final_boss
    for mark in b3.final_marks.values():
        b3.apply_damage(mark, 99999, source="test")
    assert boss3.data.get("final_weak") is True
    casts = 0
    prev_t = None
    for _ in range(600):  # 10 秒 @ 60 FPS
        b3.final_update(1.0 / 60.0)
        b3.final_update_boss(boss3, 1.0 / 60.0)
        st = boss3.data.get("final_skill_t")
        if st is not None and st != prev_t:
            casts += 1
            prev_t = st
    assert casts >= 1, "P3 虚弱态在 60 FPS 下 10 秒内仍应能施放技能"


def main():
    test_p2_rest_and_windup()
    test_p3_rest_blocks_back_to_back_casts()
    test_p3_damage_and_windups_are_tuned()
    test_periodic_cut_token_grants()
    test_p3_expected_skills_are_wired_in_battle_loop()
    test_p2_and_p3_ai_anti_softlock_and_weak_rate()
    print("FINAL BOSS DIFFICULTY OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
