# -*- coding: utf-8 -*-
"""自定义关卡格式与初始牌组的最小回归。"""
import copy
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.content import ROOMS, RUN_ROOMS
from memory_run.content.level_schema import (
    ENEMY_GROUPS, ENEMY_NAMES, ENEMY_RADIUS, GATE_LOCK_LIMIT, KEEP_ENEMIES,
    RUNTIME_INTERNAL_KINDS, RUNTIME_INTERNAL_LEVEL_CODES, VALID_KINDS,
    enemy_group, enemy_name, enemy_radius, load_level_file, load_levels,
    new_level, node_hp, normalize_level, save_level, validate_level,
)
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


NEW_KINDS = ("RUNNER", "BRUTE", "MARKSMAN", "SHORT",
             "SPLITTER", "GATE", "LOH")

# v0.8 应用层 9 个新 kind：kind -> (中文名, 分组, 默认 HP, 默认半径/1920 设计值)
APP_EXPECTED = {
    "AD_SERVER": ("广告服务", "elite", 160, 32),
    "AD_LOADER": ("广告加载器", "normal", 40, 22),
    "POPUP": ("弹窗", "normal", 20, 18),
    "AUTH_GATE": ("账号网关", "elite", 160, 32),
    "LOGIN": ("登录窗口", "normal", 50, 22),
    "CAPTCHA": ("人机验证", "normal", 60, 24),
    "REQUEST": ("请求", "normal", 20, 20),
    "ENDPOINT": ("端点", "normal", 80, 24),
    "WORKER": ("工作线程", "normal", 24, 20),
}
APP_KINDS = tuple(APP_EXPECTED)


