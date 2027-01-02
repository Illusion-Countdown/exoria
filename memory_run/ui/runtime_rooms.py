# -*- coding: utf-8 -*-
"""运行层事件 / 奖励 / 惩罚房间的面板绘制（AVG 对话先行 → 居中决策条 + 卡牌/插件悬停预览）。

只读 ``RuntimeSession`` 与 ``RunState``，返回可点击区域 ``ui``；不改状态、不结算。
复用现有游戏美术资源（自机高清立绘 + enemy_art 真实敌人/进程图集 + tooltip 悬浮预览）。
"""
import pygame
from memory_run.ui import npc_art

from memory_run.const import (
    W, H, WHITE, DIM, CYAN, AMBER, GREEN, GOLD, PURPLE, RED, MAGENTA,
    blit_text, text_w, glow, panel, dim, mix,
)
from memory_run.core.cards import CARD_DEFS
from memory_run.content import plugin_pool
from memory_run.run import event_effects
from memory_run.ui import dialogue_ui
from memory_run.ui import redesign as R
from memory_run.ui import reward_gallery
from memory_run.ui.tooltip import card_tooltip_data, plugin_tooltip_data, draw_tooltip

EVENT_COLOR = (110, 196, 245)
REWARD_COLOR = (118, 214, 152)
PUNISH_COLOR = (242, 106, 122)
BG = (7, 10, 16)
TEXT_MID = (196, 210, 224)
COST_COLOR = (255, 158, 146)
GAIN_COLOR = (122, 240, 188)

_GRADIENT_CACHE = {}

# 按事件/惩罚 ID 映射到游戏内已有敌人贴图，充分复用美术资源。
_NPC_ART_HINTS = (
    ("LOH", "LOH"),
    ("GATE", "GATE"),
    ("CYCLER", "CYCLER"),
    ("RETRY", "RUNNER"),
    ("LOOP", "RUNNER"),
    ("CACHE", "LEAK"),
    ("HOT_SWAP", "WARD"),
    ("RECURSION", "SPLITTER"),
    ("ORPHAN", "WORKER"),
    ("AUDIT", "AD_SERVER"),
    ("POPUP", "POPUP"),
    ("AD_", "AD_SERVER"),
    ("WEBHOOK", "MARKSMAN"),
    ("CIRCUIT", "GATE"),
    ("SERVICE", "WARD"),
    ("ZERO_DOWNTIME", "WARD"),
    ("OOM", "BRUTE"),
    ("DEADLOCK", "GATE"),
    ("LEAK", "LEAK"),
    ("THRASH", "RUNNER"),
    ("CORRUPT", "SHORT"),
)


# ---------------------------------------------------------------- 文案
def _card_cn(key):
    return str((CARD_DEFS.get(key) or {}).get("cn") or key)


