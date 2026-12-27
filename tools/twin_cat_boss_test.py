# -*- coding: utf-8 -*-
"""#310 双子守卫 BOSS「！？极其猫？！」的战斗逻辑回归。"""
import math
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.content.level_schema import load_levels, new_level, validate_level
from memory_run.content.card_defs import TWIN_RESET_CUT_DEF
from memory_run.core.cards import Card
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.battle.twin_cat_boss import (
    TWIN_FLASH, TWIN_PRO, TWIN_SYNC_KIND, TWIN_RESET_CUT_S,
    TWIN_SINGLE_RECOVER_S, TWIN_REVIVES,
)
from memory_run.battle.constants import ws


def level():
    return {lv["code"]: lv for lv in load_levels()}["twin_cat_demo"]


def make_battle(deck_keys=()):
    b = create_battle(RunState(level=level(), deck_keys=list(deck_keys),
                               seed=1))
    b.state = "playing"
    b.intro_t = 0.0
    b.twin_state.entry_delay_t = 999.0
    return b


def test_level_and_initial_state():
    lv = level()
    assert not validate_level(lv), validate_level(lv)
    assert lv["boss"] is True and lv["code"] == "twin_cat_demo"
    assert any(n["kind"] == "TWIN_A" for n in lv["nodes"])
    assert any(n["kind"] == "TWIN_B" for n in lv["nodes"])

    # 内部种类不能被普通公开关卡使用。
    public = new_level("unit_public_twin", "PUBLIC", "公开关卡")
    public["nodes"].append({"id": "bad", "kind": "TWIN_A",
                            "p": [0.4, 0.4], "name": "BAD"})
    assert any("kind" in e for e in validate_level(public))

    b = make_battle()
    st = b.twin_state
    assert st.active and st.link_state == "synced"
    assert st.flash.kind == TWIN_FLASH and st.pro.kind == TWIN_PRO
    assert st.flash.name == "极其猫：flash"
    assert st.pro.name == "极其猫：pro"
    assert st.flash.hp == st.pro.hp == 520.0
    assert st.flash.max_hp == st.pro.max_hp == st.shared_max_hp == 520.0
    assert st.flash.hostile and st.pro.hostile
    assert st.flash.targetable and st.pro.targetable
    assert st.flash.immortal and st.pro.immortal
    assert not st.flash.collectible and not st.pro.collectible
    assert st.revives_left == TWIN_REVIVES == 2
    assert st.sync_node.kind == TWIN_SYNC_KIND
    assert st.sync_node.alive and not st.sync_node.hostile
    assert not st.sync_node.targetable
    assert st.edge_flash.alive and st.edge_flash.functional
    assert st.edge_pro.alive and st.edge_pro.functional
    assert st.edge_flash.kind == "WEAK" and st.edge_pro.kind == "WEAK"
    assert st.edge_flash.dst is st.flash and st.edge_pro.dst is st.pro
    assert st.sync_node.x == (st.flash.x + st.pro.x) / 2.0
    # Boss 不会因为 refcount=0 被普通 GC 擦掉。
    b.gc_dirty = True
    b.resolve_gc()
    assert st.flash.alive and st.pro.alive and st.sync_node.alive


