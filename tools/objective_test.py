# -*- coding: utf-8 -*-
"""战斗任务目标完整单测（#299）：四模式、配置 fail-fast、同帧优先级、特殊敌人核心与时钟契约。"""
import copy
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.battle.entities import AliasPool, Projectile  # noqa: E402
from memory_run.battle.objective import (  # noqa: E402
    CLOCK_POLICY, SAVE_POLICY, ObjectiveConfigError, normalize_objective,
)
from memory_run.content.level_schema import new_level  # noqa: E402
from memory_run.core.model import STRONG  # noqa: E402
from memory_run.run.mapsave import capture_run, restore_run  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402


def _inp(**kw):
    base = {"mvx": 0, "mvy": 0, "dash": False, "plan": False, "mouse": (960, 540)}
    base.update(kw)
    return base


def _make_level(objective, nodes, edges=None, extra_waves=None, code="unit_obj"):
    level = new_level(code, "UNIT OBJECTIVE", "目标单测")
    for spec in nodes:
        level["nodes"].append(copy.deepcopy(spec))
    if edges is None:
        for spec in nodes:
            level["edges"].append(["scope", spec["id"], "STRONG"])
    else:
        for e in edges:
            level["edges"].append(list(e))
    if objective is not None:
        level["objective"] = copy.deepcopy(objective)
    if extra_waves is not None:
        level["extra_waves"] = copy.deepcopy(extra_waves)
    return level


def _start_battle(level, deck_keys=None, plugins=None):
    rs = RunState(level=level, deck_keys=deck_keys if deck_keys is not None else [])
    if plugins:
        rs.plugins = list(plugins)
    b = create_battle(rs)
    b.state = "playing"
    b.intro_t = 0.0
    return b


def _assert_config_error(fn, label):
    try:
        fn()
    except ObjectiveConfigError:
        return
    raise AssertionError("expected ObjectiveConfigError for: %s" % label)


