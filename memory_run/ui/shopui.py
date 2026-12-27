# -*- coding: utf-8 -*-
"""正式远征 2×2 商店界面（手牌 / 插件 / 回溯 / 跳跃 + 刷新 + 满插替换）。"""
import math

import pygame

from memory_run.const import (
    W, H, WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE,
    blit_text, dim,
)
from memory_run.core.cards import CARD_DEFS, RARITY_CN
from memory_run.ui import layout as L
from memory_run.ui import theme as T
from memory_run.ui.render import draw_wrap
from memory_run.ui.screens import _tbutton, draw_title_bg
from memory_run.run.mapstate import REWIND_LIMIT, JUMP_LIMIT


LAYER_CN = {"runtime": "运行时层", "application": "应用层", "kernel": "内核层"}
PLUGIN_COL = (GREEN, CYAN, GOLD)


def _sold_slot(screen, r):
    pygame.draw.rect(screen, (8, 8, 8), r)
    T.dashed_rect(screen, r, (62, 56, 46), L.sx(8), L.sx(4))
    blit_text(screen, "SOLD OUT / 已售罄", r.center, L.ss(21),
              (120, 106, 82), anchor="center")


def _draw_card_glyph(screen, r, col, d):
    px, py = r.right - L.sx(101), r.y + L.sy(180)
    gw, gh = d["shape"]
    cell = L.ss(26)
    ox = px - gw * cell / 2
    oy = py - gh * cell / 2
    for yy in range(gh):
        for xx in range(gw):
            cr = pygame.Rect(ox + xx * cell, oy + yy * cell,
                             cell - 4, cell - 4)
            pygame.draw.rect(screen, dim(col, 0.25), cr)
            pygame.draw.rect(screen, col, cr, 1)


def _draw_chip_glyph(screen, r, col, rarity):
    cx, cy = r.right - L.sx(101), r.y + L.sy(180)
    bw, bh = L.sx(76), L.sx(62)
    box = pygame.Rect(cx - bw / 2, cy - bh / 2, bw, bh)
    pygame.draw.rect(screen, dim(col, 0.18), box, border_radius=12)
    pygame.draw.rect(screen, col, box, 2, border_radius=12)
    for i in range(3):
        yy = box.y + 12 + i * (bh - 24) / 2.0
        for side in (-1, 1):
            x0 = box.x if side < 0 else box.right
            pygame.draw.line(screen, col, (x0, yy),
                             (x0 + side * L.sx(13), yy), 2)
    blit_text(screen, "P%d" % (int(rarity) + 1), box.center,
              L.ss(20), col, bold=True, mono=True, anchor="center")


def _draw_action_glyph(screen, r, col, kind):
    cx, cy = r.right - L.sx(101), r.y + L.sy(180)
    rad = L.sx(34)
    if kind == "rewind":
        rect = pygame.Rect(cx - rad, cy - rad, rad * 2, rad * 2)
        pygame.draw.arc(screen, col, rect, math.radians(40),
                        math.radians(330), 4)
        ax = cx + rad * 0.78
        ay = cy - rad * 0.66
        pygame.draw.polygon(screen, col, [
            (ax, ay - L.sx(10)), (ax + L.sx(10), ay + L.sx(3)),
            (ax - L.sx(10), ay + L.sx(3))])
        blit_text(screen, "REWIND", (cx, cy + rad + 18), L.ss(13), col,
                  mono=True, bold=True, anchor="center")
    else:
        for i, yy in enumerate((cy - L.sx(22), cy + L.sx(22))):
            pygame.draw.line(screen, dim(col, 0.45), (cx - rad, yy),
                             (cx + rad, yy), 2)
        pygame.draw.line(screen, col, (cx - rad * 0.4, cy),
                         (cx + rad * 0.7, cy), 4)
        pygame.draw.polygon(screen, col, [
            (cx + rad * 0.95, cy), (cx + rad * 0.45, cy - L.sx(15)),
            (cx + rad * 0.45, cy + L.sx(15))])
        blit_text(screen, "JUMP", (cx, cy + rad + 18), L.ss(13), col,
                  mono=True, bold=True, anchor="center")


