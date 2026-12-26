# -*- coding: utf-8 -*-
"""#335 UI 回归：正式战斗目标 HUD、核心标记/分裂代数、限时警示与成败反馈。"""
import copy
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run.battle_rewards import make_settlement  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import objective_ui, theme as T  # noqa: E402
from memory_run.ui import settlement_scene  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402
import memory_run.ui.app as app_module  # noqa: E402

LEVELS = {lv["code"]: lv for lv in load_levels()}
LEVELS_BY_OBJ = [lv for lv in load_levels() if lv.get("objective")]


def _input(**kw):
    base = {"mvx": 0, "mvy": 0, "dash": False,
            "plan": False, "mouse": (960, 540)}
    base.update(kw)
    return base


def _battle(code, playing=True):
    b = create_battle(RunState(level=LEVELS[code], deck_keys=[]))
    if playing:
        b.state = "playing"
        b.intro_t = 0.0
    b.banner_t = 0.0
    return b


def _capture_theme_txt(fn):
    seen = []
    orig = T.txt

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    T.txt = spy
    try:
        fn()
    finally:
        T.txt = orig
    return seen


def _capture_app_blit(fn):
    seen = []
    orig = app_module.blit_text

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    app_module.blit_text = spy
    try:
        fn()
    finally:
        app_module.blit_text = orig
    return seen


def _marker_boxes(rows, widths):
    boxes = []
    for (n, _info), width in zip(rows, widths):
        boxes.append(pygame.Rect(
            int(n.x - width / 2 - 6), int(n.y - n.r - 56),
            int(width + 12), 51))
    return boxes


def _ink_pixels(surface):
    """黑色空白底上真正被画过的像素数（RGB surface 的 alpha 恒为 255）。"""
    blank = pygame.mask.from_threshold(
        surface, (0, 0, 0), (1, 1, 1)).count()
    return surface.get_width() * surface.get_height() - blank


# ------------------------------------------------------------ 1. HUD 模型/排版
def test_hud_modes_layout_and_annihilate_silent():
    # TIMED_CLEAR：从 objective_state.time_remaining_s 读倒计时（不是旧 time)
    b = _battle("l1_04_c5u")
    b.time = 13.3
    info = objective_ui.hud_texts(b.objective_state)
    assert info["mode"] == "TIMED_CLEAR"
    assert info["timed"] and not info["has_core"] and not info["critical"]
    assert info["timer"] == "00:32", info
    assert "31.7" in info["time_detail"] and "45" in info["time_detail"], info
    assert info["badge"] == "LIVE"
    assert info["hint"] == "在倒计时内清空全部敌对目标"
    assert "core_count" not in info

    # HUD 只用只读 state 也能画：传一个只有 objective_state 的轻代理也不报错。
    class _OnlyState:
        objective_state = copy.deepcopy(b.objective_state)

    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    before = copy.deepcopy(b.objective_state)
    objective_ui.draw_hud(surf, _OnlyState())
    assert _ink_pixels(surf) > 0
    assert b.objective_state == before

    # 固定 HUD 卡不与左侧标题、右侧 RUN 计时器相碰。
    rect = objective_ui.HUD_RECT
    assert rect.right < W // 2 - 160, (rect, W // 2 - 160)
    for lv in LEVELS_BY_OBJ:
        b0 = _battle(lv["code"], playing=False)
        cap = "%s · %s" % (b0.room["code"], b0.room["title"])
        assert 45 + T.txt_w(cap, 13) < rect.x, (lv["code"], cap)
    assert 45 + T.txt_w("ZONE.02", 18) < rect.x

    # BREAK_CORE：大数字在左，右侧是读数；不能误显示倒计时。
    b = _battle("l1_07_c10l")
    info = objective_ui.hud_texts(b.objective_state)
    assert info["has_core"] and not info["timed"]
    assert info["core_count"] == 1
    assert info["core_main"] == "核心剩余 1"
    assert info["core_detail"] == "在场 1"
    assert "timer" not in info
    assert info["hint"] == "击破全部核心即可胜利"

    # TIMED_BREAK_CORE：两套读数一起显示；3 核心其中 2 个待刷。
    b = _battle("l2_08_c14l")
    b.time = 13.3
    st = b.objective_state
    info = objective_ui.hud_texts(st)
    assert info["timed"] and info["has_core"]
    assert info["timer"] == "00:52", info
    assert info["core_count"] == 3
    assert info["core_main"] == "核心剩余 3"
    assert info["core_detail"] == "在场 1 · 待刷 WAVE +1 ×2"
    assert info["hint"] == "限时内击破全部核心"

    # 不用自己数：把统一接口返回的快照改小，HUD 文案必须跟着变。
    fake = copy.deepcopy(st)
    fake["core_remaining_count"] = 7
    fake["core_pending_waves"] = fake["core_pending_waves"][:1]
    fi = objective_ui.hud_texts(fake)
    assert fi["core_main"] == "核心剩余 7"
    assert fi["core_detail"].startswith("在场 1 · 待刷 WAVE +1 ×1")

    # ANNIHILATE 不出现正式目标 HUD（原 HUD 保持，无额外像素）。
    b = _battle("l1_01_c1l")
    assert objective_ui.state_of(b) is None
    surf.fill((0, 0, 0))
    objective_ui.draw_hud(surf, b)
    assert _ink_pixels(surf) == 0

    # 四模式摘要完整，timed≤10 才进入 LOW TIME。
    assert set(objective_ui.MODE_NAME) == {
        "ANNIHILATE", "TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE"}


