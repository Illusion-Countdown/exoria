# -*- coding: utf-8 -*-
"""广告弹窗组回归（已移除服务条款与登录验证锁定，保留清晰的供能/弹窗/破盾易伤循环）。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import PLAY
from memory_run.battle.constants import APP_POPUP_SHIELD
from memory_run.battle.contracts import POPUP_EXPOSE_TIME
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


def make_battle(enemies, edges, code="application_enemies"):
    nodes = [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08], "name": "SCOPE"}]
    nodes.extend(enemies)
    level = {"code": code, "title": code, "cn": code, "zone": 0,
             "danger": 1, "boss": False, "nodes": nodes, "edges": edges}
    run = RunState(level=level, deck_keys=None)
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return battle


def find(b, kind):
    return next(n for n in b.graph.nodes if n.alive and n.kind == kind)


def find_edge(b, flag, dst=None):
    return next(e for e in b.graph.edges
                if e.alive and getattr(e, flag, False)
                and (dst is None or e.dst is dst))


def idle():
    return {"mouse": (PLAY.centerx, PLAY.centery), "mvx": 0, "mvy": 0}


def popup_battle():
    return make_battle(
        [
            {"id": "server", "kind": "AD_SERVER", "p": [0.5, 0.25], "name": "AD_SERVER.01"},
            {"id": "loader", "kind": "AD_LOADER", "p": [0.5, 0.42], "name": "AD_LOADER.01"},
        ],
        [("scope", "server", "STRONG"), ("scope", "loader", "STRONG")],
    )


def test_popup_group_no_contract_and_spawn():
    b = popup_battle()
    server = find(b, "AD_SERVER")
    loader = find(b, "AD_LOADER")
    # 已移除服务条款与 clause_anchor 锚点边
    assert b.contract is None
    assert not any(getattr(e, "clause_anchor", False) for e in b.graph.edges)
    assert find_edge(b, "ad_feed", loader).src is server

    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    assert popup.data["block_slot"] is not None
    assert b.slot_blocked(popup.data["block_slot"])
    assert b.selected != popup.data["block_slot"]
    assert server.data["shield_hp"] == APP_POPUP_SHIELD
    # 弹窗关闭线就近连向广告源，避免斜穿到顶部 ROOT
    close_edge = find_edge(b, "ad_close")
    assert close_edge.src is popup and close_edge.dst is server
    print("popup build/spawn (no contract) ok")


def test_popup_close_unlocks_and_exposes():
    b = popup_battle()
    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    block = popup.data["block_slot"]
    server = find(b, "AD_SERVER")
    assert b.use_card(b.hand.slots[block], ("slot", block)) is False

    close_edge = find_edge(b, "ad_close")
    assert b.cut_edge(close_edge)
    assert not popup.alive and not b.slot_blocked(block)
    assert server.data["shield_hp"] == 0.0
    assert server.data["exposed_t"] == POPUP_EXPOSE_TIME
    assert server.data["vuln_t"] == POPUP_EXPOSE_TIME
    print("popup close unlock/expose ok")


def test_popup_shield_and_feed_cut():
    b = popup_battle()
    server = find(b, "AD_SERVER")
    loader = find(b, "AD_LOADER")
    b.update(1 / 60, idle())
    hp0 = server.hp
    b.apply_damage(server, 10.0, source="test")
    assert server.hp == hp0 and server.data["shield_hp"] == APP_POPUP_SHIELD - 10.0

    # 切断 ad_feed 后加载器停止刷新新弹窗
    feed = find_edge(b, "ad_feed", loader)
    assert b.cut_edge(feed)
    loader.timers["popup_spawn"] = 0.0
    b.update_ad_loader(loader, 1 / 60)
    assert sum(1 for n in b.graph.nodes if n.alive and n.kind == "POPUP") == 1
    print("popup shield & ad_feed cut ok")


def test_popup_cap_two_and_damage_close():
    b = popup_battle()
    server = find(b, "AD_SERVER")
    loader = find(b, "AD_LOADER")
    b.update(1 / 60, idle())
    loader.timers["popup_spawn"] = 0.0
    b.update_ad_loader(loader, 1 / 60)
    loader.timers["popup_spawn"] = 0.0
    b.update_ad_loader(loader, 1 / 60)
    assert sum(1 for n in b.graph.nodes if n.alive and n.kind == "POPUP") == 2
    assert server.data["shield_hp"] == APP_POPUP_SHIELD * 2

    popup = find(b, "POPUP")
    b.apply_damage(popup, 999.0, source="test")
    assert not popup.alive
    assert server.data["shield_hp"] == APP_POPUP_SHIELD
    print("popup cap & damage close ok")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_popup_group_no_contract_and_spawn()
    test_popup_close_unlocks_and_exposes()
    test_popup_shield_and_feed_cut()
    test_popup_cap_two_and_damage_close()
    print("APPLICATION ENEMIES OK")


if __name__ == "__main__":
    main()
