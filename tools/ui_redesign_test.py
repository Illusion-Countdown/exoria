# -*- coding: utf-8 -*-
"""主界面/仓库改版：斜向主地图、可收放面板、左下整备入口、Chibi 仓库基本交互。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.map_redesign import MapSceneRedesign  # noqa: E402
from memory_run.ui.warehouse import WarehouseScene  # noqa: E402


def click(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))


def release(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))


def main():
    app = App(fullscreen=False, headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    app.run.shards = 30
    app.update(0.05)
    app.draw()
    scene = app.map_scene
    assert isinstance(scene, MapSceneRedesign)
    assert "map_prep" in app.ui
    prep = app.ui["map_prep"]
    assert prep.x < app.W if hasattr(app, "W") else prep.x < 400
    assert prep.centery > 1150, "整备按钮应贴在地图左下角"
    # 斜向带状布局：起点在左下、守卫在右上
    sx, sy = scene._node_screen(scene.map.start)
    gx, gy = scene._node_screen(scene.map.guardian)
    assert sx < gx and sy > gy, (sx, sy, gx, gy)
    # 地图不是锁死在当前视野：世界画布大于视口，可中键/空白拖动到右侧终点；
    # HEAD 在左侧黄金区可见，拖动后 pan 保留，不随节点选择/HEAD 重置。
    start0 = scene._node_screen(scene.map.start)
    end0 = scene._node_screen(scene.map.guardian)
    assert scene._view_rect().collidepoint(start0)
    assert not scene._view_rect().collidepoint(end0), "初始应聚焦 HEAD 一侧，终点靠拖动查看"
    pan0 = scene.pan_x
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=2, pos=(1100, 800)))
    scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(250, 800), rel=(-850, 0)))
    scene.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=2, pos=(250, 800)))
    assert scene.pan_x < pan0 - 300
    app.draw()
    end1 = scene._node_screen(scene.map.guardian)
    assert scene._view_rect().collidepoint(end1), "向左拖图后应能看到终点"
    # F 聚焦 HEAD，地图回到起点可见；拖动状态不改变地图节点数据
    scene.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f))
    app.draw()
    assert scene._view_rect().collidepoint(scene._node_screen(scene.map.start))

    # 左面板展开 -> 以浮层形式打开，不挤压地图区域；整备入口自动避让不被左面板盖住
    view_before = scene._view_rect().copy()
    node_before = scene._node_screen(scene.map.start)
    click(app, scene._left_tab_rect().center)
    assert scene.left_open
    app.draw()
    assert scene._view_rect() == view_before, "左面板展开不应挤压地图视口"
    assert scene._node_screen(scene.map.start) == node_before, "左面板展开不应挤偏节点"
    assert app.ui["map_prep"].x > 522
    # 右面板展开 -> 以浮层形式打开，地图区域依然保持完整不挤压
    click(app, scene._right_tab_rect().center)
    assert scene.right_open
    app.draw()
    assert scene._view_rect() == view_before, "右面板展开不应挤压地图视口"
    assert scene._node_screen(scene.map.start) == node_before, "右面板展开不应挤偏节点"
    assert app.ui["map_prep"].right < 1938
    # 收/展之后仍可点节点展开事件
    click(app, scene._left_close_rect().center)
    click(app, scene._right_close_rect().center)
    assert not scene.left_open and not scene.right_open
    app.draw()
    reachable = list(scene.map.reachable())
    assert reachable
    cid = reachable[0]
    pos = tuple(int(round(v)) for v in scene._node_screen(cid))
    click(app, pos)
    assert scene.selected == cid and scene.right_open
    app.draw()
    assert "enter" in scene._action_rects

    # 点地图左下角整备 -> 仓库页面（正式地图上下文）
    click(app, app.ui["map_prep"].center)
    assert app.state == "deck" and isinstance(app.editor, WarehouseScene)
    app.update(0.05)
    app.draw()
    wh = app.editor
    assert {"start", "back", "repair", "merge"} <= set(wh.buttons)
    assert wh.buttons["start"].x >= wh._char_rect.x and wh.buttons["repair"].bottom < wh.buttons["start"].top
    assert not wh.buttons["repair"].colliderect(wh.buttons["merge"])
    # 按住卡牌时按 R：实际旋转 90°（占格宽高互换），右键可取消持牌
    app.draw()
    asym_rect, asym_card = next(
        (r, c) for r, c in wh._grid_card_rects
        if c.shape[0] != c.shape[1])
    rot0, shape0 = int(asym_card.rot), asym_card.shape
    click(app, asym_rect.center)
    assert wh.held is asym_card
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert int(asym_card.rot) == (rot0 + 1) % 2
    assert asym_card.shape == (shape0[1], shape0[0])
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3,
                                        pos=asym_rect.center))
    assert wh.held is None
    # 仓库卡拖入内存网格
    run = app.run
    card = run.deck.add("HEAL")
    run.deck.grid.remove(card)
    if card not in run.deck.vault:
        run.deck.vault.append(card)
    wh.selected_uid = None
    app.draw()
    slot = next((r for r, c in wh._vault_slots if c is card), None)
    assert slot is not None
    click(app, slot.center)
    assert wh.held is card
    free = run.deck.grid.free_cells()
    assert free
    rr, cc = free[0]
    x = wh._grid_origin[0] + cc * (wh._grid_cell + wh._grid_gap) + wh._grid_cell // 2
    y = wh._grid_origin[1] + rr * (wh._grid_cell + wh._grid_gap) + wh._grid_cell // 2
    release(app, (x, y))
    assert card not in run.deck.vault and card.anchor is not None
    # 修坏死格：扣碎片、减少坏死格
    run.add_dead_cells(1)
    dead0 = len(run.deck.grid.dead)
    run.shards = 5
    app.draw()
    click(app, wh.buttons["repair"].center)
    assert len(run.deck.grid.dead) == dead0 - 1 and run.shards == 3
    # 返回地图
    app.draw()
    click(app, wh.buttons["start"].center)
    assert app.state == "map" and app.battle is None
    print("UI REDESIGN OK")
    pygame.quit()


if __name__ == "__main__":
    main()
