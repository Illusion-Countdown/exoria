# -*- coding: utf-8 -*-
"""#312 / #333 正式入口接入回归。

覆盖：
- 第一层 5 张扩容图与旧兼容图的守卫走双子猫正式关；第二层 5 张仍走梁文峰 rt_07；
- 正式双子猫关卡独立于 A 的 twin_cat_demo，TWIN_A / TWIN_B 可校验、可编辑、可进战斗，
  TWIN_SYNC 不进 JSON，公开编辑器仍只暴露原 23 种敌人；
- 正式入口从双子猫守卫结算进入第二层，并在地图里实际进入 l2_04_c8u / l2_06_c10u
  的弹窗广告组战斗；
- rt_08_app_popup_ad / rt_09_app_login_verify 仅保留为历史试玩关，不在任何正式关卡池。
"""
import contextlib
import copy
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.content import expanded_maps as em  # noqa: E402
from memory_run.content import mapgen  # noqa: E402
from memory_run.content.level_catalog import (  # noqa: E402
    BOSS_LEVEL_CODES, FINAL_BOSS_CODE, FINAL_BOSS_ID,
    FORMAL_POPUP_LEVEL_CODES, LEGACY_APP_PLAYTEST_LEVEL_CODES,
    TWIN_CAT_BOSS_ID, TWIN_CAT_GUARDIAN_CODE,
)
from memory_run.content.level_schema import (  # noqa: E402
    ENEMY_NAMES, KEEP_ENEMIES, TWIN_INTERNAL_KINDS,
    TWIN_INTERNAL_LEVEL_CODES, VALID_KINDS, load_level_file, load_levels,
    new_level, save_level, validate_level,
)
from memory_run.run import mapsave  # noqa: E402
from memory_run.ui import map_scene as ms  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.level_editor_scene import LevelEditorScene  # noqa: E402


def _levels():
    return {lv["code"]: lv for lv in load_levels()}


@contextlib.contextmanager
def _temp_save():
    old = mapsave.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        mapsave.SAVE_PATH = Path(folder) / "run.json"
        try:
            yield mapsave.SAVE_PATH
        finally:
            mapsave.SAVE_PATH = old


def _force_head(app, cid):
    """测试直达：真实正式局里该节点需要沿地图路线走到。"""
    state = app.map_state
    assert cid in state.commits
    state.head = cid
    state.visited.add(cid)


def _enter_guardian(app, cid):
    """直达守卫并走完容量 4 的入口确认，返回真实创建的 Battle。"""
    _force_head(app, cid)
    assert app.map_enter_node(cid)
    if app.guardian_prompt is not None:
        assert app.guardian_prompt["cid"] == cid
        assert app._confirm_guardian_challenge() is None
    assert app.state == "battle", app.state
    assert app.battle is not None
    return app.battle


def _start_formal_and_enter_first_guardian(app, seed=1):
    assert app.reroll_entry(seed=seed)
    assert app.start_formal_run()
    state = app.map_state
    assert state.data["layer"] == "runtime"
    gid = state.guardian
    assert state.commit(gid)["boss"] == TWIN_CAT_BOSS_ID
    return gid, _enter_guardian(app, gid)


def _finish_first_guardian_and_enter_second_layer(app):
    before_max = app.run.max_hp
    # 用真实双子猫同时倒地窗口击杀：攻击只在本回归里用于快速走到清场结算。
    battle = app.battle
    battle.state = "playing"
    battle.intro_t = 0.0
    battle.twin_state.entry_delay_t = 999.0
    battle.apply_damage(battle.twin_state.flash, 9999.0, source="test")
    battle.apply_damage(battle.twin_state.pro, 9999.0, source="test")
    assert battle.state == "clear", battle.state
    for _ in range(120):
        app.update(1 / 60)
        if app.state != "battle":
            break
    assert app.state == "settlement", app.state
    assert app.settlement["kind"] == "guardian_enter_next", app.settlement
    app._finish_settlement()
    assert app.state == "map", app.state
    assert app.map_layer_index == 1
    assert app.map_state.data["layer"] == "application"
    assert app.run.max_hp == before_max + 16


