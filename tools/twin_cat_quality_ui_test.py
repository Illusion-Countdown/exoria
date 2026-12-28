# -*- coding: utf-8 -*-
"""#346 极其猫战：QUAL 联动、画质污染徽标、安全区、引力与低画质氛围。"""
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
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import twin_cat_art  # noqa: E402
from memory_run.ui import theme as T  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402

LEVEL = {lv["code"]: lv for lv in load_levels()}["twin_cat_demo"]
BW = 896
BX = W // 2 - BW // 2


def make_battle():
    b = create_battle(RunState(level=LEVEL, deck_keys=[], seed=1))
    b.state = "playing"
    b.intro_t = 0.0
    b.banner_t = 0.0
    b.twin_state.entry_delay_t = 999.0
    b.twin_state.synergy_cd = 999.0
    return b


def capture_names():
    seen = []

    class Cap:
        def __enter__(self):
            self.orig = twin_cat_art.blit_text

            def spy(dst, s, *args, **kwargs):
                seen.append(str(s))
                return self.orig(dst, s, *args, **kwargs)

            twin_cat_art.blit_text = spy
            return seen

        def __exit__(self, *exc):
            twin_cat_art.blit_text = self.orig

    return Cap()


def hud_labels(b):
    screen = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_names() as seen:
        twin_cat_art.draw_hud(screen, b, BX, BW)
    return "\n".join(seen)


def draw_top_capture(b):
    screen = pygame.Surface((W, H))
    calls = []
    orig = T.seg_bar

    def spy(dst, x, y, w, frac, color, *args, **kwargs):
        calls.append((x, y, color))
        return orig(dst, x, y, w, frac, color, *args, **kwargs)

    T.seg_bar = spy
    try:
        BattleRenderer().draw_top(screen, b)
    finally:
        T.seg_bar = orig
    return {(x, y): color for x, y, color in calls}


def test_dynamic_badges_and_colors():
    b = make_battle()
    st = b.twin_state
    parts = twin_cat_art.hud_status_parts(st)
    text = "".join(t for t, _ in parts)
    assert "flash 护航 ×0.45" in text, text
    assert "画质污染" not in text and "画质净化" not in text
    assert "过拟合亢奋" not in text and "画质 -20" not in text

    st.praise_penalty = 44.0
    parts = twin_cat_art.hud_status_parts(st)
    text = "".join(t for t, _ in parts)
    assert "画质污染 -44（剪 pro 链净化）" in text, text
    assert any(c == twin_cat_art.PRAISE_PINK for t, c in parts
               if "画质污染" in t), parts
    assert "画质 -20" not in text

    st.praise_penalty = 0.0
    st.quality_immune_t = 2.7
    parts = twin_cat_art.hud_status_parts(st)
    text = "".join(t for t, _ in parts)
    assert "画质净化 2.7s" in text, text
    assert any(c == twin_cat_art.SAFE_GREEN for t, c in parts
               if "画质净化" in t), parts
    assert "画质污染" not in text

    st.quality_immune_t = 0.0
    st.rage_tier = 2
    parts = twin_cat_art.hud_status_parts(st)
    text = "".join(t for t, _ in parts)
    assert "过拟合亢奋" in text, text
    assert any(c == twin_cat_art.WARNING_RED for t, c in parts
               if "过拟合亢奋" in t), parts

    # 实际 draw_hud 也把这些动态徽标画出来（非仅纯函数）。
    st.praise_penalty = 22.0
    st.quality_immune_t = 1.4
    joined = hud_labels(b)
    assert "画质污染 -22（剪 pro 链净化）" in joined, joined
    assert "画质净化 1.4s" in joined, joined
    assert "过拟合亢奋" in joined and "flash 护航 ×0.45" in joined, joined


def test_quality_border_hatch_and_crash_flash():
    b = make_battle()
    st = b.twin_state
    st.praise_penalty = 44.0
    st.praise_t = 2.0
    b.twin_praise_penalty = 44.0
    b.twin_praise_t = 2.0
    assert abs(b.quality() - 56.0) < 0.01, b.quality()

    # draw_top 会把 QUAL 的污染段交给我们画斜线（56%→100%），不是旧固定文案。
    screen = pygame.Surface((W, H))
    r = BattleRenderer()
    seen_rects = []
    orig = twin_cat_art._hatch_rect

    def spy_hatch(dst, rect, *args, **kwargs):
        seen_rects.append(pygame.Rect(rect))
        return orig(dst, rect, *args, **kwargs)

    twin_cat_art._hatch_rect = spy_hatch
    try:
        r.draw_top(screen, b)
    finally:
        twin_cat_art._hatch_rect = orig
    assert seen_rects, "QUAL 污染段未画斜线"
    seg = seen_rects[0]
    assert 2170 < seg.x < 2394 and seg.x + seg.w == 2394, seg
    assert abs(seg.w - round(224 * 0.44)) <= 1, seg
    # 外框在 QUAL 条之外也真的画出像素（右上删除重复 WORK 后，QUAL 位于 y=56，上缘外框 y=52）。
    border = screen.get_at((2200, 52))
    assert border[:3] != (0, 0, 0), border

    # crash_t >= 0.8：HP（y=14）和 QUAL（y=56）的 seg 颜色相同（同步红闪）。
    b2 = make_battle()
    before = draw_top_capture(b2)
    assert before[(2170, 14)] != before[(2170, 56)], before
    b2.crash_t = 0.9
    b2.time = math.pi / 22.0  # sin=1 → 红闪最亮相位
    crash = draw_top_capture(b2)
    assert crash[(2170, 14)] == crash[(2170, 56)], crash
    b2.time = 0.0
    outro = draw_top_capture(b2)
    assert outro[(2170, 14)] == outro[(2170, 56)], outro
    assert crash[(2170, 56)] != outro[(2170, 56)], "红闪应随时间脉动"