def effect_text(eff):
    """把一条效果写成简洁直观的代价 / 收益标签（降低阅读成本）。"""
    kind = eff.get("type")
    delta = int(eff.get("delta", 0) or 0)
    count = int(eff.get("count", 1) or 1)
    if kind == "memory_cells":
        return "内存格 +%d" % delta
    if kind == "work_cap":
        return "工作上限 +%d" % delta
    if kind == "write_power":
        return "WRITE 伤害 +%d（同步 +ATK）" % delta
    if kind == "atk":
        return "攻击力 ATK %+d" % delta
    if kind == "crit_rate":
        return "暴击率 %+d%%" % delta
    if kind == "crit_dmg":
        return "暴击伤害 %+d%%" % delta
    if kind == "card_uses":
        return "洗回次数 等级 +%d（每牌多用 %d 轮）" % (delta, delta)
    if kind == "stat_level":
        from memory_run.run.runstate import STAT_LEVEL_DEFS
        sdef = STAT_LEVEL_DEFS.get(eff.get("stat"), {})
        cn = sdef.get("cn") or str(eff.get("stat") or "属性")
        per = sdef.get("per_level", "")
        return ("%s 等级 +%d（%s）" % (cn, delta, per)) if per else ("%s 等级 +%d" % (cn, delta))
    if kind == "backpack_capacity":
        return "存储 +%d 格（每 2 格 +1 手牌）" % delta
    if kind == "work_regen_pct":
        return "工作回充 +%d%%" % int(eff.get("pct", 0) or 0)
    if kind == "write_damage_pct":
        return "WRITE +%d%%" % int(eff.get("pct", 0) or 0)
    if kind == "rewind":
        return "REVERT +%d" % delta
    if kind == "jump":
        return "MERGE +%d" % delta
    if kind == "ref":
        return "REF 锚点 +%d" % delta
    if kind == "shop_slots":
        return "商店货架 +%d 格" % delta
    if kind == "card_draft":
        tier = eff.get("rarity")
        tag = ("稀有牌" if tier == 2
               else ("高阶牌" if tier is not None else "卡牌"))
        show = max(1, int(eff.get("show", 4) or 4))
        return "%s %d选%d%s" % (
            tag, show, min(show, max(1, count)),
            "（++）" if eff.get("upgraded") else "")
    if kind == "card_work_discount":
        return "自选 %d 张牌减费 −1" % count
    if kind == "grant_set_piece":
        return "套装组件 ×%d" % count
    if kind == "uninstall_random_plugin":
        return "卸下 %d 枚插件" % count
    if kind == "hp":
        return "生命 +%d" % delta if delta > 0 else "生命 -%d" % (-delta)
    if kind == "max_hp":
        if delta > 0 and eff.get("heal_same"):
            return "生命上限 +%d（同步回血）" % delta
        return "生命上限 +%d" % delta if delta > 0 else "生命上限 -%d" % (-delta)
    if kind == "speed":
        return "移速 +%d" % delta if delta > 0 else "移速 -%d" % (-delta)
    if kind == "shards":
        return "碎片 +%d" % delta if delta > 0 else "碎片 -%d" % (-delta)
    if kind == "card":
        return "卡牌「%s」" % _card_cn(eff.get("key")) if count == 1 else "卡牌「%s」×%d" % (_card_cn(eff.get("key")), count)
    if kind == "card_random":
        return "随机卡牌 ×%d" % count
    if kind == "card_random_upgraded":
        return "随机 ++ 卡牌 ×%d" % count
    if kind == "repair_dead":
        return "修复坏死格 ×%d" % count
    if kind == "lose_card":
        return "失去 %d 张随机牌" % count
    if kind == "remove_card":
        return "交出「%s」" % _card_cn(eff.get("key")) if count == 1 else "交出「%s」×%d" % (_card_cn(eff.get("key")), count)
    if kind == "remove_rarity_card":
        return "交出 %d 张稀有牌" % count
    if kind == "remove_upgraded_card":
        return "交出 %d 张 ++ 牌" % count
    if kind == "uninstall_plugin":
        return "交出 %d 枚插件" % count
    if kind == "plugin_draft":
        show = max(1, int(eff.get("show", 3) or 3))
        return "插件 %d选%d" % (show, min(show, max(1, count)))
    if kind == "hand_limit":
        return "手牌上限 +%d" % delta
    if kind == "copy_card":
        return "复制 %d 张已有牌" % count
    if kind == "upgrade_card":
        key = eff.get("key")
        return ("「%s」升级 ++" % _card_cn(key) if key
                else "自选 %d 张牌升级 ++" % count)
    if kind == "grant_plugin":
        if eff.get("id"):
            return "插件「%s」" % plugin_pool.plugin_name(eff.get("id"))
        return "随机插件 ×1"
    if kind == "lose_plugin":
        return "失去 %d 枚插件" % count
    if kind == "plugin_capacity":
        return "插件槽 +%d" % delta if delta > 0 else "插件槽 -%d" % (-delta)
    if kind == "necro":
        return "坏死格 +%d" % count
    return str(kind)


def effects_text(effects, empty="无"):
    texts = [effect_text(eff) for eff in (effects or [])]
    return "、".join(texts) if texts else empty


def option_cost_text(opt, empty="无"):
    parts = [event_effects.require_text(req) for req in (opt.get("requires") or [])]
    parts.extend(effect_text(eff) for eff in (opt.get("cost") or []))
    return "；".join(parts) if parts else empty


def _option_preview_items(opt):
    """提取选项里涉及的具体卡牌或插件，用于渲染可鼠标悬浮预览的子块标签。"""
    out = []
    seen = set()
    for role, effs in (("cost", opt.get("cost") or []), ("gain", opt.get("gain") or [])):
        for eff in effs:
            if not isinstance(eff, dict):
                continue
            kind = eff.get("type")
            if kind in ("card", "remove_card", "upgrade_card") and eff.get("key"):
                ckey = str(eff["key"])
                sig = ("card", ckey)
                if sig in seen or ckey not in CARD_DEFS:
                    continue
                seen.add(sig)
                d = CARD_DEFS[ckey]
                tip = card_tooltip_data(ckey)
                if tip:
                    out.append({
                        "kind": "card",
                        "label": "卡牌 · %s" % (d.get("cn") or ckey),
                        "accent": tuple(d.get("color", CYAN)[:3]),
                        "tooltip": tip,
                        "role": role,
                    })
            elif kind == "grant_plugin" and eff.get("id"):
                pid = str(eff["id"])
                sig = ("plugin", pid)
                if sig in seen:
                    continue
                seen.add(sig)
                pdef = plugin_pool.get_plugin(pid)
                if pdef:
                    tip = plugin_tooltip_data(pdef)
                    if tip:
                        out.append({
                            "kind": "plugin",
                            "label": "插件 · %s" % (pdef.get("name") or pid),
                            "accent": tuple(tip.get("accent", GOLD)[:3]),
                            "tooltip": tip,
                            "role": role,
                        })
    return out


def _localize_log(lines):
    """把结算器日志里的卡牌 key 换成玩家看到的中文卡名。"""
    out = []
    keys = sorted(CARD_DEFS, key=len, reverse=True)
    for raw in lines or []:
        text = str(raw)
        for key in keys:
            text = text.replace("「%s」" % key, "「%s」" % _card_cn(key))
            text = text.replace(key, "「%s」" % _card_cn(key))
        text = text.replace("随机获得 「", "随机获得「")
        text = text.replace("work", "工作内存").replace("WRITE", "写入")
        out.append(text)
    return out


