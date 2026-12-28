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
from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT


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
        blit_text(screen, "REVERT", (cx, cy + rad + 18), L.ss(13), col,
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
        blit_text(screen, "MERGE", (cx, cy + rad + 18), L.ss(13), col,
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
        col, name = PURPLE, "REVERT · 提交回退"
        sub = "GIT CMD / REVERT"
        desc = item.get("desc") or ""
        held, limit = int(session.map_state.revert_left), REVERT_LIMIT
        tag = "REVERT"
    else:
        col, name = GOLD, "MERGE · 分支合并"
        sub = "GIT CMD / MERGE"
        desc = item.get("desc") or ""
        held, limit = int(session.map_state.merge_left), MERGE_LIMIT
        tag = "MERGE"
    price = int(item.get("price", 0))
    full = held is not None and limit is not None and held >= limit
    can = run.shards >= price and not full
    return col, name, sub, desc, tag, price, can, held, limit, full


def _draw_item(screen, run, session, index, item, mouse=None):
    r = pygame.Rect(
        L.sx(94) + (index % 2) * (L.sx(820) + L.sx(56)),
        L.sy(223) + (index // 2) * (L.sy(322) + L.sy(28)),
        L.sx(820), L.sy(322))
    if item is None:
        _sold_slot(screen, r)
        return None
    col, name, sub, desc, tag, price, can, held, limit, full = _item_view(
        session, item)
    hov = mouse is not None and r.collidepoint(mouse)
    pygame.draw.rect(screen, (15, 13, 10) if (hov and can) else (10, 9, 7), r)
    pygame.draw.rect(screen, col if (hov and can) else dim(col, 0.85 if can else 0.4),
                     r, 2 if (hov and can) else 1)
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
    bhov = mouse is not None and br.collidepoint(mouse)
    screen.fill(((24, 21, 14) if bhov else (14, 12, 8)) if can else (10, 10, 10), br)
    pygame.draw.rect(screen, col if (bhov and can) else dim(col, 0.9 if can else 0.35),
                     br, 2 if (bhov and can) else 1)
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


def draw_shop_v2(screen, run, session, replace_item=None,
                 sell_open=False, sell_page=0, tuning_open=False, mouse=None):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.7)
    frame = pygame.Rect(L.sx(58), L.sy(58), W - L.sx(115), H - L.sy(115))
    T.panel_block(screen, frame, (8, 7, 6, 232), T.UI_AMBER_L)
    layer = str(getattr(session, "layer", "runtime"))
    T.txt_px(screen, "> NODE EVENT // 林海事件 · 商店 · %s 2×2 STOCK" % layer.upper(),
             (L.sx(94), L.sy(70)), L.ss(11), T.UI_AMBER_M)
    blit_text(screen, session.name, (L.sx(89), L.sy(98)), L.ss(48), GOLD,
              bold=True)
    layer_cn = LAYER_CN.get(layer, layer)
    weights = dict(session.type_weights())
    rare_pct = int(round(session.rare_chance() * 100))
    subtitle = ("%s · 第%d段 · 手牌%d%%（其中稀有%d%%） / 插件%d%%"
                " / REVERT %d%% / MERGE %d%%"
                " · 支持回收手牌、修格与系统调优"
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
    modal_active = bool(tuning_open or sell_open or replace_item is not None)
    bg_mouse = None if modal_active else mouse
    for i in range(session.SLOT_COUNT):
        item_rects.append(_draw_item(screen, run, session, i, session.items[i], mouse=bg_mouse))

    # 底部功能栏：刷新 / 回收手牌 / 修复坏死格 / 内存页框扩容
    bar_y = L.sy(915)
    bar_h = L.sy(52)
    bar_gap = L.sx(18)
    bx0 = L.sx(94)
    w_ref, w_sell, w_rep, w_mem = L.sx(418), L.sx(390), L.sx(396), L.sx(438)

    can_refresh, _reason = session.can_refresh()
    refresh_rect = pygame.Rect(bx0, bar_y, w_ref, bar_h)
    rcol = GOLD if can_refresh else DIM2
    pygame.draw.rect(screen, (22, 20, 14) if can_refresh else (11, 11, 11),
                     refresh_rect, border_radius=L.ss(10))
    pygame.draw.rect(screen, dim(rcol, 0.85), refresh_rect, 1,
                     border_radius=L.ss(10))
    rtext = ("刷新已用完（0/4）" if session.refresh_left <= 0
             else "刷新商品 ◆1 · 剩 %d/4" % session.refresh_left)
    blit_text(screen, rtext, refresh_rect.center, L.ss(15),
              WHITE if can_refresh else DIM2, anchor="center")

    can_sell = len(getattr(run.deck, "cards", ())) > 1
    sell_rect = pygame.Rect(refresh_rect.right + bar_gap, bar_y, w_sell, bar_h)
    scol = CYAN if can_sell else DIM2
    pygame.draw.rect(screen, (14, 22, 26) if can_sell else (11, 11, 11),
                     sell_rect, border_radius=L.ss(10))
    pygame.draw.rect(screen, dim(scol, 0.85), sell_rect, 1,
                     border_radius=L.ss(10))
    stext = "回收手牌换碎片（%d 张）" % len(getattr(run.deck, "cards", ()))
    blit_text(screen, stext, sell_rect.center, L.ss(15),
              WHITE if can_sell else DIM2, anchor="center")

    dead_n = len(getattr(run.deck.grid, "dead", ()))
    rep_price = session.repair_price() if hasattr(session, "repair_price") else 2
    can_rep = dead_n > 0 and run.shards >= rep_price
    repair_rect = pygame.Rect(sell_rect.right + bar_gap, bar_y, w_rep, bar_h)
    rep_col = GREEN if can_rep else DIM2
    pygame.draw.rect(screen, (12, 22, 16) if can_rep else (11, 11, 11),
                     repair_rect, border_radius=L.ss(10))
    pygame.draw.rect(screen, dim(rep_col, 0.85), repair_rect, 1,
                     border_radius=L.ss(10))
    rep_txt = ("修复坏死格 ◆%d · 剩 %d" % (rep_price, dead_n)
               if dead_n > 0 else "内存完好 · 无坏死格")
    blit_text(screen, rep_txt, repair_rect.center, L.ss(15),
              WHITE if can_rep else DIM2, anchor="center")

    gw, gh = int(run.deck.grid.w), int(run.deck.grid.h)
    entries = session.tuning_entries() if hasattr(session, "tuning_entries") else []
    can_tune = any(e["can"] for e in entries)
    mem_rect = pygame.Rect(repair_rect.right + bar_gap, bar_y, w_mem, bar_h)
    mcol = PURPLE if can_tune else CYAN
    pygame.draw.rect(screen, (22, 14, 28) if can_tune else (14, 18, 24),
                     mem_rect, border_radius=L.ss(10))
    pygame.draw.rect(screen, dim(mcol, 0.88), mem_rect, 1,
                     border_radius=L.ss(10))
    mem_txt = "系统调优 · 扩容/属性（%d×%d）" % (gw, gh)
    blit_text(screen, mem_txt, mem_rect.center, L.ss(15),
              WHITE, bold=True, anchor="center")

    out = {"items": item_rects, "back": back, "refresh": refresh_rect,
           "sell_open": sell_rect, "repair_dead": repair_rect,
           "tuning_open": mem_rect, "expand_memory": mem_rect,
           "tuning_items": [], "tuning_close": None,
           "replace": [], "replace_cancel": None,
           "sell_cards": [], "sell_close": None,
           "sell_prev": None, "sell_next": None}

    if tuning_open:
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 200))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(W // 2 - L.sx(620), L.sy(105),
                            L.sx(1240), L.sy(800))
        T.panel_block(screen, panel, (11, 13, 19, 252), PURPLE)
        T.txt_px(screen, "> SYSTEM TUNING // BASELINE UPGRADES",
                 (panel.x + L.sx(36), panel.y + L.sy(20)), L.ss(11), PURPLE)
        blit_text(screen, "系统调优 · 内存扩容与基础属性强化",
                  (panel.x + L.sx(36), panel.y + L.sy(44)), L.ss(28), WHITE,
                  bold=True)
        tip = ("随时可用碎片定向强化基础面板与内存容量（享商店会员折扣） · 当前碎片 ◆%d"
               % int(run.shards))
        blit_text(screen, tip, (panel.x + L.sx(36), panel.y + L.sy(90)),
                  L.ss(15), DIM)
        col_w = (panel.w - L.sx(96)) // 2
        row_h = L.sy(182)
        t_colors = {
            "memory": PURPLE, "max_hp": GREEN, "work_cap": CYAN,
            "work_regen": CYAN, "write_power": GOLD, "speed": AMBER,
        }
        for i, ent in enumerate(entries):
            ci, ri = i % 2, i // 2
            cr = pygame.Rect(
                panel.x + L.sx(36) + ci * (col_w + L.sx(24)),
                panel.y + L.sy(132) + ri * (row_h + L.sy(16)),
                col_w, row_h,
            )
            col = t_colors.get(ent["key"], CYAN)
            can = bool(ent["can"])
            hov = mouse is not None and cr.collidepoint(mouse)
            pygame.draw.rect(screen, ((24, 27, 36) if hov else (16, 18, 24)) if can else (11, 12, 14),
                             cr, border_radius=L.ss(10))
            pygame.draw.rect(screen, col if (hov and can) else dim(col, 0.88 if can else 0.35),
                             cr, 2 if (hov and can) else 1, border_radius=L.ss(10))
            pygame.draw.rect(screen, col if can else DIM2,
                             (cr.x + 1, cr.y + 1, cr.w - 2, L.ss(4)))
            blit_text(screen, "%s  (%d/%d)" % (ent["name"], ent["used"], ent["limit"]),
                      (cr.x + L.sx(20), cr.y + L.sy(18)), L.ss(22),
                      WHITE if not ent["maxed"] else DIM, bold=True)
            blit_text(screen, ent["preview"],
                      (cr.x + L.sx(20), cr.y + L.sy(54)), L.ss(15),
                      col if not ent["maxed"] else DIM2, mono=True, bold=True)
            draw_wrap(screen, ent["desc"], (cr.x + L.sx(20), cr.y + L.sy(86)),
                      L.ss(13), DIM, cr.w - L.sx(180), L.ss(19))
            pbox = pygame.Rect(cr.right - L.sx(144), cr.centery - L.sy(24),
                               L.sx(124), L.sy(48))
            pygame.draw.rect(screen, (22, 18, 12) if can else (12, 12, 12),
                             pbox, border_radius=L.ss(8))
            pygame.draw.rect(screen, GOLD if can else DIM2,
                             pbox, 1, border_radius=L.ss(8))
            plabel = "已满级" if ent["maxed"] else "强化 ◆%d" % int(ent["price"])
            blit_text(screen, plabel, pbox.center, L.ss(15),
                      GOLD if can else DIM2, bold=True, anchor="center")
            out["tuning_items"].append((ent["key"], cr))
        # 底部左侧：稀缺 REF 免死锚点（整局限购 1 次）
        if hasattr(session, "ref_anchor_entry"):
            ref_ent = session.ref_anchor_entry()
            ref_r = pygame.Rect(panel.x + L.sx(36), panel.bottom - L.sy(68),
                                panel.w - L.sx(304), L.sy(52))
            rcan = bool(ref_ent["can"])
            rhov = mouse is not None and ref_r.collidepoint(mouse)
            pygame.draw.rect(
                screen,
                ((34, 24, 14) if rhov else (22, 17, 11)) if rcan else (12, 12, 14),
                ref_r, border_radius=L.ss(10),
            )
            pygame.draw.rect(
                screen,
                GOLD if (rhov and rcan) else dim(GOLD, 0.85 if rcan else 0.35),
                ref_r, 2 if (rhov and rcan) else 1, border_radius=L.ss(10),
            )
            blit_text(
                screen,
                "稀缺保底 · %s" % ref_ent["name"],
                (ref_r.x + L.sx(20), ref_r.centery),
                L.ss(17), GOLD if rcan else DIM, bold=True, anchor="midleft",
            )
            blit_text(
                screen,
                ref_ent["status"],
                (ref_r.x + L.sx(275), ref_r.centery),
                L.ss(14), WHITE if rcan else DIM2, anchor="midleft",
            )
            rprice_txt = "已限购" if ref_ent["bought"] else (
                "已满" if ref_ent["maxed"] else "购买 ◆%d" % int(ref_ent["price"])
            )
            blit_text(
                screen,
                rprice_txt,
                (ref_r.right - L.sx(22), ref_r.centery),
                L.ss(16), GOLD if rcan else DIM2, bold=True, anchor="midright",
            )
            out["tuning_items"].append(("ref_anchor", ref_r))
        close_r = pygame.Rect(panel.right - L.sx(240), panel.bottom - L.sy(64),
                              L.sx(204), L.sy(44))
        pygame.draw.rect(screen, (18, 16, 26), close_r, border_radius=L.ss(8))
        pygame.draw.rect(screen, dim(PURPLE, 0.85), close_r, 1, border_radius=L.ss(8))
        blit_text(screen, "完成  ESC", close_r.center, L.ss(16), WHITE, anchor="center")
        out["tuning_close"] = close_r
        return out

    if sell_open:
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 196))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(W // 2 - L.sx(560), L.sy(125),
                            L.sx(1120), L.sy(760))
        T.panel_block(screen, panel, (11, 14, 18, 252), CYAN)
        blit_text(screen, "回收已有手牌 · 换取碎片",
                  (panel.x + L.sx(36), panel.y + L.sy(28)), L.ss(28), CYAN,
                  bold=True)
        cards = list(getattr(run.deck, "cards", ()))
        tip = ("点击任意卡牌即可出售回收（至少保留 1 张牌）；当前持有 %d 张 · 碎片 ◆%d"
               % (len(cards), int(run.shards)))
        blit_text(screen, tip, (panel.x + L.sx(36), panel.y + L.sy(76)),
                  L.ss(15), DIM)
        per_page = 8
        pages = max(1, (len(cards) + per_page - 1) // per_page)
        page = max(0, min(pages - 1, int(sell_page)))
        start = page * per_page
        shown = cards[start:start + per_page]
        vault_ids = {id(c) for c in getattr(run.deck, "vault", ())}
        col_w = (panel.w - L.sx(96)) // 2
        row_h = L.sy(116)
        can_sell_any = len(cards) > 1
        for i, card in enumerate(shown):
            ci = i % 2
            ri = i // 2
            cr = pygame.Rect(
                panel.x + L.sx(36) + ci * (col_w + L.sx(24)),
                panel.y + L.sy(124) + ri * (row_h + L.sy(14)),
                col_w, row_h,
            )
            col = card.color
            price = run.card_sell_price(card)
            hov = mouse is not None and cr.collidepoint(mouse)
            pygame.draw.rect(screen, ((22, 29, 38) if hov else (15, 19, 24)) if can_sell_any else (12, 13, 15),
                             cr, border_radius=L.ss(8))
            pygame.draw.rect(screen, col if (hov and can_sell_any) else dim(col, 0.85 if can_sell_any else 0.35),
                             cr, 2 if (hov and can_sell_any) else 1, border_radius=L.ss(8))
            pygame.draw.rect(screen, col if can_sell_any else DIM2,
                             (cr.x + 1, cr.y + 8, L.ss(4), cr.h - 16))
            where_tag = "仓库" if id(card) in vault_ids else "已装配"
            blit_text(screen, card.name, (cr.x + L.sx(22), cr.y + L.sy(20)),
                      L.ss(22), WHITE if can_sell_any else DIM, bold=True)
            sw, sh = card.shape
            meta = "%s  ·  %d×%d  ·  W%d" % (
                where_tag, sw, sh, int(card.d.get("work", 0)))
            blit_text(screen, meta, (cr.x + L.sx(22), cr.y + L.sy(58)),
                      L.ss(13), dim(col, 0.9), mono=True)
            pbox = pygame.Rect(cr.right - L.sx(138), cr.centery - L.sy(22),
                               L.sx(120), L.sy(44))
            pygame.draw.rect(screen, (20, 17, 10) if can_sell_any else (12, 12, 12),
                             pbox, border_radius=L.ss(6))
            pygame.draw.rect(screen, GOLD if can_sell_any else DIM2,
                             pbox, 1, border_radius=L.ss(6))
            blit_text(screen, "出售 +◆%d" % price if can_sell_any else "保底保留",
                      pbox.center, L.ss(14), GOLD if can_sell_any else DIM2,
                      bold=True, anchor="center")
            out["sell_cards"].append((start + i, cr))
        if pages > 1:
            prev_r = pygame.Rect(panel.x + L.sx(36), panel.bottom - L.sy(70),
                                 L.sx(130), L.sy(44))
            next_r = pygame.Rect(panel.x + L.sx(250), panel.bottom - L.sy(70),
                                 L.sx(130), L.sy(44))
            pygame.draw.rect(screen, (16, 20, 26), prev_r, border_radius=L.ss(6))
            pygame.draw.rect(screen, CYAN if page > 0 else DIM2, prev_r, 1, border_radius=L.ss(6))
            blit_text(screen, "上一页", prev_r.center, L.ss(15),
                      WHITE if page > 0 else DIM2, anchor="center")
            pygame.draw.rect(screen, (16, 20, 26), next_r, border_radius=L.ss(6))
            pygame.draw.rect(screen, CYAN if page + 1 < pages else DIM2, next_r, 1, border_radius=L.ss(6))
            blit_text(screen, "下一页", next_r.center, L.ss(15),
                      WHITE if page + 1 < pages else DIM2, anchor="center")
            blit_text(screen, "%d / %d" % (page + 1, pages),
                      (panel.x + L.sx(208), panel.bottom - L.sy(48)),
                      L.ss(15), DIM, anchor="center", mono=True)
            out["sell_prev"] = prev_r
            out["sell_next"] = next_r
        close_r = pygame.Rect(panel.right - L.sx(240), panel.bottom - L.sy(70),
                              L.sx(204), L.sy(44))
        pygame.draw.rect(screen, (16, 20, 26), close_r, border_radius=L.ss(8))
        pygame.draw.rect(screen, dim(CYAN, 0.85), close_r, 1, border_radius=L.ss(8))
        blit_text(screen, "完成  ESC", close_r.center, L.ss(16), WHITE, anchor="center")
        out["sell_close"] = close_r
        return out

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
            pygame.draw.rect(screen, (18, 15, 11), rr)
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
