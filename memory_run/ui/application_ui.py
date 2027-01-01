# -*- coding: utf-8 -*-
"""应用层 v0.8（弹窗广告组 / 残留登录验证组）的 B 侧表现。

#332 的 AD_SERVER / AD_LOADER / POPUP 优先读取 ``assets/enemies/v09/ad_group``
的正式图集与 rects.json；图集、rects 或帧缺失/损坏时回退本文件保留的程序化
占位。其余六个应用层 kind 已不从正式关卡进入，只保留旧占位。

只读取 battle 的节点 data 与边上的功能 flag；不改 A 的判定与数值。
"""
import json
import math
import pathlib

import pygame

from memory_run.const import (
    W, AMBER, GOLD, CYAN, BLUE, GREEN, PURPLE, MAGENTA, RED, WHITE,
)
from memory_run.ui import theme as T
from memory_run.ui.render_deps import (
    blit_text, glow, with_alpha, dashed_circle, mix, dim,
)

APP_KINDS = (
    "AD_SERVER", "AD_LOADER", "POPUP", "AUTH_GATE", "LOGIN", "CAPTCHA",
    "REQUEST", "ENDPOINT", "WORKER",
)

KIND_COLORS = {
    "AD_SERVER": AMBER, "AD_LOADER": GOLD, "POPUP": CYAN,
    "AUTH_GATE": BLUE, "LOGIN": GREEN, "CAPTCHA": PURPLE,
    "REQUEST": AMBER, "ENDPOINT": MAGENTA, "WORKER": RED,
}

KIND_TAGS = {
    "AD_SERVER": "AD", "AD_LOADER": "LOAD", "POPUP": "POP",
    "AUTH_GATE": "AUTH", "LOGIN": "ID", "CAPTCHA": "CAP",
    "REQUEST": "REQ", "ENDPOINT": "EP", "WORKER": "WK",
}

# #331/#347 交付的弹窗广告组六帧。只读现有状态，不新增事件或公共接口。
_AD_GROUP_DIR = (pathlib.Path(__file__).resolve().parents[2]
                 / "assets" / "enemies" / "v09" / "ad_group")
AD_GROUP_KINDS = ("AD_SERVER", "AD_LOADER", "POPUP")
AD_GROUP_FRAMES = ("server", "exposed", "loader", "feed", "block", "close")
_AD_ART_UNLOADED = object()
_AD_GROUP_META = _AD_ART_UNLOADED
_AD_GROUP_SHEET = _AD_ART_UNLOADED
_AD_GROUP_IMAGES = {}

# 组内功能边：颜色与短标签；只读 e 上的同名 flag。
_EDGE_STYLES = (
    ("ad_feed", "AD_FEED", GOLD),
    ("ad_close", "AD_CLOSE", CYAN),
    ("session", "SESSION", GREEN),
    ("verify", "VERIFY", PURPLE),
    ("clause_anchor", "CLAUSE", (255, 156, 88)),
)

_CONTRACT_STATE_LABELS = {
    "active": "ACTIVE",
    "fulfilled": "FULFILLED",
    "breached": "BREACHED",
    "broken": "BROKEN",
    "source_dead": "SOURCE DEAD",
}


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def reset_ad_group_art_cache():
    """清空图集缓存；测试缺素材回退或替换资源目录时使用。"""
    global _AD_GROUP_META, _AD_GROUP_SHEET
    _AD_GROUP_META = _AD_ART_UNLOADED
    _AD_GROUP_SHEET = _AD_ART_UNLOADED
    _AD_GROUP_IMAGES.clear()


def _ad_group_meta():
    """读取 rects.json；缺失/损坏/结构不对都返回 None，走占位回退。"""
    global _AD_GROUP_META
    if _AD_GROUP_META is _AD_ART_UNLOADED:
        try:
            data = json.loads(
                (_AD_GROUP_DIR / "rects.json").read_text(encoding="utf-8"))
            if (not isinstance(data, dict)
                    or not isinstance(data.get("frames"), dict)):
                data = None
        except Exception:
            data = None
        _AD_GROUP_META = data
    return _AD_GROUP_META