# ------------------------------------------------------------ 2. 10 秒警示/冻结
def test_time_warning_pulse_and_pause_freeze():
    b = _battle("l1_04_c5u")
    b.time = 35.0
    st = b.objective_state
    assert math.isclose(st["time_remaining_s"], 10.0, abs_tol=1e-6)
    assert objective_ui.is_critical(st)
    info = objective_ui.hud_texts(st)
    assert info["badge"] == "LOW TIME" and info["critical"]
    assert info["timer"] == "00:10"
    hot = objective_ui._time_color(st, 0.0)
    hot2 = objective_ui._time_color(st, 1.0)
    assert hot != T.UI_WHITE and hot != hot2  # 相位来自 elapsed_s

    b.time = 34.99
    st2 = b.objective_state
    assert not objective_ui.is_critical(st2)
    assert objective_ui.hud_texts(st2)["badge"] == "LIVE"
    assert objective_ui._time_color(st2, 0.0) == T.UI_WHITE

    # 暂停：App.update(5) 不推进 battle.time / elapsed_s；两张 HUD 像素一致。
    b.time = 35.0
    app = App(headless=True)
    app.battle = b
    app.state = "pause"
    surf1 = pygame.Surface((W, H))
    surf1.fill((0, 0, 0))
    objective_ui.draw_hud(surf1, b)
    snap1 = surf1.subsurface(objective_ui.HUD_RECT).copy()
    rem1 = b.objective_state["time_remaining_s"]
    pulse1 = objective_ui._pulse(b.objective_state)
    app.update(5.0)
    assert math.isclose(b.objective_state["time_remaining_s"], rem1, abs_tol=1e-7)
    assert math.isclose(objective_ui._pulse(b.objective_state), pulse1, abs_tol=1e-12)
    surf2 = pygame.Surface((W, H))
    surf2.fill((0, 0, 0))
    objective_ui.draw_hud(surf2, b)
    snap2 = surf2.subsurface(objective_ui.HUD_RECT).copy()
    assert pygame.image.tobytes(snap1, "RGB") == pygame.image.tobytes(snap2, "RGB")

    # 胜利结算阶段也不动：状态 clear 的 end_t 走时但 remaining 冻结。
    b2 = _battle("l1_04_c5u")
    b2.time = 30.0
    b2.objective_win()
    r1 = b2.objective_state["time_remaining_s"]
    b2.update(0.8, _input())
    assert b2.state == "clear"
    assert math.isclose(b2.objective_state["time_remaining_s"], r1, abs_tol=1e-7)