def test_synced_damage_and_single_link_cut():
    b = make_battle()
    st = b.twin_state
    f, p = st.flash, st.pro
    # 非对称协同减伤：pro 在场连线时给 flash 提供 ×0.45 护航减伤，pro 自身为 ×0.85
    b.apply_damage(f, 100.0, source="test")
    assert abs(f.hp - 475.0) < 1e-6, f.hp          # ×0.45 -> -45
    b.apply_damage(p, 100.0, source="test")
    assert abs(p.hp - 435.0) < 1e-6, p.hp          # ×0.85 -> -85
    b.cut_edge(st.edge_flash)
    assert st.link_state == "desynced"
    assert not st.head_flash_alive and st.head_pro_alive
    assert st.flash_hallucination and not st.pro_thinking_blocked
    assert st.head_flash_restore_t == TWIN_SINGLE_RECOVER_S
    assert st.edge_flash is None and st.edge_pro.alive
    b.apply_damage(f, 100.0, source="test")
    assert abs(f.hp - 375.0) < 1e-6, f.hp         # 减伤已解除

    # 只剪一个头不会触发双断；6 秒后自动恢复并回到协同态。
    b.twin_update(TWIN_SINGLE_RECOVER_S - 0.05)
    assert st.link_state == "desynced"
    assert not st.edge_flash
    b.twin_update(0.1)
    assert st.link_state == "synced"
    assert st.edge_flash and st.edge_flash.alive
    assert st.head_flash_alive and st.head_pro_alive
    assert not st.flash_hallucination
    b.apply_damage(f, 100.0, source="test")
    assert abs(f.hp - 330.0) < 1e-6, f.hp

    # 剪 pro 链：断思，无法触发协同技；6 秒恢复。
    b.cut_edge(st.edge_pro)
    assert st.link_state == "desynced"
    assert st.pro_thinking_blocked and not st.head_pro_alive
    b.apply_damage(st.pro, 100.0, source="test")
    assert abs(st.pro.hp - 335.0) < 1e-6, st.pro.hp
    b.twin_update(TWIN_SINGLE_RECOVER_S + 0.01)
    assert st.link_state == "synced" and not st.pro_thinking_blocked
    assert st.edge_pro.alive


def test_router_double_cut_and_vulnerability():
    b = make_battle()
    st = b.twin_state
    # SWEEP 扫中星标：两条同起点的 functional 边被一发剪断。
    cut = b.do_sweep((st.sync_node.x, st.sync_node.y), 3)
    assert cut is True and st.link_state == "split"
    assert st.split_count == 1 and st.split_stun_t == 3.0
    assert not st.edge_flash and not st.edge_pro
    assert st.head_flash_alive is False and st.head_pro_alive is False
    assert abs(st.flash.hp - (520.0 - 520.0 * 0.06)) < 1e-6
    assert abs(st.pro.hp - (520.0 - 520.0 * 0.06)) < 1e-6
    assert st.flash.stun >= 3.0 and st.pro.stun >= 3.0
    before = st.flash.hp
    b.apply_damage(st.flash, 10.0, source="test")
    assert abs((before - st.flash.hp) - 13.5) < 1e-6

    b.twin_update(3.01)
    assert st.link_state == "rebuilding_link"
    assert 0.0 < st.link_rebuild_t <= 1.5
    b.twin_update(1.5)
    assert st.link_state == "synced"
    assert st.edge_flash and st.edge_pro
    assert st.edge_flash.alive and st.edge_pro.alive

    # 双断保底 1 HP，不直接致死。
    b.cut_edge(st.edge_flash)
    b.cut_edge(st.edge_pro)
    assert st.split_count == 2 and st.split_stun_t == 2.5
    assert st.flash.hp >= 1.0 and st.pro.hp >= 1.0
    print("[ok] 双断、僵直易伤、保底 HP 与重铸")