# ------------------------------------------------------------ 1. 配置校验 fail-fast
def test_config_validation_fail_fast():
    # 旧关卡无 objective 默认 ANNIHILATE
    default_obj = normalize_objective(None)
    assert default_obj == {"mode": "ANNIHILATE", "time_limit_s": None, "core_targets": []}

    # 合法四模式归一化（大小写/去重）
    assert normalize_objective({"mode": "annihilate"})["mode"] == "ANNIHILATE"
    tc = normalize_objective({"mode": "timed_clear", "time_limit_s": 45})
    assert tc == {"mode": "TIMED_CLEAR", "time_limit_s": 45.0, "core_targets": []}
    bc = normalize_objective({"mode": "break_core", "core_targets": ["c1", "c1", " c2 "]})
    assert bc == {"mode": "BREAK_CORE", "time_limit_s": None, "core_targets": ["c1", "c2"]}
    tbc = normalize_objective({
        "mode": "TIMED_BREAK_CORE", "time_limit_s": 30.5, "core_targets": ["GATE"],
    })
    assert tbc == {"mode": "TIMED_BREAK_CORE", "time_limit_s": 30.5, "core_targets": ["GATE"]}

    # 非法静态配置必须 fail-fast，不得静默退回 ANNIHILATE
    bad_configs = [
        ("non-dict str", "ANNIHILATE"),
        ("non-dict list", ["ANNIHILATE"]),
        ("empty dict missing mode", {}),
        ("empty mode str", {"mode": ""}),
        ("whitespace mode str", {"mode": "   "}),
        ("none mode", {"mode": None}),
        ("int mode", {"mode": 123}),
        ("unknown mode escort", {"mode": "ESCORT"}),
        ("unknown mode defend", {"mode": "DEFEND"}),
        ("timed_clear missing time", {"mode": "TIMED_CLEAR"}),
        ("timed_clear zero time", {"mode": "TIMED_CLEAR", "time_limit_s": 0}),
        ("timed_clear negative time", {"mode": "TIMED_CLEAR", "time_limit_s": -10}),
        ("timed_clear bool time", {"mode": "TIMED_CLEAR", "time_limit_s": True}),
        ("timed_clear str time", {"mode": "TIMED_CLEAR", "time_limit_s": "30"}),
        ("timed_clear nan time", {"mode": "TIMED_CLEAR", "time_limit_s": float("nan")}),
        ("timed_clear inf time", {"mode": "TIMED_CLEAR", "time_limit_s": float("inf")}),
        ("annihilate bad negative time", {"mode": "ANNIHILATE", "time_limit_s": -1}),
        ("break_core missing targets", {"mode": "BREAK_CORE"}),
        ("break_core empty list", {"mode": "BREAK_CORE", "core_targets": []}),
        ("break_core empty str", {"mode": "BREAK_CORE", "core_targets": ""}),
        ("break_core blank item", {"mode": "BREAK_CORE", "core_targets": ["   "]}),
        ("break_core int item", {"mode": "BREAK_CORE", "core_targets": [123]}),
        ("break_core none item", {"mode": "BREAK_CORE", "core_targets": [None]}),
        ("timed_break_core missing core", {"mode": "TIMED_BREAK_CORE", "time_limit_s": 25}),
        ("timed_break_core missing time", {"mode": "TIMED_BREAK_CORE", "core_targets": ["LOH"]}),
    ]
    for label, cfg in bad_configs:
        _assert_config_error(lambda c=cfg: normalize_objective(c), label)

    # 加载期可解析性校验：目标不在本场敌人/波次中，或指向 ROOT，必须报错
    base_nodes = [
        {"id": "m1", "kind": "MINION", "p": [0.4, 0.5], "name": "M1", "hp": 30},
    ]
    _assert_config_error(
        lambda: create_battle(RunState(
            level=_make_level({"mode": "BREAK_CORE", "core_targets": ["NO_SUCH"]}, base_nodes),
            deck_keys=[],
        )),
        "unresolvable single core",
    )
    _assert_config_error(
        lambda: create_battle(RunState(
            level=_make_level({"mode": "BREAK_CORE", "core_targets": ["m1", "GHOST"]}, base_nodes),
            deck_keys=[],
        )),
        "partially unresolvable multi core",
    )
    _assert_config_error(
        lambda: create_battle(RunState(
            level=_make_level({"mode": "BREAK_CORE", "core_targets": ["scope"]}, base_nodes),
            deck_keys=[],
        )),
        "core targeting ROOT scope",
    )
    _assert_config_error(
        lambda: create_battle(RunState(
            level=_make_level({"mode": "TIMED_BREAK_CORE", "time_limit_s": 20, "core_targets": ["ROOT"]}, base_nodes),
            deck_keys=[],
        )),
        "core targeting ROOT kind",
    )