# ------------------------------------------------------------ 3. 核心读数/标记
def test_core_markers_lock_shield_and_multi():
    # 单核心 GATE：从 state 显示锁 2，不能只画成普通血条。
    b = _battle("l1_08_c11l")
    st = b.objective_state
    rows = objective_ui.core_marker_models(b, st)
    assert len(rows) == 1 and rows[0][1]["gate_locks"] == 2
    assert "锁 2" in objective_ui._core_tag(rows[0][1])
    assert "已解锁" in objective_ui._core_tag(dict(rows[0][1], gate_locks=0))
    assert objective_ui._marker_widths(rows) == [300]

    # AD_SERVER：盾 30 读自 objective_state，不读 model 硬编码。
    b = _battle("l2_06_c10u")
    rows = objective_ui.core_marker_models(b)
    info = rows[0][1]
    assert info["shield_hp"] == 30.0 and info["kind"] == "AD_SERVER"
    assert "护盾 30" in objective_ui._core_tag(info)

    # 多核心：l2_07 是两座 GATE；两套标记都必须生成，且互不相撞。
    b = _battle("l2_07_c12u")
    st = b.objective_state
    assert st["core_remaining_count"] == 2 and st["core_total"] == 2
    rows = objective_ui.core_marker_models(b, st)
    assert len(rows) == 2
    assert all(b.is_core_node(n) and info["gate_locks"] == 2 for n, info in rows)
    assert [n.name for n, _ in rows] == ["CORE · GATE.L", "CORE · GATE.R"]
    widths = objective_ui._marker_widths(rows)
    boxes = _marker_boxes(rows, widths)
    assert not boxes[0].colliderect(boxes[1])
    # 普通敌人不能被当作核心。
    non_cores = [n for n in b.graph.nodes if n.alive and n.hostile
                 and not b.is_core_node(n)]
    assert non_cores and all(not any(n is x for x, _ in rows) for n in non_cores)

    # 画上去后只会让核心附近出现像素；空局面不画。
    blank = pygame.Surface((W, H))
    blank.fill((0, 0, 0))
    objective_ui.draw_world(blank, b, 0, 0, 0.0)
    assert _ink_pixels(blank) > 0
    b0 = _battle("l1_01_c1l")
    blank.fill((0, 0, 0))
    objective_ui.draw_world(blank, b0, 0, 0, 0.0)
    assert _ink_pixels(blank) == 0


# ------------------------------------------------------------ 4. SPLITTER 1/2 代
def test_splitter_children_marked_and_compact_labels_do_not_overlap():
    b = _battle("l1_09_c13l")
    b.time = 7.0
    parent = next(n for n in b.graph.nodes if b.is_core_node(n))
    b.apply_damage(parent, 9999)

    st = b.objective_state
    assert b.state == "playing" and st["core_remaining_count"] == 2
    rows = objective_ui.core_marker_models(b, st)
    assert len(rows) == 2 and all(info["split_gen"] == 1 for _n, info in rows)
    assert all("第1代" in objective_ui._core_tag(info) for _n, info in rows)
    widths = objective_ui._marker_widths(rows)
    boxes = _marker_boxes(rows, widths)
    assert not boxes[0].colliderect(boxes[1])  # 两只 1 代不糊在一起

    # 两只 1 代都杀掉 → 4 只 2 代；仍然都要核心标记。
    for child in [n for n, _info in rows]:
        b.apply_damage(child, 9999)
    assert b.state == "playing"
    st = b.objective_state
    assert st["core_remaining_count"] == 4
    rows = objective_ui.core_marker_models(b, st)
    assert len(rows) == 4 and all(info["split_gen"] == 2 for _n, info in rows)
    widths = objective_ui._marker_widths(rows)
    assert all(88 <= width <= 120 for width in widths), widths
    boxes = _marker_boxes(rows, widths)
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert not boxes[i].colliderect(boxes[j]), (i, j, boxes)
    for _n, info in rows:
        assert objective_ui._core_tag(info, compact=True) == "核心·2代"

    # 用真实节点数验证：1→2→4，HUD 主数字也必须正确变化。
    assert objective_ui.core_breakdown(st)[0] == 4
    # 全部击破→目标达成（状态来自体系，不是 UI 看剩余数量猜）。
    for n, _info in rows:
        b.apply_damage(n, 9999)
    assert b.state == "clear" and b.objective_state["status"] == "won"
    assert objective_ui.core_marker_models(b) == []
    won = objective_ui.outcome_model(b.objective_state)
    assert won and won["kind"] == "won" and "核心击破" in won["detail"]
    assert "目标达成" in won["detail"]


