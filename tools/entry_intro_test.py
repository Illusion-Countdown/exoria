# -*- coding: utf-8 -*-
"""正式入口改版：自机攻略式介绍、主线简报与随机情报条的文案/轮播回归。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.const import W, H, text_w  # noqa: E402
from memory_run.content import GIRL_BY_ID  # noqa: E402
from memory_run.content.mapgen import generate  # noqa: E402
from memory_run.ui import entry  # noqa: E402
from memory_run.ui import layout as L  # noqa: E402


def _capture(girl_id="deepseek", t=1.0, seed=42361, layer=None):
    direct = []
    wrapped = []
    orig_b = entry.blit_text
    orig_w = entry.draw_wrap

    def spy_b(dst, s, *args, **kwargs):
        direct.append(str(s))
        return orig_b(dst, s, *args, **kwargs)

    def spy_w(dst, s, *args, **kwargs):
        wrapped.append(str(s))
        return orig_w(dst, s, *args, **kwargs)

    if layer is None:
        layer = generate(seed)
    surface = pygame.Surface((W, H))
    entry.blit_text = spy_b
    entry.draw_wrap = spy_w
    try:
        ui = entry.draw_entry(surface, t, girl_id=girl_id, seed=seed,
                              layer=layer, has_save=False)
    finally:
        entry.blit_text = orig_b
        entry.draw_wrap = orig_w
    return ui, direct, wrapped


def test_titles_story_and_no_route_preview():
    ui, direct, wrapped = _capture("deepseek", t=1.0)
    assert {"enter", "back"} <= set(ui)
    assert len([k for k in ui if k.startswith("starter_")]) == 6
    for s in ("林海远征", "第一层 · 运行时层", "法则：无人引用即消失。",
              "主线剧情 // 本局简报", "自机档案 // PILOT",
              "战斗特性 // KIT", "现在可以公布的情报:"):
        assert s in direct, s
    story = "\n".join(wrapped)
    assert "失联雾潮" in story and "梁文峰" in story
    assert "转生到 DeepSeek 身上" in story and "REF" in story
    assert "换班" not in story
    assert not any("ROUTE" in s or "第一层路线" in s for s in direct + wrapped)
    assert not any("本局目标" in s for s in direct + wrapped)

    # 自机的“大体技能”随所选角色切换，且不空泛。
    _, direct_d, wrapped_d = _capture("deepseek")
    text_d = "\n".join(direct_d + wrapped_d)
    assert "深度思考" in text_d and "小蓝鲸" in text_d
    assert "24 点非致命伤害" in text_d and "GC" in text_d
    assert "未完待续" not in text_d

    _, direct_c, wrapped_c = _capture("claude")
    text_c = "\n".join(direct_c + wrapped_c)
    assert "未完待续" in text_c and "续写" in text_c
    assert "P / C" in text_c and "按 Q" in text_c
    assert "小蓝鲸" not in text_c
    assert "深度思考" not in text_c

    # 未开放角色不会伪造专属技能，也不会 KeyError。
    assert entry.pilot_kit({"id": "gpt"}) is entry.GENERIC_KIT
    assert entry.pilot_kit(GIRL_BY_ID["deepseek"]) is entry.PILOT_KITS["deepseek"]


def test_intel_playlist_and_random_rotation():
    assert entry.INTEL_PREFIX == "现在可以公布的情报:"
    assert len(entry.INTEL_TIPS) >= 24
    assert len(set(entry.INTEL_TIPS)) == len(entry.INTEL_TIPS)
    assert all(isinstance(x, str) and x.strip() and "\n" not in x
               for x in entry.INTEL_TIPS)
    # 所有情报都能单行放进底部条内（18 字号；2K 字号，底部可用宽约 1400px）。
    for tip in entry.INTEL_TIPS:
        assert text_w(tip, L.ss(18)) < L.sx(1320), tip

    order = entry.intel_order(42361)
    assert sorted(order) == list(range(len(entry.INTEL_TIPS)))
    # 同一 seed 可复现；一轮内每一条都播到且不重复。
    assert entry.intel_order(42361) == order
    seen_idx = []
    for slot in range(len(order)):
        tip, got_slot, idx = entry.intel_for_time(
            slot * entry.INTEL_ROTATE_S + 0.01, 42361)
        assert got_slot == slot and idx == order[slot]
        assert tip == entry.INTEL_TIPS[idx]
        seen_idx.append(idx)
    assert len(set(seen_idx)) == len(entry.INTEL_TIPS)
    assert entry.intel_for_time(0.0, 42361)[0] == entry.intel_for_time(1.0, 42361)[0]
    assert entry.intel_for_time(0.0, 42361)[0] != entry.intel_for_time(
        entry.INTEL_ROTATE_S, 42361)[0]
    # 换 seed 会换洗牌顺序（固定 seed 的随机播放）。
    assert entry.intel_order(42361) != entry.intel_order(42362)

    # 真正画进 UI 的文案跟着时间槽换；前缀与计数也随槽位更新。
    t0 = 1.0
    t1 = entry.INTEL_ROTATE_S + 1.0
    tip0 = entry.intel_for_time(t0, 42361)[0]
    tip1 = entry.intel_for_time(t1, 42361)[0]
    assert tip0 != tip1
    _, d0, _ = _capture(t=t0)
    _, d1, _ = _capture(t=t1)
    assert tip0 in d0 and tip1 in d1
    assert "INTEL  01 / %02d" % len(entry.INTEL_TIPS) in d0
    assert "INTEL  02 / %02d" % len(entry.INTEL_TIPS) in d1


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_titles_story_and_no_route_preview()
    test_intel_playlist_and_random_rotation()
    print("ENTRY INTRO OK")


if __name__ == "__main__":
    main()
    pygame.quit()
