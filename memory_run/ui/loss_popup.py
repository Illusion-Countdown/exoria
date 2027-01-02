# -*- coding: utf-8 -*-
"""物品 / 卡牌 / 插件「撕毁 / 移除」醒目提示弹窗。

凡因事件代价、惩罚房、套装合成消耗、商店替换、战中移除等导致玩家失去卡牌、插件或道具时，
弹出带撕裂红效与明确原因的浮窗，彻底消除“以为卡牌/插件莫名其妙消失是 Bug”的困惑。
"""
import math
import pygame

from memory_run.const import (
    W, H, WHITE, RED, GOLD, CYAN, DIM, PURPLE,
    blit_text, panel, glow, dim, mix,
)
from memory_run.ui import rich_text

_KIND_META = {
    "card": ("卡牌已撕毁 / 移除", "CARD REMOVED", (255, 86, 114)),
    "plugin": ("插件已卸下 / 移除", "PLUGIN REMOVED", (255, 112, 92)),
    "synth": ("套装合成消耗", "SET SYNTHESIS", GOLD),
    "item": ("道具已消耗 / 丢失", "ITEM LOST", (255, 148, 92)),
}


_POPUP_VEIL_CACHE = {}


def _blit_veil(screen, rgba):
    # 使用 BLEND_RGB_MULT 原地压暗整屏（0.37ms，比全屏 alpha 叠加快 17 倍）
    keep = max(36, min(220, int(255 - rgba[3])))
    screen.fill((keep, keep, min(255, keep + 10)), None, pygame.BLEND_RGB_MULT)


