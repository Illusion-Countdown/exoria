"""奖励节点：按效果分类的全屏选择与核对。"""

from functools import lru_cache
from math import cos, pi, sin

import pygame

from memory_run.const import WHITE, blit_text, glow, text_w
from memory_run.core.cards import CARD_DEFS
from memory_run.ui import item_cards
from memory_run.ui import reward_picker as picker

MINT = (98, 246, 212)
BLUE = (116, 194, 255)
GOLD = (255, 199, 103)
LILAC = (192, 155, 255)
ROSE = (255, 126, 158)
SUB = (166, 191, 212)
DARK = (7, 15, 27)
D = pygame.draw


def category(kind):
    if kind in CARD_DEFS:
        return kind, CARD_DEFS[kind]["color"]
    if kind in ("hp", "max_hp", "repair_dead"):
        return "RESTORE", ROSE
    if kind in ("card_draft", "card", "card_random", "card_random_upgraded",
                "upgrade_card", "copy_card", "remove_rarity_card", "remove_upgraded_card"):
        return "DECK", LILAC
    if kind in ("memory_cells", "backpack_capacity"):
        return "MEMORY", MINT
    if kind in ("card_work_discount", "work_regen_pct", "work_cap", "speed", "hand_limit"):
        return "BOOST", BLUE
    if kind in ("write_power", "write_damage_pct"):
        return "WRITE", GOLD
    if kind in ("shards", "rewind", "jump"):
        return "CACHE", GOLD
    return "MODULE", MINT


def tint(c, k):
    return tuple(int(v * k) for v in c)


def ring(cx, cy, radius, n, angle=0):
    return [
        (cx + radius * cos(angle + i * 2 * pi / n), cy + radius * sin(angle + i * 2 * pi / n))
        for i in range(n)
    ]


def panel(s, r, color, stroke=0, cut=24):
    x, y, w, h = r
    D.polygon(
        s,
        color,
        [(x + cut, y), (x + w, y), (x + w, y + h - cut), (x + w - cut, y + h), (x, y + h), (x, y + cut)],
        stroke,
    )