def check_v06_enemies():
    """v0.6 新敌人：内容表、编辑器槽位与 GATE 双锁配置。"""
    expected_hp = {
        "RUNNER": 20, "BRUTE": 96, "MARKSMAN": 48, "SHORT": 12,
        "SPLITTER": 96, "GATE": 96, "LOH": 320,
    }
    assert set(NEW_KINDS) <= set(KEEP_ENEMIES)
    assert len(KEEP_ENEMIES) == 23 == len(set(KEEP_ENEMIES)), KEEP_ENEMIES
    for kind in KEEP_ENEMIES:
        assert kind in ENEMY_NAMES, kind
        assert enemy_radius(kind) > 0, kind
    for kind, hp in expected_hp.items():
        assert node_hp(kind) == hp, (kind, node_hp(kind), hp)
    assert enemy_radius("LOH") > enemy_radius("SHORT")

    from tools.level_editor import LevelEditor
    ed = LevelEditor()
    rects = ed._enemy_rects()
    assert len(rects) == len(KEEP_ENEMIES)
    for i, (kind, rect) in enumerate(rects):
        assert 14 <= rect.x and rect.right <= 294 and rect.bottom <= 588
        for _other_kind, other in rects[i + 1:]:
            assert not rect.colliderect(other), (rect, other)
        assert ed._panel_click(rect.center)
        assert ed.kind == kind, (ed.kind, kind)

    # Shift+1-7 选择右列的新敌人，不破坏旧 1-7 快捷键。
    ed.handle(pygame.event.Event(
        pygame.KEYDOWN, {"key": pygame.K_1, "mod": pygame.KMOD_LSHIFT,
                         "unicode": "!"}))
    assert ed.kind == KEEP_ENEMIES[7]

    # 新敌人可放置并通过校验，GATE 自动获得 gate_id 和两条锁边。
    ed = LevelEditor()
    ed.new_level()
    root = ed.level["nodes"][0]
    placed = {}
    for i, kind in enumerate(NEW_KINDS):
        ed.kind = kind
        ed.count = 1
        ed.add_node((0.16 + i * 0.1, 0.36 + (i % 2) * 0.24))
        placed[kind] = ed.level["nodes"][-1]
    ed.edge_kind = "STRONG"
    for kind in NEW_KINDS:
        if kind == "SHORT":
            continue
        ed.add_edge(root, placed[kind])
    ed.add_edge(placed["RUNNER"], placed["GATE"])

    gate = placed["GATE"]
    assert gate["gate_id"] == gate["id"]
    assert gate["gate_locks"] == [root["id"], placed["RUNNER"]["id"]]
    assert not validate_level(ed.level), validate_level(ed.level)

    # 锁模式：取消一条锁后数据不完整，换一条补回即可保存。
    gate_edges = [i for i, e in enumerate(ed.edges)
                  if e[0] in (root["id"], placed["RUNNER"]["id"])
                  and e[1] == gate["id"] and e[2] == "STRONG"]
    assert len(gate_edges) == 2
    ed._toggle_gate_lock(gate_edges[0])
    assert len(gate["gate_locks"]) == 1
    assert validate_level(ed.level), "少一条锁应被校验拒绝"
    ed._toggle_gate_lock(gate_edges[0])
    assert len(gate["gate_locks"]) == GATE_LOCK_LIMIT
    assert not validate_level(ed.level), validate_level(ed.level)

    # 显式 gate_locks：保存/加载保留字段，锁边排前并真的被战斗采纳。
    level = new_level("unit_gate_content", "GATE CONTENT", "GATE 内容测试")
    level["nodes"].extend([
        {"id": "a", "kind": "MINION", "p": [0.2, 0.5],
         "name": "a", "hp": node_hp("MINION")},
        {"id": "b", "kind": "MINION", "p": [0.4, 0.5],
         "name": "b", "hp": node_hp("MINION")},
        {"id": "c", "kind": "MINION", "p": [0.6, 0.5],
         "name": "c", "hp": node_hp("MINION")},
        {"id": "g", "kind": "GATE", "p": [0.5, 0.7],
         "name": "g", "hp": node_hp("GATE"), "gate_id": "double_lock",
         "gate_locks": ["c", "b"]},
    ])
    level["edges"] = [
        ["scope", "a", "STRONG"],
        ["scope", "g", "STRONG"],
        ["b", "g", "STRONG"],
        ["c", "g", "STRONG"],
        ["a", "g", "STRONG"],
    ]
    assert not validate_level(level), validate_level(level)
    for bad_locks in (["b"], ["b", "b"], ["c", "missing"], ["b", "c", "a"]):
        bad = copy.deepcopy(level)
        bad["nodes"][-1]["gate_locks"] = bad_locks
        assert validate_level(bad), "非法 gate_locks 应被拒绝: %r" % bad_locks

    with tempfile.TemporaryDirectory() as folder:
        loaded = load_level_file(
            save_level(level, Path(folder) / "gate_content.json"))
    loaded_gate = next(n for n in loaded["nodes"] if n["kind"] == "GATE")
    assert loaded_gate["gate_id"] == "double_lock"
    assert loaded_gate["gate_locks"] == ["c", "b"]
    assert {tuple(e[:2]) for e in loaded["edges"][:2]} == {
        ("b", "g"), ("c", "g")}

    battle = create_battle(RunState(level=loaded, deck_keys=[]))
    gate_node = battle.by_id["g"]
    inv = {id(n): key for key, n in battle.by_id.items()}
    locked = {inv[id(e.src)] for e in battle.graph.incoming(gate_node, "STRONG")
              if getattr(e, "gate_lock", False)}
    assert locked == {"b", "c"}, locked
    assert battle.gate_lock_count(gate_node) == 2

    # 自定义关卡里 7 种新敌人都能生成，并且都能被清掉。
    spawn = new_level("unit_v06_spawn", "V06 SPAWN", "新敌人刷怪测试")
    root = spawn["nodes"][0]
    for i, kind in enumerate(NEW_KINDS):
        spawn["nodes"].append({
            "id": "new_" + kind.lower(), "kind": kind,
            "p": [0.15 + i * 0.1, 0.38 + (i % 2) * 0.22],
            "name": "%s.%02d" % (kind, i + 1), "hp": node_hp(kind),
        })
    spawn["edges"] = [
        ["scope", "new_runner", "STRONG"],
        ["scope", "new_brute", "STRONG"],
        ["scope", "new_marksman", "STRONG"],
        ["scope", "new_splitter", "STRONG"],
        ["scope", "new_loh", "STRONG"],
        ["scope", "new_gate", "STRONG"],
        ["new_runner", "new_gate", "STRONG"],
    ]
    assert not validate_level(spawn), validate_level(spawn)
    with tempfile.TemporaryDirectory() as folder:
        loaded_spawn = load_level_file(
            save_level(spawn, Path(folder) / "spawn.json"))
    battle = create_battle(RunState(level=loaded_spawn, deck_keys=[]))
    battle.state = "playing"
    battle.intro_t = 0.0
    kinds = {n.kind for n in battle.graph.nodes if n.alive}
    assert set(NEW_KINDS) <= kinds, kinds
    guard = 0
    while (any(n.alive and n.hostile for n in battle.graph.nodes)
           and guard < 100):
        for node in list(battle.graph.nodes):
            if node.alive and node.hostile:
                battle.apply_damage(node, 999999, source="content_test")
        guard += 1
    assert not any(n.alive and n.hostile for n in battle.graph.nodes)
    battle.check_clear()
    assert battle.state == "clear", battle.state