def _ad_group_sheet():
    """加载整张 768×512 图集；缺图或坏图返回 None。"""
    global _AD_GROUP_SHEET
    if _AD_GROUP_SHEET is not _AD_ART_UNLOADED:
        return _AD_GROUP_SHEET
    sheet = None
    meta = _ad_group_meta()
    try:
        if isinstance(meta, dict) and meta.get("atlas"):
            path = _AD_GROUP_DIR / str(meta["atlas"])
            if path.is_file():
                sheet = pygame.image.load(str(path))
                if pygame.display.get_surface() is not None:
                    sheet = sheet.convert_alpha()
    except Exception:
        sheet = None
    _AD_GROUP_SHEET = sheet
    return sheet


def _ad_group_frame_image(frame, size):
    """按 rects.json 裁一帧并缩放至 2r，返回 (Surface, pivot_x, pivot_y)。

    pivot 是帧内原始坐标；按 ``size / rect_width`` 同比例缩放。任何缺失或
    越界的帧都返回 None，让 draw_node 继续走原有程序化占位。
    """
    if frame not in AD_GROUP_FRAMES:
        return None
    size = max(1, int(round(size)))
    key = (frame, size)
    if key in _AD_GROUP_IMAGES:
        return _AD_GROUP_IMAGES[key]
    out = None
    try:
        meta = _ad_group_meta()
        sheet = _ad_group_sheet()
        entry = (meta.get("frames") or {}).get(frame) if meta else None
        if isinstance(entry, dict) and sheet is not None:
            rx, ry, rw, rh = [int(v) for v in entry["rect"]]
            if (rw > 0 and rh > 0 and rx >= 0 and ry >= 0
                    and rx + rw <= sheet.get_width()
                    and ry + rh <= sheet.get_height()):
                img = sheet.subsurface((rx, ry, rw, rh)).copy()
                if img.get_size() != (size, size):
                    img = pygame.transform.smoothscale(img, (size, size))
                pivot = entry.get("pivot") or [rw * 0.5, rh * 0.5]
                px = float(pivot[0]) * size / float(rw)
                py = float(pivot[1]) * size / float(rh)
                out = (img, px, py)
    except Exception:
        out = None
    _AD_GROUP_IMAGES[key] = out
    return out


def ad_group_missing_art():
    """测试/交接用：列出当前缺失或损坏的广告组帧名。"""
    return [name for name in AD_GROUP_FRAMES
            if _ad_group_frame_image(name, 256) is None]


def _ad_loader_fed(b, n):
    """加载器是否有存活的 AD_SERVER → 本节点 ad_feed 入边。"""
    for e in b.graph.edges:
        if (getattr(e, "alive", False) and getattr(e, "ad_feed", False)
                and e.dst is n and e.src is not None
                and getattr(e.src, "alive", False)
                and e.src.kind == "AD_SERVER"):
            return True
    return False


def _popup_can_close(b, n):
    """弹窗是否有本次 CUT 真能走通的 ad_close 出边。

    仅提示状态，不改 CUT：终点屏障尚未消耗或免切尚未解除时，cut_edge 会先
    拦下这次剪断，所以仍显示 block 横杠。实际关窗/削盾仍由 A 侧结算。
    """
    for e in b.graph.edges:
        if (not getattr(e, "alive", False)
                or not getattr(e, "ad_close", False) or e.src is not n
                or e.dst is None):
            continue
        src, dst = e.src, e.dst
        if not getattr(src, "alive", False) or not getattr(dst, "alive", False):
            continue
        if dst.kind == "LOH":
            continue
        data = getattr(dst, "data", {}) or {}
        if data.get("cut_immune") and not data.get("cast_stripped"):
            continue
        if data.get("barrier") and not data.get("barrier_used"):
            continue
        return True
    return False