# ------------------------------------------------------------ 2. 四模式胜负 & 旧关卡默认
def test_four_modes_win_loss_and_legacy_default():
    # 旧关卡（无 objective）默认 ANNIHILATE
    legacy_lv = _make_level(None, [
        {"id": "m1", "kind": "MINION", "p": [0.3, 0.4], "name": "M1", "hp": 20},
        {"id": "m2", "kind": "MINION", "p": [0.7, 0.4], "name": "M2", "hp": 20},
    ])
    b = _start_battle(legacy_lv)
    assert b.objective["mode"] == "ANNIHILATE"
    assert b.objective_state["mode"] == "ANNIHILATE"
    assert b.objective_state["timed"] is False and b.objective_state["has_core"] is False
    b.apply_damage(b.by_id["m1"], 999)
    b.check_clear()
    assert b.state == "playing"
    b.apply_damage(b.by_id["m2"], 999)
    b.check_clear()
    assert b.state == "clear" and b.ending == "clear"

    # TIMED_CLEAR 胜 & 超时败
    tc_lv = _make_level({"mode": "TIMED_CLEAR", "time_limit_s": 10.0}, [
        {"id": "m1", "kind": "MINION", "p": [0.5, 0.4], "name": "M1", "hp": 30},
    ])
    b_win = _start_battle(tc_lv)
    b_win.time = 4.0
    b_win.apply_damage(b_win.by_id["m1"], 999)
    b_win.check_clear()
    assert b_win.state == "clear" and b_win.ending == "clear"
    assert b_win.objective_state["status"] == "won" and b_win.objective_state["timed_out"] is False

    b_lose = _start_battle(tc_lv)
    b_lose.time = 9.9
    b_lose.update(0.2, _inp())
    assert b_lose.state == "dead" and b_lose.ending == "timeout"
    assert b_lose.objective_state["status"] == "failed"
    assert b_lose.objective_state["fail_reason"] == "timeout"
    assert b_lose.objective_state["timed_out"] is True

    # BREAK_CORE：核心死即胜，非核心残留；仅杀非核心不胜；玩家死判负
    bc_lv = _make_level({"mode": "BREAK_CORE", "core_targets": ["core_1"]}, [
        {"id": "core_1", "kind": "LOH", "p": [0.5, 0.4], "name": "CORE.1", "hp": 80},
        {"id": "mob_1", "kind": "MINION", "p": [0.25, 0.4], "name": "MOB.1", "hp": 30},
    ])
    b_bc = _start_battle(bc_lv)
    b_bc.apply_damage(b_bc.by_id["mob_1"], 999)
    b_bc.check_clear()
    assert b_bc.state == "playing"
    b_bc2 = _start_battle(bc_lv)
    b_bc2.apply_damage(b_bc2.by_id["core_1"], 999)
    b_bc2.check_clear()
    assert b_bc2.state == "clear" and b_bc2.by_id["mob_1"].alive

    b_bc_die = _start_battle(bc_lv)
    b_bc_die.damage_player(9999, force=True)
    assert b_bc_die.state == "dead" and b_bc_die.ending == "hp"

    # TIMED_BREAK_CORE：限时内杀核心胜（非核心存活）；超时败；玩家死败
    tbc_lv = _make_level(
        {"mode": "TIMED_BREAK_CORE", "time_limit_s": 12.0, "core_targets": ["core_1"]},
        [
            {"id": "core_1", "kind": "LOH", "p": [0.5, 0.4], "name": "CORE.1", "hp": 60},
            {"id": "mob_1", "kind": "MINION", "p": [0.25, 0.4], "name": "MOB.1", "hp": 30},
        ],
    )
    b_tbc_win = _start_battle(tbc_lv)
    b_tbc_win.time = 8.0
    b_tbc_win.apply_damage(b_tbc_win.by_id["core_1"], 999)
    assert b_tbc_win.state == "clear" and b_tbc_win.by_id["mob_1"].alive

    b_tbc_to = _start_battle(tbc_lv)
    b_tbc_to.time = 11.95
    b_tbc_to.update(0.1, _inp())
    assert b_tbc_to.state == "dead" and b_tbc_to.ending == "timeout"