def test_rage_floor_and_low_quality_vignette():
    b = make_battle()
    st = b.twin_state
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    twin_cat_art._draw_rage_floor(surf, st, 0, 0, 0.33)
    assert pygame.mask.from_surface(surf).count() == 0
    st.rage_tier = 1
    twin_cat_art._draw_rage_floor(surf, st, 0, 0, 0.33)
    n1 = pygame.mask.from_surface(surf).count()
    assert n1 > 0
    # 第二档更亮/更粗，不能仍停在同一个档位。
    surf.fill((0, 0, 0, 0))
    st.rage_tier = 2
    twin_cat_art._draw_rage_floor(surf, st, 0, 0, 0.33)
    assert pygame.mask.from_surface(surf).count() != n1

    # Vignette only touches the outer edge; center remains pixel-identical.
    b = make_battle()
    st = b.twin_state
    screen = pygame.Surface((W, H))
    screen.fill((50, 50, 50))
    twin_cat_art.draw_screen_fx(screen, b, 0.2)
    assert screen.get_at((W // 2, H // 2))[:3] == (50, 50, 50)
    assert screen.get_at((3, 3))[:3] == (50, 50, 50), "高画质不应画边缘暗角"

    st.praise_penalty = 66.0
    st.praise_t = 2.0
    b.twin_praise_penalty = 66.0
    b.twin_praise_t = 2.0
    assert b.quality() < 50.0
    twin_cat_art.draw_screen_fx(screen, b, 0.2)
    assert screen.get_at((W // 2, H // 2))[:3] == (50, 50, 50), "中心不能被暗角遮挡"
    assert screen.get_at((0, 0))[:3] != (50, 50, 50)
    assert screen.get_at((W - 1, 0))[:3] != (50, 50, 50)

    # Even full quality gets red/purple edge warning while crash_t is wound.
    b2 = make_battle()
    b2.crash_t = 1.0
    screen.fill((50, 50, 50))
    twin_cat_art.draw_screen_fx(screen, b2, 0.2)
    assert screen.get_at((W // 2, H // 2))[:3] == (50, 50, 50)
    assert screen.get_at((0, 0))[:3] != (50, 50, 50)


def test_collapse_safe_zone_prompt_and_pull():
    b = make_battle()
    st = b.twin_state
    # 真实字段布局由 A 侧给：起点安全区半径随 collapse 状态出现。
    assert b._twin_start_collapse()
    assert st.collapse_active and st.collapse_r > 0.0
    st.collapse_phase = "active"
    st.collapse_t = 2.8
    st.collapse_total_t = 3.5
    st.pull_active = True
    # 站在圈外（把玩家放在安全区左侧外），应出引导提示。
    b.player_node.x = max(8.0, st.collapse_x - st.collapse_r - 120.0)
    b.player_node.y = st.collapse_y
    st.collapse_in_safe = False

    screen = pygame.Surface((W, H))
    screen.fill((50, 50, 50))
    with capture_names() as seen:
        twin_cat_art.draw_screen_fx(screen, b, 0.2)
    text = "\n".join(seen)
    assert "进入安全区 / 剪 pro 链打断" in text, text
    assert screen.get_at((W // 2, H // 2))[:3] != (50, 50, 50)

    # 圈内：同一条健康字段为 true 时不再催玩家进圈，但仍保留安全区表现。
    b.player_node.x, b.player_node.y = st.collapse_x, st.collapse_y
    st.collapse_in_safe = True
    with capture_names() as seen_in:
        twin_cat_art.draw_screen_fx(screen, b, 0.2)
    assert "进入安全区 / 剪 pro 链打断" not in "\n".join(seen_in)

    # pull_active 与关闭时画面有可测差异（移动虚线），且不改 A 状态。
    main_before = (b.player_node.x, b.player_node.y)
    pull_before = st.pull_active
    st.pull_active = False
    s0 = pygame.Surface((W, H))
    s0.fill((50, 50, 50))
    twin_cat_art.draw_screen_fx(s0, b, 0.2)
    st.pull_active = True
    s1 = pygame.Surface((W, H))
    s1.fill((50, 50, 50))
    twin_cat_art.draw_screen_fx(s1, b, 0.2)
    assert pygame.image.tobytes(s0, "RGB") != pygame.image.tobytes(s1, "RGB")
    assert (b.player_node.x, b.player_node.y) == main_before
    assert st.pull_active == pull_before

    # 非 collapse 状态维持原画面（不抢跑/不画假预警）。
    b2 = make_battle()
    s2 = pygame.Surface((W, H))
    s2.fill((50, 50, 50))
    before = pygame.image.tobytes(s2, "RGB")
    twin_cat_art.draw_screen_fx(s2, b2, 0.2)
    assert pygame.image.tobytes(s2, "RGB") == before


def main():
    test_dynamic_badges_and_colors()
    test_quality_border_hatch_and_crash_flash()
    test_rage_floor_and_low_quality_vignette()
    test_collapse_safe_zone_prompt_and_pull()
    print("TWIN CAT QUALITY UI OK")


if __name__ == "__main__":
    main()
    pygame.quit()