def test_downed_build_and_memory_fork():
    b = make_battle(deck_keys=[])
    st = b.twin_state
    f, p = st.flash, st.pro
    p.hp = 520.0
    f.hp = 20.0
    b.apply_damage(f, 9999.0, source="test")
    assert st.downed_who == "flash"
    assert f.alive and not f.hostile and not f.targetable
    assert f.data.get("twin_downed") and f.hp == 0.0
    assert st.link_state == "disabled"
    assert not st.edge_flash and not st.edge_pro
    assert st.rewind_t == 0.6
    assert st.revives_left == 2

    b.twin_update(0.6)
    assert st.rebuild_total_t == 9.0 and st.rebuild_t == 9.0
    assert st.rebuild_edge and st.rebuild_edge.alive
    # 初始无剪牌：进入构建时发放一次 0 费「断开对话」。
    assert st.reset_cut_given == 1
    token = next((c for c in b.hand.slots if c and
                  c.special_def is TWIN_RESET_CUT_DEF), None)
    assert token is not None and token.key == "CUT"
    assert token.d["work"] == 0 and token.d["uses"] == 1
    # 构建圈在 pro 倒地时为 pro；移动它到存活者附近。
    assert math.hypot(f.x - p.x, f.y - p.y) < 200.0

    # 剪重构连线：进度 -3s、存活者硬直 1s；1.2s 后重新接上。
    b.cut_edge(st.rebuild_edge)
    assert st.rebuild_cuts_used == 1
    assert 5.9 <= st.rebuild_t <= 6.0
    assert st.rebuild_edge is None
    assert st.pro.stun >= 0.99
    assert st.rebuild_relink_t == 1.2
    b.twin_update(1.2)
    assert st.rebuild_edge and st.rebuild_edge.alive
    assert st.rebuild_t <= 4.9
    b.twin_update(4.8)
    assert st.downed_who is None
    assert st.revives_left == 1 and st.revive_tier == 1
    assert st.shared_max_hp == 338.0
    assert f.max_hp == p.max_hp == 338.0
    assert abs(p.hp - 338.0) < 1e-6
    assert abs(f.hp - 312.0) < 1e-6       # max(338*45%, 520*60%) = 312
    assert abs(p.data.get("shield_hp", 0.0) - 45.0) < 1e-6
    assert p.data.get("twin_shield_t", 0.0) > 0.0
    assert st.link_state == "synced"
    assert st.edge_flash and st.edge_pro

    # 第 2 次倒地 → 7s 构建 → 40% 上限。
    b.apply_damage(f, 9999.0, source="test")
    assert st.downed_who == "flash" and st.rewind_t == 0.6
    b.twin_update(0.6)
    assert st.rebuild_total_t == 7.0
    b.twin_update(7.01)
    assert st.downed_who is None and st.revives_left == 0
    assert st.revive_tier == 2 and st.shared_max_hp == 208.0
    assert abs(st.pro.hp - 208.0) < 1e-6
    assert abs(f.hp - 202.8) < 1e-6

    # 第三次倒地不再复活：单只永久死亡，仅剩 pro 时自动进入过载单活模式而非木桩。
    b.apply_damage(f, 9999.0, source="test")
    assert not f.alive and p.alive
    assert st.downed_who is None and st.revives_left == 0
    assert st.pro_enraged_solo is True
    assert st.active
    b.apply_damage(p, 9999.0, source="test")
    assert not p.alive and not st.active
    assert b.state == "clear"
    print("[ok] 倒地、回卷、构建剪退、内存分叉与永久死亡")


def test_complete_kill_and_bind():
    b = make_battle(deck_keys=[])
    st = b.twin_state
    # 同时窗口：一方倒地后立刻把另一方打到 0 → 完整击杀。
    b.apply_damage(st.flash, 9999.0, source="test")
    assert st.downed_who == "flash"
    b.apply_damage(st.pro, 9999.0, source="test")
    assert not st.active
    assert not st.flash.alive and not st.pro.alive
    assert st.sync_node is None or not st.sync_node.alive
    assert b.state == "clear"

    # BIND：剪对应侧链路并眩晕 3s；之后可正常恢复。
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    assert b2.do_bind(st2.flash) is True
    assert st2.link_state == "desynced"
    assert not st2.head_flash_alive and st2.flash.stun >= 3.0
    assert st2.edge_pro and st2.edge_pro.alive
    b2.twin_update(TWIN_SINGLE_RECOVER_S + 0.01)
    assert st2.link_state == "synced" and st2.edge_flash.alive
    print("[ok] 同时窗口完整击杀与 BIND 特殊分支")