def test_twin_cat_formal_level_and_editor_contract():
    by = _levels()
    assert TWIN_CAT_GUARDIAN_CODE == "twin_cat_guardian"
    assert TWIN_CAT_GUARDIAN_CODE != "twin_cat_demo"
    demo = by["twin_cat_demo"]
    formal = by[TWIN_CAT_GUARDIAN_CODE]
    assert not validate_level(demo), validate_level(demo)
    assert not validate_level(formal), validate_level(formal)
    assert formal["boss"] is True and formal["type"] == "battle"
    assert formal["layer"] == "runtime"
    assert formal["nodes"] == [
        {"id": "scope", "kind": "ROOT", "p": [0.5, 0.08], "name": "SCOPE"},
        {"id": "flash", "kind": "TWIN_A", "p": [0.32, 0.45],
         "name": "极其猫：flash", "hp": 520},
        {"id": "pro", "kind": "TWIN_B", "p": [0.68, 0.45],
         "name": "极其猫：pro", "hp": 520},
    ], formal["nodes"]
    assert formal["edges"] == [] and formal["extra_waves"] == []
    for wave in [formal] + list(formal["extra_waves"]):
        assert not any(n.get("kind") == "TWIN_SYNC" for n in wave["nodes"])

    # 内部限定：只对白名单关卡放行；公开 23 种与任何公共自定义关都不暴露双子节点。
    assert TWIN_INTERNAL_KINDS == ("TWIN_A", "TWIN_B")
    assert TWIN_INTERNAL_LEVEL_CODES == ("twin_cat_demo", "twin_cat_guardian")
    assert len(KEEP_ENEMIES) == 23 and len(VALID_KINDS) == 24
    for kind in (*TWIN_INTERNAL_KINDS, "TWIN_SYNC"):
        assert kind not in KEEP_ENEMIES
        assert kind not in VALID_KINDS
        assert kind not in ENEMY_NAMES
        public = new_level("unit_public_%s" % kind.lower(), "PUBLIC", "公开关卡")
        public["nodes"].append({
            "id": "internal", "kind": kind, "p": [0.4, 0.4], "name": kind,
        })
        assert any("kind" in err for err in validate_level(public)), kind

    # 正式关卡本身也不能手写由战斗层生成的 TWIN_SYNC。
    bad = copy.deepcopy(formal)
    bad["nodes"].append({
        "id": "router", "kind": "TWIN_SYNC", "p": [0.5, 0.45], "name": "ROUTER",
    })
    assert any("kind" in err for err in validate_level(bad))

    # 保存/加载往返保留内部节点与默认 HP。
    with tempfile.TemporaryDirectory() as folder:
        saved = save_level(formal, Path(folder) / "twin_cat_guardian.json")
        loaded = load_level_file(saved)
    assert [n["kind"] for n in loaded["nodes"]] == ["ROOT", "TWIN_A", "TWIN_B"]
    assert loaded["nodes"][1]["hp"] == loaded["nodes"][2]["hp"] == 520

    # 游戏内编辑器能展示/保存已存在的双子节点，但背包仍只有原 23 种。
    scene = LevelEditorScene(formal)
    inventory = [kind for kind, _rect in scene._inventory_rects()]
    assert inventory == list(KEEP_ENEMIES)
    assert "TWIN_A" not in inventory and "TWIN_B" not in inventory
    assert [n["kind"] for n in scene.level["nodes"]][1:] == ["TWIN_A", "TWIN_B"]
    surf = pygame.Surface((2560, 1440))
    scene.draw(surf)
    print("[ok] #312 正式双子猫关卡/twin_cat_demo 分离、内部种类限定与编辑器 23 敌人物种不回归")