# ------------------------------------------------------------ 3. 多核心 & extra_waves
def test_multi_core_and_extra_waves():
    # 多核心：全部清除才胜
    lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["core_a", "core_b"]},
        [
            {"id": "core_a", "kind": "LOH", "p": [0.3, 0.4], "name": "CORE.A", "hp": 50},
            {"id": "core_b", "kind": "BRUTE", "p": [0.7, 0.4], "name": "CORE.B", "hp": 50},
            {"id": "mob", "kind": "MINION", "p": [0.5, 0.6], "name": "MOB", "hp": 30},
        ],
    )
    b = _start_battle(lv)
    assert b.objective_state["core_total"] == 2
    assert b.objective_state["core_remaining_count"] == 2
    b.apply_damage(b.by_id["core_a"], 999)
    assert b.state == "playing"
    assert b.objective_state["core_remaining_count"] == 1
    b.apply_damage(b.by_id["core_b"], 999)
    assert b.state == "clear" and b.by_id["mob"].alive
    assert b.objective_state["core_remaining_count"] == 0

    # 跨波次核心：波1核心死后自动触发波2刷新，不软锁；波2核心死后即胜
    wave_lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["core_w1", "core_w2"]},
        [
            {"id": "core_w1", "kind": "LOH", "p": [0.4, 0.4], "name": "CORE.W1", "hp": 40},
            {"id": "mob_w1", "kind": "MINION", "p": [0.2, 0.4], "name": "MOB.W1", "hp": 40},
        ],
        extra_waves=[{
            "wait": 0.3,
            "nodes": [
                {"id": "scope2", "kind": "ROOT", "p": [0.5, 0.15], "name": "SCOPE2"},
                {"id": "core_w2", "kind": "LOH", "p": [0.6, 0.4], "name": "CORE.W2", "hp": 40},
                {"id": "mob_w2", "kind": "MINION", "p": [0.8, 0.4], "name": "MOB.W2", "hp": 40},
            ],
            "edges": [["scope2", "core_w2", "STRONG"], ["scope2", "mob_w2", "STRONG"]],
        }],
    )
    bw = _start_battle(wave_lv)
    assert bw.objective_state["core_total"] == 2
    assert len(bw.objective_state["core_pending_waves"]) == 1
    bw.apply_damage(bw.by_id["core_w1"], 999)
    assert bw.state == "playing"
    assert bw.wave_wait > 0.0
    # 推进时间让波 2 刷出
    for _ in range(10):
        bw.update(0.05, _inp())
    assert "core_w2" in bw.by_id and bw.by_id["core_w2"].alive
    bw.apply_damage(bw.by_id["core_w2"], 999)
    assert bw.state == "clear" and bw.by_id["mob_w1"].alive and bw.by_id["mob_w2"].alive