def _item_view(session, item):
    run = session.run
    kind = item.get("kind")
    held = limit = None
    if kind == "card":
        d = CARD_DEFS[item["key"]]
        col, name = d["color"], d["cn"]
        sub = "%s / %s / W%d ×%d" % (
            d["en"], RARITY_CN[d["rarity"]], d["work"], d.get("uses", 2))
        desc, tag = d["desc"], "CARD"
    elif kind == "plugin":
        rarity = int(item.get("rarity", 0) or 0)
        col = PLUGIN_COL[max(0, min(2, rarity))]
        name = item.get("name") or item.get("id") or "插件"
        sub = "%s / PLUGIN / %s" % (
            item.get("id") or "?", RARITY_CN[rarity])
        desc, tag = item.get("desc") or "", "PLUGIN"
    elif kind == "rewind":
        col, name = PURPLE, "回溯"
        sub = "ACTION / REWIND"
        desc = item.get("desc") or ""
        held, limit = int(session.map_state.rewind_left), REWIND_LIMIT
        tag = "REWIND"
    else:
        col, name = GOLD, "跳跃"
        sub = "ACTION / JUMP"
        desc = item.get("desc") or ""
        held, limit = int(session.map_state.jump_left), JUMP_LIMIT
        tag = "JUMP"
    price = int(item.get("price", 0))
    full = held is not None and limit is not None and held >= limit
    can = run.shards >= price and not full
    return col, name, sub, desc, tag, price, can, held, limit, full


