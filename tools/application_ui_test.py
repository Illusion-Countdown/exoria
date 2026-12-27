# -*- coding: utf-8 -*-
"""应用层 B 侧：弹窗遮挡、状态文案与 3 类正式素材 / 其余 6 类占位回退。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H, PLAY
from memory_run.battle.constants import APP_POPUP_CLAUSE_TIME
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.render_core import BattleRenderer
from memory_run.ui import application_ui
from memory_run.ui import theme as T


def make_battle(enemies, edges, code):
    nodes = [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
              "name": "SCOPE"}]
    nodes.extend(enemies)
    level = {"code": code, "title": code, "cn": code, "zone": 0,
             "danger": 1, "boss": False, "nodes": nodes, "edges": edges}
    b = create_battle(RunState(level=level, deck_keys=None))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def popup_battle():
    return make_battle(
        [
            {"id": "server", "kind": "AD_SERVER", "p": [0.36, 0.34],
             "name": "AD_SERVER.01"},
            {"id": "loader", "kind": "AD_LOADER", "p": [0.64, 0.34],
             "name": "AD_LOADER.01"},
        ],
        [("scope", "server", "STRONG"), ("scope", "loader", "STRONG")],
        "popup_ad",
    )


def login_battle():
    return make_battle(
        [
            {"id": "gate", "kind": "AUTH_GATE", "p": [0.30, 0.40],
             "name": "AUTH_GATE.01"},
            {"id": "login", "kind": "LOGIN", "p": [0.50, 0.30],
             "name": "LOGIN.01"},
            {"id": "captcha", "kind": "CAPTCHA", "p": [0.70, 0.58],
             "name": "CAPTCHA.01"},
        ],
        [("scope", "gate", "STRONG"), ("scope", "login", "STRONG"),
         ("scope", "captcha", "STRONG")],
        "login_verify",
    )


def showcase_battle():
    return make_battle(
        [
            {"id": "server", "kind": "AD_SERVER", "p": [0.18, 0.25],
             "name": "AD_SERVER.01"},
            {"id": "loader", "kind": "AD_LOADER", "p": [0.36, 0.25],
             "name": "AD_LOADER.01"},
            {"id": "gate", "kind": "AUTH_GATE", "p": [0.64, 0.25],
             "name": "AUTH_GATE.01"},
            {"id": "login", "kind": "LOGIN", "p": [0.82, 0.25],
             "name": "LOGIN.01"},
            {"id": "request", "kind": "REQUEST", "p": [0.18, 0.55],
             "name": "REQUEST.01"},
            {"id": "endpoint", "kind": "ENDPOINT", "p": [0.36, 0.55],
             "name": "ENDPOINT.01"},
            {"id": "worker", "kind": "WORKER", "p": [0.54, 0.55],
             "name": "WORKER.01"},
            {"id": "captcha", "kind": "CAPTCHA", "p": [0.80, 0.55],
             "name": "CAPTCHA.01"},
        ],
        [("scope", "server", "STRONG"), ("scope", "loader", "STRONG"),
         ("scope", "gate", "STRONG"), ("scope", "login", "STRONG"),
         ("scope", "request", "STRONG"), ("scope", "endpoint", "STRONG"),
         ("scope", "worker", "STRONG"), ("scope", "captcha", "STRONG")],
        "showcase",
    )


def idle():
    return {"mouse": (PLAY.centerx, PLAY.centery), "mvx": 0, "mvy": 0}


def find(b, kind):
    return next(n for n in b.graph.nodes if n.alive and n.kind == kind)


def find_edge(b, flag, dst=None):
    return next(e for e in b.graph.edges
                if e.alive and getattr(e, flag, False)
                and (dst is None or e.dst is dst))


def capture_hud(b):
    labels = []
    orig = T.txt

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig(dst, s, *args, **kwargs)

    T.txt = spy
    try:
        r = BattleRenderer()
        surf = pygame.Surface((W, H))
        surf.fill((0, 0, 0))
        r.draw_top(surf, b)
    finally:
        T.txt = orig
    return labels


def capture_world(b, patch_text=True, patch_edges=False):
    labels = []
    r = BattleRenderer()
    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    orig_app = application_ui.blit_text
    orig_world = None

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig_app(dst, s, *args, **kwargs)

    if patch_text:
        application_ui.blit_text = spy
    if patch_edges:
        from memory_run.ui import render_world
        orig_world = render_world.blit_text

        def spy_world(dst, s, *args, **kwargs):
            labels.append(str(s))
            return orig_world(dst, s, *args, **kwargs)

        render_world.blit_text = spy_world
    try:
        r.draw_world(surf, b, (0, 0), (0, 0))
    finally:
        application_ui.blit_text = orig_app
        if orig_world is not None:
            from memory_run.ui import render_world
            render_world.blit_text = orig_world
    return labels


def test_contract_hud_and_states():
    assert application_ui.contract_state_label(
        {"state": "active", "last_result": None}) == "ACTIVE"
    assert application_ui.contract_state_label(
        {"state": "active", "last_result": "breach"}) == "BREACHED"
    assert application_ui.contract_state_label(
        {"state": "fulfilled"}) == "FULFILLED"
    assert application_ui.contract_state_label(
        {"state": "broken"}) == "BROKEN"
    assert application_ui.contract_state_label(
        {"state": "source_dead"}) == "SOURCE DEAD"

    # 服务条款已移除：广告弹窗组战斗不再产生 contract，顶部不画条款横条。
    b = popup_battle()
    b.update(1 / 60, idle())
    server = find(b, "AD_SERVER")
    assert b.contract is None
    assert server.data["shield_hp"] == 15.0
    labels = capture_hud(b)
    assert not any("服务条款" in s for s in labels), labels


def test_blocked_slot_feedback():
    b = popup_battle()
    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    slot = popup.data.get("block_slot")
    assert slot is not None

    r = BattleRenderer()
    surf = pygame.Surface((W, H))
    labels = []
    orig = T.txt

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig(dst, s, *args, **kwargs)

    T.txt = spy
    try:
        r.draw_hand(surf, b, (0, 0))
        assert "弹窗遮挡" in labels, labels
        assert any("遮挡槽 %d" % (slot + 1) in s for s in labels), labels
        close = find_edge(b, "ad_close")
        assert b.cut_edge(close)
        labels.clear()
        r.t += 0.10
        r.draw_hand(surf, b, (0, 0))
        assert "已恢复" in labels, labels
    finally:
        T.txt = orig


def test_login_lock_verify_and_art():
    b2 = popup_battle()
    b2.update(1 / 60, idle())
    labels = capture_world(b2)
    assert any("护盾 15" in s for s in labels), labels
    slot = find(b2, "POPUP").data.get("block_slot")
    assert any("遮挡槽 %d" % (slot + 1) in s for s in labels), labels
    assert b2.cut_edge(find_edge(b2, "ad_close"))
    labels2 = capture_world(b2)
    assert any("暴露 3.5s" in s for s in labels2), labels2

    b3 = showcase_battle()
    b3.update(1 / 60, idle())
    labels = capture_world(b3)
    found = set(labels)
    # AD_SERVER / AD_LOADER / POPUP 已由 #347 正式图集接管，不再画旧文字标签。
    for kind in application_ui.AD_GROUP_KINDS:
        assert application_ui.KIND_TAGS[kind] not in found, (
            kind, labels)
    for kind in application_ui.APP_KINDS:
        if kind in application_ui.AD_GROUP_KINDS:
            continue
        assert application_ui.KIND_TAGS[kind] in found, (
            kind, application_ui.KIND_TAGS[kind], labels)


def test_functional_edge_labels():
    b = popup_battle()
    b.update(1 / 60, idle())
    labels = capture_world(b, patch_text=False, patch_edges=True)
    assert "AD_FEED" in labels, labels
    assert "AD_CLOSE" in labels, labels
    assert "CLAUSE" not in labels, labels


def main():
    test_contract_hud_and_states()
    test_blocked_slot_feedback()
    test_login_lock_verify_and_art()
    test_functional_edge_labels()
    print("APPLICATION UI OK")


if __name__ == "__main__":
    main()