def _wrap(text, size, max_w, bold=False):
    lines = []
    for raw in str(text).split("\n"):
        if not raw:
            lines.append("")
            continue
        cur = ""
        for ch in raw:
            if cur and text_w(cur + ch, size, bold=bold) > max_w:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
    return lines or [""]


def _paragraphs(screen, paragraphs, x, y, max_w, size=24, color=WHITE,
                line_h=40, gap=12, bold=False):
    for para in paragraphs or []:
        for line in _wrap(para, size, max_w, bold):
            blit_text(screen, line, (x, y), size, color, bold=bold)
            y += line_h
        y += gap
    return y


def _npc_name(content):
    chars = [str(c) for c in (content.get("characters") or []) if str(c) and str(c) != "我"]
    return chars[0] if chars else ""


def _npc_concept(content):
    return str(content.get("npc_concept") or "").strip()


def _npc_enemy_kind(content):
    eid = str(content.get("id") or "").upper()
    for token, kind in _NPC_ART_HINTS:
        if token in eid:
            return kind
    if content.get("mode") == "npc":
        return "WORKER"
    return None


def _pilot_name(run):
    girl = getattr(run, "girl", None)
    if isinstance(girl, dict) and girl.get("name"):
        return str(girl["name"])
    gid = str(getattr(run, "girl_id", "deepseek") or "deepseek")
    return "DeepSeek" if gid == "deepseek" else gid.upper()


def _parse_speaker(line, pilot_name, npc_name, npc_concept=""):
    """按对话内容智能判断说话人、站位、右侧标签与概念小字注释。"""
    s = str(line or "").strip()
    if npc_name:
        if (s.startswith("我：") or "我问" in s or "我说" in s or "我答" in s
                or "我仰头" in s or "我笑了笑" in s
                or (s.startswith("「") and "我" in s and "它" not in s and "他" not in s and "她" not in s)):
            return pilot_name, "left", "自机回应", ""
        if (s.startswith(npc_name) or "「" in s and (
                "它" in s or "他" in s or "她" in s or "说" in s or "喊" in s
                or "问" in s or "笑" in s or npc_name in s)):
            return npc_name, "right", "", npc_concept
    if s.startswith("「") and not npc_name:
        return "系统回响", "right", "SIGNAL", ""
    if s.startswith("我") or "我" in s[:6]:
        return pilot_name, "left", "现场观察", ""
    return ("林海记录", "center", "EVENT LOG", "")


def _v_gradient(w, h, top_alpha, bot_alpha, color=(5, 10, 18)):
    """生成并缓存柔和无边框垂直透明渐变层，替代生硬的矩形框。"""
    key = (w, h, top_alpha, bot_alpha, color)
    surf = _GRADIENT_CACHE.get(key)
    if surf is not None:
        return surf
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    r, g, b = color
    for yy in range(h):
        k = yy / float(max(1, h - 1))
        a = int(round(top_alpha + (bot_alpha - top_alpha) * k))
        if a > 0:
            pygame.draw.line(surf, (r, g, b, max(0, min(255, a))), (0, yy), (w, yy))
    _GRADIENT_CACHE[key] = surf
    return surf


# ---------------------------------------------------------------- 部件
def _button(screen, rect, label, color, enabled=True, selected=False, size=24, hover=False):
    r = pygame.Rect(rect)
    fill = (24, 36, 50) if (hover and enabled) else ((15, 23, 34) if enabled else (11, 14, 19))
    if selected and enabled:
        fill = (22, 38, 46)
        glow(screen, r.centerx, r.centery, r.w * 0.48, color, 0.12)
    pygame.draw.rect(screen, fill, r, border_radius=14)
    pygame.draw.rect(screen, color if enabled else (52, 62, 76), r,
                     3 if (selected or (hover and enabled)) else 2, border_radius=14)
    blit_text(screen, label, r.center, size,
              WHITE if enabled else DIM, bold=True, anchor="center")
    return r


def _stage_bg(screen, run, accent, t, content=None):
    layer = "runtime"
    if run is not None and getattr(run, "map", None) is not None:
        layer = str((getattr(run.map, "data", None) or {}).get("layer") or "runtime")
    from .branch_art import district, setting
    screen.blit(district(setting(content,accent==PUNISH_COLOR)) or R.background(layer),(0,0))
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((4, 8, 15, 110))
    screen.blit(veil, (0, 0))
    # 顶部柔和渐变头带（取代厚重实心黑块）
    screen.blit(_v_gradient(W, 180, 210, 0, (6, 11, 19)), (0, 0))
    pygame.draw.line(screen, dim(accent, 0.45), (100, 134), (W - 100, 134), 1)