def test_map_pool_guardian_routing_and_preview():
    by = _levels()
    assert BOSS_LEVEL_CODES[TWIN_CAT_BOSS_ID] == TWIN_CAT_GUARDIAN_CODE
    assert BOSS_LEVEL_CODES[FINAL_BOSS_ID] == FINAL_BOSS_CODE == "rt_07"
    assert BOSS_LEVEL_CODES["gc_core"] == "custom_01"
    assert BOSS_LEVEL_CODES["refstorm"] == "rt_08_refstorm"
    fake = SimpleNamespace(levels=list(by.values()))

    for layer, info in em.LAYERS.items():
        expected_boss = TWIN_CAT_BOSS_ID if layer == "runtime" else FINAL_BOSS_ID
        expected_code = (TWIN_CAT_GUARDIAN_CODE if layer == "runtime"
                         else FINAL_BOSS_CODE)
        for key in em.map_keys(layer):
            skeleton = em.load_skeleton(layer, key)
            guardian = next(c for c in skeleton["commits"]
                            if c.get("role") == "guardian")
            assert guardian["boss"] == expected_boss, (layer, key, guardian)
            for seed in (0, 1, 2):
                data = em.generate(seed, layer, key)
                commit = next(c for c in data["commits"] if c["type"] == "guardian")
                assert commit["boss"] == expected_boss, (layer, key, seed, commit)
                assert App._level_for_commit(fake, commit)["code"] == expected_code
                preview = ms.node_preview_info(commit)
                assert preview["title"] == by[expected_code]["cn"], preview
                assert ("关卡", expected_code) in preview["facts"], preview

    # 旧单层兼容图也同步到新第一层守卫，不再误走梁文峰。
    old = mapgen.load_skeleton()
    old_guardian = next(c for c in old["commits"]
                        if c.get("role") == "guardian")
    assert old_guardian["boss"] == TWIN_CAT_BOSS_ID
    assert old_guardian["boss"] != FINAL_BOSS_ID
    print("[ok] #312 两层 10 张守卫分流与旧兼容图同步：第一层 twin_cat、第二层梁文峰不变")


def test_formal_entry_twin_cat_then_liang_guardian():
    pygame.init()
    pygame.display.set_mode((64, 64))
    with _temp_save() as save_path:
        app = App(headless=True)
        _gid, battle = _start_formal_and_enter_first_guardian(app, seed=1)
        assert battle.room["code"] == "twin_cat_guardian", battle.room["code"]
        twin = battle.twin_state
        assert twin.active and twin.link_state == "synced"
        assert {twin.flash.kind, twin.pro.kind} == {"TWIN_A", "TWIN_B"}
        assert twin.flash.name == "极其猫：flash"
        assert twin.pro.name == "极其猫：pro"
        assert twin.flash.x < twin.pro.x
        assert twin.sync_node is not None and twin.sync_node.kind == "TWIN_SYNC"
        assert twin.edge_flash.functional and twin.edge_pro.functional
        assert battle.final_boss is None and not battle.final_state.active
        app.draw()

        _finish_first_guardian_and_enter_second_layer(app)
        assert save_path.exists(), "守卫结算后应写入临时存档"
        state2 = app.map_state
        gid2 = state2.guardian
        guardian2 = state2.commit(gid2)
        assert guardian2["boss"] == FINAL_BOSS_ID
        assert app._level_for_commit(guardian2)["code"] == FINAL_BOSS_CODE
        battle2 = _enter_guardian(app, gid2)
        assert battle2.room["code"] == "rt_07", battle2.room["code"]
        assert battle2.final_boss is not None and battle2.final_state.active
        assert not battle2.twin_state.active
        print("[ok] #312 正式入口：第一层真实进入双子猫；结算后第二层守卫仍进入梁文峰")