# ------------------------------------------------------------ 4. 同帧优先级
def test_same_frame_priority():
    # 4a. 同帧：玩家死亡 > 核心击破胜利（同一 update 帧内子弹击杀玩家 + 延迟爆炸击杀核心）
    lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["core_1"]},
        [{"id": "core_1", "kind": "LOH", "p": [0.5, 0.3], "name": "CORE", "hp": 10}],
    )
    b = _start_battle(lv)
    b.hp = 5.0
    b.iframe = 0.0
    core = b.by_id["core_1"]
    b.projectiles.append(Projectile(
        b.player_node.x, b.player_node.y, 0.0, 0.0, 12.0, 50.0, (255, 0, 0),
    ))
    b.delayed_blasts.append({
        "x": core.x, "y": core.y, "radius": 200.0, "damage": 200.0, "t": 0.01,
    })
    b.update(0.05, _inp())
    assert b.state == "dead" and b.ending == "hp"

    # 4b. 同帧：LINK 分摊击杀核心的同时玩家致死 -> 仍判玩家死亡
    b_link = _start_battle(lv)
    b_link.hp = 5.0
    b_link.iframe = 0.0
    c_link = b_link.by_id["core_1"]
    c_link.hp = 1.0
    b_link.graph.add_edge(b_link.player_node, c_link, STRONG, unique=False)
    b_link.damage_player(100.0, force=True)
    assert not c_link.alive
    assert b_link.state == "dead" and b_link.ending == "hp"

    # 4c. 同帧：AliasPool（核心在成员列表中排在玩家前面）血池归零 -> 玩家死亡优先
    b_alias = _start_battle(lv)
    c_alias = b_alias.by_id["core_1"]
    pool = AliasPool([c_alias, b_alias.player_node], duration=5.0)
    pool.hp = 1.0
    b_alias.aliases.append(pool)
    b_alias.alias_pool = pool
    b_alias.kill_pool(pool)
    assert not c_alias.alive
    assert b_alias.state == "dead" and b_alias.ending == "alias"

    # 4d. 同帧：BOMB 核心自爆致死玩家 -> 玩家死亡优先
    bomb_lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["bomb_core"]},
        [{"id": "bomb_core", "kind": "BOMB", "p": [0.5, 0.5], "name": "BOMB.C", "hp": 10}],
    )
    b_bomb = _start_battle(bomb_lv)
    bomb = b_bomb.by_id["bomb_core"]
    bomb.x, bomb.y = b_bomb.player_node.x, b_bomb.player_node.y
    b_bomb.hp = 1.0
    b_bomb.iframe = 0.0
    b_bomb.apply_damage(bomb, 999)
    assert b_bomb.state == "dead" and b_bomb.ending == "hp"

    # 4e. 同帧：玩家死亡 > 超时判负
    tbc_lv = _make_level(
        {"mode": "TIMED_BREAK_CORE", "time_limit_s": 10.0, "core_targets": ["core_1"]},
        [{"id": "core_1", "kind": "LOH", "p": [0.5, 0.3], "name": "CORE", "hp": 10}],
    )
    b_dt = _start_battle(tbc_lv)
    b_dt.time = 9.98
    b_dt.hp = 5.0
    b_dt.iframe = 0.0
    b_dt.projectiles.append(Projectile(
        b_dt.player_node.x, b_dt.player_node.y, 0.0, 0.0, 12.0, 50.0, (255, 0, 0),
    ))
    b_dt.update(0.05, _inp())
    assert b_dt.state == "dead" and b_dt.ending == "hp"

    # 4f. 同帧：超时判负 > 核心击破胜利（计时归零同一帧核心才刚死 -> 判超时）
    b_tc = _start_battle(tbc_lv)
    b_tc.time = 9.98
    c_tc = b_tc.by_id["core_1"]
    b_tc.delayed_blasts.append({
        "x": c_tc.x, "y": c_tc.y, "radius": 200.0, "damage": 200.0, "t": 0.01,
    })
    b_tc.update(0.05, _inp())
    assert not c_tc.alive
    assert b_tc.state == "dead" and b_tc.ending == "timeout"

    # 4g. 核心在倒计时归零前死亡 -> 胜利，后续帧时间不推进且保持胜利
    b_ok = _start_battle(tbc_lv)
    b_ok.time = 9.90
    c_ok = b_ok.by_id["core_1"]
    b_ok.delayed_blasts.append({
        "x": c_ok.x, "y": c_ok.y, "radius": 200.0, "damage": 200.0, "t": 0.01,
    })
    b_ok.update(0.05, _inp())
    assert b_ok.state == "clear" and b_ok.ending == "clear"
    t_win = b_ok.time
    b_ok.update(0.5, _inp())
    assert b_ok.state == "clear" and math.isclose(b_ok.time, t_win)


# ------------------------------------------------------------ 5. SPLITTER 全家族核心
def test_splitter_full_family_core():
    lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["sp_core"]},
        [
            {"id": "sp_core", "kind": "SPLITTER", "p": [0.35, 0.35], "name": "SPLIT.CORE", "hp": 40},
            {"id": "sp_other", "kind": "SPLITTER", "p": [0.75, 0.35], "name": "SPLIT.OTHER", "hp": 40},
            {"id": "mob", "kind": "MINION", "p": [0.5, 0.55], "name": "MOB", "hp": 40},
        ],
    )
    b = _start_battle(lv)
    # 远离玩家避免分裂爆裂伤到玩家
    b.player_node.x, b.player_node.y = 50.0, 950.0
    sp_core = b.by_id["sp_core"]
    sp_other = b.by_id["sp_other"]
    assert b.is_core_node(sp_core) and not b.is_core_node(sp_other)

    # 击杀母体 -> 生成 2 只 1 代核心，不能提前胜利
    b.apply_damage(sp_core, 999)
    assert b.state == "playing"
    gen1 = [n for n in b.graph.nodes
            if n.alive and n.kind == "SPLITTER" and b.is_core_node(n)]
    assert len(gen1) == 2 and all(n.data.get("split_gen") == 1 for n in gen1)
    assert b.objective_state["core_remaining_count"] == 2

    # 击杀两只 1 代 -> 生成 4 只 2 代核心，仍未胜利
    for child in list(gen1):
        b.apply_damage(child, 999)
    assert b.state == "playing"
    gen2 = [n for n in b.graph.nodes
            if n.alive and n.kind == "SPLITTER" and b.is_core_node(n)]
    assert len(gen2) == 4 and all(n.data.get("split_gen") == 2 for n in gen2)

    # 杀 3 只 2 代仍未胜；杀第 4 只立刻胜利，且非核心 sp_other / mob 仍存活
    for child in gen2[:3]:
        b.apply_damage(child, 999)
    assert b.state == "playing" and b.objective_state["core_remaining_count"] == 1
    b.apply_damage(gen2[3], 999)
    assert b.state == "clear"
    assert sp_other.alive and b.by_id["mob"].alive


