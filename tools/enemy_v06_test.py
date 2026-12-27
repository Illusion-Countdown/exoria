# -*- coding: utf-8 -*-
"""v0.6 运行时层普通/精英敌人的行为回归。"""
import os
import sys
import math

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H, PLAY
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_level(enemies, edges, code="unit_v06"):
    nodes = [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
              "name": "SCOPE"}]
    for spec in enemies:
        nodes.append(spec)
    return {
        "code": code, "title": code, "cn": code, "zone": 0,
        "danger": 1, "boss": False, "nodes": nodes,
        "edges": edges,
    }


def make_battle(enemies, edges):
    level = make_level(enemies, edges)
    run = RunState(level=level, deck_keys=[])
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return battle


def find(battle, kind):
    return next(n for n in battle.graph.nodes
                if n.alive and n.kind == kind)


def input_idle():
    return {"mouse": (PLAY.centerx, PLAY.centery), "mvx": 0, "mvy": 0}


def tick(battle, seconds):
    inp = input_idle()
    for _ in range(int(seconds * 60)):
        battle.update(1 / 60, inp)
        if battle.finished:
            break


def test_runner():
    b = make_battle(
        [{"id": "runner", "kind": "RUNNER", "p": [0.5, 0.7],
          "name": "RUNNER.01"}],
        [("scope", "runner", "STRONG")],
    )
    tick(b, 1.0)
    n = find(b, "RUNNER")
    assert not b.projectiles, "RUNNER must not create projectiles"
    assert (n.data.get("dash_windup", 0) > 0 or
            n.data.get("dash_t", 0) > 0 or
            n.data.get("dash_cd", 0) > 0), "RUNNER never entered dash state"
    print("RUNNER ok")


def test_brute():
    b = make_battle(
        [{"id": "brute", "kind": "BRUTE", "p": [0.5, 0.7],
          "name": "BRUTE.01"}],
        [("scope", "brute", "STRONG")],
    )
    tick(b, 2.0)
    n = find(b, "BRUTE")
    assert not b.projectiles, "BRUTE must not create projectiles"
    assert (n.data.get("charge_windup", 0) > 0 or
            n.data.get("charge_t", 0) > 0 or
            n.data.get("charge_stun", 0) > 0 or
            n.data.get("charge_cd", 0) > 0), "BRUTE never entered charge state"
    print("BRUTE ok")


def test_marksman():
    b = make_battle(
        [{"id": "marksman", "kind": "MARKSMAN", "p": [0.5, 0.5],
          "name": "MARKSMAN.01"}],
        [("scope", "marksman", "STRONG")],
    )
    tick(b, 1.2)
    n = find(b, "MARKSMAN")
    assert not b.projectiles, "MARKSMAN must not create projectiles"
    assert n.data.get("aim_t", 0) > 0 or n.data.get("aim_cd", 0) > 0, \
        "MARKSMAN never aimed/fired"
    print("MARKSMAN ok")


def test_short():
    b = make_battle(
        [{"id": "short", "kind": "SHORT", "p": [0.5, 0.86],
          "name": "SHORT.01"}],
        [],
    )
    n = find(b, "SHORT")
    assert n.immortal and not n.collectible, "SHORT must not be GC-erased"
    start_dead = len(b.deck.grid.dead)
    tick(b, 2.0)
    assert not any(x.alive and x.kind == "SHORT" for x in b.graph.nodes), \
        "SHORT did not self-destruct"
    assert len(b.deck.grid.dead) >= start_dead, "SHORT death lost dead-cell data"
    print("SHORT ok")