def ad_group_frame(b, n):
    """按 A 侧既有状态返回 #347 六帧之一；无状态返回 None。"""
    if n.kind not in AD_GROUP_KINDS or not getattr(n, "alive", False):
        return None
    data = getattr(n, "data", {}) or {}
    if n.kind == "AD_SERVER":
        return "exposed" if _num(data.get("exposed_t")) > 0 else "server"
    if n.kind == "AD_LOADER":
        return "feed" if _ad_loader_fed(b, n) else "loader"
    return "close" if _popup_can_close(b, n) else "block"


def _draw_ad_group_art(surf, b, n, x, y, r):
    """画出状态对应帧；不可用时返回 False，由调用方保留原占位。"""
    frame = ad_group_frame(b, n)
    if frame is None:
        return False
    art = _ad_group_frame_image(frame, int(round(r * 2)))
    if art is None:
        return False
    img, px, py = art
    surf.blit(img, (int(round(x - px)), int(round(y - py))))
    return True


def is_app_kind(kind):
    return kind in KIND_COLORS


def color_of(kind):
    return KIND_COLORS.get(kind, AMBER)


def edge_style(e):
    """返回 (标签, 颜色)；没有应用层功能 flag 时返回 None。"""
    if e is None:
        return None
    for flag, label, color in _EDGE_STYLES:
        if getattr(e, flag, False):
            return label, color
    return None


def blocked_slots(b):
    """当前 POPUP 占住的手牌槽索引。"""
    out = set()
    for n in b.graph.nodes:
        if not getattr(n, "alive", False) or n.kind != "POPUP":
            continue
        slot = n.data.get("block_slot")
        if slot is not None:
            try:
                out.add(int(slot))
            except (TypeError, ValueError):
                pass
    return out


def _live_edges(b, flag):
    return [e for e in b.graph.edges
            if getattr(e, "alive", False) and getattr(e, flag, False)
            and e.src is not None and e.dst is not None
            and getattr(e.src, "alive", True)
            and getattr(e.dst, "alive", True)]


def _has_session(b, node):
    return any(e.alive and getattr(e, "session", False)
               and e.dst is node and e.src.alive
               and e.src.kind == "LOGIN"
               for e in b.graph.edges)


def _contract_source(c):
    return c.get("source") if c is not None else None


def contract_state_label(c):
    if c is None:
        return ""
    state = str(c.get("state") or "active")
    if state == "active" and c.get("last_result") == "breach":
        return "BREACHED"
    return _CONTRACT_STATE_LABELS.get(state, state.upper())


def contract_color(c):
    if c is None:
        return T.UI_AMBER
    state = str(c.get("state") or "active")
    if state == "fulfilled":
        return T.UI_GREEN
    if state == "broken":
        return T.UI_CYAN
    if state == "source_dead":
        return T.UI_AMBER_L
    if state == "active":
        if c.get("last_result") == "breach":
            return T.UI_RED
        if _num(c.get("timer")) <= 2.0:
            return T.UI_RED
    return T.UI_AMBER


def contract_left_text(c):
    if c is None:
        return ""
    title = str(c.get("title") or "服务条款")
    text = str(c.get("text") or "")
    return f"{title} · {text}" if text else title


def contract_right_text(b, c):
    if c is None:
        return ""
    parts = []
    source = _contract_source(c)
    if source is not None:
        name = getattr(source, "name", None) or getattr(source, "kind", "?")
        parts.append("来源 " + str(name))
    cid = c.get("id")
    if cid == "popup_ad":
        count = sum(1 for n in b.graph.nodes
                    if n.alive and n.kind == "POPUP")
        if count:
            parts.append("弹窗×%d" % count)
    elif cid == "login_verify":
        if (c.get("state") == "fulfilled"
                or c.get("last_result") == "fulfill"
                or any(n.kind == "CAPTCHA" and n.data.get("verified")
                       for n in b.graph.nodes)):
            parts.append("验证通过")
        elif _live_edges(b, "session"):
            parts.append("会话保护中")
        elif c.get("active"):
            parts.append("等待验证")
    if source is not None:
        data = getattr(source, "data", {}) or {}
        shield = _num(data.get("shield_hp"))
        if shield > 0:
            parts.append("护盾 %d" % int(round(shield)))
    breaches = int(c.get("breaches") or 0)
    if breaches > 0:
        parts.append("违约×%d" % breaches)
    exposed = _num(c.get("exposed_t"))
    if source is not None:
        exposed = max(exposed, _num(
            (getattr(source, "data", {}) or {}).get("exposed_t")))
    if exposed > 0:
        parts.append("暴露 %.1fs" % exposed)
    parts.append(contract_state_label(c))
    if c.get("active"):
        parts.append("剩余 %.1fs" % max(0.0, _num(c.get("timer"))))
    return " · ".join(parts)


