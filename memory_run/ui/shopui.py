# -*- coding: utf-8 -*-
"""林海商店界面：左侧 NPC 柜台展区（预留立绘位）+ 右侧统一竖卡/芯片/胶囊货架。

布局要点：
- 左侧预留独立 NPC 柜台舞台（立绘占位 + 店主双行名牌 + 对话气泡 + 熟客扩柜进度与打点扩容按钮）；
- 右侧货架按当前解锁槽数（初始 4 槽，最高可扩至 8 槽）自适应排布：
  - 卡牌采用全局统一 5:7 竖版实体卡牌；
  - 插件采用全局统一八角芯片模块；
  - 调优强化 / MERGE / REVERT / REF 锚点采用全局统一双切角数据胶囊；
- 底部精简为「刷新货架」与「打开整备界面」（卖卡、修坏死格、排版、合成 ++ 统一回整备界面操作）。
"""
import math

import pygame
from . import item_art
from memory_run.ui import npc_art

from memory_run.const import (
    W, H, WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE,
    blit_text, dim, mix, glow, panel, text_w,
)
from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT
from memory_run.ui import item_cards
from memory_run.ui import layout as L
from memory_run.ui import theme as T
from memory_run.ui.render import draw_wrap
from memory_run.ui.screens import _tbutton, draw_title_bg
from memory_run.ui.tooltip import (
    card_tooltip_data, draw_tooltip, plugin_tooltip_data, resource_tooltip_data,
)


LAYER_CN = {"runtime": "运行时层", "application": "应用层", "kernel": "内核层"}
TUNING_COL = {
    "memory": PURPLE,
    "max_hp": GREEN,
    "work_cap": CYAN,
    "work_regen": CYAN,
    "write_power": GOLD,
    "crit_rate": AMBER,
    "crit_dmg": GOLD,
    "card_uses": CYAN,
    "speed": AMBER,
    "ref_anchor": GOLD,
}


def _sold_slot(screen, rect):
    r = pygame.Rect(rect)
    pygame.draw.rect(screen, (9, 10, 12), r, border_radius=16)
    T.dashed_rect(screen, r, (64, 58, 48), 10, 5)
    blit_text(screen, "SOLD OUT", (r.centerx, r.centery - 12), 18,
              (124, 112, 92), bold=True, mono=True, anchor="center")
    blit_text(screen, "已售罄", (r.centerx, r.centery + 16), 16,
              (96, 88, 76), anchor="center")


