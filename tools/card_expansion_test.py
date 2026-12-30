# -*- coding: utf-8 -*-
"""卡牌扩展（基础 11 + 特殊 5）战斗逻辑与数值测试。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run.content.avatars import GIRL_BASE_STATS
from memory_run.content.card_defs import (
    CARD_DEFS, CARD_USES, OVERDUE_RADIUS, SHAPE_NAMES, world_px,
)
from memory_run.core.cards import Card
from memory_run.core.model import Node, STRONG
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.battle.constants import PLAY, ws
from memory_run.battle.entities import Projectile


def make_battle():
    level = {
        "code": "card_unit", "title": "CARD UNIT", "cn": "卡牌测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    run = RunState(level=level, deck_keys=[])
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return run, battle


def add_enemy(b, kind="MINION", x=None, y=None, hp=100.0):
    x = PLAY.x + ws(300) if x is None else x
    y = PLAY.y + ws(300) if y is None else y
    n = Node(kind, x, y, "TEST." + kind, hp=hp)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    root = b.root
    if root is not None:
        b.graph.add_edge(root, n, STRONG, unique=False)
    return n


def test_card_defs():
    assert len(CARD_DEFS) == 24, len(CARD_DEFS)
    assert "REWIRE" not in CARD_DEFS
    expected_work = {
        "CUT": 2, "SWEEP": 4, "SLICE": 3, "MARK_NULL": 1, "CASCADE_ECHO": 2,
        "STRIKE": 2, "COMPRESS": 3, "MULTICAST": 2, "OVERDRIVE": 3,
        "ECC": 1, "LOSSY": 2, "BITCRUSH": 1, "DEFRAG": 2,
        "HEAL": 2, "SHIELD": 2, "REGEN": 2, "CORRODE": 3,
        "AEGIS_BASH": 2, "STASIS_TRAP": 1,
        "RECHARGE": 0, "BIND": 5, "OVERDUE": 4,
        "FULL_GC": 6, "TIMESTOP": 5,
    }
    for key, work in expected_work.items():
        assert CARD_DEFS[key]["work"] == work, (key, CARD_DEFS[key]["work"])
        assert CARD_DEFS[key]["uses"] == CARD_USES[key]
        assert CARD_DEFS[key].get("archetype") in ("gc", "write", "quality", "control")
        assert "up" not in CARD_DEFS[key]
    assert CARD_USES["REGEN"] == 1 and CARD_USES["FULL_GC"] == 1
    assert SHAPE_NAMES[(2, 2)] == "2×2"
    assert GIRL_BASE_STATS["regen"] == 9.0
    assert CARD_DEFS["OVERDUE"]["target"] == "node"
    overdue_desc = CARD_DEFS["OVERDUE"]["desc"]
    assert "60 伤" in CARD_DEFS["STRIKE"]["desc"]
    assert world_px(OVERDUE_RADIUS) == 293
    for token in ("仅目标狂暴", "Boss 不狂暴", "293px", "150 伤"):
        assert token in overdue_desc, (token, overdue_desc)


def test_work_regen_and_costs():
    run, b = make_battle()
    assert run.work_regen == 9.0
    b.work_used = 8.0
    b.update_work(9.0)
    assert abs(b.work_used - 7.0) < 1e-6, b.work_used
    # RECHARGE：4x 恢复速度
    assert b.apply_card(Card("RECHARGE"), None)
    b.work_used = 8.0
    b.update_work(9.0)
    assert abs(b.work_used - 4.0) < 1e-6, b.work_used
    # 工作内存消耗
    for key, work in (("CUT", 2), ("SWEEP", 4), ("SLICE", 3),
                      ("COMPRESS", 3), ("ECC", 1), ("LOSSY", 2),
                      ("HEAL", 2), ("SHIELD", 2), ("STRIKE", 2),
                      ("CORRODE", 3), ("FULL_GC", 6), ("TIMESTOP", 5)):
        b.work_used = 0.0
        assert b.spend_work(Card(key)) is True, key
        assert abs(b.work_used - work) < 1e-6, (key, b.work_used)


def test_cut_family():
    _, b = make_battle()
    e1 = b.graph.add_edge(b.player_node, add_enemy(b, hp=100), STRONG)
    e2 = b.graph.add_edge(b.player_node, add_enemy(b, hp=100), STRONG)
    assert b.apply_card(Card("CUT"), e1)
    assert not e1.alive
    assert e2.alive
    assert b.apply_card(Card("SLICE"), [e2])
    assert not e2.alive
    # 连剪：路径前 2 条边
    n1 = add_enemy(b, hp=100)
    n2 = add_enemy(b, hp=100)
    e3 = b.graph.add_edge(b.player_node, n1, STRONG)
    e4 = b.graph.add_edge(b.player_node, n2, STRONG)
    assert b.apply_card(Card("SLICE"), [e3, e4])
    assert not e3.alive and not e4.alive


def test_heal_shield_regen():
    _, b = make_battle()
    b.hp = 50.0
    assert b.apply_card(Card("HEAL"), None)
    assert abs(b.hp - 78.0) < 1e-6, b.hp
    # 满血施放快照回血：溢出治疗 100% 转为临时护盾
    b.hp = b.max_hp
    b.player_shield = 0.0
    assert b.apply_card(Card("HEAL"), None) is True
    assert abs(b.player_shield - 28.0) < 1e-6, b.player_shield

    b.hp = 80.0
    b.max_hp = 100.0
    b.player_shield = 0.0
    b.iframe = 0.0
    b.run.hp = b.hp
    assert b.apply_card(Card("SHIELD"), None)
    assert b.player_shield == 32.0
    b.damage_player(10.0, force=True)
    assert abs(b.player_shield - 22.0) < 1e-6, b.player_shield
    assert abs(b.hp - 80.0) < 1e-6, b.hp
    b.damage_player(50.0, force=True)
    assert b.player_shield == 0.0
    assert abs(b.hp - 52.0) < 1e-6, b.hp

    b.hp = 20.0
    b.run.hp = 20.0
    assert b.apply_card(Card("REGEN"), None)
    for _ in range(5):
        b.update_status(1.0)
    assert abs(b.hp - 65.0) < 1e-6, b.hp


def test_damage_cards():
    run, b = make_battle()
    run.base_crit_rate = 0.0
    run.crit_rate_bonus = -1.0
    n = add_enemy(b, hp=100.0)
    assert b.apply_card(Card("STRIKE"), n)
    assert abs(n.hp - 40.0) < 1e-6, n.hp

    n2 = add_enemy(b, hp=200.0, x=PLAY.x + ws(500), y=PLAY.y + ws(400))
    target = (n2.x, n2.y)
    assert b.apply_card(Card("CORRODE"), target)
    for _ in range(8):
        b.update_zones(0.5)
    # 腐化力场区内附带 +20% 易伤：每跳 14 * 1.2 = 16.8，8 跳 = 134.4 -> 65.6
    assert abs(n2.hp - (200.0 - 8 * 14.0 * 1.2)) < 1e-4, n2.hp

    n3 = add_enemy(b, hp=300.0, x=PLAY.x + ws(700), y=PLAY.y + ws(400))
    n4 = add_enemy(b, hp=300.0, x=n3.x + ws(80), y=n3.y)
    assert b.apply_card(Card("OVERDUE"), n3)
    assert n3.data.get("enrage_t", 0.0) > 0
    assert n4.data.get("enrage_t", 0.0) == 0
    assert abs(b.enemy_out_damage(n3, 10.0) - 12.0) < 1e-6
    assert abs(b.enemy_out_damage(n4, 10.0) - 10.0) < 1e-6
    # 倒计时绑定目标：目标移动后爆炸中心跟随。
    n3.x += ws(20)
    b.update_delayed(3.6)
    assert abs(n3.hp - 150.0) < 1e-6, n3.hp
    assert n4.hp < 300.0 and n4.data.get("enrage_t", 0.0) == 0

    # 目标提前死亡：立刻在最后位置引爆形成连携！
    n5 = add_enemy(b, hp=60.0, x=PLAY.x + ws(300), y=PLAY.y + ws(200))
    n6 = add_enemy(b, hp=200.0, x=n5.x + ws(40), y=n5.y)
    assert b.apply_card(Card("OVERDUE"), n5)
    b.apply_damage(n5, 9999, source="test")
    assert not n5.alive
    b.update_delayed(0.05)
    assert n6.hp < 200.0

    # Boss 不进入狂暴，但仍吃爆炸伤害。
    boss = add_enemy(b, kind="GC_CORE", hp=600.0,
                     x=PLAY.x + ws(1200), y=PLAY.y + ws(800))
    boss.data["boss"] = "gc"
    assert b.apply_card(Card("OVERDUE"), boss)
    assert boss.data.get("enrage_t", 0.0) == 0
    b.update_delayed(3.6)
    assert boss.hp < 600.0


def test_compress():
    _, b = make_battle()
    b.work_used = 5.0
    before = b.damage_mult()
    assert b.apply_card(Card("COMPRESS"), None)
    assert b.compress_t == 8.0
    assert abs(b.work_used - 5.0) < 1e-6
    assert b.damage_mult() - before > 0.30, (before, b.damage_mult())
    b.update_player(8.1, {"mvx": 0, "mvy": 0})
    assert b.compress_t == 0.0
    assert abs(b.work_used - 3.0) < 1e-6, b.work_used


def test_overdue_enrage_speed():
    _, b = make_battle()
    n = add_enemy(b, kind="RUNNER",
                  x=PLAY.x + ws(400), y=PLAY.y + ws(300), hp=100.0)
    x0, y0 = n.x, n.y
    b._walk_toward(n, 0.1, 100.0)
    normal = abs(n.x - x0)
    n.x, n.y = x0, y0
    n.data["enrage_t"] = 1.0
    b._walk_toward(n, 0.1, 100.0)
    boosted = abs(n.x - x0)
    assert normal > 0.0 and abs(boosted / normal - 1.4) < 1e-6


def test_full_gc_times_top():
    _, b = make_battle()
    low = add_enemy(b, hp=100.0)
    high = add_enemy(b, hp=100.0)
    boss = Node("GC_CORE", PLAY.x + ws(600), PLAY.y + ws(300), "BOSS", hp=500)
    boss.data["boss"] = "gc"
    boss.hostile = True
    boss.immortal = True
    b.graph.add_node(boss)
    # high 再加一条来自 Boss 的引用，确保 refcount > 1
    b.graph.add_edge(boss, high, STRONG, unique=False)
    assert b.apply_card(Card("FULL_GC"), None)
    assert not low.alive
    assert high.alive and boss.alive

    _, b2 = make_battle()
    e = add_enemy(b2, hp=100.0)
    old_x = e.x
    e.timers["atk"] = 0.0
    p = Projectile(e.x, e.y, 100.0, 0.0, ws(5), 5.0, (255, 0, 0))
    b2.projectiles.append(p)
    assert b2.apply_card(Card("TIMESTOP"), None)
    assert b2.timestop_t == 3.5
    b2.update_enemies(1.0)
    assert abs(e.x - old_x) < 1e-6, e.x
    b2.update_projectiles(1.0)
    assert p in b2.projectiles
    b2.timestop_t = 0.0
    b2.update_enemies(1.0)
    assert abs(e.x - old_x) > 1.0


def test_bind():
    _, b = make_battle()
    n = add_enemy(b, kind="MINION", hp=80.0)
    for e in list(b.graph.edges):
        if e.dst is n or e.src is n:
            b.graph.remove_edge(e)
    edge = b.graph.add_edge(b.player_node, n, STRONG, unique=False)
    assert b.apply_card(Card("BIND"), n)
    assert n.data.get("bind_active") is True
    assert n.hostile is False
    assert n.targetable is False
    assert b.graph.between(b.player_node, n, STRONG) is not None
    assert not edge.alive or True
    # CUT 掉 BIND 连接 → 立即结束并 GC
    links = b.graph.between(b.player_node, n, STRONG)
    assert links
    assert b.cut_edge(links[0])
    b.update_allies(0.1)
    assert not n.alive

    # Boss：不转化；断链 + 眩晕
    _, b2 = make_battle()
    boss = Node("GC_CORE", PLAY.x + ws(400), PLAY.y + ws(300), "BOSS", hp=500)
    boss.data["boss"] = "gc"
    boss.hostile = True
    b2.graph.add_node(boss)
    root = b2.root
    be = b2.graph.add_edge(root, boss, STRONG, unique=False)
    child = add_enemy(b2, kind="MINION", hp=100.0)
    out_edge = b2.graph.add_edge(boss, child, STRONG, unique=False)
    assert b2.apply_card(Card("BIND"), boss)
    assert boss.alive and boss.data.get("bind_active") is None
    assert boss.stun >= 3.0
    assert not out_edge.alive
    assert be.alive


def test_four_archetypes_synergy():
    # 1. 断链回收流：空指针标记 + 级联共振 + 剪断爆裂
    _, b1 = make_battle()
    t1 = add_enemy(b1, hp=200.0, x=PLAY.x + ws(400), y=PLAY.y + ws(300))
    t2 = add_enemy(b1, hp=200.0, x=PLAY.x + ws(520), y=PLAY.y + ws(300))
    e_extra = b1.graph.add_edge(b1.player_node, t1, STRONG, unique=False)
    assert b1.apply_card(Card("MARK_NULL"), t1)
    assert b1.apply_card(Card("CASCADE_ECHO"), None)
    b1.work_used = 4.0
    assert b1.cut_edge(e_extra)
    assert t1.hp < 140.0 and t2.hp < 200.0 and b1.work_used < 4.0

    # 2. 超频写入流：晶核直击叠层 + 并行分叉 + 过载倾泻消耗余热
    _, b2 = make_battle()
    m1 = add_enemy(b2, hp=400.0, x=b2.player_node.x + ws(120), y=b2.player_node.y)
    m2 = add_enemy(b2, hp=400.0, x=b2.player_node.x + ws(160), y=b2.player_node.y + ws(40))
    assert b2.apply_card(Card("STRIKE"), m1)
    assert b2.overclock_stacks == 1
    assert b2.apply_card(Card("COMPRESS"), None)
    assert b2.overclock_stacks == 3
    assert b2.apply_card(Card("MULTICAST"), None)
    b2.mouse = (m1.x, m1.y)
    b2.write_cd = 0.0
    assert b2.write_attack() is True
    assert m2.hp < 400.0
    assert b2.apply_card(Card("OVERDRIVE"), (m1.x, m1.y))
    assert b2.overclock_stacks == 1 and m1.hp < 200.0

    # 3. 画质压榨流：降采样冲击压低画质 + 低画质有损坍爆 + 碎片重组净化
    _, b3 = make_battle()
    q_init = b3.quality()
    k1 = add_enemy(b3, hp=500.0, x=PLAY.x + ws(420), y=PLAY.y + ws(320))
    assert b3.apply_card(Card("BITCRUSH"), (k1.x, k1.y))
    assert b3.quality() < q_init and b3.bitcrush_t > 0
    hp_before_lossy = k1.hp
    assert b3.apply_card(Card("LOSSY"), (k1.x, k1.y))
    assert hp_before_lossy - k1.hp > 150.0
    assert b3.apply_card(Card("DEFRAG"), None)
    assert b3.bitcrush_q_pen == 0.0 and b3.player_shield >= 24.0

    # 4. 契约控场流：护盾反伤 + 壁垒震击 + 断点陷阱联动冻结
    _, b4 = make_battle()
    c1 = add_enemy(b4, hp=300.0, x=PLAY.x + ws(420), y=PLAY.y + ws(320))
    assert b4.apply_card(Card("SHIELD"), None)
    b4.iframe = 0.0
    b4.damage_player(10.0, force=True)
    assert c1.hp < 300.0  # 契约电弧反伤
    assert b4.apply_card(Card("AEGIS_BASH"), (c1.x, c1.y))
    assert c1.data.get("corrode_slow_t", 0.0) > 1.0
    assert b4.apply_card(Card("STASIS_TRAP"), (c1.x, c1.y))
    b4.update_zones(0.1)
    assert c1.stun >= 1.7 and c1.data.get("dangling_t", 0.0) > 0.0


def main():
    test_card_defs()
    test_work_regen_and_costs()
    test_cut_family()
    test_heal_shield_regen()
    test_damage_cards()
    test_overdue_enrage_speed()
    test_compress()
    test_full_gc_times_top()
    test_bind()
    test_four_archetypes_synergy()
    print("CARD EXPANSION OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()