def test_reset_cut_quality_and_synergy():
    b = make_battle(deck_keys=[])
    st = b.twin_state
    assert b.quality() >= 75.0
    q0 = b.quality()
    b.twin_apply_praise()
    assert abs((q0 - b.quality()) - 22.0) < 1e-6
    b.twin_apply_praise()
    assert abs((q0 - b.quality()) - 44.0) < 1e-6
    b.twin_update(6.51)
    assert abs(b.quality() - q0) < 1e-6

    # 无剪牌协同态 12 秒：自动发一张 RESET CUT，同时最多一张。
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    b2.twin_update(11.5)
    assert st2.reset_cut_given == 0
    b2.twin_update(0.7)
    assert st2.reset_cut_given == 1
    token = next((c for c in b2.hand.slots if c and
                  c.special_def is TWIN_RESET_CUT_DEF), None)
    assert token is not None
    assert token.name == "断开对话" and token.d["en"] == "RESET CUT"
    b2.twin_update(TWIN_RESET_CUT_S + 0.1)
    assert st2.reset_cut_given == 1

    # 协同技：读条结束的交叉扫描线 8 + 0.4 秒后的扑击 11。
    b3 = make_battle(deck_keys=[])
    st3 = b3.twin_state
    st3.entry_delay_t = 0.0
    st3.synergy_cd = 0.0
    hp0 = b3.hp
    b3.twin_update(0.01)
    assert st3.synergy_active and st3.synergy_phase == "thinking"
    b3.twin_update(2.2)
    assert st3.synergy_phase == "after"
    assert abs((hp0 - b3.hp) - 8.0) < 1e-6
    b3.twin_update(0.4)
    assert not st3.synergy_active
    assert abs((hp0 - b3.hp) - 19.0) < 1e-6

    # 画质惩罚后接大招仍可结算，不留下坏状态。
    b3.twin_update(14.01)
    assert b3.twin_state.active
    print("[ok] RESET CUT、极其赞美画质惩罚与多模态推演")


def test_timestop_freeze_and_overdue_lock():
    # TIMESTOP：Boss 只停 1.5 秒；冻结包括回卷与构建计时。
    b = make_battle(deck_keys=[])
    st = b.twin_state
    b.apply_damage(st.flash, 9999.0, source="test")
    b.timestop_t = 2.0
    b.twin_update(0.5)
    assert st.rewind_t == 0.6 and st.downed_who == "flash"
    b.timestop_t = 0.0
    b.twin_update(0.6)
    assert st.rebuild_total_t == 9.0

    # OVERDUE：目标倒地后，倒计时爆炸中心不再跟随回卷后的身体。
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    card = Card("OVERDUE")
    b2.hand.slots[0] = card
    b2.selected = 0
    assert b2.use_card(card, ("slot", 0), target=st2.flash) is True
    blast = b2.delayed_blasts[-1]
    x0, y0 = blast["x"], blast["y"]
    st2.flash.x += 100.0
    b2.update_delayed(0.1)
    assert abs(blast["x"] - (x0 + 100.0)) < 1e-6
    before_x, before_y = blast["x"], blast["y"]
    b2.apply_damage(st2.flash, 9999.0, source="test")
    assert blast.get("twin_fixed") is True
    b2.update_delayed(0.1)
    assert blast["x"] == before_x and blast["y"] == before_y
    print("[ok] TIMESTOP 冻结构建并保留 OVERDUE 原地爆点")


