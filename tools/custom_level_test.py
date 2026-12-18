# -*- coding: utf-8 -*-
"""自定义关卡：多关卡保存、多波次配置与商店型关卡回归。"""
import copy
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.content.level_schema import (
    KEEP_ENEMIES, load_level_file, load_levels, new_level, normalize_level,
    save_level, validate_level,
)
from memory_run.ui.app import App
from memory_run.ui import layout as L
from memory_run.ui import screens


def _level(code, **extra):
    level = new_level(code, code.upper(), "测试 " + code)
    level.update(extra)
    return level


def _wave_level():
    level = _level("custom_wave")
    level["nodes"].append({
        "id": "m1", "kind": "MINION", "p": [0.3, 0.4],
        "name": "M1", "hp": 24,
    })
    level["edges"].append(["scope", "m1", "STRONG"])
    level["extra_waves"] = [{
        "name": "WAVE 2",
        "wait": 2.0,
        "spawn": "sequence",
        "entrances": [[0.08, 0.5], [0.92, 0.5]],
        "nodes": [{
            "id": "m2", "kind": "MINION", "p": [0.5, 0.2],
            "name": "M2", "hp": 24,
        }],
        "edges": [],
    }]
    return level


def main():
    # 1. 多关卡：分别保存、都能重新加载、互不覆盖
    with tempfile.TemporaryDirectory() as folder:
        a = _level("custom_91")
        b = _level("custom_92")
        pa = save_level(a, Path(folder) / "a.json")
        pb = save_level(b, Path(folder) / "b.json")
        assert pa != pb
        levels = load_levels(Path(folder))
        assert [lv["code"] for lv in levels] == ["custom_91", "custom_92"]
        assert load_level_file(pa)["code"] == "custom_91"
        assert len(load_level_file(pa)["nodes"]) == 1

    # 2. 多波次：配置往返（name/wait/spawn/entrances 原样保留）
    wave = _wave_level()
    assert not validate_level(wave), validate_level(wave)
    with tempfile.TemporaryDirectory() as folder:
        path = save_level(wave, Path(folder) / "wave.json")
        loaded = load_level_file(path)
    item = loaded["extra_waves"][0]
    assert item["name"] == "WAVE 2"
    assert abs(float(item["wait"]) - 2.0) < 1e-9
    assert item["spawn"] == "sequence"
    assert item["entrances"] == [[0.08, 0.5], [0.92, 0.5]]
    assert loaded["nodes"][1]["id"] == "m1"

    # 旧关卡没有 extra_waves 时不受影响
    old = _level("custom_old")
    assert old["extra_waves"] == []

    # 2b. 多波次字段：缺省补 batch / 1.5，非法值拒绝
    bare = _level("wave_bare")
    bare["extra_waves"] = [{
        "nodes": [{"id": "m9", "kind": "MINION", "p": [0.5, 0.5],
                   "name": "M9", "hp": 24}],
        "edges": [],
    }]
    assert not validate_level(bare), validate_level(bare)
    norm = normalize_level(bare)["extra_waves"][0]
    assert norm["name"] == "WAVE 2"
    assert abs(float(norm["wait"]) - 1.5) < 1e-9
    assert norm["spawn"] == "batch"
    assert "entrances" not in norm

    bad = copy.deepcopy(bare)
    bad["extra_waves"][0]["wait"] = 0.1
    assert validate_level(bad), "wait < 0.2 应拒绝"
    bad["extra_waves"][0]["wait"] = 1.5
    bad["extra_waves"][0]["spawn"] = "onebyone"
    assert validate_level(bad), "未知 spawn 应拒绝"
    bad["extra_waves"][0]["spawn"] = "batch"
    bad["extra_waves"][0]["entrances"] = [[2.0, 0.5]]
    assert validate_level(bad), "越界出生口应拒绝"

    # 2c. 编辑器：波次增删、切波、wait / spawn / 出生口
    from tools.level_editor import LevelEditor
    ed = LevelEditor()
    ed.add_wave()
    assert ed.wave_index == 0
    assert ed.wave["name"] == "WAVE 2"
    ed.begin_wave_input("wait")
    ed.input_text = "0.5"
    ed.commit_input()
    ed.begin_wave_input("spawn")
    ed.input_text = "sequence"
    ed.commit_input()
    assert ed.wave["wait"] == 0.5 and ed.wave["spawn"] == "sequence"
    ed.add_node((0.4, 0.4))
    ed.toggle_entrance_mode()
    assert isinstance(ed.wave.get("entrances"), list)
    before = len(ed.wave["entrances"])
    ed.add_entrance((0.2, 0.9))
    assert len(ed.wave["entrances"]) == before + 1
    ed.duplicate_wave()
    assert ed.wave_count() == 3
    ed.delete_wave()
    assert ed.wave_count() == 2
    assert not validate_level(ed.level), validate_level(ed.level)
    pygame.quit()

    # 3. 商店型关卡：type / shards 可保存与加载
    shop = {
        "code": "shop_test",
        "title": "SHOP TEST",
        "cn": "测试商店",
        "zone": 1,
        "type": "shop",
        "shards": 30,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    assert not validate_level(shop), validate_level(shop)
    norm = normalize_level(shop)
    assert norm["type"] == "shop" and norm["shards"] == 30
    with tempfile.TemporaryDirectory() as folder:
        path = save_level(shop, Path(folder) / "shop.json")
        loaded_shop = load_level_file(path)
    assert loaded_shop["type"] == "shop"
    assert int(loaded_shop["shards"]) == 30

    # 3b. 商店关卡可以没有节点/边，也不必是 ROOT
    empty_shop = {
        "code": "shop_empty",
        "title": "SHOP EMPTY",
        "cn": "空商店",
        "type": "shop",
        "pool": "zone_1",
        "shards": 7,
        "nodes": [],
        "edges": [],
    }
    assert not validate_level(empty_shop), validate_level(empty_shop)
    with tempfile.TemporaryDirectory() as folder:
        path = save_level(empty_shop, Path(folder) / "shop_empty.json")
        loaded_empty = load_level_file(path)
    assert loaded_empty["type"] == "shop"
    assert loaded_empty["pool"] == "zone_1"
    assert loaded_empty["shards"] == 7
    assert loaded_empty["nodes"] == [] and loaded_empty["edges"] == []

    # 3c. battle 缺省 type、旧关卡兼容、非法字段拒绝
    plain = _level("plain_battle")
    assert plain["type"] == "battle"
    legacy = _level("legacy")
    legacy.pop("type")
    assert normalize_level(legacy)["type"] == "battle"
    assert normalize_level(legacy)["shards"] == 0
    assert validate_level(dict(empty_shop, type="puzzle")), "unknown type should fail"
    assert validate_level(dict(empty_shop, type="event")), "event 只预留名字"
    assert validate_level(dict(empty_shop, shards=-1)), "negative shards should fail"
    assert validate_level(dict(empty_shop, pool="")), "empty pool should fail"
    assert validate_level(dict(empty_shop, extra_waves=[{"nodes": []}])), \
        "shop should reject extra_waves"

    # 3d. new_level 直接建商店关
    built = new_level("shop_built", type="shop", pool="zone_2", shards=5)
    assert built["type"] == "shop"
    assert built["nodes"] == [] and built["edges"] == []
    assert built["pool"] == "zone_2" and built["shards"] == 5
    assert not validate_level(built), validate_level(built)

    # 3e. 编辑器：切类型 / 改 pool / 改 shards
    from tools.level_editor import LevelEditor
    ed = LevelEditor()
    ed.toggle_type()
    assert ed.level["type"] == "shop"
    ed.begin_input("pool")
    ed.input_text = "zone_3"
    ed.commit_input()
    ed.begin_input("shards")
    ed.input_text = "12"
    ed.commit_input()
    assert ed.level["pool"] == "zone_3" and ed.level["shards"] == 12
    assert not validate_level(ed.level), validate_level(ed.level)
    pygame.quit()

    # 4. App：选关点“开始”直接进商店，购买后 Esc 返回选关
    app = App(fullscreen=False, headless=True)
    app.levels = [shop]
    app.level_index = 0
    app.state = "level"
    app.ui = {"start": pygame.Rect(0, 0, 10, 10)}
    app.ev_level(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                    {"pos": (5, 5), "button": 1}))
    assert app.state == "shop", app.state
    assert app.shop_from == "level"
    assert app.run.shards == 30
    assert app.shop_items
    item = min(app.shop_items, key=lambda it: it["price"])
    before = app.run.shards
    assert before >= item["price"]
    ok, msg = app.run.buy_shop_item(item)
    assert ok, msg
    assert app.run.shards == before - item["price"]
    app.ev_shop(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    assert app.state == "level"
    pygame.quit()

    # 5. new_run(shop) 也走商店；战斗关卡仍正常进战斗
    app2 = App(fullscreen=False, headless=True)
    app2.levels = [shop]
    assert app2.new_run(shop)
    assert app2.state == "shop"
    battle_level = load_levels()[0]
    app2.levels = [battle_level]
    app2.new_run(battle_level, ["CUT"])
    assert app2.state == "battle"
    pygame.quit()

    # 6. 自定义关卡敌人预览：旧/新敌人映射、快捷栏/背包布局
    app3 = App(fullscreen=False, headless=True)
    preview_level = load_levels()[0]
    entries = screens._level_enemy_entries(preview_level)
    assert entries, "示例关卡应至少有一种敌人可供预览"
    screens.draw_level_select(app3.screen, [preview_level], 0, 0.0)
    app3.levels = [preview_level]
    app3.level_index = 0
    app3.open_editor()
    scene = app3.editor_scene
    inventory = scene._inventory_rects()
    assert len(inventory) == len(KEEP_ENEMIES)
    inv_panel = L.rect(250, 180, 1160, 600)
    assert all(inv_panel.contains(r) for _kind, r in inventory)
    scene.inventory_open = True
    scene.draw(app3.screen)
    pygame.quit()

    print("CUSTOM LEVEL OK")


if __name__ == "__main__":
    main()