# ------------------------------------------------------------ 6. GATE / AD_SERVER / AUTH_GATE
def test_gate_ad_server_auth_gate_preserved():
    # GATE：保留双锁减伤（2 锁 = 0.2x），解锁后正常受伤，击杀即胜无需清非核心
    gate_lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["gate_1"]},
        [
            {"id": "k1", "kind": "MINION", "p": [0.3, 0.3], "name": "K1", "hp": 50},
            {"id": "k2", "kind": "MINION", "p": [0.7, 0.3], "name": "K2", "hp": 50},
            {"id": "gate_1", "kind": "GATE", "p": [0.5, 0.45], "name": "GATE.1", "hp": 100,
             "gate_locks": ["k1", "k2"]},
        ],
        edges=[
            ["scope", "k1", "STRONG"], ["scope", "k2", "STRONG"],
            ["k1", "gate_1", "STRONG"], ["k2", "gate_1", "STRONG"],
        ],
    )
    bg = _start_battle(gate_lv)
    gate = bg.by_id["gate_1"]
    assert bg.gate_lock_count(gate) == 2
    assert bg.objective_state["core_remaining"][0]["gate_locks"] == 2
    hp0 = gate.hp
    bg.apply_damage(gate, 10.0)
    assert math.isclose(hp0 - gate.hp, 2.0, abs_tol=1e-4)  # 保留双锁 0.2x 减伤
    for e in list(bg.graph.incoming(gate, STRONG)):
        bg.graph.remove_edge(e)
    assert bg.gate_lock_count(gate) == 0
    hp1 = gate.hp
    bg.apply_damage(gate, 10.0)
    assert math.isclose(hp1 - gate.hp, 10.0, abs_tol=1e-4)
    bg.apply_damage(gate, 999.0)
    assert bg.state == "clear" and bg.by_id["k1"].alive and bg.by_id["k2"].alive

    # AD_SERVER：保留条款与违约护盾机制，击杀即胜无需清 AD_LOADER/POPUP
    ad_lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["AD_SERVER"]},
        [
            {"id": "ads", "kind": "AD_SERVER", "p": [0.5, 0.35], "name": "ADS", "hp": 120},
            {"id": "adl", "kind": "AD_LOADER", "p": [0.3, 0.5], "name": "ADL", "hp": 40},
            {"id": "pop", "kind": "POPUP", "p": [0.7, 0.5], "name": "POP", "hp": 20},
        ],
    )
    ba = _start_battle(ad_lv)
    ads = ba.by_id["ads"]
    assert ba.contract is not None and ba.contract["id"] == "popup_ad" and ba.contract["active"]
    ba._breach_contract()
    shield0 = ads.data["shield_hp"]
    assert shield0 > 0
    hp_before = ads.hp
    ba.apply_damage(ads, min(5.0, shield0))
    assert ads.hp == hp_before and ads.data["shield_hp"] < shield0  # 护盾先吸收
    ba.apply_damage(ads, 9999.0)
    assert ba.state == "clear"
    assert ba.by_id["adl"].alive and ba.by_id["pop"].alive
    assert not ba.contract["active"]

    # AUTH_GATE：保留登录条款锁定（targetable=False），破解/验证后暴露并击杀即胜
    auth_lv = _make_level(
        {"mode": "BREAK_CORE", "core_targets": ["AUTH_GATE"]},
        [
            {"id": "ag", "kind": "AUTH_GATE", "p": [0.5, 0.35], "name": "AUTH", "hp": 120},
            {"id": "lg", "kind": "LOGIN", "p": [0.3, 0.5], "name": "LOGIN", "hp": 50},
            {"id": "cap", "kind": "CAPTCHA", "p": [0.7, 0.5], "name": "CAPTCHA", "hp": 60},
        ],
    )
    bu = _start_battle(auth_lv)
    ag = bu.by_id["ag"]
    assert bu.contract is not None and bu.contract["id"] == "login_verify"
    assert ag.targetable is False  # 保留条款锁定
    assert bu.objective_state["core_remaining"][0]["targetable"] is False
    bu._break_contract()
    assert ag.targetable is True
    bu.apply_damage(ag, 9999.0)
    assert bu.state == "clear"
    assert bu.by_id["lg"].alive and bu.by_id["cap"].alive