def test_splitter():
    b = make_battle(
        [{"id": "split", "kind": "SPLITTER", "p": [0.5, 0.55],
          "name": "SPLIT.01"}],
        [("scope", "split", "STRONG")],
    )
    n = find(b, "SPLITTER")
    assert int(n.data.get("split_gen", 0)) == 0
    tree_id = n.data.get("split_tree_id")
    b.apply_damage(n, 9999, source="test")
    gen1 = [x for x in b.graph.nodes if x.alive and x.kind == "SPLITTER"
            and int(x.data.get("split_gen", 0)) == 1]
    assert len(gen1) == 2, f"expected 2 gen1, got {len(gen1)}"
    assert b.split_debris, "gen0 debris was not recorded"
    assert gen1[0].data.get("split_tree_id") == tree_id
    assert gen1[0].data.get("split_parent_id") == n.uid
    assert abs(gen1[0].x - gen1[1].x) > 300, "children are too close"
    for x in gen1:
        incoming = list(b.graph.incoming(x, "STRONG"))
        assert len(incoming) == 1, \
            "each gen1 child must have exactly one logical parent edge"
        e = incoming[0]
        assert getattr(e, "split_chain", False)
        assert e.src.data.get("split_anchor")
        assert e.src not in b.graph.nodes, "gray parent is not a live graph node"
        assert e.src.x == n.x and e.src.y == n.y
        assert e.bend == 0.0
        # 真实边与可见父代链重合：CUT 命中应该是这条边，而不是 ROOT 隐边。
        mid = ((e.src.x + x.x) / 2, (e.src.y + x.y) / 2)
        assert b.edge_at(*mid) is e
    # 剪断一条父代边应直接 GC 该 gen1 子代，并按规则产生 gen2。
    cut_child = gen1[0]
    cut_edge = b.graph.incoming(cut_child, "STRONG")[0]
    assert b.cut_edge(cut_edge)
    assert not cut_child.alive
    assert not cut_edge.alive
    for x in list(gen1):
        b.apply_damage(x, 9999, source="test")
    gen2 = [x for x in b.graph.nodes if x.alive and x.kind == "SPLITTER"
            and int(x.data.get("split_gen", 0)) == 2]
    assert len(gen2) == 4, f"expected 4 gen2, got {len(gen2)}"
    for x in gen2:
        assert x.data.get("split_parent_x") is not None
        assert x.data.get("split_tree_id") == tree_id
        incoming = list(b.graph.incoming(x, "STRONG"))
        assert len(incoming) == 1
        assert getattr(incoming[0], "split_chain", False)
        assert incoming[0].src.data.get("split_anchor")
        assert incoming[0].src.data.get("split_gen") == 1
    for i, a in enumerate(gen2):
        for c in gen2[i + 1:]:
            assert math.hypot(a.x - c.x, a.y - c.y) > 80, \
                "third-generation middle children overlap"
    for x in list(gen2):
        b.apply_damage(x, 9999, source="test")
    assert not any(x.alive and x.kind == "SPLITTER" for x in b.graph.nodes)
    assert not b.split_debris, "whole split tree debris should clear"
    print("SPLITTER ok")


def test_gate():
    b = make_battle(
        [{"id": "gate", "kind": "GATE", "p": [0.5, 0.5],
          "name": "GATE.01"}],
        [("scope", "gate", "STRONG"), ("scope", "gate", "STRONG")],
    )
    g = find(b, "GATE")
    assert b.gate_lock_count(g) == 2, "GATE should have 2 locks"
    hp = g.hp
    b.apply_damage(g, 10, source="test")
    assert abs((hp - g.hp) - 2.0) < 0.01, (hp, g.hp)
    edges = list(b.graph.incoming(g, "STRONG"))
    assert len(edges) == 2
    b.cut_edge(edges[0])
    assert b.gate_lock_count(g) == 1
    hp = g.hp
    b.apply_damage(g, 10, source="test")
    assert abs((hp - g.hp) - 7.0) < 0.01, (hp, g.hp)
    print("GATE ok")


def test_loh():
    b = make_battle(
        [{"id": "loh", "kind": "LOH", "p": [0.5, 0.5], "name": "LOH.01"},
         {"id": "child", "kind": "MINION", "p": [0.7, 0.5], "name": "M.01"}],
        [("scope", "loh", "STRONG"), ("loh", "child", "STRONG")],
    )
    n = find(b, "LOH")
    child = find(b, "MINION")
    assert n.immortal and not n.collectible
    in_edge = next(e for e in b.graph.edges if e.dst is n)
    out_edge = next(e for e in b.graph.edges if e.src is n and e.dst is child)
    assert b.cut_edge(in_edge) is False, "LOH incoming edge must not be cuttable"
    assert in_edge.alive, "LOH incoming edge was removed by CUT"
    assert b.cut_edge(out_edge) is True, "LOH outgoing edge must be cuttable"
    assert not out_edge.alive and not child.alive, "cutting LOH outgoing edge should GC child"
    hp = n.hp
    b.apply_damage(n, 10, source="test")
    assert n.hp == hp - 10
    print("LOH ok")


def main():
    pygame.init()
    pygame.display.set_mode((W, H))
    test_runner()
    test_brute()
    test_marksman()
    test_short()
    test_splitter()
    test_gate()
    test_loh()
    pygame.quit()
    print("ENEMY V06 OK")


if __name__ == "__main__":
    main()