@lru_cache(maxsize=24)
def badge(kind):
    label, c = category(kind)
    s = pygame.Surface((360, 360), pygame.SRCALPHA)
    low, mid = tint(c, 0.26), tint(c, 0.62)
    for rad in [119, 151]:
        D.circle(s, low, (180, 180), rad, 2)
    for i, pt in enumerate(ring(180, 180, 151, 60)):
        D.line(s, c if not i % 5 else low, pt, ring(180, 180, 141, 60)[i], 3 if not i % 5 else 1)
    for a in (0.2, pi + 0.2):
        D.arc(s, mid, (43, 43, 274, 274), a, a + 1.05, 4)

    def crystal(points):
        center = tuple(sum(t) / len(t) for t in zip(*points))
        for i, p in enumerate(points):
            D.polygon(s, (mid, c, low, mid)[i % 4], (p, points[i - 1], center))
        D.lines(s, WHITE, True, points, 2)

    if kind in CARD_DEFS:
        w, h = CARD_DEFS[kind]["shape"]
        cell = 92 if w * h > 1 else 126
        for i in range(w):
            for j in range(h):
                x = 180 + (i - w / 2) * cell + 4
                y = 180 + (j - h / 2) * cell + 4
                panel(s, (x, y, cell - 8, cell - 8), low, cut=12)
                panel(s, (x, y, cell - 8, cell - 8), c, 3, 12)
                center = (x + cell / 2 - 4, y + cell / 2 - 4)
                crystal(ring(*center, cell * 0.24, 4))
        return pygame.transform.smoothscale(s, (248, 248))
    if label == "MEMORY":
        # 3×3 发光内存页框矩阵图标（与普通模块芯片区分，一眼识别内存扩容）
        cell, gap = 42, 10
        span = 3 * cell + 2 * gap
        ox = 180 - span // 2
        oy = 180 - span // 2
        for rr in range(3):
            for cc in range(3):
                bx = ox + cc * (cell + gap)
                by = oy + rr * (cell + gap)
                is_new = (rr == 2 or cc == 2)
                panel(s, (bx, by, cell, cell), mid if is_new else low, cut=8)
                panel(s, (bx, by, cell, cell), WHITE if is_new else c, 3 if is_new else 2, cut=8)
                if is_new and rr == 2 and cc == 2:
                    D.line(s, WHITE, (bx + cell // 2 - 9, by + cell // 2),
                           (bx + cell // 2 + 9, by + cell // 2), 3)
                    D.line(s, WHITE, (bx + cell // 2, by + cell // 2 - 9),
                           (bx + cell // 2, by + cell // 2 + 9), 3)
    elif label == "MODULE":
        for i in range(4):
            for j in (-1, 1):
                a = 135 + i * 30
                D.line(s, c, (a, 180 + j * 72), (a, 180 + j * 93), 7)
                D.line(s, c, (180 + j * 72, a), (180 + j * 93, a), 7)
        panel(s, (106, 106, 148, 148), low)
        panel(s, (106, 106, 148, 148), c, 4)
        crystal(ring(180, 180, 53, 6, pi / 2))
        D.circle(s, WHITE, (180, 180), 10)
    elif label == "DECK":
        for a in (-22, 0, 22):
            pts = [
                pygame.Vector2(x, y).rotate(a) + (180 + a * 1.7, 188)
                for x, y in [(-46, -75), (46, -75), (46, 75), (-46, 75)]
            ]
            D.polygon(s, low, pts)
            D.lines(s, c, True, pts, 4)
        panel(s, (123, 85, 114, 161), DARK, cut=14)
        panel(s, (123, 85, 114, 161), c, 4, 14)
        crystal([(180, 112), (214, 163), (180, 217), (146, 163)])
    elif label == "WRITE":
        for rad in (81, 56):
            D.circle(s, c, (180, 180), rad, 4)
        for x, y in [(0, 1), (1, 0), (0, -1), (-1, 0)]:
            D.polygon(
                s,
                c,
                [
                    (180 + x * 110 + y * 9, 180 + y * 110 + x * 9),
                    (180 + x * 110 - y * 9, 180 + y * 110 - x * 9),
                    (180 + x * 38, 180 + y * 38),
                ],
            )
        crystal(ring(180, 180, 32, 4))
    elif label == "BOOST":
        for i in range(3):
            y = 98 + i * 50
            D.polygon(
                s,
                (c, mid, low)[i],
                [(90, y + 51), (180, y), (270, y + 51), (250, y + 67), (180, y + 32), (110, y + 67)],
            )
    elif kind == "max_hp":
        for x in (139, 221):
            D.circle(s, c, (x, 150), 47)
        D.polygon(s, c, [(98, 172), (180, 265), (262, 172), (180, 136)])
        D.rect(s, DARK, (143, 166, 74, 19), border_radius=4)
        D.rect(s, DARK, (170, 139, 19, 74), border_radius=4)
    elif kind == "hp":
        D.arc(s, c, (94, 94, 172, 172), .72, 2*pi+.12, 13)
        D.polygon(s, c, [(238, 183), (273, 143), (284, 190)])
        for w, h in ((92, 28), (28, 92)):
            D.rect(s, WHITE, (180-w//2, 180-h//2, w, h), border_radius=5)
    elif kind == "repair_dead":
        for x in (103, 158, 213):
            for y in (103, 158, 213):
                if x == 213 and y == 213:
                    continue
                panel(s, (x, y, 44, 44), mid, cut=8)
                panel(s, (x, y, 44, 44), c, 3, cut=8)
        D.lines(s, WHITE, False, [(194, 234), (220, 258), (267, 199)], 13)
    else:
        for x, y in [(123, 196), (237, 196), (180, 146)]:
            crystal([(x, y - 74), (x + 40, y), (x, y + 74), (x - 40, y)])
    return s


@lru_cache(maxsize=1)
def backdrop():
    s = pygame.Surface((2560, 1440))
    from .signal_field import paint
    paint(s)
    glow(s, 560, 270, 1000, BLUE, 0.085)
    glow(s, 2130, 810, 1050, LILAC, 0.075)
    for x in range(0, 2560, 80):
        for y in range(0, 1440, 80):
            D.circle(s, (35, 54, 71), (x, y), 2)
    for y in (98, 1140):
        D.line(s, (45, 70, 87), (144, y), (2416, y), 2)
    for x in range(144, 294, 22):
        D.line(s, MINT, (x, 98), (x + 8, 84), 5)
    return s


def text(s, value, x, y, size, color=WHITE, bold=False, anchor="center"):
    blit_text(s, value, (x, y), size, color, bold=bold, anchor=anchor)


@lru_cache(maxsize=256)
def wrap(value, width, size):
    rows = []
    line = ""
    for ch in value:
        if line and text_w(line + ch, size) > width:
            n = len(line) - 1 if ch in "。，！？、；：）】」" else len(line)
            rows.append(line[:n])
            line = line[n:]
        line += ch
    rows.append(line)
    if len(rows) > 1 and len(rows[-1]) < 4 and len(rows[-2]) > 8:
        tail = rows[-2] + rows[-1]
        n = len(tail) // 2
        while n > 0 and tail[n] in "。，！？、；：）】」":
            n -= 1
        if 0 < n and max(text_w(tail[:n], size), text_w(tail[n:], size)) <= width:
            rows[-2:] = [tail[:n], tail[n:]]
    return tuple(rows)


def lines(s, value, x, y, w, size, color):
    for i, row in enumerate(wrap(value, w, size)):
        text(s, row, x, y + i * (size + 14), size, color)


def tile(s, r, num, name, details, kind, selected, t, hover=False, plugin=None):
    # 卡牌候选统一使用全局 5:7 竖版实体卡牌外观；插件候选统一使用八角芯片外观
    if kind in CARD_DEFS:
        cw = min(r.w, 340)
        ch = min(r.h, int(round(cw * 1.42)))
        cr = pygame.Rect(r.centerx - cw // 2, r.centery - ch // 2, cw, ch)
        upgraded = str(name).endswith("++")
        item_cards.draw_unified_card(
            s, cr, kind,
            upgraded=upgraded,
            selected=selected, hover=hover,
            badge_text=("✓" if selected else "%02d" % num),
            show_desc=True,
        )
        return
    if kind in ("grant_set_piece", "plugin_draft", "uninstall_random_plugin", "grant_plugin"):
        cw = min(r.w, 340)
        ch = min(r.h, 520)
        cr = pygame.Rect(r.centerx - cw // 2, r.centery - ch // 2, cw, ch)
        plugin = plugin or {}
        if plugin and kind == "plugin_draft":
            details = details[1:]  # rarity is shown just below the name
        desc = " ".join(str(x) for x in (details or []))
        item_cards.draw_unified_plugin(
            s, cr, plugin.get("id", str(name)), str(name), desc,
            rarity=plugin.get("rarity", 1), selected=selected, hover=hover,
            badge_text=("✓" if selected else "%02d" % num),
        )
        return
    label, c = category(kind)
    x, y, w, _h = r
    cx = r.centerx
    panel(s, r, (19, 36, 56) if (hover and not selected) else (13, 26, 41))
    panel(s, r, c if (selected or hover) else (58, 79, 102),
          4 if selected else (3 if hover else 2))
    D.line(s, c, (x + 28, y + 2), (x + 124, y + 2), 5)
    text(s, "%02d   /   %s" % (num, label), x + 32, y + 54, 23, c, True, "midleft")
    D.circle(s, c if selected else (73, 93, 113), (r.right - 50, y + 54), 19, 0 if selected else 2)
    if selected:
        D.lines(
            s, DARK, False, [(r.right - 60, y + 54), (r.right - 53, y + 61), (r.right - 40, y + 47)], 5
        )
    card = kind in CARD_DEFS
    center = y + (191 if card else 255)
    glow(s, cx, center, 214, c, 0.26 if selected else 0.12)
    from . import expedition_art as art
    art.traces(s,pygame.Rect(x+14,center-50,w-28,100),tint(c,.35))
    bob = int(4 * sin(t * 2 + num))
    if art.reward(s,kind,cx,center+bob,min(324,w-48)):
        for j in range(4):
            angle = pi*j/2 + t*.18
            D.arc(s,tint(c,.52), (cx-167,center-167,334,334),angle,angle+.48,2)
        D.ellipse(s,tint(c,.5),(cx-92,center+148,184,20),2)
    else:
        image=badge(kind)
        s.blit(image,image.get_rect(center=(cx,center+bob)))
    if card:
        y -= 112
    D.line(s, tint(c, 0.35), (x + 40, y + 436), (r.right - 40, y + 436), 2)
    text(s, name, cx, y + 497, 33 if text_w(name, 36, True) > w - 40 else 36, WHITE, True)
    for i, detail in enumerate(details):
        size = 25 if not i else 22
        top = y + 563 + i * 56
        while size > 15 and (len(wrap(detail, w - 48, size)) - 1) * (size + 14) + top + 35 > r.bottom:
            size -= 1
        lines(s, detail, cx, top, w - 48, size, c if not i else SUB)
    if selected and len(details)==1:
        text(s,"已选中",cx,r.bottom-48,18,c,True)
    if selected:
        D.line(s, c, (cx - 64, r.bottom - 3), (cx + 64, r.bottom - 3), 6)


def draw(screen, session, run, t, describe, localize, mouse=None):
    ui = {"options": [], "back": None, "confirm": None}
    p = getattr(session, "picker", None)
    group = p.group if p else None
    receipt = session.can_finish or (p and not group)
    from .signal_field import flow
    screen.blit(backdrop(), (0, 0))
    flow(screen, t)
    if p:
        ui["picker_page"] = (p.step, p.page)
    is_event = session.kind == "event"
    sel_indices = ([session.selected] if is_event and isinstance(session.selected, int)
                   else list(session.selected or []))
    header_tag = ("EVENT   /   目标选择" if is_event
                  else ("REWARD L2   /   应用层补给" if session.content.get("layer") == "application"
                        else "REWARD   /   补给节点"))
    text(screen, header_tag, 144, 56, 24, MINT, True, "midleft")
    g = getattr(getattr(run, "deck", None), "grid", None)
    mem_txt = ("%d×%d" % (int(g.w), int(g.h))) if g is not None else "--"
    plg_txt = "%d/%d" % (len(getattr(run, "plugins", []) or []),
                         int(getattr(run, "plugin_capacity", 3) or 3))
    text(
        screen,
        "生命 %d/%d   ·   碎片 %d   ·   内存 %s   ·   插件 %s   ·   移速 %d" % (
            run.hp, run.max_hp, run.shards, mem_txt, plg_txt, run.speed),
        2330,
        56,
        22,
        SUB,
        False,
        "midright",
    )
    title = (
        "领取完成"
        if session.can_finish
        else ("确认本次结算" if is_event else "确认本次补给")
        if receipt
        else group["title"]
        if group
        else session.title
    )
    text(screen, title, 1280, 190, 57, WHITE, True)
    if p or session.can_finish:
        story = (
            session.title
            + "    /    "
            + "   +   ".join(session.options[i]["label"] for i in sel_indices)
        )
    else:
        story = session.content.get("text") or "选择本次远征的补给。"
    lines(screen, story, 1280, 277, 1850, 27, SUB)

    def button(key, rect, label, enabled=True, primary=False):
        r = pygame.Rect(rect)
        hov = mouse is not None and enabled and r.collidepoint(mouse)
        bg = ((132, 255, 224) if hov else MINT) if (enabled and primary) else ((32, 54, 74) if hov else (22, 39, 54))
        panel(screen, r, bg)
        if not primary:
            panel(screen, r, MINT if hov else (68, 98, 122), 3 if hov else 2)
        text(
            screen,
            label,
            *r.center,
            30,
            DARK if enabled and primary else WHITE if enabled else (113, 137, 161),
            True,
        )
        ui[key] = r
        if not enabled:
            ui.setdefault("_disabled", []).append((r, "请先完成选择" if primary else "当前不可用"))

    if receipt:
        if p:
            rows = [
                (g["title"], "、".join(item["name"] for item in g["items"] if item["id"] in chosen))
                for g, chosen in zip(p.plan["groups"], p.picks)
            ]
            for idx in sel_indices:
                opt = session.options[idx]
                extra = [e for e in opt.get("gain", []) if e["type"] not in picker.TARGETS]
                if extra:
                    rows.append((opt["label"], describe(extra)))
        else:
            rows = [("已领取", v) for v in localize(session.result.get("log") or ["已入库"])]
        for i, (label, detail) in enumerate(rows):
            y = 735 + (i - (len(rows) - 1) / 2) * 166
            panel(screen, (405, y - 70, 1750, 140), (18, 36, 51))
            D.rect(screen, MINT, (405, y - 44, 6, 88))
            text(screen, label, 478, y, 30, MINT, True, "midleft")
            lines(screen, detail, 1440, y, 1290, 32, WHITE)
        ready = True
        status = "奖励已发放" if session.can_finish else "确认后将一次执行全部选择"
    else:
        if group:
            start = p.page * picker.PAGE
            kind = group.get("type") or "MODULE"
            entries = [
                (
                    item["name"],
                    item["lines"],
                    item.get("card_key") or kind,
                    item["id"] in p.picks[p.step],
                )
                for item in group["items"][start : start + picker.PAGE]
            ]
            ready = p.ready
            status = "第 %d / %d 步     已选 %d / %d" % (
                p.step + 1,
                len(p.picks),
                len(p.picks[p.step]),
                group["count"],
            )
            if len(group["items"]) < group["count"]:
                status = "可选目标不足，请返回改选"
                if not entries:
                    text(screen, "没有符合条件的目标", 1280, 725, 38, GOLD, True)
            if p.pages > 1:
                button("prev", (1000, 1180, 128, 72), "←", p.page > 0)
                button("next", (1432, 1180, 128, 72), "→", p.page + 1 < p.pages)
                text(screen, "%d / %d" % (p.page + 1, p.pages), 1280, 1216, 27)
        else:
            entries = [
                (
                    opt["label"],
                    [describe([e]) for e in opt["gain"]],
                    opt["gain"][0]["type"],
                    i in session.selected,
                )
                for i, opt in enumerate(session.options)
            ]
            ready = session.reward_ready
            status = "%d 项选 %d 项     已选 %d / %d" % (
                len(entries),
                session.pick,
                len(session.selected),
                session.pick,
            )
        tip = None
        count = len(entries)
        width = min(562, (2340 - 32 * (count - 1)) // max(count, 1))
        for i, entry in enumerate(entries):
            x = 1280 - (count * width + (count - 1) * 32) // 2 + i * (width + 32)
            rect = pygame.Rect(x, 381 if entry[-1] else 404, width, 694)
            plugin = None
            if group and (pid := group["items"][start + i].get("plugin_id")):
                from memory_run.content.plugin_pool import get_plugin
                plugin = get_plugin(pid)
                # Leave a dedicated strip below the row for the comparison tooltip.
                rect = pygame.Rect(x + (width - 340)//2, 333 if entry[-1] else 350, 340, 520)
            hov = mouse is not None and rect.collidepoint(mouse)
            if hov and plugin:
                tip = (plugin, rect)
            tile(screen, rect, i + 1, *entry, t, hover=hov, plugin=plugin)
            ui["options"].append(rect)
        if tip:
            from .tooltip import draw_tooltip, plugin_tooltip_data
            draw_tooltip(screen, mouse, plugin_tooltip_data(tip[0]), avoid=tip[1], max_width=820, below=True)
    text(screen, status, 144, 1220, 34, MINT, True, "midleft")
    if p:
        button("back", (1640, 1176, 222, 94), "返回")
    label = (
        "继续"
        if session.can_finish
        else "确定目标"
        if group
        else "选择目标"
        if not p and picker.needs_targets(session)
        else "确认领取"
    )
    button("continue" if session.can_finish else "confirm", (1894, 1176, 522, 94), label, ready, True)
    hint = "Enter  继续" if session.can_finish else "数字键 / 点击选择     Enter  确认"
    if p:
        hint = "Esc  返回     Enter  确认" if not group else hint + "     Esc  返回     ← →  翻页"
    text(screen, session.error or hint, 144, 1332, 25, GOLD if session.error else SUB, False, "midleft")
    return ui