# ------------------------------------------------------------ 7. 倒计时与暂停/顿帧/慢动作契约
def test_countdown_clock_and_pause_rules():
    lv = _make_level({"mode": "TIMED_CLEAR", "time_limit_s": 30.0}, [
        {"id": "m1", "kind": "MINION", "p": [0.5, 0.3], "name": "M1", "hp": 200},
    ])
    b = create_battle(RunState(level=lv, deck_keys=[]))
    assert b.state == "intro"
    assert b.objective_state["clock_policy"] == CLOCK_POLICY
    assert b.objective_state["status"] == "pending"
    # intro 阶段不扣倒计时
    b.update(1.0, _inp())
    assert b.time == 0.0 and b.objective_state["time_remaining_s"] == 30.0

    # 进入 active playing 后正常推进
    b.state, b.intro_t = "playing", 0.0
    b.update(1.0, _inp())
    assert math.isclose(b.time, 1.0, abs_tol=1e-6)
    assert math.isclose(b.objective_state["time_remaining_s"], 29.0, abs_tol=1e-6)

    # 顿帧（hitstop > 0）冻结倒计时
    b.clock.add_hitstop(0.3)
    b.update(0.2, _inp())
    assert math.isclose(b.time, 1.0, abs_tol=1e-6)
    assert math.isclose(b.clock.hitstop, 0.1, abs_tol=1e-6)
    b.clock.hitstop = 0.0

    # 专注慢动作（plan=True）按 0.35 缩放倒计时
    b.focus = 3.0
    b.update(1.0, _inp(plan=True))
    assert math.isclose(b.time, 1.35, abs_tol=1e-6)

    # 战斗慢放（clock.slow）按 clock.time_scale() 缩放倒计时
    b.clock.slow(0.5, 2.0)
    b.update(1.0, _inp(plan=False))
    assert math.isclose(b.time, 1.85, abs_tol=1e-6)

    # App 暂停与结算界面不推进倒计时
    app = App(headless=True)
    app.battle = b
    app.state = "pause"
    t_before_pause = b.time
    app.update(5.0)
    assert math.isclose(b.time, t_before_pause, abs_tol=1e-6)
    app.state = "settlement"
    app.update(5.0)
    assert math.isclose(b.time, t_before_pause, abs_tol=1e-6)


