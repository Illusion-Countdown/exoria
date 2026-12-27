# -*- coding: utf-8 -*-
"""Git 地图界面：图例、滚动/缩放、平滑连线、预览与确认流程。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H
from memory_run.content.map_schema import load_map_file
from memory_run.run.mapstate import MapState
from memory_run.ui import map_scene as ms


def make_state(advanced=False):
    data = load_map_file(os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "memory_run", "content", "maps", "layer_runtime.json"))
    state = MapState(data)
    if advanced:
        assert state.arrive("a1")
        assert state.complete()
    return state


def event(kind, **kw):
    return pygame.event.Event(kind, **kw)


def capture_draw(scene, surf, t=0.2):
    seen = []
    orig = ms.blit_text

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return orig(dst, s, *args, **kwargs)

    ms.blit_text = spy
    try:
        scene.draw(surf, t, 0.016)
    finally:
        ms.blit_text = orig
    return seen


def test_legend_and_names():
    labels = {kind: ms.TYPE_META[kind][0] for kind in ms.LEGEND_KINDS}
    assert labels["shop"] == "商店", labels
    assert labels["event"] == "事件", labels
    assert labels["guardian"] == "层守卫", labels
    assert labels["boss"] == "区 BOSS", labels
    assert "punishment" not in ms.LEGEND_KINDS
    assert ms.commit_display_name({"id": "b1", "type": "battle"}) == "feat（b1）"
    assert ms.commit_display_name({"id": "d4", "type": "boss"}) == "merge（d4）"
    assert ms.commit_display_name({"id": "g00", "type": "guardian"}) == "release（g00）"
    assert ms.commit_display_name(
        {"id": "x", "type": "battle", "name": "深潜"}) == "feat（深潜）"
    assert ms.commit_display_name(
        {"id": "x", "type": "battle", "name": "feat（已有）"}) == "feat（已有）"


def test_scroll_zoom_and_drag():
    state = make_state()
    scene = ms.MapScene(state)
    view = scene._view_rect()
    inside = sum(1 for cid in state.commits
                 if view.collidepoint(scene._node_screen(cid)))
    assert 0 < inside < len(state.commits), (inside, len(state.commits))

    scene._zoom_at((view.centerx, view.centery), 30)
    assert scene.zoom == ms.MAX_ZOOM
    scene._zoom_at((view.centerx, view.centery), -100)
    assert scene.zoom == ms.MIN_ZOOM

    # 找一个地图内的空白点，拖动平移。
    scene = ms.MapScene(state)
    empty = None
    for y in range(view.y + 40, view.bottom - 40, 55):
        for x in range(view.x + 40, view.right - 40, 55):
            if scene._node_at((x, y)) is None:
                empty = (x, y)
                break
        if empty:
            break
    assert empty is not None
    before = tuple(scene.cam)
    scene.handle(event(pygame.MOUSEBUTTONDOWN, button=1, pos=empty))
    scene.handle(event(pygame.MOUSEMOTION, pos=(empty[0] + 70, empty[1] + 44),
                       buttons=(1, 0, 0)))
    scene.handle(event(pygame.MOUSEBUTTONUP, button=1,
                       pos=(empty[0] + 70, empty[1] + 44)))
    assert tuple(scene.cam) != before


def test_click_previews_then_confirm_enters():
    state = make_state()
    calls = []
    scene = ms.MapScene(
        state,
        enter_fn=lambda cid: calls.append(("enter", cid)) or True,
        merge_fn=lambda cid: calls.append(("merge", cid)) or True,
        revert_fn=lambda cid: calls.append(("revert", cid)) or True,
    )
    surf = pygame.Surface((W, H))
    scene._focus_on("b1", ahead=0)
    scene.draw(surf, 0.2, 0.016)
    pos = tuple(int(v) for v in scene._node_screen("b1"))
    assert scene._view_rect().collidepoint(pos)
    assert scene._node_at(pos) == "b1"
    scene.handle(event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    assert scene.selected == "b1"
    assert calls == []
    scene.draw(surf, 0.2, 0.016)
    assert "enter" in scene._action_rects
    button = scene._action_rects["enter"].center
    scene.handle(event(pygame.MOUSEBUTTONDOWN, button=1, pos=button))
    assert calls == [("enter", "b1")], calls


def test_hover_bar_and_curves_and_labels():
    state = make_state()
    scene = ms.MapScene(state)
    surf = pygame.Surface((W, H))
    x, y = scene._node_screen("b1")
    rect, title, suffix, _col, summary_lines = scene._tooltip_metrics(
        "b1", x, y, scene._node_radius("b1"))
    assert title == "自定义关卡 04 · 三角引用", title
    assert "战斗" in suffix, suffix
    assert rect.height > 42 and rect.width > 42 * 3
    summary = "".join(summary_lines)
    assert "三条边转一圈" in summary, summary
    scene.hover = "b1"
    seen = capture_draw(scene, surf)
    assert title in seen, seen
    assert any("三条边转一圈" in text for text in seen), seen
    assert "feat（b1）" in seen, seen
    assert "init（c00）" in seen, seen
    assert "merge（d4）" in seen, seen
    pts = scene._edge_curve("c00", "a1", "path")
    assert len(pts) >= 20
    ax, ay = pts[0]
    bx, by = pts[-1]
    px, py = pts[len(pts) // 3]
    cross = abs((bx - ax) * (py - ay) - (by - ay) * (px - ax))
    assert cross > 1, cross
    assert ms.NODE_R <= 28


def test_preview_content_names_and_summaries():
    state = make_state()
    event = ms.node_preview_info(state.commits["b2"])
    assert event["title"] == "只读页的背面", event
    assert "只读内存" in event["summary"], event
    assert any("选项" in name for name, _value in event["facts"]), event
    assert any("代价" in name for name, _value in event["facts"]), event

    reward = ms.node_preview_info(state.commits["a2"])
    if state.commits["a2"]["reward"] == "reward_backup":
        assert reward["title"] == "备份", reward
        assert "纯收益" in reward["summary"] and "生命上限 +8" in reward["summary"]
    else:
        assert reward["title"] == "均衡矩阵 · 全域整备", reward
        assert "4 选 2" in reward["summary"] and "生命上限" in reward["summary"]
        assert ("档位", "第 1 段") in reward["facts"]
        ring = ms.node_preview_info(dict(type="reward", reward="reward_star_ring_workshop@2"))
        assert "含插件回收" in ring["summary"] and "纯收益" not in ring["summary"]

    battle = ms.node_preview_info(state.commits["b1"])
    assert battle["title"] == "自定义关卡 04 · 三角引用", battle
    assert "三条边转一圈" in battle["summary"], battle
    assert ("关卡", "custom_04") in battle["facts"]

    boss = ms.node_preview_info(state.commits["d4"])
    assert boss["title"] == "自定义关卡 01 · 回收核心三塔", boss
    guardian = ms.node_preview_info(state.commits["g00"])
    assert guardian["title"] == "第一层守卫 · ！？极其猫？！", guardian
    assert ("关卡", "twin_cat_guardian") in guardian["facts"], guardian
    assert ms.node_preview_info(state.commits["c00"])["title"] == "起点"
    placeholder = ms.node_preview_info(state.commits["a3"])
    assert "占位" in placeholder["title"] and "暂未开放" in placeholder["summary"]

    scene = ms.MapScene(state)
    scene.selected = "b2"
    surf = pygame.Surface((W, H))
    seen = capture_draw(scene, surf)
    assert "只读页的背面" in seen, seen
    assert any("只读内存" in text for text in seen), seen
    assert "EV_READONLY_BACKSIDE" not in seen, "右侧预览不应再只显示原始事件 id"


def test_merge_verify_and_revert_from_preview():
    state = make_state(advanced=True)
    calls = []
    scene = ms.MapScene(
        state,
        enter_fn=lambda cid: calls.append(("enter", cid)) or True,
        merge_fn=lambda cid: (calls.append(("merge", cid)),
                              state.merge(cid))[1],
        revert_fn=lambda cid: (calls.append(("revert", cid)),
                               state.revert(cid))[1],
    )
    surf = pygame.Surface((W, H))
    assert scene._preview_actions("b2")[0][0] == "merge"
    scene.selected = "b2"
    scene._focus_on("b2", ahead=0)
    scene.draw(surf, 0.2, 0.016)
    assert "merge" in scene._action_rects
    scene.handle(event(pygame.MOUSEBUTTONDOWN, button=1,
                       pos=scene._action_rects["merge"].center))
    assert state.created_links, state.created_links
    assert calls[-1][0] == "merge"
    assert scene._is_verified("b2")
    scene.draw(surf, 0.2, 0.016)
    assert "revert" not in scene._action_rects
    assert "enter" in scene._action_rects
    assert any("verified" in text for text in capture_draw(scene, surf))

    scene.selected = "c00"
    scene._focus_on("c00", ahead=0)
    scene.draw(surf, 0.2, 0.016)
    assert "revert" in scene._action_rects
    scene.handle(event(pygame.MOUSEBUTTONDOWN, button=1,
                       pos=scene._action_rects["revert"].center))
    assert state.head == "c00"
    assert scene.selected == "c00"


def main():
    test_legend_and_names()
    test_scroll_zoom_and_drag()
    test_click_previews_then_confirm_enters()
    test_hover_bar_and_curves_and_labels()
    test_preview_content_names_and_summaries()
    test_merge_verify_and_revert_from_preview()
    print("MAP SCENE OK")


if __name__ == "__main__":
    main()