def _draw_item(screen, run, session, index, item):
    r = pygame.Rect(
        L.sx(94) + (index % 2) * (L.sx(820) + L.sx(56)),
        L.sy(223) + (index // 2) * (L.sy(322) + L.sy(28)),
        L.sx(820), L.sy(322))
    if item is None:
        _sold_slot(screen, r)
        return None
    col, name, sub, desc, tag, price, can, held, limit, full = _item_view(
        session, item)
    pygame.draw.rect(screen, (10, 9, 7), r)
    pygame.draw.rect(screen, dim(col, 0.85 if can else 0.4), r, 1)
    pygame.draw.rect(screen, dim(col, 0.9 if can else 0.45),
                     (r.x + 1, r.y + 1, r.w - 2, L.ss(4)))
    T.corners(screen, r, dim(col, 0.9 if can else 0.4), L.ss(19), 2)
    T.txt_px(screen, "> %s %02d" % (tag, index + 1),
             (r.x + L.sx(20), r.y + L.sy(14)), L.ss(11), T.UI_AMBER_M)
    price_box = pygame.Rect(r.right - L.sx(114), r.y + L.sy(10),
                            L.sx(94), L.sy(31))
    pygame.draw.rect(screen, (14, 12, 8), price_box)
    pygame.draw.rect(screen, dim(GOLD if can else DIM2, 0.9), price_box, 1)
    blit_text(screen, "◆%d" % price, price_box.center, L.ss(17),
              GOLD if can else DIM2, mono=True, bold=True, anchor="center")
    T.dotted(screen, (r.x + L.sx(20), r.y + L.sy(48)),
             (r.right - L.sx(20), r.y + L.sy(48)), T.UI_AMBER_X, 7, 3)
    blit_text(screen, name, (r.x + L.sx(24), r.y + L.sy(60)), L.ss(31),
              WHITE, bold=True)
    blit_text(screen, sub, (r.x + L.sx(24), r.y + L.sy(101)), L.ss(12),
              dim(col, 0.9), mono=True)
    wrap_w = r.w - L.sx(210)
    draw_wrap(screen, desc, (r.x + L.sx(24), r.y + L.sy(132)),
              L.ss(16), WHITE, wrap_w, L.ss(23))
    if held is not None:
        blit_text(screen, "持有  %d/%d" % (held, limit),
                  (r.x + L.sx(24), r.bottom - L.sy(96)), L.ss(14),
                  col if not full else DIM2, mono=True)
    if item["kind"] == "card":
        _draw_card_glyph(screen, r, col, CARD_DEFS[item["key"]])
    elif item["kind"] == "plugin":
        _draw_chip_glyph(screen, r, col, item.get("rarity", 0))
    else:
        _draw_action_glyph(screen, r, col, item["kind"])
    br = pygame.Rect(r.x + L.sx(24), r.bottom - L.sy(70),
                     r.w - L.sx(48), L.sy(48))
    screen.fill((14, 12, 8) if can else (10, 10, 10), br)
    pygame.draw.rect(screen, dim(col, 0.9 if can else 0.35), br, 1)
    pygame.draw.line(screen, col if can else DIM2, (br.x, br.y),
                     (br.x + 7, br.y), 2)
    label = "购买  %d 碎片" % price
    if full:
        label = "已达持有上限"
    elif item["kind"] == "plugin" and len(run.plugins) >= int(run.plugin_capacity):
        label = "替换并购买  %d 碎片" % price
    blit_text(screen, label, (br.centerx, br.centery), L.ss(17),
              WHITE if can else DIM2, anchor="center")
    return br


def draw_shop_v2(screen, run, session, replace_item=None):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.7)
    frame = pygame.Rect(L.sx(58), L.sy(58), W - L.sx(115), H - L.sy(115))
    T.panel_block(screen, frame, (8, 7, 6, 232), T.UI_AMBER_L)
    layer = str(getattr(session, "layer", "runtime"))
    T.txt_px(screen, "> BLACK MARKET // %s · 2×2 STOCK" % layer.upper(),
             (L.sx(94), L.sy(70)), L.ss(11), T.UI_AMBER_M)
    blit_text(screen, session.name, (L.sx(89), L.sy(98)), L.ss(48), GOLD,
              bold=True)
    layer_cn = LAYER_CN.get(layer, layer)
    weights = dict(session.type_weights())
    rare_pct = int(round(session.rare_chance() * 100))
    subtitle = ("%s · 第%d段 · 手牌%d%%（其中稀有%d%%） / 插件%d%%"
                " / 回溯%d%% / 跳跃%d%%"
                " · 每轮回退跳跃各最多1个 · 刷新1碎片最多4次"
                % (layer_cn, session.segment, weights["card"], rare_pct,
                   weights["plugin"], weights["rewind"], weights["jump"]))
    blit_text(screen, subtitle, (L.sx(94), L.sy(168)), L.ss(14), DIM)
    T.txt_px(screen, "SHARDS", (L.sx(1500), L.sy(94)), L.ss(10),
             T.UI_AMBER_L, anchor="topright")
    blit_text(screen, str(run.shards), (L.sx(1500), L.sy(115)), L.ss(38), GOLD,
              bold=True, mono=True, anchor="topright")
    back = _tbutton(screen, (L.sx(1560), L.sy(101), L.sx(204), L.sy(48)),
                    "返回  ESC", DIM, L.ss(16))
    item_rects = []
    for i in range(session.SLOT_COUNT):
        item_rects.append(_draw_item(screen, run, session, i, session.items[i]))
    can_refresh, _reason = session.can_refresh()
    refresh_rect = pygame.Rect(W // 2 - L.sx(265), L.sy(915),
                               L.sx(530), L.sy(48))
    fill = (22, 20, 14) if can_refresh else (11, 11, 11)
    rcol = GOLD if can_refresh else DIM2
    pygame.draw.rect(screen, fill, refresh_rect, border_radius=L.ss(10))
    pygame.draw.rect(screen, dim(rcol, 0.85), refresh_rect, 1,
                     border_radius=L.ss(10))
    if session.refresh_left <= 0:
        rtext = "刷新次数已用完（0/4）"
    else:
        rtext = "刷新商品  ◆1 碎片  ·  剩余 %d/4 次" % session.refresh_left
    blit_text(screen, rtext, refresh_rect.center, L.ss(17),
              WHITE if can_refresh else DIM2, anchor="center")
    out = {"items": item_rects, "back": back, "refresh": refresh_rect,
           "replace": [], "replace_cancel": None}
    if replace_item is not None:
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(W // 2 - L.sx(470), L.sy(160),
                            L.sx(940), L.sy(690))
        T.panel_block(screen, panel, (12, 10, 8, 252), T.UI_AMBER_L)
        blit_text(screen, "插件架已满 · 选择要替换的插件",
                  (panel.x + L.sx(36), panel.y + L.sy(30)), L.ss(28), GOLD,
                  bold=True)
        desc = "购买「%s」需要替换一枚旧插件；旧插件销毁且不退款。" % (
            replace_item.get("name") or "插件")
        blit_text(screen, desc, (panel.x + L.sx(36), panel.y + L.sy(82)),
                  L.ss(15), DIM)
        from memory_run.content import plugin_pool
        y = panel.y + L.sy(130)
        for i, pid in enumerate(list(run.plugins)):
            rr = pygame.Rect(panel.x + L.sx(36), y, panel.w - L.sx(72),
                              L.sy(72))
            pg = pygame.draw.rect(screen, (18, 15, 11), rr)
            pygame.draw.rect(screen, dim(AMBER, 0.65), rr, 1)
            try:
                name = plugin_pool.plugin_name(pid)
                pdef = plugin_pool.get_plugin(pid)
                pdesc = str(pdef.get("desc") or "")[:60]
            except Exception:
                name, pdesc = pid, ""
            blit_text(screen, "%02d  %s" % (i + 1, name),
                      (rr.x + L.sx(18), rr.centery - 12), L.ss(19), WHITE,
                      bold=True, anchor="midleft")
            blit_text(screen, pdesc, (rr.x + L.sx(18), rr.centery + 16),
                      L.ss(12), DIM, anchor="midleft")
            out["replace"].append(rr)
            y += rr.h + L.sy(10)
        cancel = pygame.Rect(panel.centerx - L.sx(140),
                             panel.bottom - L.sy(72), L.sx(280), L.sy(44))
        pygame.draw.rect(screen, (15, 14, 12), cancel, border_radius=L.ss(8))
        pygame.draw.rect(screen, dim(DIM, 0.8), cancel, 1,
                         border_radius=L.ss(8))
        blit_text(screen, "取消  ESC", cancel.center, L.ss(16), WHITE,
                  anchor="center")
        out["replace_cancel"] = cancel
    return out