# ------------------------------------------------------------ 8. 只读状态 & 胜后止损
def test_objective_state_readonly_and_post_victory_halt():
    lv = _make_level(
        {"mode": "TIMED_BREAK_CORE", "time_limit_s": 25.0, "core_targets": ["core_1"]},
        [
            {"id": "core_1", "kind": "AD_SERVER", "p": [0.5, 0.35], "name": "CORE.AD", "hp": 50},
            {"id": "mob", "kind": "MINION", "p": [0.25, 0.5], "name": "MOB", "hp": 50},
        ],
        extra_waves=[{
            "wait": 0.2,
            "nodes": [{"id": "w2", "kind": "MINION", "p": [0.8, 0.4], "name": "W2", "hp": 30}],
            "edges": [],
        }],
    )
    b = _start_battle(lv)
    st = b.objective_state
    assert st["save_policy"] == SAVE_POLICY
    assert st["mode"] == "TIMED_BREAK_CORE"
    assert st["core_remaining_count"] == 1
    # 篡改返回快照不会影响内部状态
    st["mode"] = "HACKED"
    st["core_remaining"].clear()
    assert b.objective["mode"] == "TIMED_BREAK_CORE"
    assert b.objective_state["core_remaining_count"] == 1

    # 放入指向玩家的弹幕、延迟爆炸、后续波次
    b.projectiles.append(Projectile(
        b.player_node.x, b.player_node.y, 0.0, 0.0, 20.0, 40.0, (255, 0, 0),
    ))
    b.delayed_blasts.append({
        "x": b.player_node.x, "y": b.player_node.y, "radius": 200.0, "damage": 50.0, "t": 0.01,
    })
    b.wave_wait = 0.05

    # 击破核心 -> 立即清空残余威胁与后续波次，不再扣血、不再刷怪
    b.apply_damage(b.by_id["core_1"], 999)
    assert b.state == "clear"
    assert len(b.projectiles) == 0
    assert len(b.delayed_blasts) == 0
    assert len(b.extra_waves) == 0
    assert not b.contract["active"]

    hp_after_win = b.hp
    b.damage_player(50.0, force=True)
    assert b.hp == hp_after_win and b.hp_spent == 0.0
    for _ in range(40):
        b.update(0.1, _inp())
    assert b.finished is True and b.result["cleared"] is True
    assert b.result["objective_mode"] == "TIMED_BREAK_CORE"
    assert b.result["ending"] == "clear" and b.result["timed_out"] is False
    assert "w2" not in b.by_id


# ------------------------------------------------------------ 9. 读档/回溯重置与卡牌插件兼容
def test_save_rewind_reset_and_card_compat():
    lv = _make_level(
        {"mode": "TIMED_BREAK_CORE", "time_limit_s": 20.0, "core_targets": ["core_1"]},
        [
            {"id": "core_1", "kind": "MINION", "p": [0.5, 0.4], "name": "CORE.1", "hp": 30},
            {"id": "mob_1", "kind": "MINION", "p": [0.25, 0.4], "name": "MOB.1", "hp": 30},
        ],
    )
    rs = RunState(level=lv, deck_keys=["CUT", "CUT", "STRIKE"])
    snap = copy.deepcopy(capture_run(rs))

    b1 = create_battle(rs)
    b1.state, b1.intro_t = "playing", 0.0
    b1.update(6.0, _inp())
    assert math.isclose(b1.time, 6.0, abs_tol=1e-6)
    # 通过剪断核心唯一强引用触发 GC 清除核心（验证卡牌/GC 与核心目标兼容）
    edge = next(e for e in b1.graph.incoming(b1.by_id["core_1"], STRONG))
    b1.cut_edge(edge)
    assert b1.state == "clear" and b1.by_id["mob_1"].alive

    # 回溯/读档后重进房间：倒计时与核心存活完整重置（SAVE_POLICY = reset_on_reenter）
    restore_run(rs, snap)
    b2 = create_battle(rs)
    b2.state, b2.intro_t = "playing", 0.0
    assert b2.time == 0.0
    assert b2.objective_state["time_remaining_s"] == 20.0
    assert b2.objective_state["core_remaining_count"] == 1
    assert b2.by_id["core_1"].alive


def main():
    test_config_validation_fail_fast()
    test_four_modes_win_loss_and_legacy_default()
    test_multi_core_and_extra_waves()
    test_same_frame_priority()
    test_splitter_full_family_core()
    test_gate_ad_server_auth_gate_preserved()
    test_countdown_clock_and_pause_rules()
    test_objective_state_readonly_and_post_victory_halt()
    test_save_rewind_reset_and_card_compat()
    print("OBJECTIVE TEST OK")
    pygame.quit()


if __name__ == "__main__":
    main()
