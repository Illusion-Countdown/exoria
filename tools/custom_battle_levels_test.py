# -*- coding: utf-8 -*-
"""自定义战斗关卡内容回归：波次、GATE 锁边与 Boss 一阶段 marked 状态。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402


def _wave_records(level):
    return [level] + list(level.get("extra_waves") or [])


def _strong_sources(wave, gate_id):
    return [e[0] for e in wave.get("edges", [])
            if e[1] == gate_id and e[2] == "STRONG"]


def _playing(level):
    b = create_battle(RunState(level=level, deck_keys=["CUT"],
                               seed=123, girl_id="gpt"))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def test_custom_level_content():
    levels = [lv for lv in load_levels() if str(lv.get("code", "")).startswith("custom_")]
    by = {lv["code"]: lv for lv in levels}
    assert {"custom_%02d" % i for i in range(1, 9)} <= set(by)
    double_lock_seen = 0
    marked_levels = 0
    for code, level in by.items():
        waves = _wave_records(level)
        assert 1 <= len(waves) <= 2, (code, len(waves))
        if len(waves) == 2:
            assert level["extra_waves"][0].get("nodes"), code
        if any(n.get("marked") for w in waves for n in w.get("nodes", [])):
            marked_levels += 1
        for wave in waves:
            for node in wave.get("nodes", []):
                if node.get("kind") != "GATE":
                    continue
                sources = _strong_sources(wave, node["id"])
                locks = node.get("gate_locks") or []
                assert len(locks) == min(2, len(sources)), (code, node["id"])
                assert all(src in sources for src in locks)
                if len(sources) >= 3 and len(locks) == 2:
                    double_lock_seen += 1
                    assert [s for s in sources if s not in locks]
    assert double_lock_seen >= 1, double_lock_seen
    assert marked_levels == len(by), marked_levels

    # custom_01 是旧回归使用的 GC_CORE 固定关卡，不带额外波次。
    assert by["custom_01"].get("boss") is True
    assert not by["custom_01"].get("extra_waves")
    print("[ok] 8 张自定义战斗关 / 1–2 波 / GATE 两锁+普通链 / marked 覆盖")


def test_marked_state_and_extra_waves():
    by = {lv["code"]: lv for lv in load_levels()
          if str(lv.get("code", "")).startswith("custom_")}
    b = _playing(by["custom_03"])
    relay = b.by_id["relay"]
    assert relay.data["marked"] is True
    assert relay.data["mark_source"] == "boss_scan"
    assert relay.data["clean"] is False
    assert relay.data["visited"] is True
    assert relay.data["origin_node_id"] == "relay"
    assert relay.data["debt_type"] is None
    assert relay.data["echo_candidate"] is True

    for code, level in by.items():
        if not level.get("extra_waves"):
            continue
        b = _playing(level)
        for _ in range(5):
            living = list(b.graph.hostiles())
            if not living:
                break
            for n in living:
                b.apply_damage(n, 99999.0, source="test")
        for _ in range(600):
            b.update(1 / 60, {"mouse": (0, 0), "mvx": 0, "mvy": 0})
            if b.wave_index > 1:
                break
        assert b.wave_index == 2, code
        assert any(n.alive and n.hostile for n in b.graph.nodes), code
        for n in b.graph.nodes:
            if n.data.get("marked"):
                assert n.data["mark_source"] == "boss_scan", (code, n.name)
                assert n.data["origin_node_id"] == n.data["_level_id"]
                assert n.data["echo_candidate"] is True
        if code == "custom_08":
            assert not any(n.kind == "GATE" for n in b.graph.nodes)
            assert any(n.data.get("marked") for n in b.graph.nodes)
    print("[ok] marked 状态接口字段完整，全部第二波可正常生成并保留状态")


def test_extra_wave_keeps_hud_room_metadata():
    """第一波换代后仍要保持 HUD 的 room['code'] / room['title']。"""
    app = App(fullscreen=False, headless=True)
    level = next(lv for lv in app.levels if lv.get("code") == "custom_02")
    app.new_run(level, ["CUT", "CUT", "LOSSY", "STRIKE", "SHIELD"])
    b = app.battle
    b.state = "playing"
    b.intro_t = 0.0
    for _ in range(6):
        living = list(b.graph.hostiles())
        if not living:
            break
        for n in living:
            b.apply_damage(n, 99999.0, source="test")
    for _ in range(600):
        app.update(1 / 60)
        app.draw()
        if b.wave_index > 1:
            break
    assert b.wave_index == 2
    assert b.room["code"] == "custom_02"
    assert b.room["title"] == level["title"]
    app.draw()
    print("[ok] 第二波交接后 App.update()+draw() 不报 HUD room 元数据 KeyError")


def main():
    test_custom_level_content()
    test_marked_state_and_extra_waves()
    test_extra_wave_keeps_hud_room_metadata()
    print("CUSTOM BATTLE LEVELS OK")


if __name__ == "__main__":
    main()