def draw_loss_popup(screen, notice, t=0.0, queue_left=0, mouse=None):
    """绘制撕毁/丢弃醒目提示弹窗，返回 {'confirm': Rect}。"""
    if not isinstance(notice, dict):
        return {}
    kind = str(notice.get("kind") or "card")
    name = str(notice.get("name") or "未知物品")
    reason = str(notice.get("reason") or "由于当前事件或系统效果，该物品已从你的配置中移除。")
    extra = str(notice.get("extra") or "")
    title, tag, col = _KIND_META.get(kind, _KIND_META["item"])

    _blit_veil(screen, (6, 4, 10, 206))

    pw, ph = 980, 520
    rect = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
    pulse = 0.08 + 0.04 * math.sin(t * 5.0)
    glow(screen, rect.centerx, rect.centery, 540, col, pulse)
    panel(screen, rect, fill=(18, 10, 16), line=col, radius=24, width=3, alpha=248)
    pygame.draw.rect(screen, col, (rect.x + 28, rect.y + 3, rect.w - 56, 4), border_radius=2)

    blit_text(screen, "> %s" % tag, (rect.x + 42, rect.y + 34), 16, col, bold=True, mono=True)
    if queue_left > 0:
        blit_text(screen, "还有 %d 条变动待确认" % queue_left,
                  (rect.right - 42, rect.y + 34), 16, DIM, anchor="topright")
    blit_text(screen, title, (rect.x + 42, rect.y + 66), 36, WHITE, bold=True)
    pygame.draw.line(screen, dim(col, 0.45), (rect.x + 40, rect.y + 124), (rect.right - 40, rect.y + 124), 1)

    # 左侧：撕裂卡牌 / 碎裂芯片程序化视觉符号
    icon_box = pygame.Rect(rect.x + 48, rect.y + 154, 210, 232)
    panel(screen, icon_box, fill=(32, 12, 20), line=dim(col, 0.72), radius=18, width=2, alpha=235)
    icx, icy = icon_box.center
    shift = int(6 + 3 * math.sin(t * 4.0))
    # 左半截撕裂片
    left_poly = [
        (icx - 58 - shift, icy - 76), (icx - 6 - shift, icy - 76),
        (icx + 4 - shift, icy - 30), (icx - 14 - shift, icy + 8),
        (icx + 2 - shift, icy + 44), (icx - 10 - shift, icy + 76),
        (icx - 58 - shift, icy + 76),
    ]
    # 右半截撕裂片
    right_poly = [
        (icx + 4 + shift, icy - 76), (icx + 58 + shift, icy - 76),
        (icx + 58 + shift, icy + 76), (icx + 0 + shift, icy + 76),
        (icx + 12 + shift, icy + 44), (icx - 4 + shift, icy + 8),
        (icx + 14 + shift, icy - 30),
    ]
    pygame.draw.polygon(screen, (52, 18, 28), left_poly)
    pygame.draw.polygon(screen, col, left_poly, 2)
    pygame.draw.polygon(screen, (52, 18, 28), right_poly)
    pygame.draw.polygon(screen, col, right_poly, 2)
    # 中心裂痕闪电
    crack = [(icx - 2, icy - 84), (icx + 8, icy - 30), (icx - 8, icy + 8),
             (icx + 8, icy + 46), (icx - 4, icy + 84)]
    pygame.draw.lines(screen, mix(col, WHITE, 0.45), False, crack, 3)
    blit_text(screen, "已移除" if kind != "synth" else "已合成",
              (icx, icon_box.bottom - 20), 15, col, bold=True, anchor="center")

    # 右侧：物品名称 + 原因说明
    tx = icon_box.right + 38
    tw = rect.right - 46 - tx
    blit_text(screen, "受影响对象", (tx, rect.y + 158), 15, DIM)
    blit_text(screen, name, (tx, rect.y + 188), 34, mix(col, WHITE, 0.25), bold=True)
    blit_text(screen, "变动原因", (tx, rect.y + 248), 15, DIM)
    used_h = rich_text.draw_rich_wrap(
        screen, reason, (tx, rect.y + 276), 22, (238, 242, 248), tw, lh=34, accent=col,
    )
    if extra:
        rich_text.draw_rich_wrap(
            screen, extra, (tx, rect.y + 286 + used_h), 18, (182, 212, 232), tw, lh=28, accent=CYAN,
        )

    # 底部确认按钮
    btn = pygame.Rect(rect.centerx - 170, rect.bottom - 88, 340, 58)
    hov = mouse is not None and btn.collidepoint(mouse)
    panel(screen, btn, fill=(46, 20, 28) if hov else (28, 14, 22),
          line=WHITE if hov else col, radius=14, width=2, alpha=245)
    blit_text(screen, "知道了  ENTER / SPACE", btn.center, 21, WHITE, bold=True, anchor="center")
    return {"confirm": btn}