def draw_contract_hud(screen, b):
    """顶部单行条款状态：条款文字、来源、组状态、护盾/暴露、状态与倒计时。"""
    c = getattr(b, "contract", None)
    if c is None:
        return
    left = contract_left_text(c)
    right = contract_right_text(b, c)
    color = contract_color(c)
    x = W // 2 - 620
    y = 108
    w, h = 1240, 46
    T.panel_block(screen, (x, y, w, h), (8, 7, 6, 196),
                  dim(color, 0.62))
    size = 13
    while size > 10 and T.txt_w(left, size) + T.txt_w(right, size) + 44 > w:
        size -= 1
    T.txt(screen, left, (x + 16, y + 5), size, T.UI_WHITE)
    T.txt(screen, right, (x + w - 16, y + 5), size, color,
          anchor="topright")


def _node_status(b, n):
    """节点上方的占位状态文本与主色。"""
    data = getattr(n, "data", {}) or {}
    bits = []
    primary = None

    def add(text, color):
        nonlocal primary
        bits.append(text)
        if primary is None:
            primary = color

    if n.kind == "AUTH_GATE" and not getattr(n, "targetable", True):
        add("登录锁定", T.UI_RED)
    elif n.kind == "CAPTCHA":
        if not getattr(n, "targetable", True):
            add("会话锁定" if _has_session(b, n) else "锁定", T.UI_RED)
        elif data.get("verified"):
            add("已验证", T.UI_GREEN)
        else:
            add("可验证", T.UI_CYAN)
    shield = _num(data.get("shield_hp"))
    if shield > 0:
        add("护盾 %d" % int(round(shield)), BLUE)
    exposed = _num(data.get("exposed_t"))
    if exposed > 0:
        add("暴露 %.1fs" % exposed, MAGENTA)
    if n.kind == "POPUP" and data.get("block_slot") is not None:
        add("遮挡槽 %d" % (int(data["block_slot"]) + 1), T.UI_CYAN)
    if not bits:
        return "", None
    return " · ".join(bits), primary or T.UI_WHITE


def _draw_lock(surf, x, y, color):
    body = pygame.Rect(int(round(x)) - 8, int(round(y)) - 4, 16, 13)
    pygame.draw.rect(surf, (10, 8, 7), body)
    pygame.draw.rect(surf, color, body, 2)
    pygame.draw.arc(surf, color, (body.x + 3, body.y - 8, 10, 11),
                    math.pi, math.tau, 2)


def _draw_check(surf, x, y, color):
    x, y = int(round(x)), int(round(y))
    pygame.draw.lines(surf, color, False,
                      [(x - 8, y), (x - 2, y + 7), (x + 8, y - 7)], 3)


def draw_preview(surface, kind, center, size, t):
    """Scale the actual battle symbol, including its lettering and stroke widths."""
    from types import SimpleNamespace
    icon = pygame.Surface((128, 128), pygame.SRCALPHA)
    node = SimpleNamespace(kind=kind, r=38, data={})
    draw_node(icon, None, node, 64, 64, False, t)
    size = int(size)
    image = pygame.transform.smoothscale(icon, (size, size))
    surface.blit(image, image.get_rect(center=center))