# ------------------------------------------------------------ 5. 成败反馈文案
def test_outcome_banner_timeout_and_core_win():
    renderer = BattleRenderer()
    screen = pygame.Surface((W, H))

    # TIMED_CLEAR 超时：TIME OUT + 清晰原因，而不是 SEGFAULT。
    b = _battle("l1_04_c5u")
    b.time = 44.95
    b.update(0.1, _input())
    st = b.objective_state
    assert b.state == "dead" and st["status"] == "failed"
    assert st["fail_reason"] == "timeout" and st["timed_out"]
    out = objective_ui.outcome_model(st)
    assert out and out["kind"] == "timeout" and out["title"] == "TIME OUT"
    assert "倒计时归零" in out["detail"]
    seen = _capture_theme_txt(lambda: renderer.draw_banner(screen, b))
    assert "TIME OUT" in seen and any("倒计时归零" in s for s in seen), seen
    assert "SEGFAULT" not in seen

    # TIMED_BREAK_CORE 超时：文案还要报出剩余核心（来自 state）。
    b = _battle("l2_06_c10u")
    b.time = 44.95
    b.update(0.1, _input())
    out = objective_ui.outcome_model(b.objective_state)
    assert out and out["kind"] == "timeout"
    assert "核心剩余 1" in out["detail"], out

    # BREAK_CORE 击破：ROOM CLEARED 下方给明确“目标达成”文案。
    b = _battle("l1_07_c10l")
    core = next(n for n in b.graph.nodes if b.is_core_node(n))
    b.apply_damage(core, 9999)
    b.update(0.01, _input())
    assert b.state == "clear" and b.objective_state["status"] == "won"
    out = objective_ui.outcome_model(b.objective_state)
    assert out and out["kind"] == "won"
    assert "核心击破" in out["detail"] and "目标达成" in out["detail"]
    seen = _capture_theme_txt(lambda: renderer.draw_banner(screen, b))
    assert "ROOM CLEARED" in seen and any("核心击破" in s for s in seen), seen
    assert "SEGFAULT" not in seen

    # 另外两种胜利用同一只读结果接口。
    st = copy.deepcopy(_battle("l1_04_c5u").objective_state)
    st["status"] = "won"
    ow = objective_ui.outcome_model(st)
    assert ow and "限时清场" in ow["detail"] and "目标达成" in ow["detail"]
    st2 = copy.deepcopy(_battle("l2_07_c12u").objective_state)
    st2["status"] = "won"
    ow2 = objective_ui.outcome_model(st2)
    assert ow2 and "限时核心击破" in ow2["detail"] and "目标达成" in ow2["detail"]

    # ANNIHILATE 不进入目标文案。
    ann = objective_ui.outcome_model(_battle("l1_01_c1l").objective_state)
    assert ann is None