def draw_gain_popup(screen, notice, t=0.0, queue_left=0, mouse=None):
    """绘制「获得新卡牌 / 新插件 / 新道具」展示弹窗（带真实竖版卡牌或八角芯片预览），返回 {'confirm': Rect}。"""
    if not isinstance(notice, dict):
        return {}
    from memory_run.ui import item_cards, item_art
    kind = str(notice.get("kind") or "card")
    name = str(notice.get("name") or "新物品")
    key_id = str(notice.get("key") or "")
    source = str(notice.get("source") or "冒险收获")
    desc = str(notice.get("desc") or "")
    rarity = int(notice.get("rarity", 0) or 0)
    upgraded = bool(notice.get("upgraded", False))

    if kind == "plugin":
        col = GOLD if rarity >= 2 else (CYAN if rarity == 1 else (112, 238, 164))
        tag = "NEW PLUGIN  //  获得新插件"
        title = "获得插件：「%s」" % name
        tip = "已存入插件背包 · 离开当前房间后将自动打开整备台方便装配"
    elif kind == "card":
        col = GOLD if (upgraded or rarity >= 2) else CYAN
        tag = "NEW CARD  //  获得新卡牌"
        title = "获得卡牌：「%s」" % name
        tip = "已存入卡牌背包 · 离开当前房间后将自动打开整备台方便拖入网格"
    else:
        col = GOLD
        tag = "NEW ITEM  //  获得新道具"
        title = "获得道具：「%s」" % name
        tip = "已收入随身道具仓"

    _blit_veil(screen, (4, 8, 16, 198))

    pw, ph = 960, 600
    rect = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
    pulse = 0.10 + 0.04 * math.sin(t * 4.5)
    glow(screen, rect.centerx, rect.centery, 540, col, pulse)
    panel(screen, rect, fill=(10, 18, 30), line=col, radius=24, width=3, alpha=248)
    pygame.draw.rect(screen, col, (rect.x + 28, rect.y + 3, rect.w - 56, 4), border_radius=2)

    blit_text(screen, "> " + tag, (rect.x + 42, rect.y + 34), 19, col, bold=True, mono=True)
    if queue_left > 0:
        blit_text(screen, "还有 %d 件新收获待查看" % queue_left,
                  (rect.right - 42, rect.y + 34), 19, GOLD, bold=True, anchor="topright")
    blit_text(screen, title, (rect.x + 42, rect.y + 70), 38, WHITE, bold=True)
    pygame.draw.line(screen, dim(col, 0.45), (rect.x + 40, rect.y + 130), (rect.right - 40, rect.y + 130), 1)

    # 左侧真实物品展示（竖版卡牌 / 八角芯片插件 / 道具图标）
    if kind == "card" and key_id:
        preview_r = pygame.Rect(rect.x + 62, rect.y + 154, 224, 308)
        glow(screen, preview_r.centerx, preview_r.centery, 180, col, 0.24)
        item_cards.draw_unified_card(screen, preview_r, key_id, upgraded=upgraded, selected=True, hover=True)
    elif kind == "plugin" and key_id:
        preview_r = pygame.Rect(rect.x + 56, rect.y + 160, 240, 294)
        glow(screen, preview_r.centerx, preview_r.centery, 180, col, 0.24)
        item_cards.draw_unified_plugin(
            screen, preview_r, key_id, name, desc, rarity=rarity, hover=True,
        )
    else:
        preview_r = pygame.Rect(rect.x + 68, rect.y + 174, 200, 220)
        panel(screen, preview_r, fill=(14, 26, 40), line=col, radius=18, width=2, alpha=238)
        if not item_art.draw(screen, key_id or "ref", preview_r.centerx, preview_r.centery, 112):
            blit_text(screen, name[:4], preview_r.center, 30, col, bold=True, anchor="center")

    # 右侧来源 + 简明效果 + 背包去向说明
    tx = preview_r.right + 44
    tw = rect.right - 46 - tx
    blit_text(screen, "获取来源", (tx, rect.y + 158), 18, DIM)
    blit_text(screen, source, (tx, rect.y + 190), 27, col, bold=True)
    blit_text(screen, "效果说明", (tx, rect.y + 244), 18, DIM)
    body = desc or "可在整备台查看详情并拖拽装配。"
    rich_text.draw_rich_wrap(screen, body, (tx, rect.y + 276), 25, (236, 244, 252), tw, lh=38, accent=col)
    tip_r = pygame.Rect(tx, rect.bottom - 172, tw, 62)
    panel(screen, tip_r, fill=(14, 28, 42), line=dim(col, 0.60), radius=12, width=1, alpha=224)
    blit_text(screen, tip, (tip_r.x + 18, tip_r.centery), 18, mix(col, WHITE, 0.35), bold=True, anchor="midleft")

    btn = pygame.Rect(rect.centerx - 190, rect.bottom - 88, 380, 58)
    hov = mouse is not None and btn.collidepoint(mouse)
    panel(screen, btn, fill=(22, 46, 62) if hov else (14, 28, 42),
          line=WHITE if hov else col, radius=14, width=2, alpha=245)
    blit_text(screen, "收入背包  ENTER / SPACE", btn.center, 23, WHITE, bold=True, anchor="center")
    return {"confirm": btn}