def draw_node(surf, b, n, x, y, hover, t):
    """优先画 #347 广告组状态帧；缺图/缺帧时沿用下方程序化占位。"""
    kind = n.kind
    r = max(12.0, float(n.r))
    col = color_of(kind)
    pulse = 0.5 + 0.5 * math.sin(t * 3.2 + x * 0.01)
    glow(surf, x, y, r * 2.5, col, 0.12 + 0.05 * pulse)
    ox, oy = int(round(x)), int(round(y))

    art_drawn = (kind in AD_GROUP_KINDS
                 and _draw_ad_group_art(surf, b, n, x, y, r))
    if art_drawn:
        pass
    elif kind == "AD_SERVER":
        w, h = r * 1.72, r * 1.48
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (9, 12, 14), body, border_radius=8)
        pygame.draw.rect(surf, col, body, 2, border_radius=8)
        for k in range(3):
            yy = body.y + body.h * (0.28 + 0.22 * k)
            pygame.draw.line(surf, dim(col, 0.55),
                             (body.x + 10, int(yy)),
                             (body.right - 10, int(yy)), 2)
            led = 0.5 + 0.5 * math.sin(t * 4.0 + k * 1.7)
            pygame.draw.circle(surf, mix(col, WHITE, 0.25 + 0.45 * led),
                               (body.right - 9, int(yy)), 2)
        pygame.draw.line(surf, dim(col, 0.8), (ox, body.y),
                         (ox, body.y - int(r * 0.28)), 2)
        blit_text(surf, KIND_TAGS[kind], (x, body.bottom - 7), 9, col,
                  anchor="midbottom", mono=True, shadow=1)

    elif kind == "AD_LOADER":
        rect = pygame.Rect(int(round(x - r)), int(round(y - r)),
                           int(round(r * 2)), int(round(r * 2)))
        for k in range(3):
            a0 = t * (2.1 + k * 0.4) + k * 1.7
            pygame.draw.arc(surf, with_alpha(col, 210 - k * 45), rect,
                            a0, a0 + 1.35, 3)
        pygame.draw.circle(surf, (10, 12, 14), (ox, oy), int(round(r * 0.64)))
        pygame.draw.circle(surf, col, (ox, oy), int(round(r * 0.64)), 2)
        blit_text(surf, KIND_TAGS[kind], (x, y), 8, col,
                  anchor="center", mono=True, shadow=1)

    elif kind == "POPUP":
        w, h = r * 1.88, r * 1.42
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (8, 15, 18), body, border_radius=4)
        pygame.draw.rect(surf, col, body, 2, border_radius=4)
        bar_h = max(8, int(round(h * 0.24)))
        pygame.draw.rect(surf, dim(col, 0.40),
                         (body.x + 2, body.y + 2, body.w - 4, bar_h),
                         border_radius=3)
        pygame.draw.line(surf, col, (body.x + 8, body.y + bar_h + 8),
                         (body.right - 8, body.y + bar_h + 8), 1)
        pygame.draw.line(surf, col, (body.right - 16, body.y + 7),
                         (body.right - 8, body.y + 15), 2)
        pygame.draw.line(surf, col, (body.right - 16, body.y + 15),
                         (body.right - 8, body.y + 7), 2)
        blit_text(surf, KIND_TAGS[kind], (x, body.centery + 7), 9, col,
                  anchor="center", mono=True, shadow=1)

    elif kind == "AUTH_GATE":
        w, h = r * 1.62, r * 1.72
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (7, 10, 16), body, border_radius=6)
        pygame.draw.rect(surf, col, body, 2, border_radius=6)
        arch = pygame.Rect(body.x + 7, body.y + 7, body.w - 14,
                           int(body.h * 0.54))
        pygame.draw.arc(surf, col, arch, 0, math.pi, 3)
        pygame.draw.line(surf, dim(col, 0.9), (body.x + 9, body.y + 22),
                         (body.x + 9, body.bottom - 9), 2)
        pygame.draw.line(surf, dim(col, 0.9), (body.right - 9, body.y + 22),
                         (body.right - 9, body.bottom - 9), 2)
        blit_text(surf, KIND_TAGS[kind], (x, body.bottom - 14), 9, col,
                  anchor="midbottom", mono=True, shadow=1)

    elif kind == "LOGIN":
        w, h = r * 1.55, r * 1.16
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (7, 14, 11), body, border_radius=8)
        pygame.draw.rect(surf, col, body, 2, border_radius=8)
        cy = body.centery - 3
        pygame.draw.circle(surf, col, (ox, cy), max(4, int(round(r * 0.18))), 2)
        pygame.draw.line(surf, col, (ox, cy + 5), (ox, cy + 17), 3)
        blit_text(surf, KIND_TAGS[kind], (body.x + 12, body.y + 8), 8, col,
                  anchor="topleft", mono=True, shadow=1)

    elif kind == "CAPTCHA":
        w, h = r * 1.55, r * 1.55
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (13, 9, 18), body, border_radius=7)
        pygame.draw.rect(surf, col, body, 2, border_radius=7)
        dot = max(2, int(round(r * 0.10)))
        for k in range(4):
            cx = body.x + body.w * (0.34 + 0.32 * (k % 2))
            cy = body.y + body.h * (0.34 + 0.32 * (k // 2))
            pygame.draw.circle(surf, dim(col, 0.85), (int(cx), int(cy)), dot, 2)
        blit_text(surf, KIND_TAGS[kind], (x, body.bottom - 8), 9, col,
                  anchor="midbottom", mono=True, shadow=1)

    elif kind == "REQUEST":
        w, h = r * 1.62, r * 1.18
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (15, 12, 7), body, border_radius=4)
        pygame.draw.rect(surf, col, body, 2, border_radius=4)
        for k in range(2):
            yy = body.y + body.h * (0.35 + 0.28 * k)
            pygame.draw.line(surf, dim(col, 0.70),
                             (body.x + 10, int(yy)),
                             (body.right - 28, int(yy)), 2)
        tip = (body.right - 8, body.centery)
        pygame.draw.polygon(surf, col, [
            tip, (body.right - 22, body.centery - 8),
            (body.right - 22, body.centery + 8)])
        blit_text(surf, KIND_TAGS[kind], (body.x + 10, body.y + 8), 8, col,
                  anchor="topleft", mono=True, shadow=1)

    elif kind == "ENDPOINT":
        w = r * 1.05
        pts = [(x + w * math.cos(a), y + w * math.sin(a))
               for a in (-math.pi / 2 + k * math.tau / 6 for k in range(6))]
        pygame.draw.polygon(surf, (17, 7, 14), pts)
        pygame.draw.polygon(surf, col, pts, 2)
        pygame.draw.circle(surf, (10, 6, 10), (ox, oy), max(4, int(r * 0.30)))
        pygame.draw.circle(surf, col, (ox, oy), max(4, int(r * 0.30)), 2)
        for k in range(3):
            ang = -math.pi / 2 + k * math.tau / 3
            px = x + math.cos(ang) * r * 0.55
            py = y + math.sin(ang) * r * 0.55
            pygame.draw.circle(surf, col, (int(px), int(py)), 2)
        blit_text(surf, KIND_TAGS[kind], (x, y), 7, col,
                  anchor="center", mono=True, shadow=1)

    elif kind == "WORKER":
        w, h = r * 1.40, r * 1.40
        body = pygame.Rect(int(round(x - w / 2)), int(round(y - h / 2)),
                           int(round(w)), int(round(h)))
        pygame.draw.rect(surf, (18, 7, 7), body, border_radius=5)
        pygame.draw.rect(surf, col, body, 2, border_radius=5)
        for k in range(2):
            xx = body.x + body.w * (0.30 + 0.40 * k)
            pygame.draw.line(surf, dim(col, 0.8), (int(xx), body.y - 7),
                             (int(xx), body.y), 2)
            pygame.draw.line(surf, dim(col, 0.8), (int(xx), body.bottom),
                             (int(xx), body.bottom + 7), 2)
        pygame.draw.rect(surf, dim(col, 0.65),
                         (body.x + body.w * 0.28, body.y + body.h * 0.28,
                          body.w * 0.44, body.h * 0.44), 2)
        blit_text(surf, KIND_TAGS[kind], (x, y), 8, col,
                  anchor="center", mono=True, shadow=1)

    if hover:
        pygame.draw.circle(surf, with_alpha(WHITE, 150),
                           (ox, oy), int(round(r + 5)), 2)


def draw_overlays(surf, b, n, x, y, t):
    """节点状态：锁定/验证、护盾、暴露与弹窗遮挡槽。"""
    data = getattr(n, "data", {}) or {}
    text, color = _node_status(b, n)
    shield = _num(data.get("shield_hp"))
    exposed = _num(data.get("exposed_t"))
    if shield > 0:
        dashed_circle(surf, BLUE, x, y, n.r + 5, 8, 5, 2, 170)
    if exposed > 0:
        glow(surf, x, y, n.r * 2.6, MAGENTA, 0.10)
        dashed_circle(surf, MAGENTA, x, y, n.r + 10, 10, 6, 2, 190)

    locked = (n.kind in ("AUTH_GATE", "CAPTCHA")
              and not getattr(n, "targetable", True))
    if locked:
        _draw_lock(surf, x + n.r * 0.62, y - n.r * 0.62, T.UI_RED)
    elif n.kind == "CAPTCHA" and data.get("verified"):
        _draw_check(surf, x + n.r * 0.62, y - n.r * 0.62, T.UI_GREEN)

    if text:
        blit_text(surf, text, (x, y - n.r - 27), 12, color or WHITE,
                  anchor="midbottom", bold=True, shadow=1)


def draw_locked_slot(screen, rect, idx, t, flash=0.0):
    """手牌被弹窗遮住时的槽位覆盖层。"""
    w, h = rect.w, rect.h
    overlay = pygame.Surface((w, h), pygame.SRCALPHA)
    overlay.fill((5, 10, 14, 154))
    for x0 in range(-h, w, 26):
        pygame.draw.line(overlay, (108, 222, 255, 34),
                         (x0, h), (x0 + h, 0), 2)
    screen.blit(overlay, rect.topleft)
    border = mix(CYAN, WHITE, 0.35 * max(0.0, min(1.0, flash)))
    pygame.draw.rect(screen, border, rect, 3)
    bar = pygame.Rect(rect.x + 9, rect.y + 10, rect.w - 18, 24)
    pygame.draw.rect(screen, (6, 13, 17), bar)
    pygame.draw.rect(screen, T.UI_CYAN, bar, 1)
    pygame.draw.circle(screen, T.UI_CYAN,
                       (bar.x + 13, bar.centery), 4)
    T.txt_px(screen, "AD", (bar.x + 25, bar.y + 4), 9, T.UI_CYAN,
             mono=True)
    T.txt_px(screen, "LOCK", (bar.right - 8, bar.y + 4), 9, T.UI_CYAN,
             mono=True, anchor="topright")
    T.txt(screen, "弹窗遮挡", (rect.centerx, rect.y + 62), 19,
          T.UI_CYAN, anchor="midtop", bold=True)
    T.txt(screen, "遮挡槽 %d · CLOSE POPUP" % (idx + 1),
          (rect.centerx, rect.y + 112), 10, T.UI_WHITE,
          anchor="midtop")


def draw_restored_slot(screen, rect, strength=1.0):
    """弹窗关闭后短促的“遮挡恢复”反馈。"""
    k = max(0.0, min(1.0, float(strength)))
    color = mix(T.UI_GREEN, T.UI_WHITE, 0.25 * k)
    pygame.draw.rect(screen, color, rect, 3)
    if k > 0.15:
        T.txt(screen, "已恢复", (rect.centerx, rect.y + 12), 13,
              color, anchor="midtop", bold=True)
