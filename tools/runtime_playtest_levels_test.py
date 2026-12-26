# -*- coding: utf-8 -*-
"""#132 local playtest levels: custom picker, map routing and boss entry."""
import os
import sys
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.content import mapgen
from memory_run.content.level_schema import (
    ENEMY_GROUPS, load_levels, validate_level,
)
from memory_run.ui.app import App
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.screens import draw_level_select
from memory_run.run.runstate import RunState


def by_code(levels):
    return {lv["code"]: lv for lv in levels}


def build(level):
    return create_battle(RunState(level=level, deck_keys=["CUT"]))


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    levels = load_levels()
    by = by_code(levels)
    wanted = ["rt_%02d" % i for i in range(1, 6)]
    wanted += ["rt_06_gc", "rt_07"]
    map_battles = ["custom_02", "custom_04", "custom_03", "custom_05",
                   "custom_07"]
    for code in wanted:
        assert code in by, "缺少本地试玩关卡: %s" % code
        level = by[code]
        errors = validate_level(level)
        assert not errors, (code, errors)

    # 普通关：至少 2 个无精英、3 个精英关；精英种类覆盖 GATE/SPLITTER/LOH。
    no_elite, elite_kinds = [], set()
    for code in wanted[:5]:
        kinds = {n["kind"] for n in by[code]["nodes"]}
        groups = {ENEMY_GROUPS.get(k) for k in kinds}
        if "elite" in groups:
            elite_kinds.update(k for k in kinds
                               if ENEMY_GROUPS.get(k) == "elite")
        else:
            no_elite.append(code)
        assert not by[code].get("boss"), "%s 不应误带 boss 标记" % code
    assert len(no_elite) >= 2, no_elite
    assert elite_kinds == {"GATE", "SPLITTER", "LOH"}, elite_kinds

    gc = by["rt_06_gc"]
    assert gc.get("boss") is True
    gc_kinds = [n["kind"] for n in gc["nodes"]]
    assert gc_kinds.count("GC_CORE") == 1 and gc_kinds.count("PYLON") == 3

    final = by["rt_07"]
    assert final.get("boss") is True
    assert final.get("id") == "final_boss_p1_mark"
    assert not validate_level(final)

    # 所有普通战斗关都能构造，且普通关不产生应用层 contract。
    for code in wanted[:5]:
        b = build(by[code])
        assert b.contract is None
        if code == "rt_03":
            gate = next(n for n in b.graph.nodes if n.kind == "GATE")
            assert b.gate_lock_count(gate) == 2
    b = build(gc)
    assert any(n.kind == "GC_CORE" for n in b.graph.nodes)
    b_final = build(final)
    assert b_final.final_boss is not None
    assert b_final.final_state.active

    # mapgen：五场普通战斗用最后一次整理的自定义关卡，且同 seed 稳定。
    for seed in (0, 7, 424242):
        layer = mapgen.generate(seed)
        battle_levels = [c.get("level") for c in layer["commits"]
                         if c.get("type") == "battle"]
        assert sorted(battle_levels) == sorted(map_battles), (seed, battle_levels)
    static_layer = mapgen.load_fallback()
    assert sorted(c.get("level") for c in static_layer["commits"]
                  if c.get("type") == "battle") == sorted(map_battles)

    # d4 走 GC_CORE 三塔，e7 走引用风暴（#239）；第一层守卫走双子猫，
    # 第二层最终守卫仍走梁文峰；未知 id（含旧占位 auditor）仍回退 GC_CORE。
    fake = SimpleNamespace(levels=levels)
    def route(commit):
        lv = App._level_for_commit(fake, commit)
        return lv and lv.get("code")
    assert route({"type": "boss", "boss": "gc_core"}) == "custom_01"
    assert route({"type": "boss", "boss": "refstorm"}) == "rt_08_refstorm"
    assert route({"type": "boss", "boss": "auditor"}) == "custom_01"
    assert route({"type": "guardian", "boss": "twin_cat"}) == \
        "twin_cat_guardian"
    assert route({"type": "guardian", "boss": "runtime_layer_boss"}) == \
        "rt_07"
    assert route({"type": "boss", "boss": "not_a_real_boss"}) == \
        "custom_01"
    ref_level = by["rt_08_refstorm"]
    assert ref_level["boss"] is True
    assert any(n["kind"] == "REFSTORM" for n in ref_level["nodes"])
    b_ref = build(ref_level)
    boss = next(n for n in b_ref.graph.nodes if n.kind == "REFSTORM")
    assert boss.alive and boss.hp == boss.max_hp == 420.0
    assert boss.data.get("boss") == "refstorm"
    assert b_ref.contract is None
    assert b_ref.refstorm_layers(boss) == 3
    assert len(b_ref.refstorm_anchors(boss)) == 2

    # 选关列表：8 个关卡只看 5 行，但必须能选中最后一项且按钮不重叠。
    surf = pygame.Surface((2560, 1440))
    buttons = draw_level_select(surf, levels, len(levels) - 1, 0.0)
    assert len(levels) - 1 in buttons
    assert "start" in buttons and "back" in buttons and "editor" in buttons
    for key, rect in buttons.items():
        if isinstance(key, int):
            assert rect.bottom <= buttons["start"].top, (key, rect, buttons["start"])
    print("RUNTIME PLAYTEST LEVELS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