def test_formal_entry_reaches_popup_levels():
    shown = _levels()
    # 正式 30 战（原 26 场 + 4 场特殊协议关）与历史试玩关分类明确，关卡引用不悬空。
    assert len(em.FORMAL_BATTLE_LEVEL_CODES) == 30
    assert len(set(em.FORMAL_BATTLE_LEVEL_CODES)) == 30
    assert set(em.FORMAL_BATTLE_LEVEL_CODES) <= set(shown)
    assert set(LEGACY_APP_PLAYTEST_LEVEL_CODES) == {
        "rt_08_app_popup_ad", "rt_09_app_login_verify",
    }
    assert not (set(em.FORMAL_BATTLE_LEVEL_CODES)
                & set(LEGACY_APP_PLAYTEST_LEVEL_CODES))
    assert tuple(FORMAL_POPUP_LEVEL_CODES) == ("l2_04_c8u", "l2_06_c10u")
    assert set(FORMAL_POPUP_LEVEL_CODES) <= set(em.LAYERS["application"]["levels"])
    legacy_popup = shown["rt_08_app_popup_ad"]
    legacy_login = shown["rt_09_app_login_verify"]
    assert legacy_popup["status"] == "legacy_playtest"
    assert legacy_popup["formal_entry"] is False
    assert legacy_popup["replaced_by"] == list(FORMAL_POPUP_LEVEL_CODES)
    assert legacy_login["status"] == "deprecated_playtest"
    assert legacy_login["formal_entry"] is False and legacy_login["replaced_by"] == []
    for layer, info in em.LAYERS.items():
        for key in em.map_keys(layer):
            for seed in range(5):
                data = em.generate(seed, layer, key)
                battles = [c["level"] for c in data["commits"]
                           if c["type"] == "battle"]
                assert len(battles) == info["quota"]["battle"], (layer, key, seed)
                assert set(battles) <= set(info["levels"]), (layer, key, seed)
                assert not (set(battles) & set(LEGACY_APP_PLAYTEST_LEVEL_CODES))
    for layer, info in em.LAYERS.items():
        for code in info["levels"]:
            assert not validate_level(shown[code]), (code, validate_level(shown[code]))

    # 从正式入口走第一层守卫 → 第二层地图 → 实际进入两场弹窗广告组战斗。
    pygame.init()
    pygame.display.set_mode((64, 64))
    with _temp_save():
        app = App(headless=True)
        _start_formal_and_enter_first_guardian(app, seed=1)
        _finish_first_guardian_and_enter_second_layer(app)
        state = app.map_state
        popup_commits = [c for c in state.commits.values()
                         if c.get("type") == "battle"
                         and c.get("level") in FORMAL_POPUP_LEVEL_CODES]
        assert sorted(c["level"] for c in popup_commits) == sorted(FORMAL_POPUP_LEVEL_CODES)
        for commit in popup_commits:
            code = commit["level"]
            _force_head(app, commit["id"])
            assert app.map_enter_node(commit["id"]), code
            assert app.state == "battle", (code, app.state)
            battle = app.battle
            assert battle.room["code"] == code
            kinds = {n.kind for n in battle.graph.nodes if n.alive}
            assert {"AD_SERVER", "AD_LOADER", "POPUP"} <= kinds, (code, kinds)
            assert battle.contract is None
            assert any(getattr(e, "ad_feed", False) for e in battle.graph.edges)
            if code == "l2_06_c10u":
                assert any(getattr(e, "ad_close", False) for e in battle.graph.edges)
                app.draw()
        print("[ok] #333 正式入口第二层实际进入 l2_04_c8u / l2_06_c10u 弹窗广告组；"
              "rt_08/rt_09 已标为历史试玩")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_twin_cat_formal_level_and_editor_contract()
    test_map_pool_guardian_routing_and_preview()
    test_formal_entry_twin_cat_then_liang_guardian()
    test_formal_entry_reaches_popup_levels()
    print("FORMAL ENTRY INTEGRATION OK")


if __name__ == "__main__":
    main()