def check_v08_application_enemies():
    """v0.8 应用层：9 个新 kind 的默认值、编辑器和两张应用层房间。"""
    assert KEEP_ENEMIES[14:] == APP_KINDS, KEEP_ENEMIES[14:]
    assert "GEMINI" not in KEEP_ENEMIES, "GEMINI 是预留 Boss，本轮不接入"
    for kind, (cn, group, hp, radius) in APP_EXPECTED.items():
        assert kind in KEEP_ENEMIES, kind
        assert ENEMY_NAMES[kind] == enemy_name(kind) == cn, (kind, ENEMY_NAMES.get(kind))
        assert ENEMY_GROUPS[kind] == enemy_group(kind) == group, kind
        assert ENEMY_RADIUS[kind] == enemy_radius(kind) == radius, kind
        assert node_hp(kind) == hp, (kind, node_hp(kind), hp)
    assert {k for k in APP_KINDS if enemy_group(k) == "elite"} == {
        "AD_SERVER", "AUTH_GATE"}
    assert {k for k in APP_KINDS if enemy_group(k) == "normal"} == set(APP_KINDS) - {
        "AD_SERVER", "AUTH_GATE"}

    # 工具编辑器：23 种全部可点击选择，旧 1-7 / Shift+1-7 不变，
    # 应用层 9 种在下方独立区块，可用 Alt+1-9（Ctrl+1-9 同效）。
    from tools.level_editor import LevelEditor
    ed = LevelEditor()
    rects = ed._enemy_rects()
    assert [kind for kind, _rect in rects] == list(KEEP_ENEMIES)
    group_cn = {"normal": "普通", "elite": "精英", "boss": "小BOSS"}
    for kind, rect in rects:
        assert ed._panel_click(rect.center)
        assert ed.kind == kind, (ed.kind, kind)
        assert ed.status == "kind %s / %s / %s" % (
            kind, enemy_name(kind), group_cn[enemy_group(kind)]), ed.status

    def press(key, mod=0):
        assert ed.handle(pygame.event.Event(
            pygame.KEYDOWN, {"key": key, "mod": mod, "unicode": ""}))

    for digit in range(1, 8):
        press(pygame.K_1 + digit - 1)
        assert ed.kind == KEEP_ENEMIES[digit - 1], (digit, ed.kind)
        press(pygame.K_1 + digit - 1, pygame.KMOD_LSHIFT)
        assert ed.kind == KEEP_ENEMIES[7 + digit - 1], (digit, ed.kind)
    for digit in range(1, 10):
        press(pygame.K_1 + digit - 1, pygame.KMOD_LALT)
        assert ed.kind == KEEP_ENEMIES[14 + digit - 1], (digit, ed.kind)
    press(pygame.K_9, pygame.KMOD_LCTRL)
    assert ed.kind == "WORKER", ed.kind
    ed._set_kind("MINION")
    for key, mod in ((pygame.K_8, 0), (pygame.K_9, 0),
                     (pygame.K_8, pygame.KMOD_LSHIFT),
                     (pygame.K_9, pygame.KMOD_LSHIFT)):
        press(key, mod)
        assert ed.kind == "MINION", (key, mod, ed.kind)

    # 工具编辑器：9 种都放在独立区块内；放置后只连普通 STRONG root 边，
    # 不需要手写功能边；校验与保存/加载不删除、不改写这些普通边。
    ed.new_level()
    root = ed.level["nodes"][0]
    placed = {}
    for i, kind in enumerate(APP_KINDS):
        ed.kind = kind
        ed.count = 1
        ed.add_node((0.12 + i * 0.09, 0.36 + (i % 2) * 0.22))
        node = ed.level["nodes"][-1]
        placed[kind] = node
        assert node["kind"] == kind, node
        assert node["hp"] == APP_EXPECTED[kind][2], node
        assert node["name"].startswith(kind + "."), node
    ed.edge_kind = "STRONG"
    for kind in APP_KINDS:
        ed.add_edge(root, placed[kind])
    ordinary_edges = [[root["id"], placed[kind]["id"], "STRONG"]
                      for kind in APP_KINDS]
    assert ed.level["edges"] == ordinary_edges, ed.level["edges"]
    assert not validate_level(ed.level), validate_level(ed.level)
    assert normalize_level(ed.level)["edges"] == ordinary_edges
    with tempfile.TemporaryDirectory() as folder:
        saved = save_level(ed.level, Path(folder) / "app_editor.json")
        loaded = load_level_file(saved)
    loaded_nodes = {n["kind"]: n for n in loaded["nodes"] if n["kind"] != "ROOT"}
    assert set(loaded_nodes) == set(APP_KINDS), loaded_nodes.keys()
    for kind, (_cn, _group, hp, _radius) in APP_EXPECTED.items():
        assert loaded_nodes[kind]["hp"] == hp, (kind, loaded_nodes[kind])
    assert loaded["edges"] == ordinary_edges, loaded["edges"]

    # 游戏内编辑器背包：23 种排进原面板，9 种新 kind 都能点选。
    from memory_run.ui import layout as L
    from memory_run.ui.level_editor_scene import LevelEditorScene
    scene = LevelEditorScene(new_level("unit_app_scene", "APP EDITOR", "应用层编辑器"))
    inventory = scene._inventory_rects()
    assert [kind for kind, _rect in inventory] == list(KEEP_ENEMIES)
    inventory_panel = L.rect(250, 180, 1160, 600)
    for i, (kind, rect) in enumerate(inventory):
        assert inventory_panel.contains(rect), (kind, rect, inventory_panel)
        for _other, other in inventory[i + 1:]:
            assert not rect.colliderect(other), (kind, rect, other)
    for kind in APP_KINDS:
        rect = next(r for k, r in inventory if k == kind)
        scene.inventory_open = True
        scene._inventory_click(rect.center)
        assert scene.kind == kind, (scene.kind, kind)
        assert not scene.inventory_open
        assert enemy_name(kind) in scene.status, scene.status

    # 关卡数据：两张应用层房间覆盖全部 9 种；只写普通 STRONG root 引用，
    # 功能边由 A 在战斗构建时自动补齐。
    levels = load_levels()
    by = {lv["code"]: lv for lv in levels}
    assert levels[0]["code"] == "custom_01"
    expected_rooms = {
        "rt_08_app_popup_ad": {"AD_SERVER", "AD_LOADER", "POPUP",
                               "REQUEST", "WORKER"},
        "rt_09_app_login_verify": {"AUTH_GATE", "LOGIN", "CAPTCHA", "ENDPOINT"},
    }
    seen = set()
    for code, expected in expected_rooms.items():
        level = by[code]
        assert not validate_level(level), validate_level(level)
        assert level.get("type") == "battle" and not level.get("extra_waves"), level
        kinds = {n["kind"] for n in level["nodes"]}
        assert kinds == expected | {"ROOT"}, (code, kinds)
        seen |= kinds - {"ROOT"}
        for node in level["nodes"]:
            if node["kind"] == "ROOT":
                continue
            assert node["hp"] == APP_EXPECTED[node["kind"]][2], (code, node)
        assert level["edges"] == [["scope", n["id"], "STRONG"]
                                  for n in level["nodes"] if n["kind"] != "ROOT"]
    assert seen == set(APP_KINDS), seen

    b = create_battle(RunState(level=by["rt_08_app_popup_ad"],
                               deck_keys=["CUT"] * 4, seed=1))
    assert b.contract and b.contract["active"], b.contract
    assert b.contract["id"] == "popup_ad", b.contract["id"]
    assert b.contract["source"].kind == "AD_SERVER", b.contract["source"].kind
    placed_popup = next(n for n in b.graph.nodes
                        if n.alive and n.kind == "POPUP" and n.name == "POPUP.01")
    assert placed_popup.data.get("block_slot") is not None, placed_popup.data
    for flag in ("ad_feed", "ad_close", "clause_anchor"):
        edges = [e for e in b.graph.edges if getattr(e, flag, False)]
        assert edges and all(e.kind == "WEAK" and getattr(e, "functional", False)
                             for e in edges), flag
    for kind in expected_rooms["rt_08_app_popup_ad"]:
        node = next(n for n in b.graph.nodes if n.kind == kind and n.alive)
        assert any(e.kind == "STRONG" and e.src is b.root and e.dst is node
                   for e in b.graph.edges), (kind, "普通 STRONG root 引用应保留")
    b.state = "playing"
    b.intro_t = 0.0
    b.update(1 / 60, {"mouse": (b.player_node.x, b.player_node.y),
                      "mvx": 0, "mvy": 0})
    assert 1 <= sum(1 for n in b.graph.nodes
                    if n.alive and n.kind == "POPUP") <= 2
    assert b.contract["active"] and b.contract["id"] == "popup_ad"

    b = create_battle(RunState(level=by["rt_09_app_login_verify"],
                               deck_keys=["CUT"] * 4, seed=1))
    assert b.contract and b.contract["active"], b.contract
    assert b.contract["id"] == "login_verify", b.contract["id"]
    gate = next(n for n in b.graph.nodes if n.kind == "AUTH_GATE")
    captcha = next(n for n in b.graph.nodes if n.kind == "CAPTCHA")
    assert b.contract["source"] is gate
    assert not gate.targetable, "未验证前 AUTH_GATE 不可选"
    assert not captcha.targetable, "有会话保护时 CAPTCHA 不可选"
    for flag in ("session", "verify", "clause_anchor"):
        edges = [e for e in b.graph.edges if getattr(e, flag, False)]
        assert edges and all(e.kind == "WEAK" and getattr(e, "functional", False)
                             for e in edges), flag
    for kind in expected_rooms["rt_09_app_login_verify"]:
        node = next(n for n in b.graph.nodes if n.kind == kind and n.alive)
        assert any(e.kind == "STRONG" and e.src is b.root and e.dst is node
                   for e in b.graph.edges), (kind, "普通 STRONG root 引用应保留")
    print("[ok] v0.8 应用层 9 种 kind：默认值/名称/分组、双编辑器、两张房间与自动功能边")


