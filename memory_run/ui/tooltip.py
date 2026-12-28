# -*- coding: utf-8 -*-
"""卡牌/插件悬浮说明：统一的玻璃浮层，放在鼠标旁边且不截断主要功能。"""
import pygame

from memory_run.const import W, H, blit_text, get_font, dim, mix
from memory_run.core.cards import CARD_DEFS, RARITY_CN
from memory_run.ui import redesign as R


def card_tooltip_data(card_or_key):
    """接受 Card 或 key；返回悬浮说明所需的展示数据。"""
    if isinstance(card_or_key, str):
        d = CARD_DEFS.get(card_or_key)
        if not d:
            return None
        up = False
    else:
        try:
            d = card_or_key.d
        except Exception:
            d = CARD_DEFS.get(getattr(card_or_key, "key", ""))
        up = bool(getattr(card_or_key, "up", False))
    if not d:
        return None
    rarity = int(d.get("rarity", 0) or 0)
    shape = d.get("shape", (1, 1))
    meta = "%s  ·  %d×%d  ·  Work %s  ·  每场 %s 次" % (
        RARITY_CN[min(3, max(0, rarity))], shape[0], shape[1],
        d.get("work", 0), d.get("uses", 2))
    return {
        "tag": "CARD  //  指令封片",
        "title": str(d.get("cn") or getattr(card_or_key, "key", "卡牌")) + ("++" if up else ""),
        "subtitle": str(d.get("en") or ""),
        "meta": meta,
        "body": str(d.get("desc") or ""),
        "footer": "编入随身页框阵列（且所在格未坏死）才会进入战斗牌堆；同名二合一可内联编译为 ++。",
        "accent": tuple(d.get("color", (160, 200, 220))[:3]),
    }


def plugin_tooltip_data(item):
    """item 可为 resolved_plugins 条目或含 def 的商店插件近似结构。"""
    if not item:
        return None
    pdef = item.get("def") if isinstance(item.get("def"), dict) else item
    pdef = pdef or {}
    rarity = int(pdef.get("rarity", item.get("rarity", 0)) or 0)
    colors = ((112, 238, 164), (93, 224, 255), (255, 205, 112))
    accent = colors[max(0, min(2, rarity))]
    name = item.get("name") or pdef.get("name") or pdef.get("id") or "插件"
    en = pdef.get("en") or ""
    origin = str(item.get("origin") or pdef.get("origin") or "").strip()
    body = item.get("desc") or pdef.get("desc") or ""
    meta_parts = [RARITY_CN[min(3, max(0, rarity))]]
    if origin:
        meta_parts.append("制造：%s" % origin)
    else:
        meta_parts.append("开放总线自动生效")
    return {
        "tag": "PLUGIN  //  扩展晶核",
        "title": str(name),
        "subtitle": str(en),
        "meta": "  ·  ".join(meta_parts),
        "body": str(body),
        "footer": "挂载于高阶 AI 娘插件总线；满额覆写将熔毁旧晶核释出槽位（不退款）。",
        "accent": accent,
    }


def draw_tooltip(screen, mouse, data, max_width=620):
    """在鼠标旁绘制悬浮说明；自动避开屏幕右/下边缘。"""
    if not data:
        return None
    accent = tuple(data.get("accent", (125, 215, 235))[:3])
    pad = 24
    body_font = get_font(18)
    max_body_w = max_width - pad * 2
    lines = R.wrap_lines(str(data.get("body") or ""), body_font, max_body_w, 6) or [""]
    footer_lines = R.wrap_lines(str(data.get("footer") or ""), get_font(13), max_body_w, 2)
    # 自适应布局高度：标签 + 标题 + meta + 分割 + 正文行 + 间距 + footer，确保绝不重叠
    body_line_h = 30
    footer_line_h = 22
    body_start = 142
    body_end = body_start + len(lines) * body_line_h
    if footer_lines:
        footer_start = body_end + 16
        height = footer_start + len(footer_lines) * footer_line_h + 12
    else:
        footer_start = body_end
        height = body_end + 16
    width = max_width
    mx, my = int(mouse[0]), int(mouse[1])
    x = mx + 26
    y = my + 24
    if x + width > W - 18:
        x = mx - width - 26
    if x < 18:
        x = 18
    if y + height > H - 18:
        y = my - height - 24
    if y < 18:
        y = 18
    rect = pygame.Rect(x, y, width, height)
    # 很淡的阴影 + 暗色玻璃浮层
    shadow = rect.inflate(18, 18)
    R.draw_panel(screen, shadow, accent, fill=(2, 6, 12), alpha=95, radius=24, width=0)
    R.draw_panel(screen, rect, accent, fill=(8, 17, 29), alpha=250, radius=20, width=2)
    # 顶部强调色条
    pygame.draw.line(screen, accent, (x + 4, y + 4), (x + width - 4, y + 4), 3)
    blit_text(screen, str(data.get("tag") or "INFO"), (x + pad, y + 27), 12,
              accent, bold=True, mono=True, anchor="midleft")
    blit_text(screen, str(data.get("title") or ""), (x + pad, y + 65), 30,
              (244, 251, 255), bold=True, anchor="midleft")
    subtitle = str(data.get("subtitle") or "")
    if subtitle:
        blit_text(screen, subtitle, (x + width - pad, y + 68), 14,
                  dim(accent, .90), mono=True, anchor="midright")
    blit_text(screen, str(data.get("meta") or ""), (x + pad, y + 98), 14,
              (159, 184, 202), anchor="midleft")
    pygame.draw.line(screen, dim(accent, .36), (x + pad, y + 116),
                     (x + width - pad, y + 116), 1)
    ty = y + body_start
    for line in lines:
        blit_text(screen, line, (x + pad, ty), 18, (213, 228, 240), anchor="midleft")
        ty += body_line_h
    if footer_lines:
        pygame.draw.line(screen, dim(accent, .20), (x + pad, y + body_end + 1),
                         (x + width - pad, y + body_end + 1), 1)
        fy = y + footer_start
        for i, line in enumerate(footer_lines):
            blit_text(screen, line, (x + pad, fy + i * footer_line_h), 13,
                      mix(accent, (226, 238, 248), .52), anchor="midleft")
    return rect