def test_basic_attacks():
    # flash 快反冲刺：前摇 0.75s 后沿长条冲刺，命中 10。
    b = make_battle(deck_keys=[])
    st = b.twin_state
    st.entry_delay_t = 0.0
    st.synergy_cd = 999.0
    st.pro.stun = 999.0
    st.flash.x = b.player_node.x - ws(360)
    st.flash.y = b.player_node.y
    hp0 = b.hp
    b.twin_update(0.01)
    assert st.flash_action == "dash" and st.flash_action_phase == "windup"
    b.twin_update(0.75)
    assert st.flash_action_phase == "dash"
    b.twin_update(0.18)
    assert st.flash_action == ""
    assert abs((hp0 - b.hp) - 10.0) < 1e-6

    # pro 扇弹：5 发 → 复活 1 次后 7 发。
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    st2.entry_delay_t = 0.0
    st2.synergy_cd = 999.0
    st2.flash.stun = 999.0
    st2.pro.timers["twin_ring_cd"] = 999.0
    st2.pro.timers["twin_praise_cd"] = 999.0
    b2.twin_update(0.01)
    assert len(b2.projectiles) == 5
    st2.pro.timers["twin_fan_cd"] = 0.0
    st2.revive_tier = 1
    b2.twin_update(0.01)
    assert len(b2.projectiles) == 12

    # pro 环形弹：12 发里固定空 2 发（10 发实弹）。
    b3 = make_battle(deck_keys=[])
    st3 = b3.twin_state
    st3.entry_delay_t = 0.0
    st3.synergy_cd = 999.0
    st3.flash.stun = 999.0
    b3.player_node.x = st3.pro.x - ws(180)
    b3.player_node.y = st3.pro.y
    b3.twin_update(0.01)
    assert st3.pro_action == "ring"
    b3.twin_update(0.75)
    assert len(b3.projectiles) == 10
    assert st3.pro.timers["twin_ring_cd"] == 9.0
    print("[ok] flash 冲刺与 pro 扇弹/环形弹")


