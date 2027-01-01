"""Shared, read-only interaction feedback. The scene still owns hit testing."""
from dataclasses import dataclass
from functools import lru_cache
import pygame as pg

from memory_run.const import W

CYAN = (93, 232, 255)
MINT = (96, 255, 199)
GOLD = (255, 204, 101)
CORAL = (255, 108, 126)
INK = (6, 17, 33)
WHITE = (245, 254, 255)


@dataclass
class Focus:
    rect: object = None
    kind: str = "idle"
    color: tuple = CYAN
    reason: str = ""


def blocked(rect, reason):
    return Focus(rect, "disabled", CORAL, reason)


def controls(ui):
    if not isinstance(ui, dict):
        return
    for key, rect in ui.items():
        if key in ("_disabled", "list", "panel", "selected", "picker_page", "body", "viewport"):
            continue
        if isinstance(rect, pg.Rect):
            yield key, rect
        elif isinstance(rect, dict):
            for r in rect.values():
                if isinstance(r, pg.Rect):
                    yield key, r
        elif isinstance(rect, (tuple, list)):
            for r in rect:
                if isinstance(r, (tuple, list)) and len(r) == 2:
                    r = r[1]
                if isinstance(r, pg.Rect):
                    yield key, r


def map_focus(scene, pos):
    if not hasattr(scene, "_left_tab_rect"):
        return Focus()
    if scene.dragging:
        return Focus(None, "drag", MINT)
    for side in ("left", "right"):
        opened = getattr(scene, side + "_open")
        r = getattr(scene, "_" + side + ("_close_rect" if opened else "_tab_rect"))()
        if r.collidepoint(pos):
            return Focus(r, "button")
    for key, r in scene._action_rects.items():
        if r.collidepoint(pos):
            return Focus(r, "primary", GOLD)
    if ((scene.left_open and scene._left_panel_rect.collidepoint(pos)) or
            (scene.right_open and scene._right_panel_rect.collidepoint(pos))):
        return Focus()
    cid = scene._node_at(pos)
    if cid is not None:
        size = 2 * (scene._node_radius(cid) + 10)
        r = pg.Rect(0, 0, size, size)
        r.center = scene._node_screen(cid)
        return Focus(r, "node", MINT)
    return Focus()


def resolve(app, pos):
    state = app.state
    ui = app.ui
    modal = app.guardian_prompt is not None or app.codex_intro is not None
    if not modal and state == "battle" and app.boss_intro.active:
        return Focus(None, "button", GOLD)
    if not modal and (state == "tutorial_stage" or
                      (state == "title" and app.tutorial_phase == "welcome")):
        ui = app.tutorial_ui
        modal = True
    if not modal and app.manual_toast_rect and app.manual_toast_rect.collidepoint(pos):
        return Focus(app.manual_toast_rect, "button")
    if not modal and state == "battle":
        r = getattr(app.renderer, "pause_rect", None)
        if r and r.collidepoint(pos):
            return Focus(r, "button")
        if app.card_press:
            return Focus(None, "drag", MINT)
        for r, _, card in reversed(app.renderer.hand_rects):
            if card and r.collidepoint(pos):
                return Focus(None, "card", GOLD)
        return Focus(None, "aim")
    if state == "deck" and not modal and "back" in ui and ui.get("start") == ui["back"]:
        ui = {k:r for k,r in ui.items() if k != "start"}
    if not modal and state == "deck":
        editor = app.editor
        if any(getattr(editor, attr, None) is not None for attr in ("held", "held_plugin", "held_item")):
            sell = editor._in_edge_sell_zone(pos) if hasattr(editor, "_in_edge_sell_zone") else False
            return Focus(None, "drag", CORAL if sell else MINT)
        for r, card in getattr(editor, "_bus_slots", ()):
            if r.collidepoint(pos):
                return Focus(r, "preview", CYAN)
        for name in ("_grid_card_rects", "_vault_slots", "_plugin_slots",
                     "_vault_plugin_slots", "_item_slots"):
            for r, item, *_ in getattr(editor, name, ()):
                if item is not None and r.collidepoint(pos):
                    return Focus(r, "grab", MINT)
    if not modal:
        for r, reason in getattr(app, "inactive_ui", ()):
            if r.collidepoint(pos):
                return blocked(r, reason)
    if not modal and state == "editor" and app.editor_scene:
        ed = app.editor_scene
        if ed.inventory_open:
            ui = dict(ed._inventory_rects())
        else:
            ui = dict(ed._button_rects(), options=[ed._hotbar_rect(i) for i in range(9)])
    if not modal and isinstance(ui, dict):
        for r, msg in ui.get("_disabled", ()):
            if r.collidepoint(pos):
                return blocked(r, msg)
    for key, r in controls(ui):
        if not r.collidepoint(pos):
            continue
        if key in ("dialogue_next", "box"):
            return Focus(None, "button")
        if not modal and state == "shop" and app.shop_session:
            session = app.shop_session
            if isinstance(key, int):
                item = session.item_at(key)
                if not item:
                    return blocked(r, "已售罄")
                from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT
                m = session.map_state
                if item.get("kind") in ("rewind", "jump"):
                    if m is None:
                        return blocked(r, "仅限远征地图")
                    if (m.merge_left >= MERGE_LIMIT if item["kind"] == "jump"
                            else m.revert_left >= REVERT_LIMIT):
                        return blocked(r, "持有数量已达上限")
                cost = item.get("price", 0)
                if cost > app.run.shards:
                    return blocked(r, "还差 %d 碎片" % (cost-app.run.shards))
                return Focus(r, "card", GOLD)
            if key in ("refresh", "expand_shelf"):
                ok, reason = (session.can_refresh() if key == "refresh"
                              else session.can_expand_shelf())
                if not ok:
                    return blocked(r, reason or "暂不可用")
        if state == "deck" and key == "repair":
            if not app.run.deck.grid.dead:
                return blocked(r, "没有坏死格")
            if app.run.shards < 2:
                return blocked(r, "需要 2 碎片")
        if state == "deck" and key == "merge" and hasattr(app.editor, "mergeable_pairs") and not app.editor.mergeable_pairs():
            return blocked(r, "缺少可合成的同名卡")
        if key in ("giveup", "quit", "exit", "abandon", "restart", "delete"):
            return Focus(r, "danger", CORAL)
        if key in ("back", "title", "menu", "guardian_back", "close", "cancel", "replace_cancel"):
            return Focus(r, "back", (161, 211, 255))
        if key in ("enter", "guardian_challenge", "again", "start", "formal", "confirm", "continue", "retry", "challenge", "resume"):
            return Focus(r, "primary", MINT)
        if key in ("cards", "options", "choices", "merge", "refresh", "expand_shelf"):
            return Focus(r, "card", GOLD)
        return Focus(r, "button")
    if not modal and state == "map" and app.map_scene:
        return map_focus(app.map_scene, pos)
    return Focus()