def check_refstorm_content():
    """#239：REFSTORM 仅作运行时内部 Boss；e7 路由到专属关卡。"""
    assert RUNTIME_INTERNAL_KINDS == ("REFSTORM",)
    assert RUNTIME_INTERNAL_LEVEL_CODES == ("rt_08_refstorm",)
    for internal in ("REFSTORM", "REF_ANCHOR"):
        assert internal not in KEEP_ENEMIES, internal
        assert internal not in VALID_KINDS, internal
        assert internal not in ENEMY_NAMES, internal
    assert node_hp("REFSTORM") == 420, node_hp("REFSTORM")

    # 公开自定义关卡不能写内部 Boss / 引用锚；指定内部关卡才允许 REFSTORM。
    for internal in ("REFSTORM", "REF_ANCHOR"):
        public = new_level("unit_internal_%s" % internal.lower(),
                           "INTERNAL TEST", "内部节点测试")
        public["nodes"].append({"id": "internal", "kind": internal,
                                "p": [0.5, 0.5], "name": internal,
                                "hp": 420})
        public["edges"] = [["scope", "internal", "STRONG"]]
        errors = validate_level(public)
        assert errors and any("kind" in e for e in errors), (internal, errors)

    levels = load_levels()
    by = {lv["code"]: lv for lv in levels}
    assert levels[0]["code"] == "custom_01"
    level = by["rt_08_refstorm"]
    assert not validate_level(level), validate_level(level)
    assert level["type"] == "battle" and level["boss"] is True, level
    assert level["title"] == "BOSS · REFSTORM", level["title"]
    assert level["cn"] == "引用风暴 · 溢出者", level["cn"]
    assert not level.get("extra_waves"), level
    kinds = [n["kind"] for n in level["nodes"]]
    assert kinds == ["ROOT", "REFSTORM"], kinds
    spec = level["nodes"][1]
    assert spec["id"] == "refstorm" and spec["hp"] == 420, spec
    assert spec["p"] == [0.5, 0.52], spec
    assert level["edges"] == [["scope", "refstorm", "STRONG"]], level["edges"]

    # 保存/加载往返保留内部节点与普通 STRONG 引用。
    with tempfile.TemporaryDirectory() as folder:
        saved = save_level(level, Path(folder) / "rt_08_refstorm.json")
        loaded = load_level_file(saved)
    assert [n["kind"] for n in loaded["nodes"]] == ["ROOT", "REFSTORM"]
    assert loaded["nodes"][1]["hp"] == 420
    assert loaded["edges"] == [["scope", "refstorm", "STRONG"]]

    # 地图里 e7 是 REFSTORM；Boss 解析命中专属关卡；未知/旧 id 回退 GC_CORE。
    from memory_run.content import mapgen
    skeleton = mapgen.load_skeleton()
    fixed = {c["id"]: c for c in skeleton["commits"]
             if c.get("role") in ("boss", "guardian")}
    assert fixed["d4"]["boss"] == "gc_core", fixed["d4"]
    assert fixed["e7"]["boss"] == "refstorm", fixed["e7"]
    assert fixed["g00"]["boss"] == "runtime_layer_boss", fixed["g00"]
    assert mapgen.load_fallback()["commits"]
    fallback_by = {c["id"]: c for c in mapgen.load_fallback()["commits"]}
    assert fallback_by["e7"]["boss"] == "refstorm", fallback_by["e7"]
    assert fallback_by["d4"]["boss"] == "gc_core", fallback_by["d4"]
    assert fallback_by["g00"]["boss"] == "runtime_layer_boss", fallback_by["g00"]

    from types import SimpleNamespace
    from memory_run.ui.app import BOSS_LEVEL_CODES, App
    assert BOSS_LEVEL_CODES["refstorm"] == "rt_08_refstorm", BOSS_LEVEL_CODES
    fake = SimpleNamespace(levels=levels)

    def route(commit):
        found = App._level_for_commit(fake, commit)
        return found and found.get("code")

    assert route({"type": "boss", "boss": "refstorm"}) == "rt_08_refstorm"
    assert route({"type": "boss", "boss": "gc_core"}) == "custom_01"
    assert route({"type": "guardian", "boss": "runtime_layer_boss"}) == "rt_07"
    for unknown in ("unknown_boss", "auditor"):
        assert route({"type": "boss", "boss": unknown}) == "custom_01", unknown

    # 实际关卡进入战斗：REFSTORM 420 HP、初始 ROOT→Boss + 2 锚 = 3 层。
    b = create_battle(RunState(level=level, deck_keys=["CUT"] * 4, seed=123))
    bosses = [n for n in b.graph.nodes if n.kind == "REFSTORM"]
    assert len(bosses) == 1, bosses
    boss = bosses[0]
    assert boss.name == "REFSTORM.01" and boss.hp == boss.max_hp == 420.0
    assert boss.data.get("boss") == "refstorm", boss.data
    assert boss.immortal and not boss.collectible, boss
    assert boss.hostile and boss.targetable, boss
    assert b.refstorm_layers(boss) == 3, b.refstorm_layers(boss)
    anchors = b.refstorm_anchors(boss)
    assert len(anchors) == 2, anchors
    assert all(a.kind == "REF_ANCHOR" and a.alive for a in anchors)
    assert all(not a.hostile and not a.targetable and not a.collectible
               and a.immortal for a in anchors)
    strong_in = [e for e in b.graph.incoming(boss, "STRONG") if e.alive]
    assert len(strong_in) == 3, len(strong_in)
    assert sum(1 for e in strong_in if e.src is b.root) == 1
    assert sum(1 for e in strong_in if e.src.data.get("ref_anchor")) == 2
    assert b.contract is None, b.contract
    print("[ok] REFSTORM 仅内部使用：rt_08_refstorm 可加载，e7→refstorm 解析命中且初始 3 层/2 锚")