def test_rewritten_ai_behaviors():
    # 1. 双猫各自独立收招空拍：flash 冲刺刹车时不卡住 pro 施放扇弹；且 E 冲刺无敌帧可完整躲开冲刺/连爪/协同技。
    b = make_battle(deck_keys=[])
    st = b.twin_state
    st.entry_delay_t = 0.0
    st.synergy_cd = 999.0
    st.pro.timers["twin_ring_cd"] = 999.0
    st.pro.timers["twin_praise_cd"] = 999.0
    st.flash.x = b.player_node.x - ws(360)
    st.flash.y = b.player_node.y
    hp0 = b.hp
    b.twin_update(0.01)
    assert st.flash_action == "dash"
    # pro 弹体半径只换算一次 ws()（不再双重 ws）。
    assert len(b.projectiles) == 5
    assert abs(b.projectiles[0].r - ws(6)) < 1e-6
    # 扇弹应对称分布：首尾夹角对称。
    angs = sorted(math.atan2(p.vy, p.vx) for p in b.projectiles)
    diffs = [angs[i + 1] - angs[i] for i in range(len(angs) - 1)]
    assert max(diffs) - min(diffs) < 1e-4, diffs
    # 冲刺命中瞬间处于 E 冲刺无敌帧 → 0 伤，且结束后不冻结 pro。
    b.twin_update(0.75)
    b.dash_t = 0.25
    b.twin_update(0.18)
    assert st.flash_action == ""
    assert abs(b.hp - hp0) < 1e-6, "E 冲刺无敌帧未躲开 flash 快反冲刺"
    assert st.flash.timers["twin_rest"] > 0.4
    assert st.rest_t == 0.0
    st.pro.timers["twin_fan_cd"] = 0.0
    b.twin_update(0.01)
    assert len(b.projectiles) == 10

    # 2. 近身急躁爪击二连（5×2），无 140~150 死区；站吃两段=10，冲刺可躲。
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    st2.entry_delay_t = 0.0
    st2.synergy_cd = 999.0
    st2.pro.stun = 999.0
    st2.flash.x = b2.player_node.x - ws(145)
    st2.flash.y = b2.player_node.y
    hp0 = b2.hp
    b2.twin_update(0.01)
    assert st2.flash_action == "slash"
    st2.flash.x = b2.player_node.x - ws(90)
    b2.twin_update(0.55)
    assert st2.flash_action_phase == "slash_followup"
    assert abs((hp0 - b2.hp) - 5.0) < 1e-6
    b2.twin_update(0.30)
    assert st2.flash_action == ""
    assert abs((hp0 - b2.hp) - 10.0) < 1e-6

    # 3. pro 倒地构建期：玩家在圈外勾引 flash 扑击脱圈 (>ws(260)) 暂停构建，随后 flash 主动回圈恢复构建。
    b3 = make_battle(deck_keys=[])
    st3 = b3.twin_state
    st3.synergy_cd = 999.0
    b3.apply_damage(st3.pro, 9999.0, source="test")
    b3.twin_update(0.6)
    assert st3.downed_who == "pro" and st3.rebuild_total_t == 9.0
    st3.entry_delay_t = 0.0
    st3.flash.x = st3.pro.x + ws(100)
    st3.flash.y = st3.pro.y
    b3.player_node.x = st3.pro.x + ws(330)
    b3.player_node.y = st3.pro.y
    st3.flash.timers["twin_slash_cd"] = 999.0
    st3.flash.timers["twin_dash_cd"] = 999.0
    st3.flash.timers["twin_pounce_cd"] = 0.0
    b3.twin_update(0.01)
    assert st3.flash_action == "pounce"
    b3.twin_update(0.86)
    b3.twin_update(0.01)
    assert st3.rebuild_paused is True
    # 恢复后 flash 优先冲回圈内恢复构建。
    for _ in range(120):
        b3.twin_update(0.05)
        if not st3.rebuild_paused:
            break
    assert st3.rebuild_paused is False

    # 4. 协同技破招：剪断 pro 链立即取消；剪断 flash 链后激光照放但扑击锁旧坐标并过热。
    b4 = make_battle(deck_keys=[])
    st4 = b4.twin_state
    st4.entry_delay_t = 0.0
    st4.synergy_cd = 0.0
    b4.twin_update(0.01)
    assert st4.synergy_active
    b4.cut_edge(st4.edge_pro)
    assert not st4.synergy_active and st4.pro_thinking_blocked

    b5 = make_battle(deck_keys=[])
    st5 = b5.twin_state
    st5.entry_delay_t = 0.0
    st5.synergy_cd = 0.0
    old_x, old_y = b5.player_node.x, b5.player_node.y
    b5.twin_update(0.01)
    b5.cut_edge(st5.edge_flash)
    assert st5.synergy_active
    b5.time += 0.6
    b5.player_node.x = old_x + ws(260)
    b5.twin_update(2.2)
    b5.twin_update(0.4)
    assert not st5.synergy_active
    assert st5.flash.timers["twin_overheat"] > 0.0
    assert abs(st5.flash.x - old_x) < ws(40)
    print("[ok] 独立空拍、冲刺无敌帧、构建圈勾引回防与协同技破招")