@lru_cache(64)
def lens(size, color, down):
    w, h = size
    layer = pg.Surface((w+24, h+24), pg.SRCALPHA)
    r = pg.Rect(12, 12, w, h)
    radius = min(15, h//3)
    for inset, alpha in ((20, 10), (12, 22), (6, 46)):
        pg.draw.rect(layer, (*color, alpha), r.inflate(inset, inset), border_radius=radius+inset//2)
    pg.draw.rect(layer, (*color, 60 if down else 24), r, border_radius=radius)
    pg.draw.rect(layer, color, r, 3, border_radius=radius)
    return layer


def _editor_highlight(dst, target, k, down):
    r, c = target.rect, target.color
    if r is None or r.w >= W or min(r.size) < 8:
        return
    if target.kind == "node":
        radius = r.w//2 + round(k*5)
        pg.draw.circle(dst, c, r.center, radius, 2)
        pg.draw.circle(dst, WHITE, r.center, radius-6, 2)
        return
    if down:
        r = r.inflate(-6, -6)
    if r.h < 175 and r.w < 1250:
        dst.blit(lens(r.size, c, down), (r.x-12, r.y-12))
    # Large artwork: keep the center unobstructed and mark only the corners.
    length = min(36, r.h//3, r.w//4)
    d = int(9 - k*6)
    for x, sx in ((r.left-d, 1), (r.right+d, -1)):
        for y, sy in ((r.top-d, 1), (r.bottom+d, -1)):
            pts = [(x, y+sy*length), (x, y+sy*6), (x+sx*6, y), (x+sx*length, y)]
            pg.draw.lines(dst, INK, False, pts, 7)
            pg.draw.lines(dst, c, False, pts, 4)
    if target.kind == "disabled":
        return
    if r.h < 160 and r.w >= 110:
        span = int((r.w-42) * (.24 + .76*k))
        x0 = r.right-21-span if target.kind == "back" else r.x+21
        pg.draw.line(dst, WHITE, (x0,r.bottom-3), (x0+span,r.bottom-3), 3)
    if target.kind in ("primary", "back", "danger"):
        side = -1 if target.kind == "back" else 1
        x = (r.left if side < 0 else r.right) + side * int(24-8*k)
        y = r.centery
        pg.draw.lines(dst, c, False, [(x-9*side,y-12),(x,y),(x-9*side,y+12)], 4)


def highlight(dst, target, k, down):
    """Keep hit boxes still. Only the small control face lifts, never the scene."""
    r, color = target.rect, target.color
    if not r or target.kind in ("idle", "node", "drag") or min(r.size) < 8:
        return
    if r.w > 1250 or r.h > 176:
        return  # large artwork, cards and dialogue have scene-specific feedback
    face = r.clip(dst.get_rect())
    if not face:
        return
    disabled = target.kind == "disabled"
    lift = 0 if down or disabled else round(4 * k)
    if lift:
        dst.blit(dst.subsurface(face).copy(), face.move(0, -lift))
    pg.draw.rect(dst, INK, (face.left + 9, face.bottom - lift, face.width - 18, lift),
                 border_radius=2)
    tint = pg.Surface(face.size, pg.SRCALPHA)
    if disabled:
        color = INK
    alpha = 68 if disabled else (54 if down else round(30 * k))
    pg.draw.rect(tint, (*color, alpha), tint.get_rect(), border_radius=min(14, face.h // 4))
    dst.blit(tint, face.move(0, -lift), special_flags=pg.BLEND_ALPHA_SDL2)


def cursor(dst, pos, target, down=False):
    x, y = pos
    c = target.color
    if target.kind == "aim":
        for dx, dy in ((0,1),(0,-1),(1,0),(-1,0)):
            for color, width in ((INK,5),(WHITE,2)):
                pg.draw.line(dst,color,(x+dx*9,y+dy*9),(x+dx*19,y+dy*19),width)
        pg.draw.circle(dst, c, pos, 3)
        return
    if target.kind == "drag":
        for dx, dy in ((0,1),(0,-1),(1,0),(-1,0)):
            pg.draw.polygon(dst,c,[(x+dx*21,y+dy*21),(x+dx*9+dy*6,y+dy*9+dx*6),
                                    (x+dx*9-dy*6,y+dy*9-dx*6)])
        pg.draw.circle(dst,WHITE,pos,5,2)
        return
    if target.kind == "disabled":
        pg.draw.circle(dst, INK, pos, 16)
        pg.draw.circle(dst, c, pos, 14, 4)
        pg.draw.line(dst, c, (x-9,y-9),(x+9,y+9),4)
        if target.reason:
            from memory_run.const import text
            msg = text(target.reason, 22, WHITE, True)
            box = msg.get_rect().inflate(36, 22)
            if target.rect is not None:
                box.midbottom = (target.rect.centerx, target.rect.top-14)
                if box.top < 8:
                    box.top = target.rect.bottom + 14
            else:
                box.topleft = x+25, y+24
            box.clamp_ip(dst.get_rect().inflate(-24,-24))
            pg.draw.rect(dst, INK, box, border_radius=10)
            pg.draw.rect(dst, c, box, 2, border_radius=10)
            dst.blit(msg, msg.get_rect(center=box.center))
        return
    hot = target.kind != "idle"
    pts = [(x,y),(x+11,y+35),(x+17,y+20),(x+33,y+15)]
    pg.draw.polygon(dst, c if hot else WHITE, pts)
    pg.draw.polygon(dst, INK, pts, 2)
    pg.draw.polygon(dst, INK, [(x+6,y+7),(x+13,y+23),(x+15,y+15)])
    if hot:
        pg.draw.circle(dst, INK, (x+27,y+29), 8)
        pg.draw.circle(dst, c, (x+27,y+29), 6, 0 if down else 3)


def draw(app):
    pos = app._mouse_pos()
    if app.headless or app.state == "boot" or not pg.mouse.get_focused() or not app.screen.get_rect().collidepoint(pos):
        if getattr(app, "_pointer_hidden", False):
            pg.mouse.set_visible(True)
            app._pointer_hidden = False
        return
    target = resolve(app, pos)
    app._focus_display = target
    down = pg.mouse.get_pressed()[0]
    now = pg.time.get_ticks()
    # The cover moves with parallax. Track the object, not its animated pixels.
    key = None
    if app.state == "title" and target.rect is not None:
        key = next((name for name, rect in controls(app.ui) if rect is target.rect), None)
    sig = (app.state, target.kind, key if key is not None else
           (tuple(target.rect) if target.rect else None))
    if target.kind == "node":
        sig = (app.state, target.kind, app.map_scene._node_at(pos))
    if sig != getattr(app, "_pointer_sig", None):
        app._pointer_sig = sig
        app._pointer_start = now
        if key is not None:
            app._cover_anchor = target.rect.copy()
    k = 1 - max(0, 1 - (now-app._pointer_start)/140)**3
    # Keep click testing live. Flying objects already have their own glow and label.
    if app.state in ("level", "editor"):
        _editor_highlight(app.screen, target, k, down)
    elif key is None:
        highlight(app.screen, target, k, down)
    elif key not in ("boat", "whale", "codex"):
        highlight(app.screen, Focus(app._cover_anchor, target.kind, target.color), k, down)
    cursor(app.screen, pos, target, down)
    if not getattr(app, "_pointer_hidden", False) or pg.mouse.get_visible():
        pg.mouse.set_visible(False)
        app._pointer_hidden = True