def main():
    assert len(ROOMS) == len(RUN_ROOMS) and ROOMS, ROOMS
    assert {n["kind"] for n in ROOMS[0]["nodes"]} <= set(KEEP_ENEMIES) | {"ROOT"}
    assert not validate_level(ROOMS[0]), validate_level(ROOMS[0])

    bad = copy.deepcopy(ROOMS[0])
    bad["edges"].append(["scope", "missing", "STRONG"])
    assert validate_level(bad), "missing edge endpoint should fail"

    bad = copy.deepcopy(ROOMS[0])
    bad["nodes"][1]["p"] = [2.0, 0.5]
    assert validate_level(bad), "out-of-range p should fail"

    empty = new_level("unit_empty", "UNIT EMPTY", "单元空关")
    assert not validate_level(empty)
    assert empty["nodes"][0]["kind"] == "ROOT"

    level = load_levels()[0]
    r = RunState(level=level, deck_keys=["CUT", "CUT", "LOSSY"])
    assert [c.key for c in r.deck.cards] == ["CUT", "CUT", "LOSSY"]

    r0 = RunState(level=level, deck_keys=[])
    assert r0.deck.cards == []
    pygame.init()
    pygame.display.set_mode((1600, 900))
    b = create_battle(r0)
    assert b.room["code"] == level["code"]
    assert any(n.kind == "ROOT" for n in b.graph.nodes)
    boss = next(n for n in b.graph.nodes if n.kind == "GC_CORE")
    for edge in [e for e in b.graph.edges if e.dst is boss and e.alive]:
        b.cut_edge(edge)
    assert boss.alive, "boss must not be erased by cutting its in-edge"

    # 后续波次：第一波清空后应自动刷出 extra_waves[0]。
    wave_level = new_level("unit_wave", "UNIT WAVE", "单元波次")
    wave_level["nodes"].append(
        {"id": "base", "kind": "MINION", "p": [0.5, 0.5],
         "name": "BASE", "hp": 24})
    wave_level["edges"].append(["scope", "base", "STRONG"])
    wave_level["extra_waves"] = [{
        "wait": 0.2,
        "nodes": [{"id": "w2", "kind": "MINION", "p": [0.4, 0.5],
                   "name": "WAVE.02", "hp": 24}],
        "edges": [],
    }]
    assert not validate_level(wave_level), validate_level(wave_level)
    wr = RunState(level=wave_level, deck_keys=["CUT"])
    wb = create_battle(wr)
    wb.state = "playing"
    wb.intro_t = 0
    for n in list(wb.graph.nodes):
        if n.alive and n.hostile:
            wb.apply_damage(n, 99999, source="test")
    inp = {"mouse": (800, 400), "mvx": 0, "mvy": 0}
    for _ in range(120):
        wb.update(1 / 60, inp)
        if getattr(wb, "wave_index", 1) > 1:
            break
    assert wb.wave_index > 1, "extra wave did not spawn"
    assert any(n.name == "WAVE.02" for n in wb.graph.nodes)

    from tools.level_editor import LevelEditor
    ed = LevelEditor()
    ed.kind = "MINION"
    ed.count = 1
    ed.add_node((0.4, 0.4))
    new = ed.level["nodes"][-1]
    root = next(n for n in ed.level["nodes"] if n["kind"] == "ROOT")
    ed.edge_kind = "WEAK"
    ed.add_edge(root, new)
    assert not validate_level(ed.level), validate_level(ed.level)
    assert any(e[0] == root["id"] and e[1] == new["id"] and e[2] == "WEAK"
               for e in ed.level["edges"])
    check_v06_enemies()
    check_v08_application_enemies()
    check_refstorm_content()
    pygame.quit()
    print("CONTENT OK")


if __name__ == "__main__":
    main()