def _header(screen, session, run, accent):
    kind_label = ("NODE EVENT  //  林海事件 · 高危异变" if session.kind == "punishment"
                  else ("NODE EVENT  //  林海事件 · 奇遇" if session.kind == "event"
                        else "NODE EVENT  //  林海事件 · 澄光补给"))
    depth_tag = str((session.content or {}).get("_node_depth_label") or "").strip()
    if depth_tag:
        kind_label = "%s  ·  %s" % (kind_label, depth_tag)
    blit_text(screen, kind_label, (112, 30), 17, accent, bold=True, mono=True)
    blit_text(screen, session.title, (112, 62), 40, WHITE, bold=True)
    if run is None:
        return
    g = getattr(getattr(run, "deck", None), "grid", None)
    mem_str = ("%d×%d(坏%d)" % (int(g.w), int(g.h), len(g.dead))) if g is not None else "--"
    plg_str = "%d/%d" % (len(getattr(run, "plugins", []) or []),
                         int(getattr(run, "plugin_capacity", 3) or 3))
    text = "HP %.0f/%.0f   ·   碎片 %d   ·   内存 %s   ·   插件 %s   ·   移速 %.0f" % (
        float(run.hp), float(run.max_hp), int(getattr(run, "shards", 0)),
        mem_str, plg_str, float(getattr(run, "speed", 0)))
    blit_text(screen, text, (W - 220, 82), 19, TEXT_MID, anchor="topright", mono=True)