# ------------------------------------------------------------ 6. retry / settlement
def test_retry_and_settlement_show_objective_result():
    # App 超时→重试页：说明“倒计时归零/未完成”，及 state 在过程中被保存。
    app = App(headless=True)
    app.new_run(LEVELS["l1_04_c5u"], [])
    b = app.battle
    b.state = "playing"
    b.intro_t = 0.0
    b.banner_t = 0.0
    b.time = 44.95
    app.update(0.1)
    assert b.state == "dead" and app.state == "battle"
    app.update(1.7)
    assert app.state == "retry" and app.death_reason == "timeout"
    assert app.last_failed_objective
    assert app.last_failed_objective["fail_reason"] == "timeout"
    seen = _capture_app_blit(lambda: app.draw())
    assert any("倒计时归零" in s for s in seen), seen
    assert "SEGFAULT" not in seen

    # 结算页：三种非 ANNIHILATE 模式都附加“目标达成”标记（保留原奖励）。
    run = RunState(level=LEVELS["l1_07_c10l"], deck_keys=[])
    surf = pygame.Surface((W, H))
    for mode, phrase in (
            ("TIMED_CLEAR", "限时清场完成"),
            ("BREAK_CORE", "核心击破完成"),
            ("TIMED_BREAK_CORE", "限时核心击破完成")):
        sd = make_settlement(mode, "battle", 0.0, 0)
        sd["applied"] = {"shards": sd["shards"]}
        seen_s = []
        orig = settlement_scene.blit_text

        def spy(dst, s, *args, **kwargs):
            seen_s.append(str(s))
            return orig(dst, s, *args, **kwargs)

        settlement_scene.blit_text = spy
        try:
            settlement_scene.draw_settlement(
                surf, run, sd, [], [], layer="runtime",
                map_state=None, mouse=(0, 0))
        finally:
            settlement_scene.blit_text = orig
        assert any("目标达成" in s and phrase in s for s in seen_s), (mode, seen_s[-8:])

    # ANNIHILATE 的旧结算文案不动。
    sd = make_settlement("ANNIHILATE", "battle", 0.0, 0)
    sd["applied"] = {"shards": sd["shards"]}
    seen_s = []
    orig = settlement_scene.blit_text

    def spy2(dst, s, *args, **kwargs):
        seen_s.append(str(s))
        return orig(dst, s, *args, **kwargs)

    settlement_scene.blit_text = spy2
    try:
        settlement_scene.draw_settlement(
            surf, run, sd, [], [], layer="runtime", map_state=None, mouse=(0, 0))
    finally:
        settlement_scene.blit_text = orig
    assert not any("目标达成" in s for s in seen_s)


# ------------------------------------------------------------ 7. 全部正式目标关可画
def test_all_formal_objective_modes_render_and_readonly():
    renderer = BattleRenderer()
    surf = pygame.Surface((W, H))
    seen = set()
    for lv in LEVELS_BY_OBJ:
        b = _battle(lv["code"])
        mode = b.objective_state["mode"]
        if mode != "ANNIHILATE":
            b.time = 1.0
        st = copy.deepcopy(b.objective_state)
        renderer.draw(surf, b, (0, 0), 0.016)
        seen.add(mode)
        assert b.objective_state == st, lv["code"]
    assert seen == {"ANNIHILATE", "TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE"}
    print("objective ui render modes:", ",".join(sorted(seen)))
    # 核心带也在实际完整渲染里跑过（非单独函数测试）。
    b = _battle("l1_09_c13l")
    core = next(n for n in b.graph.nodes if b.is_core_node(n))
    b.apply_damage(core, 9999)
    renderer.draw(surf, b, (0, 0), 0.016)
    assert b.objective_state["core_remaining_count"] == 2


def main():
    test_hud_modes_layout_and_annihilate_silent()
    test_time_warning_pulse_and_pause_freeze()
    test_core_markers_lock_shield_and_multi()
    test_splitter_children_marked_and_compact_labels_do_not_overlap()
    test_outcome_banner_timeout_and_core_win()
    test_retry_and_settlement_show_objective_result()
    test_all_formal_objective_modes_render_and_readonly()
    print("OBJECTIVE UI OK")


if __name__ == "__main__":
    main()