def _shelf_rects(area, count):
    """按 4–8 个货架槽位计算居中整齐的竖版卡片矩阵（绝不拉伸成宽扁长方形）。"""
    n = max(4, min(8, int(count)))
    if n <= 4:
        cols, rows = 4, 1
        cw, ch = 356, 510
        gap_x, gap_y = 44, 0
    elif n <= 6:
        cols, rows = 3, 2
        cw, ch = 296, 408
        gap_x, gap_y = 58, 30
    else:
        cols, rows = 4, 2
        cw, ch = 278, 398
        gap_x, gap_y = 38, 28
    # 按容器尺寸做等比防护
    max_w = (area.w - gap_x * (cols - 1)) // cols
    max_h = (area.h - gap_y * (rows - 1)) // rows
    scale = min(1.0, max_w / float(cw), max_h / float(ch))
    cw = int(round(cw * scale))
    ch = int(round(ch * scale))
    total_h = rows * ch + (rows - 1) * gap_y
    top_y = area.y + max(8, (area.h - total_h) // 2)
    rects = []
    for idx in range(n):
        row = idx // cols
        col = idx % cols
        row_items = min(cols, n - row * cols)
        row_w = row_items * cw + (row_items - 1) * gap_x
        start_x = area.x + (area.w - row_w) // 2
        rects.append(pygame.Rect(
            start_x + col * (cw + gap_x),
            top_y + row * (ch + gap_y),
            cw, ch,
        ))
    return rects


def _draw_npc_counter(screen, run, session, rect, mouse=None):
    """左侧独立商店 NPC 柜台展区（为未来商店老板立绘贴图预留完整舞台）。"""
    r = pygame.Rect(rect)
    panel(screen, r, fill=(10, 12, 18), line=dim(GOLD, 0.56), radius=24, width=2, alpha=218)
    pygame.draw.rect(screen, dim(GOLD, 0.85), (r.x + 28, r.y + 1, r.w - 56, 4), border_radius=2)

    npc = getattr(session, "npc", None) or {
        "name": "哈希", "concept": "哈希表 · 键值典藏师",
        "greet": "欢迎光临黑市，慢慢挑选。",
    }
    blit_text(screen, "SHOPKEEPER  //  黑市柜台", (r.x + 28, r.y + 26), 15,
              dim(GOLD, 0.90), bold=True, mono=True)
    # 角色双行铭牌（主名 + 下方清晰计算机概念注释）
    blit_text(screen, npc.get("name", "店主"), (r.x + 28, r.y + 54), 38,
              WHITE, bold=True)
    blit_text(screen, npc.get("concept", "商店主理"), (r.x + 30, r.y + 102), 18,
              GOLD)

    # 店主立绘舞台
    stage = pygame.Rect(r.x + 28, r.y + 140, r.w - 56, 590)
    glow(screen, stage.centerx, stage.centery, 265, GOLD, 0.16)
    # Frame the merchant above the counter, keeping the tray and face visible.
    portrait = stage.inflate(0, -64).move(0, -18)
    previous_clip = screen.get_clip()
    screen.set_clip(previous_clip.clip(portrait))
    try:
        drawn = npc_art.draw(screen, npc.get("name"), portrait, portrait_top=portrait.top, counter=True)
    finally:
        screen.set_clip(previous_clip)
    pygame.draw.line(screen, dim(GOLD, .6), portrait.bottomleft, portrait.bottomright, 2)
    if not drawn:
        # 优雅几何店主柜台剪影占位（无外部贴图时的干净占位）
        cx, cy = stage.centerx, stage.centery - 24
        pygame.draw.circle(screen, dim(GOLD, 0.24), (cx, cy - 84), 56)
        pygame.draw.circle(screen, dim(GOLD, 0.72), (cx, cy - 84), 56, 2)
        shoulders = pygame.Rect(cx - 108, cy - 12, 216, 188)
        pygame.draw.rect(screen, dim(GOLD, 0.18), shoulders, border_top_left_radius=90, border_top_right_radius=90,
                         border_bottom_left_radius=24, border_bottom_right_radius=24)
        pygame.draw.rect(screen, dim(GOLD, 0.65), shoulders, 2, border_top_left_radius=90, border_top_right_radius=90,
                         border_bottom_left_radius=24, border_bottom_right_radius=24)
        # 柜台横条与留白提示标
        pygame.draw.line(screen, dim(GOLD, 0.75), (stage.x + 26, stage.bottom - 118),
                         (stage.right - 26, stage.bottom - 118), 2)
        blit_text(screen, "COUNTER STAGE · 店主立绘预留区",
                  (stage.centerx, stage.bottom - 72), 17, dim(GOLD, 0.88),
                  mono=True, anchor="center")
    blit_text(screen, "交易累积或事件偶遇可永久扩充货架",
              (stage.centerx, stage.bottom - 22), 16, (176, 194, 210), anchor="center")

    # 店主实时对话气泡
    bubble = pygame.Rect(r.x + 28, stage.bottom + 18, r.w - 56, 192)
    panel(screen, bubble, fill=(14, 19, 28), line=dim(CYAN, 0.50), radius=16, width=1, alpha=242)
    blit_text(screen, "「%s」" % npc.get("name", "店主"), (bubble.x + 20, bubble.y + 18),
              19, GOLD, bold=True)
    line_txt = getattr(session, "npc_line", None) or npc.get("greet", "")
    draw_wrap(screen, line_txt, (bubble.x + 20, bubble.y + 54), 20,
              (232, 242, 250), bubble.w - 40, 30)

    # 底部：货架容量 + 熟客自动扩槽进度 + 付费扩柜按钮
    card = pygame.Rect(r.x + 28, bubble.bottom + 18, r.w - 56, r.bottom - bubble.bottom - 42)
    panel(screen, card, fill=(13, 16, 23), line=dim(GOLD, 0.42), radius=16, width=1, alpha=242)
    cur_slots = session.slot_count
    max_slots = session.MAX_SLOT_COUNT
    blit_text(screen, "货架容量", (card.x + 22, card.y + 28), 19, (186, 204, 220), anchor="midleft")
    blit_text(screen, "%d / %d 格" % (cur_slots, max_slots),
              (card.right - 22, card.y + 28), 24, GOLD, bold=True, mono=True, anchor="midright")

    prog, step, can_more = session.loyalty_status()
    if can_more:
        remain = step - prog
        blit_text(screen, "熟客进度：再成交 %d 单自动 +1 货架" % remain,
                  (card.x + 22, card.y + 68), 17, (206, 222, 236), anchor="midleft")
        bar = pygame.Rect(card.x + 22, card.y + 92, card.w - 44, 12)
        pygame.draw.rect(screen, (22, 28, 38), bar, border_radius=6)
        if prog > 0:
            fw = int(bar.w * (prog / float(step)))
            pygame.draw.rect(screen, GOLD, (bar.x, bar.y, fw, bar.h), border_radius=6)
    else:
        blit_text(screen, "货架已扩至最大容量（全店生效）",
                  (card.x + 22, card.y + 72), 18, GREEN, bold=True, anchor="midleft")

    exp_can, _reason = session.can_expand_shelf()
    exp_price = session.expand_shelf_price()
    exp_rect = pygame.Rect(card.x + 20, card.bottom - 70, card.w - 40, 54)
    ehov = mouse is not None and exp_rect.collidepoint(mouse)
    pygame.draw.rect(
        screen,
        ((36, 28, 16) if ehov else (24, 19, 11)) if exp_can else (14, 15, 18),
        exp_rect, border_radius=12,
    )
    pygame.draw.rect(
        screen,
        GOLD if (ehov and exp_can) else dim(GOLD, 0.85 if exp_can else 0.32),
        exp_rect, 2 if (ehov and exp_can) else 1, border_radius=12,
    )
    exp_txt = ("货架已满（%d/%d）" % (cur_slots, max_slots) if cur_slots >= max_slots
               else "打点店主 · 扩充货架 +1 格（◆%d）" % exp_price)
    blit_text(screen, exp_txt, exp_rect.center, 18,
              WHITE if exp_can else DIM2, bold=True, anchor="center")
    return exp_rect


def _draw_shelf_item(screen, run, session, rect, item, hover=False):
    if item is None:
        _sold_slot(screen, rect)
        return None
    kind = item.get("kind")
    price = int(item.get("price", 0))
    can_afford = int(run.shards) >= price
    if kind == "card":
        return item_cards.draw_unified_card(
            screen, rect, item["key"],
            hover=hover, price=price, can_buy=can_afford,
        )
    if kind == "plugin":
        replace = len(run.plugins) >= int(run.plugin_capacity)
        return item_cards.draw_unified_plugin(
            screen, rect,
            item.get("id") or "?",
            item.get("name") or item.get("id") or "芯片",
            item.get("desc") or "",
            rarity=item.get("rarity", 0),
            archetype=item.get("archetype"),
            hover=hover, price=price, can_buy=can_afford,
            replace_hint=replace,
        )
    if kind == "tuning":
        tkey = item.get("key") or "memory"
        col = TUNING_COL.get(tkey, PURPLE)
        tag = "SCARCE // REF" if tkey == "ref_anchor" else "TUNING // 调优"
        return item_cards.draw_unified_item(
            screen, rect, tkey,
            item.get("name") or "系统调优",
            tag,
            item.get("desc") or "",
            color=col,
            preview=item.get("preview") or "",
            hover=hover, price=price, can_buy=can_afford,
        )
    if kind == "rewind":
        held = int(session.map_state.revert_left) if session.map_state else 0
        full = held >= REVERT_LIMIT
        return item_cards.draw_unified_item(
            screen, rect, "rewind",
            "REVERT · 回退",
            "GIT CMD // REVERT",
            item.get("desc") or "",
            color=PURPLE,
            held_text="持有 %d/%d" % (held, REVERT_LIMIT),
            hover=hover, price=price, can_buy=(can_afford and not full),
            full_text=("已达上限" if full else None),
        )
    held = int(session.map_state.merge_left) if session.map_state else 0
    full = held >= MERGE_LIMIT
    return item_cards.draw_unified_item(
        screen, rect, "jump",
        "MERGE · 合并",
        "GIT CMD // MERGE",
        item.get("desc") or "",
        color=GOLD,
        held_text="持有 %d/%d" % (held, MERGE_LIMIT),
        hover=hover, price=price, can_buy=(can_afford and not full),
        full_text=("已达上限" if full else None),
    )


def draw_shop_v2(screen, run, session, replace_item=None,
                 sell_open=False, sell_page=0, tuning_open=False, mouse=None):
    from .signal_field import paint
    from . import expedition_art as art
    bg = art.market()
    if bg is None:
        paint(screen, "market")
    else:
        screen.blit(bg,(0,0))
    if hasattr(session, "sync_slots"):
        session.sync_slots()

    modal_active = bool(replace_item is not None)
    bg_mouse = None if modal_active else mouse

    # 左侧 NPC 柜台展区
    npc_rect = pygame.Rect(58, 70, 560, H - 140)
    expand_shelf_rect = _draw_npc_counter(screen, run, session, npc_rect, mouse=bg_mouse)

    # 右侧主货架框架
    right_frame = pygame.Rect(646, 70, W - 704, H - 140)
    panel(screen, right_frame, fill=(9, 11, 16), line=dim(GOLD, 0.56), radius=24, width=2, alpha=94)
    panel(screen,pygame.Rect(right_frame.x+3,right_frame.y+4,right_frame.w-6,144),
          fill=(6,14,26),line=None,radius=20,width=0,alpha=224)
    pygame.draw.rect(screen, dim(GOLD, 0.85),
                     (right_frame.x + 28, right_frame.y + 1, right_frame.w - 56, 4), border_radius=2)

    layer = str(getattr(session, "layer", "runtime"))
    layer_cn = LAYER_CN.get(layer, layer)
    blit_text(screen, "NODE EVENT  //  林海事件 · 商店  ·  %s" % layer.upper(),
              (right_frame.x + 36, right_frame.y + 26), 15, dim(GOLD, 0.90), bold=True, mono=True)
    blit_text(screen, session.name, (right_frame.x + 36, right_frame.y + 54), 44, GOLD, bold=True)
    rare_pct = int(round(session.rare_chance() * 100))
    subtitle = "%s · 第%d段 · 货架 %d/%d 格 · 含卡牌（稀有%d%%）/ 插件 / 调优强化 / MERGE / REVERT" % (
        layer_cn, session.segment, session.slot_count, session.MAX_SLOT_COUNT, rare_pct)
    blit_text(screen, subtitle, (right_frame.x + 38, right_frame.y + 114), 17, (176, 194, 210))

    # 右上角碎片余额与返回按钮
    blit_text(screen, "SHARDS", (right_frame.right - 290, right_frame.y + 34), 12,
              dim(GOLD, 0.78), mono=True, anchor="topright")
    balance = str(int(run.shards))
    bx, by = right_frame.right - 290, right_frame.y + 54
    icon_x = bx - text_w(balance, 38, bold=True, mono=True) - 23
    if not item_art.draw(screen, "shard", icon_x, by + 22, 38):
        balance = "◆ " + balance
    blit_text(screen, balance, (bx, by), 38, GOLD, bold=True, mono=True, anchor="topright")
    back = _tbutton(screen, (right_frame.right - 256, right_frame.y + 44, 220, 56),
                    "返回  ESC", DIM, 18)

    pygame.draw.line(screen, (38, 46, 58),
                     (right_frame.x + 34, right_frame.y + 148),
                     (right_frame.right - 34, right_frame.y + 148), 1)

    # 中央自适应货架区域（竖版实体卡牌 / 芯片插件 / 切角数据胶囊）
    shelf_area = pygame.Rect(
        right_frame.x + 36, right_frame.y + 168,
        right_frame.w - 72, right_frame.h - 294,
    )
    rects = _shelf_rects(shelf_area, len(session.items))
    art.rack(screen, shelf_area, rects, GOLD)
    item_rects = []
    hovered_tip = None
    hovered_rect = None
    from memory_run.ui import ui_feel
    for i, item in enumerate(session.items):
        sr = rects[i]
        hov = (bg_mouse is not None and sr.collidepoint(bg_mouse) and item is not None)
        lift = ui_feel.FX.spring(("shop_item", i), hov, speed=18.0)
        draw_r = sr.move(0, -int(round(12 * lift))) if lift > 0.01 else sr
        if lift > 0.02:
            glow(screen, draw_r.centerx, draw_r.bottom + 6, int(draw_r.w * 0.55), GOLD, 0.10 * lift)
        hit = _draw_shelf_item(screen, run, session, draw_r, item, hover=hov)
        if item is not None:
            ui_feel.FX.draw_sheen(screen, draw_r, ("shop_item", i), hov, radius=18)
        item_rects.append(sr if hit is not None else None)
        if hov and item is not None:
            hovered_rect = draw_r
            kind = item.get("kind")
            if kind == "card":
                hovered_tip = card_tooltip_data(item["key"])
            elif kind == "plugin":
                hovered_tip = plugin_tooltip_data(item)
            elif kind == "rewind":
                held = int(session.map_state.revert_left) if session.map_state else 0
                hovered_tip = resource_tooltip_data("revert", held, REVERT_LIMIT)
            elif kind == "jump":
                held = int(session.map_state.merge_left) if session.map_state else 0
                hovered_tip = resource_tooltip_data("merge", held, MERGE_LIMIT)
            elif kind == "tuning" and item.get("key") == "ref_anchor":
                hovered_tip = resource_tooltip_data("ref", getattr(run, "refs", 0), 2)

    # 底部精简双按钮栏：刷新货架 + 打开整备界面
    bar_y = right_frame.bottom - 94
    bar_h = 64
    gap = 28
    half_w = (right_frame.w - 72 - gap) // 2

    can_refresh, _reason = session.can_refresh()
    refresh_rect = pygame.Rect(right_frame.x + 36, bar_y, half_w, bar_h)
    rhov = bg_mouse is not None and refresh_rect.collidepoint(bg_mouse)
    rcol = GOLD if can_refresh else DIM2
    pygame.draw.rect(screen, ((34, 28, 16) if rhov else (22, 19, 13)) if can_refresh else (12, 13, 15),
                     refresh_rect, border_radius=14)
    pygame.draw.rect(screen, GOLD if (rhov and can_refresh) else dim(rcol, 0.85),
                     refresh_rect, 2 if (rhov and can_refresh) else 1, border_radius=14)
    rtext = ("刷新次数已用完（0/4）" if session.refresh_left <= 0
             else "刷新商品 ◆1  ·  剩余 %d / 4" % session.refresh_left)
    blit_text(screen, rtext, refresh_rect.center, 18,
              WHITE if can_refresh else DIM2, bold=True, anchor="center")

    prep_rect = pygame.Rect(refresh_rect.right + gap, bar_y, half_w, bar_h)
    phov = bg_mouse is not None and prep_rect.collidepoint(bg_mouse)
    pygame.draw.rect(screen, (18, 34, 46) if phov else (12, 24, 34),
                     prep_rect, border_radius=14)
    pygame.draw.rect(screen, CYAN if phov else dim(CYAN, 0.85),
                     prep_rect, 2 if phov else 1, border_radius=14)
    gw, gh = int(run.deck.grid.w), int(run.deck.grid.h)
    dead_n = len(getattr(run.deck.grid, "dead", ()))
    prep_txt = "打开整备界面（排版 / 卖卡 / 修格%s · 内存 %d×%d）" % (
        (" 坏%d" % dead_n) if dead_n > 0 else "", gw, gh)
    blit_text(screen, prep_txt, prep_rect.center, 18, WHITE, bold=True, anchor="center")

    out = {
        "items": item_rects,
        "back": back,
        "refresh": refresh_rect,
        "open_prep": prep_rect,
        "expand_shelf": expand_shelf_rect,
        "replace": [],
        "replace_cancel": None,
    }

    if hovered_tip is not None and bg_mouse is not None:
        draw_tooltip(screen, bg_mouse, hovered_tip, avoid=hovered_rect, below=len(rects)<=4)

    if replace_item is not None:
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        screen.blit(overlay, (0, 0))
        row_h, gap = 116, 10
        height = 326 + (row_h + gap) * len(run.plugins)
        p = pygame.Rect(0, 0, 1490, height)
        p.center = W // 2, H // 2
        T.panel_block(screen, p, (12, 14, 21, 252), T.UI_AMBER_L)
        x = p.left + 44
        blit_text(screen, "插件架已满 · 选择要替换的插件", (x, p.y + 24), 36, GOLD, bold=True)
        blit_text(screen, "旧插件将销毁，不退还碎片", (p.right - 44, p.y + 38),
                  20, (255, 166, 130), anchor="topright")
        new = plugin_tooltip_data(replace_item)
        blit_text(screen, "购入  /  %s   ◆ %s" % (new["title"], replace_item.get("price", 0)),
                  (x, p.y + 88), 26, CYAN, bold=True)
        draw_wrap(screen, new["body"], (x, p.y + 132), 21, WHITE, p.w - 88, 30)
        y = p.y + 214
        for i, pid in enumerate(run.plugins):
            rr = pygame.Rect(x, y, p.w - 88, row_h)
            hot = mouse is not None and rr.collidepoint(mouse)
            pygame.draw.rect(screen, (49, 39, 26) if hot else (22, 27, 37), rr, border_radius=10)
            old = plugin_tooltip_data(pid)
            blit_text(screen, "%02d  %s" % (i + 1, old["title"]),
                      (rr.x + 22, rr.y + 10), 24, GOLD if hot else WHITE, bold=True)
            draw_wrap(screen, old["body"], (rr.x + 22, rr.y + 48), 20,
                      WHITE if hot else (183, 202, 221), rr.w - 44, 28)
            out["replace"].append(rr)
            y += row_h + gap
        cancel = pygame.Rect(p.centerx - 186, p.bottom - 86, 372, 60)
        pygame.draw.rect(screen, (15, 14, 12), cancel, border_radius=L.ss(8))
        pygame.draw.rect(screen, dim(DIM, 0.8), cancel, 1, border_radius=L.ss(8))
        blit_text(screen, "取消  ESC", cancel.center, L.ss(16), WHITE, anchor="center")
        out["replace_cancel"] = cancel
    return out