def test_quality_core_collapse_and_pro_pressure():
    # 1. 画质污染可叠加（22 -> 44 -> 66），剪断 pro 链立即净化并给 3s 防侵蚀
    b = make_battle(deck_keys=[])
    st = b.twin_state
    q0 = b.quality()
    b.twin_apply_praise()
    b.twin_apply_praise()
    b.twin_apply_praise()
    b.twin_apply_praise()
    assert abs(st.praise_penalty - 66.0) < 1e-6
    assert abs((q0 - b.quality()) - 66.0) < 1e-6
    b.cut_edge(st.edge_pro)
    assert st.praise_penalty == 0.0 and st.quality_immune_t >= 2.99
    assert abs(b.quality() - q0) < 1e-6
    # 防侵蚀期间免疫极其赞美
    b.twin_apply_praise()
    assert st.praise_penalty == 0.0

    # 1b. 协同态被动算力压制：双链完好且已开战时持续侵蚀画质；瘦猫协同命中附带画质干扰
    b_sync = make_battle(deck_keys=[])
    st_s = b_sync.twin_state
    st_s.entry_delay_t = 0.0
    st_s.synergy_cd = 999.0
    st_s.collapse_cd = 999.0
    st_s.flash.stun = 999.0
    st_s.pro.timers["twin_fan_cd"] = 999.0
    st_s.pro.timers["twin_ring_cd"] = 999.0
    st_s.pro.timers["twin_praise_cd"] = 999.0
    b_sync.twin_update(2.0)
    assert st_s.praise_penalty >= 3.1, st_s.praise_penalty
    pen_before_hit = st_s.praise_penalty
    b_sync._twin_flash_hit_player(5.0)
    assert st_s.praise_penalty >= pen_before_hit + 5.9, st_s.praise_penalty

    # 2. 低画质双猫过拟合亢奋：<50 档1 / <25 档2
    b2 = make_battle(deck_keys=[])
    st2 = b2.twin_state
    b2.quality_penalty = 0.0
    b2.twin_update(0.01)
    assert st2.rage_tier == 0
    b2.quality_penalty = 60.0
    b2.twin_update(0.01)
    assert st2.rage_tier == 1
    b2.quality_penalty = 85.0
    b2.twin_update(0.01)
    assert st2.rage_tier == 2

    # 3. 胖猫上下文坍缩：安全区外压低画质 + 牵引，进安全区不掉画质，剪 pro 链立即打断
    b3 = make_battle(deck_keys=[])
    st3 = b3.twin_state
    st3.entry_delay_t = 0.0
    st3.synergy_cd = 999.0
    st3.collapse_cd = 0.0
    st3.flash.stun = 999.0
    b3.twin_update(0.01)
    assert st3.collapse_active and st3.collapse_phase == "windup"
    b3.twin_update(1.85)
    assert st3.collapse_phase == "active"
    # 故意放在安全区外 -> 画质持续被压低且 pull_active 为 True
    b3.player_node.x = st3.collapse_x + st3.collapse_r + ws(180)
    b3.player_node.y = st3.collapse_y
    pen_before = st3.praise_penalty
    b3.twin_update(0.5)
    assert st3.collapse_in_safe is False and st3.pull_active is True
    assert st3.praise_penalty > pen_before
    # 剪断 pro 链 -> 立即打断坍缩并净化画质
    b3.cut_edge(st3.edge_pro)
    assert st3.collapse_active is False and st3.praise_penalty == 0.0

    # 4. 瘦猫倒地时胖猫不再是木桩：构建期开启引力牵引并主动输出
    b4 = make_battle(deck_keys=[])
    st4 = b4.twin_state
    b4.apply_damage(st4.flash, 9999.0, source="test")
    b4.twin_update(0.6)
    st4.entry_delay_t = 0.0
    b4.player_node.x = st4.pro.x + ws(300)
    b4.player_node.y = st4.pro.y
    d0 = math.hypot(b4.player_node.x - st4.pro.x, b4.player_node.y - st4.pro.y)
    b4.twin_update(0.3)
    d1 = math.hypot(b4.player_node.x - st4.pro.x, b4.player_node.y - st4.pro.y)
    assert st4.pull_active is True and d1 < d0
    assert len(b4.projectiles) > 0
    print("[ok] 非对称护航、叠加画质污染/净化、低画质亢奋、上下文坍缩与胖猫构建压迫")


def main():
    test_level_and_initial_state()
    test_synced_damage_and_single_link_cut()
    test_router_double_cut_and_vulnerability()
    test_downed_build_and_memory_fork()
    test_complete_kill_and_bind()
    test_reset_cut_quality_and_synergy()
    test_timestop_freeze_and_overdue_lock()
    test_basic_attacks()
    test_rewritten_ai_behaviors()
    test_quality_core_collapse_and_pro_pressure()
    print("TWIN CAT BOSS OK")


if __name__ == "__main__":
    main()