def _draw_stage_characters(screen, session, run, accent, speaking_side, t, choice_mode=False):
    """人形角色以膝上近景入画，机械体沿用完整展示区。"""
    gid = str(getattr(run, "girl_id", "deepseek") or "deepseek")
    npc_name = _npc_name(session.content)
    npc_kind = _npc_enemy_kind(session.content)
    has_npc = bool(npc_kind or npc_name)
    if choice_mode:
        # 决策态：左右完整大立绘分列两侧，把舞台正中央优雅让给居中选项条！
        left_cx = 355 if has_npc else 440
        foot_y = 1230
        max_h = 840
        right_cx = 2195
        right_cy = 600
        right_size = 495
    else:
        left_cx = 560
        foot_y = 1096
        max_h = 861
        right_cx = 1960
        right_cy = 619
        right_size = 650

    top = 258 if choice_mode else 198
    height = 1690 if choice_mode else 1570
    dialogue_ui.draw_pilot_stage(
        screen, girl_id=gid, cx=left_cx, foot_y=top+height, portrait_top=top,
        max_h=height, active=(speaking_side in ("left", "both", "center")),
        with_whale=(not choice_mode), t=t,
    )
    if has_npc:
        if npc_name.lower() == "claude":
            dialogue_ui.draw_pilot_stage(
                screen, girl_id="claude", cx=right_cx, foot_y=top+height, portrait_top=top,
                max_h=height, active=(speaking_side in ("right", "both")),
                with_whale=False, t=t,
            )
            plate_y = foot_y - 36
        elif npc_art.draw(
            screen, npc_name, pygame.Rect(right_cx - 310, foot_y - max_h, 620, max_h - 60),
            active=speaking_side in ("right", "both"), portrait_top=top,
        ):
            plate_y = foot_y - 36
        else:
            if npc_kind == "LOH":
                # Rest the two feet on the corridor floor rather than bobbing in midair.
                right_cy = 868 if choice_mode else 712
                floor_y = right_cy + round(.53 * right_size)
                shadow = pygame.Surface((right_size + 120, 54), pygame.SRCALPHA)
                pygame.draw.ellipse(shadow, (7, 5, 20, 124), shadow.get_rect())
                screen.blit(shadow, shadow.get_rect(center=(right_cx, floor_y)))
            dialogue_ui.draw_enemy_showcase(
                screen, npc_kind, cx=right_cx, cy=right_cy,
                size=right_size, accent=accent,
                active=(speaking_side in ("right", "both")), t=t,
            )
            plate_y = right_cy + int(right_size*.63) + (20 if npc_kind == "LOH" else 0)
        if npc_name and (choice_mode or speaking_side != "right"):
            # 去框化透明排版名牌（告别偷懒矩形框：柔和暗雾 + 大字主名 + 细光丝 + 概念副注）
            concept = _npc_concept(session.content)
            pw = max(280, int(text_w(npc_name, 25, bold=True)) + 64,
                     int(text_w(concept, 14)) + 56 if concept else 0)
            plate_y = min(plate_y, 1190 if choice_mode else 1070)
            ph = 76 if concept else 48
            mist = pygame.Surface((pw, ph), pygame.SRCALPHA)
            for mx in range(pw):
                f = 1.0 - abs((mx / float(max(1, pw - 1))) * 2.0 - 1.0)
                a = int(150 * (f ** 1.25))
                pygame.draw.line(mist, (5, 11, 20, a), (mx, 0), (mx, ph - 1))
            screen.blit(mist, (right_cx - pw // 2, plate_y))
            blit_text(screen, npc_name, (right_cx, plate_y + (22 if concept else 24)), 25,
                      WHITE, bold=True, anchor="center", shadow=2)
            # 短渐隐装饰光丝
            lw = min(140, pw - 60)
            ls = pygame.Surface((lw, 2), pygame.SRCALPHA)
            for lx in range(lw):
                f = 1.0 - abs((lx / float(max(1, lw - 1))) * 2.0 - 1.0)
                ls.set_at((lx, 0), accent + (int(210 * f),))
            screen.blit(ls, (right_cx - lw // 2, plate_y + 42))
            if concept:
                blit_text(screen, concept, (right_cx, plate_y + 58), 14,
                          mix(accent, WHITE, 0.36), anchor="center", shadow=1)


    if not choice_mode:
        screen.blit(_v_gradient(W, 340, 0, 255), (0, H-340))


def _draw_choice_bar(screen, rect, opt, index, accent, unavailable=False,
                     reason="", hover=False, mouse=None, run=None):
    """AVG 经典居中横向决策条：字大清晰、严格居中、支持卡牌/插件子块悬停预览。"""
    from memory_run.ui import ui_feel
    _k = ui_feel.FX.spring(("choice", index), hover and not unavailable, speed=18.0)
    r = pygame.Rect(rect).inflate(int(round(18 * _k)), int(round(6 * _k)))
    if unavailable:
        fill = (10, 14, 20)
        border = (54, 64, 78)
        bg_alpha = 148
    elif hover:
        fill = mix((13, 24, 38), accent, 0.24)
        border = accent
        bg_alpha = 216
    else:
        fill = (9, 17, 28)
        border = dim(accent, 0.42)
        bg_alpha = 172
    if hover and not unavailable:
        glow(screen, r.centerx, r.centery, int(r.w * 0.42), accent, 0.14)
    panel(screen, r, fill=fill, line=border, radius=18,
          width=2 if (hover and not unavailable) else 1, alpha=bg_alpha)
    # 左右柔和强调边线
    side_col = accent if not unavailable else (54, 64, 78)
    pygame.draw.rect(screen, side_col, (r.x + 2, r.y + 20, 4, r.h - 40), border_radius=2)

    # 左侧居中菱形/圆角数字序号
    badge = pygame.Rect(r.x + 26, r.centery - 24, 48, 48)
    panel(screen, badge,
          fill=(18, 34, 50) if (hover and not unavailable) else (14, 22, 34),
          line=accent if not unavailable else (66, 74, 86), radius=12, width=2 if hover else 1, alpha=245)
    blit_text(screen, str(index + 1), badge.center, 22,
              WHITE if not unavailable else DIM, bold=True, mono=True, anchor="center")

    # 右侧不可用原因或轻量操作提示
    if unavailable:
        tag = reason if reason and len(reason) <= 16 else "条件未满足"
        blit_text(screen, tag, (r.right - 26, r.y + 28), 16, COST_COLOR,
                  bold=True, anchor="midright")

    # 预览子块（若该选项包含具体卡牌或插件）
    previews = _option_preview_items(opt)
    has_chips = bool(previews)

    # 标题大字严格水平居中
    title_y = r.y + (34 if has_chips else 42)
    blit_text(screen, opt.get("label", "?"), (r.centerx, title_y), 28,
              WHITE if not unavailable else DIM, bold=True, anchor="center")

    # 代价/条件 + 预期收益（高危异变选项突出显示实时逆转暴击率，含命运插件加成！）
    cost_txt = "代价：" + option_cost_text(opt)
    anom_base = float(opt.get("anomaly_chance") or 0.0)
    anom_bonus = run.anomaly_crit_bonus() if (run is not None and hasattr(run, "anomaly_crit_bonus")) else 0.0
    anom_chance = min(0.95, anom_base + anom_bonus) if anom_base > 0.0 else 0.0
    anom_gain = opt.get("anomaly_gain") or []
    if anom_chance > 0.0 and anom_gain:
        gain_txt = "逆转(%d%%)：免代价并%s" % (int(round(anom_chance * 100)), effects_text(anom_gain))
        gain_col = GOLD if not unavailable else DIM
    else:
        gain_txt = "收益：" + effects_text(opt.get("gain") or [])
        gain_col = GAIN_COLOR if not unavailable else DIM
    max_line_w = r.w - 190
    if text_w(cost_txt + "    |    " + gain_txt, 19) <= max_line_w:
        # 较短时合并居中展示，视觉更轻盈紧凑
        row_y = r.y + (78 if has_chips else 100)
        cw = text_w(cost_txt, 19)
        sep_w = text_w("   ·   ", 19)
        gw = text_w(gain_txt, 19)
        start_x = r.centerx - (cw + sep_w + gw) // 2
        blit_text(screen, cost_txt, (start_x, row_y), 19,
                  COST_COLOR if not unavailable else (136, 124, 132), anchor="midleft")
        blit_text(screen, "   ·   ", (start_x + cw, row_y), 19,
                  (86, 104, 122), anchor="midleft")
        blit_text(screen, gain_txt, (start_x + cw + sep_w, row_y), 19,
                  gain_col, bold=(anom_chance > 0.0), anchor="midleft")
        chip_y = row_y + 38
    else:
        row1_y = r.y + (72 if has_chips else 84)
        c_ln = _wrap(cost_txt, 18, max_line_w)[0]
        g_ln = _wrap(gain_txt, 18, max_line_w)[0]
        blit_text(screen, c_ln, (r.centerx, row1_y), 18,
                  COST_COLOR if not unavailable else (136, 124, 132), anchor="center")
        blit_text(screen, g_ln, (r.centerx, row1_y + 30), 18,
                  gain_col, bold=(anom_chance > 0.0), anchor="center")
        chip_y = row1_y + 62

    # 居中渲染可悬停预览的卡牌/插件子块
    chip_hits = []
    if has_chips:
        gap = 16
        specs = []
        for pv in previews[:3]:
            lbl = pv["label"] + "（悬停预览）"
            pw = max(180, int(text_w(lbl, 15, bold=True)) + 34)
            specs.append((pv, lbl, pw))
        total_w = sum(s[2] for s in specs) + gap * (len(specs) - 1)
        cx0 = r.centerx - total_w // 2
        cy = min(r.bottom - 24, chip_y)
        for pv, lbl, pw in specs:
            cr = pygame.Rect(cx0, cy - 18, pw, 36)
            chov = mouse is not None and cr.collidepoint(mouse)
            ac = pv["accent"]
            panel(screen, cr, fill=mix((10, 18, 28), ac, 0.34 if chov else 0.16),
                  line=ac if chov else dim(ac, 0.85), radius=10,
                  width=2 if chov else 1, alpha=245)
            blit_text(screen, lbl, cr.center, 15, WHITE if chov else ac,
                      bold=True, anchor="center")
            chip_hits.append((cr, pv["tooltip"]))
            cx0 += pw + gap
    ui_feel.FX.draw_sheen(screen, r, ("choice", index), hover and not unavailable,
                          color=accent, radius=18)
    return chip_hits


# ---------------------------------------------------------------- 主入口
def draw_runtime_session(screen, session, run, t=0.0, mouse=None):
    """绘制当前事件/奖励/惩罚会话；返回 {"options": [...], "confirm": Rect, ...}。"""
    if session.kind == "reward" or getattr(session, "picker", None) is not None:
        return reward_gallery.draw(screen, session, run, t,
                                   effects_text, _localize_log, mouse=mouse)
    accent = PUNISH_COLOR if session.kind == "punishment" else EVENT_COLOR
    _stage_bg(screen, run, accent, t, session.content)
    _header(screen, session, run, accent)

    ui = {
        "options": [], "confirm": None, "back": None, "continue": None,
        "dialogue_next": None, "dialogue_skip": None, "dialogue_replay": None,
        "preview_chips": [],
    }
    pilot = _pilot_name(run)
    npc = _npc_name(session.content)
    lines = session.dialogue_lines

    # ---- 阶段 1：AVG 对话先行（逐句推进，支持跳过直接做决策）
    if (not getattr(session, "dialogue_done", True)) and session.phase in ("choose", "intro") and lines:
        idx = max(0, min(len(lines) - 1, int(getattr(session, "dialogue_idx", 0))))
        cur_line = lines[idx]
        npc_concept = _npc_concept(session.content)
        speaker, side, tag, sp_sub = _parse_speaker(cur_line, pilot, npc, npc_concept)
        _draw_stage_characters(screen, session, run, accent, side, t, choice_mode=False)
        is_last = (idx >= len(lines) - 1)
        box_ui = dialogue_ui.draw_avg_box(
            screen,
            speaker=speaker,
            text=cur_line,
            t=t,
            accent=accent if side != "left" else CYAN,
            tag=tag,
            speaker_sub=sp_sub,
            progress="对话 %d / %d" % (idx + 1, len(lines)),
            skip_label="跳过对话 → 选项",
            next_label=("点击 / Space 进入决策" if is_last else "点击 / Space 下一句"),
            mouse=mouse,
        )
        ui["dialogue_next"] = box_ui["box"]
        ui["dialogue_skip"] = box_ui["skip"]
        return ui

    # ---- 无分支线性事件（保留兼容）
    if session.content.get("structure") == "linear":
        _draw_stage_characters(screen, session, run, accent, "both", t, choice_mode=False)
        text_seq = (session.content.get("after") if session.phase == "after"
                    else session.content.get("body")) or ["..."]
        body_txt = "\n".join(str(x) for x in text_seq[:3])
        btn_lbl = (session.content.get("continue_label") or "继续") if session.phase == "intro" else "继续前进"
        box_ui = dialogue_ui.draw_avg_box(
            screen, speaker=session.title, text=body_txt, t=t, accent=accent,
            tag="出口事件", choices=[("continue", btn_lbl, accent)],
            next_label=None, mouse=mouse,
        )
        if box_ui["choices"]:
            ui["continue"] = box_ui["choices"][0][1]
        return ui

    # ---- 阶段 2：AVG 视觉小说居中决策态（左右保留角色近景 + 顶部无框渐变台词 + 正中紧凑选项条）
    if session.phase == "choose":
        _draw_stage_characters(screen, session, run, accent, "both", t, choice_mode=True)
        # 正中紧凑横向决策条参数（顶部语境台词、提示与底部重看按钮沿同一中心轴对齐）
        opts = session.options
        n = max(1, len(opts))
        has_npc = bool(_npc_enemy_kind(session.content) or npc)
        bar_w = 1040 if has_npc else 1120
        bar_x = (W // 2 - bar_w // 2) if has_npc else (W // 2 - bar_w // 2 + 120)
        axis_x = bar_x + bar_w // 2

        # 顶部全宽无缝透明渐变语境提示（彻底去掉方框与左右硬边）
        if lines:
            top_grad = _v_gradient(W, 165, 145, 0, (6, 12, 22))
            screen.blit(top_grad, (0, 136))
            last_line = lines[-1]
            wrapped = _wrap(last_line, 22, bar_w + 40)[:2]
            ly = 194 if len(wrapped) == 1 else 176
            for ln in wrapped:
                blit_text(screen, ln, (axis_x, ly), 22, (224, 236, 248), anchor="center")
                ly += 34

        bar_heights = [178 if _option_preview_items(o) else 148 for o in opts]
        gap = 22
        total_h = sum(bar_heights) + gap * max(0, n - 1)
        y_cur = max(310, (H - 120) // 2 - total_h // 2 + 30)

        prompt = ("高危异变博弈：选高危项搏逆转暴击，或选稳妥项止损（点击或按 1–%d）" % n
                  if session.kind == "punishment"
                  else "做出你的决策（点击或按数字键 1–%d）" % n)
        blit_text(screen, prompt, (axis_x, y_cur - 34), 20,
                  dim(accent, 0.95), bold=True, anchor="center")

        hovered_tooltip = None
        for i, opt in enumerate(opts):
            bh = bar_heights[i]
            cr = pygame.Rect(bar_x, y_cur, bar_w, bh)
            errors = event_effects.check_option(run, opt)
            hov = mouse is not None and cr.collidepoint(mouse)
            chips = _draw_choice_bar(
                screen, cr, opt, i, accent,
                unavailable=bool(errors),
                reason=(errors[0] if errors else ""),
                hover=hov,
                mouse=mouse,
                run=run,
            )
            ui["options"].append(cr)
            if errors:
                ui.setdefault("_disabled", []).append((cr, errors[0]))
            for chip_rect, tip_data in chips:
                ui["preview_chips"].append((chip_rect, tip_data))
                if mouse is not None and chip_rect.collidepoint(mouse):
                    hovered_tooltip = tip_data
            y_cur += bh + gap

        # 底部柔和透明渐变 + 轻量「重看对话」幽灵按钮
        screen.blit(_v_gradient(W, 130, 0, 175, (5, 9, 16)), (0, H - 130))
        if lines:
            rep_r = pygame.Rect(bar_x + bar_w // 2 - 84, H - 76, 168, 40)
            rhov = mouse is not None and rep_r.collidepoint(mouse)
            panel(screen, rep_r, fill=(18, 30, 44) if rhov else (9, 16, 26),
                  line=accent if rhov else dim(accent, 0.50), radius=12,
                  width=2 if rhov else 1, alpha=210)
            blit_text(screen, "重看前段对话", rep_r.center, 15,
                      WHITE if rhov else TEXT_MID, bold=True, anchor="center")
            ui["dialogue_replay"] = rep_r

        if session.error:
            blit_text(screen, _localize_log([session.error])[0],
                      (bar_x + bar_w // 2, y_cur + 16), 20, COST_COLOR, bold=True, anchor="center")
        # 鼠标悬停在卡牌/插件子块上时，在最顶层绘制高清悬浮详情卡！
        if hovered_tooltip is not None and mouse is not None:
            draw_tooltip(screen, mouse, hovered_tooltip)
        return ui

    # ---- 强制单步惩罚 intro
    if session.kind == "punishment" and session.phase == "intro":
        _draw_stage_characters(screen, session, run, accent, "right", t, choice_mode=False)
        effs = list(session.content.get("cost") or session.content.get("effects") or [])
        body = "代价：" + effects_text(effs)
        box_ui = dialogue_ui.draw_avg_box(
            screen, speaker="系统惩罚", text=body, t=t, accent=accent,
            tag="MANDATORY", choices=[("confirm", "接受惩罚", accent)],
            next_label=None, mouse=mouse,
        )
        if box_ui["choices"]:
            ui["confirm"] = box_ui["choices"][0][1]
        return ui

    # ---- 阶段 3：确认预览浮窗（确认选择 / 返回重选 + 同样支持悬停预览卡牌/插件）
    if session.phase == "preview":
        _draw_stage_characters(screen, session, run, accent, "both", t, choice_mode=True)
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((3, 6, 12, 156))
        screen.blit(ov, (0, 0))
        preview = session.preview() or {}
        box = pygame.Rect(W // 2 - 520, 320, 1040, 680)
        panel(screen, box, fill=(10, 17, 27), line=accent, radius=24, width=2, alpha=248)
        pygame.draw.rect(screen, accent, (box.x + 28, box.y + 1, box.w - 56, 4), border_radius=2)
        blit_text(screen, "CONFIRM DECISION  //  确认决策", (box.centerx, box.y + 38),
                  15, accent, bold=True, mono=True, anchor="center")
        blit_text(screen, preview.get("label", ""), (box.centerx, box.y + 88),
                  36, WHITE, bold=True, anchor="center")
        pygame.draw.line(screen, (42, 62, 82), (box.x + 56, box.y + 136),
                         (box.right - 56, box.y + 136), 1)
        yy = box.y + 172
        blit_text(screen, "代价 / 条件", (box.centerx, yy), 19, COST_COLOR, bold=True, anchor="center")
        yy += 38
        for ln in _wrap(option_cost_text(preview), 24, box.w - 120)[:2]:
            blit_text(screen, ln, (box.centerx, yy), 24, WHITE, anchor="center")
            yy += 38
        yy += 24
        blit_text(screen, "预期收益", (box.centerx, yy), 19, GAIN_COLOR, bold=True, anchor="center")
        yy += 38
        for ln in _wrap(effects_text(preview.get("gain")), 24, box.w - 120)[:2]:
            blit_text(screen, ln, (box.centerx, yy), 24, (190, 248, 220), anchor="center")
            yy += 38

        # 确认窗内也提供卡牌/插件悬停预览子块
        previews = _option_preview_items(preview)
        hovered_tooltip = None
        if previews:
            yy += 16
            gap = 16
            specs = [(pv, pv["label"] + "（悬停预览）",
                      max(200, int(text_w(pv["label"] + "（悬停预览）", 16, bold=True)) + 36))
                     for pv in previews[:3]]
            cx0 = box.centerx - (sum(s[2] for s in specs) + gap * (len(specs) - 1)) // 2
            for pv, lbl, pw in specs:
                cr = pygame.Rect(cx0, yy, pw, 40)
                chov = mouse is not None and cr.collidepoint(mouse)
                ac = pv["accent"]
                panel(screen, cr, fill=mix((10, 18, 28), ac, 0.34 if chov else 0.16),
                      line=ac if chov else dim(ac, 0.85), radius=10,
                      width=2 if chov else 1, alpha=245)
                blit_text(screen, lbl, cr.center, 16, WHITE if chov else ac, bold=True, anchor="center")
                ui["preview_chips"].append((cr, pv["tooltip"]))
                if chov:
                    hovered_tooltip = pv["tooltip"]
                cx0 += pw + gap

        blit_text(screen, "确认后立即执行并不可撤销（按 Esc 返回重选）",
                  (box.centerx, box.bottom - 134), 18, DIM, anchor="center")
        back = pygame.Rect(box.x + 84, box.bottom - 96, 360, 68)
        confirm = pygame.Rect(box.right - 524, box.bottom - 96, 440, 68)
        _button(screen, back, "返回重选  ESC", (128, 146, 166), size=22,
                hover=(mouse is not None and back.collidepoint(mouse)))
        _button(screen, confirm, "确认执行  Enter", accent, size=25,
                hover=(mouse is not None and confirm.collidepoint(mouse)))
        ui["confirm"] = confirm
        ui["back"] = back
        if session.error:
            blit_text(screen, _localize_log([session.error])[0],
                      (box.centerx, box.bottom + 26), 20, COST_COLOR, bold=True, anchor="center")
        if hovered_tooltip is not None and mouse is not None:
            draw_tooltip(screen, mouse, hovered_tooltip)
        return ui

    # ---- 阶段 4：结算反馈（回到 AVG 对话框展示角色反应与实际数值变化）
    _draw_stage_characters(screen, session, run, accent, "left", t, choice_mode=False)
    anom_hit = bool(getattr(session, "anomaly_triggered", False))
    feedback = ""
    if isinstance(session.selected, int) and 0 <= session.selected < len(session.options):
        opt_sel = session.options[session.selected]
        feedback = (opt_sel.get("anomaly_feedback") or opt_sel.get("feedback", "")) if anom_hit else opt_sel.get("feedback", "")
    log_lines = _localize_log((session.result or {}).get("log") or [])
    if log_lines:
        # 透明渐隐结算横幅（置于对话框上方且留足安全间距，不遮挡说话人名牌）
        log_bar = pygame.Rect(220, 1026, W - 440, 56)
        bar_col = GOLD if anom_hit else (GAIN_COLOR if session.kind == "event" else COST_COLOR)
        ls = pygame.Surface((log_bar.w, log_bar.h), pygame.SRCALPHA)
        for lx in range(log_bar.w):
            f = min(1.0, lx / 120.0, (log_bar.w - 1 - lx) / 120.0)
            a = int(172 * (f ** 0.8))
            pygame.draw.line(ls, ((26, 20, 8) if anom_hit else (8, 18, 28)) + (a,),
                             (lx, 0), (lx, log_bar.h - 1))
        screen.blit(ls, log_bar.topleft)
        prefix = "异变逆转暴击  ·  " if anom_hit else "结算结果  ·  "
        blit_text(screen, prefix + "  /  ".join(log_lines[:3]),
                  log_bar.center, 21, bar_col, bold=True, anchor="center", shadow=1)
    box_ui = dialogue_ui.draw_avg_box(
        screen,
        speaker=(pilot if (session.kind == "event" or anom_hit) else "系统回执"),
        text=feedback or ("；".join(log_lines) if log_lines else "已记录本次决策。"),
        t=t,
        accent=GOLD if anom_hit else (GAIN_COLOR if session.kind == "event" else accent),
        tag="OVERLOAD JACKPOT // 异变逆转" if anom_hit else "SETTLED // 决策反馈",
        choices=[("continue", "继续前进  Enter", GOLD if anom_hit else accent)],
        next_label=None,
        mouse=mouse,
    )
    if box_ui["choices"]:
        ui["continue"] = box_ui["choices"][0][1]
    return ui
