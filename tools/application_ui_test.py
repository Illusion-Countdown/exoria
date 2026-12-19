# -*- coding: utf-8 -*-
"""#232 应用层 v0.8 B 侧：条款 HUD、弹窗遮挡、会话/验证与 9 类占位表现。"""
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

    b = popup_battle()
    b.update(1 / 60, idle())
    server = find(b, "AD_SERVER")
    assert b.contract and b.contract["active"]
    b.contract["timer"] = 5.2
    assert application_ui.contract_left_text(b.contract) == \
        "服务条款 · 6 秒内关闭 1 个弹窗"
    assert application_ui.contract_right_text(b, b.contract) == \
        "来源 AD_SERVER.01 · 弹窗×1 · 护盾 15 · ACTIVE · 剩余 5.2s"
    labels = capture_hud(b)
    assert "服务条款 · 6 秒内关闭 1 个弹窗" in labels, labels
    assert "来源 AD_SERVER.01 · 弹窗×1 · 护盾 15 · ACTIVE · 剩余 5.2s" in labels, labels

    # 违约：来源护盾 +20，违约计数 +1，计时重置。
    b.update_contract(APP_POPUP_CLAUSE_TIME + 0.01)
    assert b.contract["last_result"] == "breach"
    assert b.contract["breaches"] == 1
    assert server.data["shield_hp"] == 35.0
    right = application_ui.contract_right_text(b, b.contract)
    for token in ("来源 AD_SERVER.01", "护盾 35", "违约×1",
                  "BREACHED", "6.0s"):
        assert token in right, right
    labels = capture_hud(b)
    assert any("BREACHED" in s and "违约×1" in s for s in labels), labels

    # 关闭弹窗：履约、来源暴露与手牌恢复由不同状态层处理。
    close = find_edge(b, "ad_close")
    assert b.cut_edge(close)
    assert b.contract["state"] == "fulfilled"
    right = application_ui.contract_right_text(b, b.contract)
    for token in ("来源 AD_SERVER.01", "暴露 4.0s", "FULFILLED"):
        assert token in right, right
    labels = capture_hud(b)
    assert any("FULFILLED" in s and "暴露 4.0s" in s for s in labels), labels

    # 破解条款锚点：BROKEN + 2 秒来源暴露。
    b2 = popup_battle()
    b2.update(1 / 60, idle())
    anchor = find_edge(b2, "clause_anchor")
    assert b2.cut_edge(anchor)
    assert b2.contract["state"] == "broken"
    right = application_ui.contract_right_text(b2, b2.contract)
    for token in ("暴露 2.0s", "BROKEN"):
        assert token in right, right

    # 来源死亡。
    b3 = popup_battle()
    source = find(b3, "AD_SERVER")
    b3.apply_damage(source, 1000.0, source="test")
    b3.update_contract(0.0)
    assert b3.contract["state"] == "source_dead"
    assert "SOURCE DEAD" in application_ui.contract_right_text(
        b3, b3.contract)

    # 登录组：会话保护 -> 等待验证 -> 验证通过并暴露。
    b4 = login_battle()
    assert application_ui.contract_right_text(b4, b4.contract) == \
        "来源 AUTH_GATE.01 · 会话保护中 · ACTIVE · 剩余 8.0s"
    labels = capture_hud(b4)
    assert "来源 AUTH_GATE.01 · 会话保护中 · ACTIVE · 剩余 8.0s" in labels, labels
    assert b4.cut_edge(find_edge(b4, "session"))
    assert "等待验证" in application_ui.contract_right_text(b4, b4.contract)
    assert b4.cut_edge(find_edge(b4, "verify"))
    right = application_ui.contract_right_text(b4, b4.contract)
    for token in ("来源 AUTH_GATE.01", "验证通过", "暴露 4.0s",
                  "FULFILLED"):
        assert token in right, right

    # CAPTCHA 被击杀也算验证通过；HUD 不能因为节点已死而丢掉该状态。
    b5 = login_battle()
    captcha = find(b5, "CAPTCHA")
    b5.apply_damage(captcha, 1000.0, source="test")
    b5.update_contract(0.0)
    assert b5.contract["state"] == "fulfilled"
    assert "验证通过" in application_ui.contract_right_text(
        b5, b5.contract)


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
    b = login_battle()
    labels = capture_world(b)
    assert "登录锁定" in labels, labels
    assert "会话锁定" in labels, labels

    assert b.cut_edge(find_edge(b, "session"))
    labels = capture_world(b)
    assert "可验证" in labels, labels
    assert "会话锁定" not in labels, labels

    assert b.cut_edge(find_edge(b, "verify"))
    labels = capture_world(b)
    assert "已验证" in labels, labels
    assert "暴露 4.0s" in labels, labels
    assert "登录锁定" not in labels, labels

    b2 = popup_battle()
    b2.update(1 / 60, idle())
    labels = capture_world(b2)
    assert any("护盾 15" in s for s in labels), labels
    slot = find(b2, "POPUP").data.get("block_slot")
    assert any("遮挡槽 %d" % (slot + 1) in s for s in labels), labels

    b3 = showcase_battle()
    b3.update(1 / 60, idle())
    labels = capture_world(b3)
    found = set(labels)
    for kind in application_ui.APP_KINDS:
        assert application_ui.KIND_TAGS[kind] in found, (
            kind, application_ui.KIND_TAGS[kind], labels)


def test_functional_edge_labels():
    b = popup_battle()
    b.update(1 / 60, idle())
    labels = capture_world(b, patch_text=False, patch_edges=True)
    assert "AD_FEED" in labels, labels
    assert "AD_CLOSE" in labels, labels
    assert "CLAUSE" in labels, labels

    b2 = login_battle()
    labels = capture_world(b2, patch_text=False, patch_edges=True)
    assert "SESSION" in labels, labels
    assert "VERIFY" in labels, labels
    assert "CLAUSE" in labels, labels


def main():
    test_contract_hud_and_states()
    test_blocked_slot_feedback()
    test_login_lock_verify_and_art()
    test_functional_edge_labels()
    print("APPLICATION UI OK")


if __name__ == "__main__":
    main()
