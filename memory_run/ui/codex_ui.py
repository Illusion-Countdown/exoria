# -*- coding: utf-8 -*-
"""敌人图鉴的只读查看页与首次遭遇弹窗（Owner: C，#292）。

界面不读写记录：``draw_codex_panel`` 只读取 CodexStore 的状态并返回可点击
区域；首次遭遇的收录时机由 App 在玩家确认之后调用 store.record。
"""
import math
import re
from functools import lru_cache
from types import SimpleNamespace

import pygame

from memory_run.const import *
from memory_run.content.enemy_codex import CODEX_ENTRIES, rank_label
from memory_run.ui import theme as T


LIST_ROWS = 10
ROW_H = 82
ROW_STEP = 92

_BG = (6, 10, 16)
_PANEL = (11, 17, 26)
_PANEL_2 = (15, 23, 34)
_BORDER = (40, 58, 78)
_INK = (8, 12, 19)
_AMBER = T.UI_AMBER
_AMBER_DIM = T.UI_AMBER_M
_CYAN = T.UI_CYAN
_WHITE = T.UI_WHITE
_DIM = (154, 170, 188)
_RED = T.UI_RED
_GREEN = T.UI_GREEN


_NO_HEAD = "，。；：、？！）》」』】…,.!?;:"
_TOKEN_RE = re.compile(r"[A-Za-z0-9_./+\-→]+|[ \t]+|\n|[^A-Za-z0-9_./+\-→\s]")


def _wrap(s, size, maxw, mono=False):
    """图鉴正文换行：英文/代码词不拆开，行首禁则标点挂在上一行末尾。"""
    lines, cur = [], ""
    for token in _TOKEN_RE.findall(str(s)):
        if token == "\n":
            lines.append(cur.rstrip())
            cur = ""
            continue
        if token.isspace():
            if cur:
                cur += " "
            continue
        if not cur or text_w(cur + token, size, mono=mono) <= maxw:
            cur += token
        elif token[0] in _NO_HEAD:
            cur += token  # 悬挂标点，最多超出约一个字符宽。
        else:
            lines.append(cur.rstrip())
            cur = token
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def _draw_wrap(dst, s, pos, size, color, maxw, lh=None, bold=False):
    lines = _wrap(s, size, maxw)
    lh = lh or size + 6
    for i, line in enumerate(lines):
        blit_text(dst, line, (pos[0], pos[1] + i * lh), size, color,
                  bold=bold, anchor="topleft")
    return len(lines) * lh


def title_entry_rect():
    """融入标题居室的「敌人图鉴」交互画框热区（沙发上方三联挂画，2K 逻辑坐标）。"""
    return pygame.Rect(746, 272, 368, 150)


def draw_title_entry(screen, t, mouse=None):
    """在标题居室三联挂画处绘制融入环境的「敌人图鉴」交互图形（告别突兀顶栏方框）。"""
    rect = title_entry_rect()
    hover = bool(mouse is not None and rect.collidepoint(mouse))
    from . import title_scene
    if hover or getattr(getattr(title_scene,"_STATE",None),"hints",False):
        glow(screen,rect.centerx,rect.centery,215,_CYAN,.16)
        label=pygame.Rect(rect.centerx-92,rect.bottom+4,184,43)
        pygame.draw.rect(screen,(11,26,44),label,border_radius=12)
        pygame.draw.rect(screen,_CYAN,label,2,border_radius=12)
        blit_text(screen,"敌人图鉴",label.center,22,_WHITE,bold=True,anchor="center")
    else:
        pygame.draw.circle(screen,_AMBER,(rect.centerx,rect.bottom+3),4)
    return rect


def draw_archive_tabs(screen, active_tab, mouse=None, cy=146):
    """档案与指南统一 3 标签顶部切换条（教学手册 / 敌人图鉴 / 操作速查）。"""
    tabs = (
        ("tab_manual", "教学手册", _GREEN),
        ("tab_codex", "敌人图鉴", _AMBER),
        ("tab_help", "操作速查", _CYAN),
    )
    tw, th, gap = 192, 48, 16
    total_w = tw * len(tabs) + gap * (len(tabs) - 1)
    x0 = W // 2 - total_w // 2
    out = {}
    for i, (key, label, col) in enumerate(tabs):
        r = pygame.Rect(x0 + i * (tw + gap), cy - th // 2, tw, th)
        is_act = (key == "tab_" + str(active_tab))
        hov = (mouse is not None and r.collidepoint(mouse))
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        if is_act:
            pygame.draw.rect(s, (16, 30, 44, 232), s.get_rect(), border_radius=14)
            pygame.draw.rect(s, col + (220,), s.get_rect(), 2, border_radius=14)
            pygame.draw.rect(s, col + (235,), (24, r.h - 3, r.w - 48, 3), border_radius=2)
        elif hov:
            pygame.draw.rect(s, (16, 24, 36, 185), s.get_rect(), border_radius=14)
            pygame.draw.rect(s, col + (135,), s.get_rect(), 1, border_radius=14)
        else:
            pygame.draw.rect(s, (9, 14, 22, 130), s.get_rect(), border_radius=14)
        screen.blit(s, r.topleft)
        blit_text(screen, label, r.center, 18,
                  _WHITE if (is_act or hov) else _DIM, bold=is_act, anchor="center")
        out[key] = r
    return out


# ---------------------------------------------------------------- 预览
def _blit_fitted(surface, img, rect, max_w, max_h):
    """等比缩放居中贴到 surface；仅用于图鉴静态预览。"""
    if img is None:
        return False
    w, h = img.get_size()
    if w <= 0 or h <= 0:
        return False
    k = min(float(max_w) / w, float(max_h) / h)
    if abs(k - 1.0) > 0.01:
        img = pygame.transform.smoothscale(
            img, (max(1, int(round(w * k))), max(1, int(round(h * k)))))
    surface.blit(img, img.get_rect(center=rect.center))
    return True


def _draw_art_preview(surface, entry, rect, t):
    """按 atlas_key 取静态形象；返回 False 表示当前素材不可用。"""
    w, h = rect.size
    canvas = pygame.Surface(rect.size, pygame.SRCALPHA)
    cx, cy = w // 2, h // 2
    key = entry.atlas_key
    if key == "REFSTORM":
        from memory_run.ui import refstorm_ui
        frame = refstorm_ui._art_frame("REFSTORM")
        if frame is None:
            return False
        return _blit_fitted(surface,frame[0],rect,int(w*.96),int(h*.96))
    if key == "TWIN_CAT":
        from memory_run.ui import twin_cat_art
        both = []
        for kind in ("TWIN_A", "TWIN_B"):
            obj = twin_cat_art._art_object(kind)
            if obj is not None:
                both.append(obj[0])
        if not both:
            return False
        # 两只并排，整体保持在预览框内。
        gap = 18
        total_w = sum(img.get_width() for img in both) + gap * (len(both) - 1)
        k = min(1.75, float(w - 36) / max(1, total_w),
                float(h - 36) / max(img.get_height() for img in both))
        x = (w - int(round(total_w * k))) // 2
        for img in both:
            iw, ih = img.get_size()
            pic = pygame.transform.smoothscale(
                img, (max(1, int(round(iw * k))),
                      max(1, int(round(ih * k)))))
            canvas.blit(pic, (x, (h - pic.get_height()) // 2))
            x += pic.get_width() + int(round(gap * k))
        surface.blit(canvas, rect.topleft)
        return True
    if key in ("CAPTCHA_BOSS", "GROK_BOSS"):
        bid = "captcha_vault" if key == "CAPTCHA_BOSS" else "grok_rival"
        sz = min(w - 36, h - 36, 628)
        pic = _boss_plate(bid, max(1,sz))
        if pic is not None and sz > 16:
            canvas.blit(pic, pic.get_rect(center=(cx, cy)))
            surface.blit(canvas, rect.topleft)
            return True
    if key == "RUNTIME_FINAL":
        from memory_run.ui import final_boss_art
        ok = final_boss_art._draw_clip(
            canvas, "adjust_glasses", cx, int(h * 0.94),
            int(t * 1000) % 60000, height=min(560, int(h * 0.93)),
            hover=False, draw_accents=False)
        if ok:
            surface.blit(canvas, rect.topleft)
        return bool(ok)
    from memory_run.ui import application_ui, enemy_art
    if application_ui.is_app_kind(key):
        node = SimpleNamespace(kind=key, r=min(96.0, h * 0.22), data={})
        application_ui.draw_node(canvas, None, node, cx, cy, False, t)
        surface.blit(canvas, rect.topleft)
        return True
    size = {"normal": 250, "elite": 310, "boss": 350}.get(entry.rank, 250)
    if entry.rank in ("elite","boss"):
        size = round(min(w,h)*.94)
    else:
        size = min(size,int(h*.78))
    if enemy_art.draw_preview(canvas, key, cx, cy, size):
        surface.blit(canvas, rect.topleft)
        return True
    return False


def draw_entry_preview(surface, entry, rect, t=0.0):
    """画一个条目的静态预览；缺图时画明确的占位并返回 False。"""
    rect = pygame.Rect(rect)
    if _draw_art_preview(surface, entry, rect, t):
        return True
    canvas = pygame.Surface(rect.size, pygame.SRCALPHA)
    w, h = rect.size
    cx, cy = w // 2, h // 2
    color = {"normal": _CYAN, "elite": (186, 138, 255),
             "boss": _AMBER}.get(entry.rank, _CYAN)
    pygame.draw.circle(canvas, with_alpha(color, 34), (cx, cy - 24), 98)
    pygame.draw.circle(canvas, with_alpha(color, 190), (cx, cy - 24), 98, 3)
    pygame.draw.rect(canvas, with_alpha(color, 190), (cx - 38, cy - 62, 76, 76),
                     3, border_radius=8)
    blit_text(canvas, "图", (cx, cy - 24), 44, color, bold=True,
              anchor="center")
    blit_text(canvas, "图像资料暂缺", (cx, cy + 112), 28, _DIM,
              anchor="center")
    surface.blit(canvas, rect.topleft)
    return False


# ---------------------------------------------------------------- 只读查看页
def _rank_color(rank):
    return {"normal": _CYAN, "elite": (186, 138, 255),
            "boss": _AMBER}.get(rank, _CYAN)


def _draw_back(screen, mouse=None):
    rect = pygame.Rect(W - 410, 112, 250, 70)
    hover = bool(mouse is not None and rect.collidepoint(mouse))
    color = _CYAN if hover else _AMBER_DIM
    pygame.draw.rect(screen, (12, 19, 28), rect, border_radius=12)
    pygame.draw.rect(screen, color, rect, 2, border_radius=12)
    blit_text(screen, "返回  ESC", rect.center, 25, _WHITE, bold=True,
              anchor="center")
    return rect


def _draw_header(screen, store, t, mouse):
    blit_text(screen, "> ARCHIVE // ENEMY CODEX", (178, 108), 23,
              _AMBER_DIM, mono=True)
    blit_text(screen, "敌人图鉴", (174, 142), 66, _WHITE, bold=True)
    if store.status == "unavailable":
        count = "记录不可用"
        color = _RED
    else:
        count = "已收录  %d / %d" % (len(store), len(CODEX_ENTRIES))
        color = _AMBER
    blit_text(screen, count, (W - 450, 154), 32, color, bold=True,
              anchor="topright")
    T.dotted(screen, (176, 242), (W - 174, 242), T.UI_AMBER_X, 10, 4, 2)
    return _draw_back(screen, mouse)


def _draw_unavailable(screen, store, t):
    box = pygame.Rect(360, 398, W - 720, 520)
    pygame.draw.rect(screen, (14, 18, 26), box, border_radius=18)
    pygame.draw.rect(screen, (110, 48, 54), box, 2, border_radius=18)
    glow(screen, box.centerx, box.y + 112, 210, _RED, 0.10)
    # 警告三角。
    cx, cy = box.centerx, box.y + 112
    pygame.draw.polygon(screen, _AMBER,
                        [(cx, cy - 62), (cx + 66, cy + 52),
                         (cx - 66, cy + 52)], 5)
    blit_text(screen, "!", (cx, cy + 16), 58, _AMBER, bold=True,
              anchor="center")
    blit_text(screen, "图鉴记录暂不可用", (cx, box.y + 238), 55, _WHITE,
              bold=True, anchor="center")
    blit_text(screen, "读取失败、文件损坏或版本不兼容；当前不会把损坏文件当作空记录。",
              (cx, box.y + 322), 31, _DIM, anchor="center")
    detail = store.load_error or "记录文件不可读"
    detail = detail.replace("\n", " ")
    if len(detail) > 92:
        detail = detail[:89] + "…"
    blit_text(screen, detail, (cx, box.y + 374), 22, _RED, mono=False,
              anchor="center")
    blit_text(screen, "请检查存档目录中的图鉴记录后重新打开；本次不会改动该文件。",
              (cx, box.y + 448), 26, _DIM, anchor="center")


def _draw_locked_detail(screen, panel, store, index, t):
    x = panel.x + 66
    blit_text(screen, "#%02d · 未收录" % (index + 1), (x, panel.y + 52), 24,
              _AMBER_DIM, mono=True)
    blit_text(screen, "？ ？ ？", (x - 4, panel.y + 102), 68, (86, 104, 124),
              bold=True)
    # 占据右侧预览位的大型锁形徽记。
    cx, cy = panel.right - 350, panel.y + 318
    pygame.draw.circle(screen, (15, 23, 35), (cx, cy), 145)
    pygame.draw.circle(screen, (46, 66, 88), (cx, cy), 145, 3)
    body = pygame.Rect(cx - 66, cy - 8, 132, 108)
    pygame.draw.rect(screen, (22, 34, 48), body, border_radius=14)
    pygame.draw.rect(screen, _DIM, body, 3, border_radius=14)
    pygame.draw.arc(screen, _DIM, (cx - 45, cy - 86, 90, 132),
                    math.radians(2), math.radians(178), 6)
    pygame.draw.circle(screen, _DIM, (cx, cy + 36), 13, 4)
    empty = store.status == "empty"
    heading = "尚未收录任何敌人" if empty else "这个敌人尚未收录"
    blit_text(screen, heading, (x, panel.y + 300), 50, _WHITE, bold=True)
    if empty:
        body_text = ("在战斗中第一次遭遇敌人时，会先弹出简短介绍；"
                     "读完并确认后，它才会加入图鉴。")
    else:
        body_text = "继续探索，第一次遇到它并读完介绍后，就会在这里留下档案。"
    _draw_wrap(screen, body_text, (x, panel.y + 394), 34, (205, 216, 228),
               780, 56)
    T.dotted(screen, (x, panel.y + 574), (panel.right - 66, panel.y + 574),
             T.UI_AMBER_X, 10, 4, 2)
    blit_text(screen, "> 只读查看", (x, panel.y + 618), 26, _AMBER_DIM,
              mono=True)
    _draw_wrap(screen, "图鉴仅供查阅。从这里点开条目不会解锁，也不会改写已收录记录。",
               (x, panel.y + 670), 34, _WHITE, 780, 56)
    blit_text(screen, "首次介绍与收录只会发生在战斗中的首次遭遇。",
              (x, panel.y + 796), 28, _DIM)


def _draw_collected_detail(screen, panel, entry, t):
    left = panel.x + 58
    top = panel.y + 44
    rank_color = _rank_color(entry.rank)
    blit_text(screen, "#%02d · %s" % (entry_at_index(entry) + 1,
                                      entry.atlas_key),
              (left, top), 23, _AMBER_DIM, mono=True)
    blit_text(screen, entry.name, (left - 4, top + 36), 60, _WHITE,
              bold=True)
    rank = rank_label(entry)
    badge_w = max(132, len(rank) * 32 + 54)
    badge = pygame.Rect(panel.right - 60 - badge_w, top + 42, badge_w, 58)
    pygame.draw.rect(screen, (17, 25, 36), badge, border_radius=14)
    pygame.draw.rect(screen, rank_color, badge, 2, border_radius=14)
    blit_text(screen, rank, badge.center, 30, rank_color, bold=True,
              anchor="center")
    blit_text(screen, "已收录", (badge.x - 28, badge.centery), 26, _GREEN,
              bold=True, anchor="midright")

    preview = pygame.Rect(left, top + 148, 486, 456)
    pygame.draw.rect(screen, _INK, preview, border_radius=16)
    pygame.draw.rect(screen, _BORDER, preview, 2, border_radius=16)
    # 斜向网格作为预览底纹。
    clip = screen.get_clip()
    screen.set_clip(preview.inflate(-4, -4))
    for k in range(-500, 1200, 56):
        pygame.draw.line(screen, (15, 25, 37),
                         (preview.x + k, preview.y),
                         (preview.x + k - 456, preview.bottom), 1)
    screen.set_clip(clip)
    glow(screen,*preview.center,236,rank_color,.20)
    for radius in (188,206):
        pygame.draw.circle(screen,dim(rank_color,.22),preview.center,radius,2)
    T.corners(screen,preview.inflate(-12,-12),rank_color,26,2)
    draw_entry_preview(screen, entry, preview.inflate(-16, -16), t)
    blit_text(screen, "识别码 · %s" % entry.kind,
              (preview.x, preview.bottom + 24), 24, _AMBER_DIM, mono=True)

    tx = panel.x + 626
    tw = panel.right - 58 - tx
    y = top + 138
    blit_text(screen, "> 首次遭遇记录", (tx, y), 28, _AMBER, bold=True,
              mono=False)
    y += 54
    h1 = _draw_wrap(screen, entry.intro, (tx, y), 35, _WHITE, tw, 56)
    y += h1 + 42
    T.dotted(screen, (tx, y), (tx + tw, y), T.UI_AMBER_X, 10, 4, 2)
    y += 42
    blit_text(screen, "> 应对要点", (tx, y), 28, _CYAN, bold=True)
    y += 54
    _draw_wrap(screen, entry.response, (tx, y), 35, (232, 238, 246), tw, 56)


def entry_at_index(entry):
    from memory_run.content.enemy_codex import ENTRY_INDEX
    return ENTRY_INDEX.get(entry.kind, 0)


def draw_codex_panel(screen, store, t=0.0, selected=0, scroll=0, mouse=None):
    """绘制共用只读查看页并返回交互区。

    返回 ``back``、``rows``（目录下标 -> Rect，仅当前可见页）；
    记录不可用时不返回 ``rows``。
    """
    from .signal_field import paint, flow
    paint(screen)
    flow(screen, t)
    # 细网格与顶部暖光，保持与终端菜单同一视觉语言。
    for x in range(0, W + 1, 128):
        pygame.draw.line(screen, (10, 16, 24), (x, 0), (x, H), 1)
    for y in range(0, H + 1, 128):
        pygame.draw.line(screen, (10, 16, 24), (0, y), (W, y), 1)
    glow(screen, W - 380, 120, 520, _AMBER, 0.035)
    frame = pygame.Rect(120, 76, W - 240, H - 152)
    T.panel_block(screen, frame, (8, 12, 19, 246), T.UI_AMBER_L)
    T.corners(screen, frame, T.UI_AMBER, 24, 2)
    back = _draw_header(screen, store, t, mouse)
    result = {"back": back, "status": store.status}
    if store.status == "unavailable":
        _draw_unavailable(screen, store, t)
        blit_text(screen, "ESC / 返回键 回到原界面 · 本次查看不会修改记录",
                  (frame.x + 56, frame.bottom - 58), 25, _DIM)
        return result

    catalog = CODEX_ENTRIES
    selected = max(0, min(len(catalog) - 1, int(selected)))
    scroll = max(0, min(max(0, len(catalog) - LIST_ROWS), int(scroll)))
    left = pygame.Rect(172, 278, 720, 980)
    right = pygame.Rect(920, 278, 1460, 980)
    pygame.draw.rect(screen, _PANEL, left, border_radius=16)
    pygame.draw.rect(screen, _BORDER, left, 2, border_radius=16)
    pygame.draw.rect(screen, _PANEL, right, border_radius=16)
    pygame.draw.rect(screen, _BORDER, right, 2, border_radius=16)

    rows = {}
    for slot, idx in enumerate(range(scroll, min(len(catalog), scroll + LIST_ROWS))):
        entry = catalog[idx]
        revealed = store.contains(entry.kind)
        rect = pygame.Rect(192, 298 + slot * ROW_STEP, 680, ROW_H)
        rows[idx] = rect
        active = idx == selected
        accent = _rank_color(entry.rank) if revealed else (92, 108, 126)
        if active:
            fill = (19, 35, 50) if revealed else (18, 23, 32)
            border = accent if revealed else _AMBER_DIM
            glow(screen, rect.centerx, rect.centery, 360,
                 accent if revealed else _AMBER_DIM, 0.055)
        else:
            fill = (14, 22, 33) if revealed else (10, 15, 23)
            border = (32, 48, 64)
        pygame.draw.rect(screen, fill, rect, border_radius=11)
        pygame.draw.rect(screen, border, rect, 2 if active else 1,
                         border_radius=11)
        blit_text(screen, "%02d" % (idx + 1), (rect.x + 24, rect.centery),
                  21, accent if revealed else (70, 86, 104), mono=True,
                  anchor="midleft")
        if revealed:
            blit_text(screen, entry.name, (rect.x + 86, rect.centery),
                      30, _WHITE, bold=active, anchor="midleft")
            blit_text(screen, "已收录", (rect.right - 24, rect.centery), 21,
                      _GREEN if active else (102, 174, 132), anchor="midright")
        else:
            blit_text(screen, "？？？", (rect.x + 86, rect.centery), 30,
                      (95, 111, 130), anchor="midleft")
            blit_text(screen, "未收录", (rect.right - 24, rect.centery), 21,
                      (86, 102, 122), anchor="midright")

    # 长列表滚动条：显示当前窗口在目录中的位置。
    if len(catalog) > LIST_ROWS:
        track = pygame.Rect(left.right - 26, 306, 5,
                            ROW_STEP * (LIST_ROWS - 1) + ROW_H - 16)
        pygame.draw.rect(screen, (25, 36, 50), track, border_radius=3)
        visible = LIST_ROWS
        thumb_h = max(52, int(track.h * visible / float(len(catalog))))
        max_scroll = len(catalog) - visible
        thumb_y = track.y + int((track.h - thumb_h) * scroll / float(max_scroll))
        pygame.draw.rect(screen, _AMBER_DIM, (track.x, thumb_y, track.w, thumb_h),
                         border_radius=3)

    selected_entry = catalog[selected]
    if store.contains(selected_entry.kind):
        _draw_collected_detail(screen, right, selected_entry, t)
    else:
        _draw_locked_detail(screen, right, store, selected, t)

    blit_text(screen, "↑ ↓ 选择 · PgUp / PgDn 翻页 · 滚轮浏览",
              (frame.x + 56, frame.bottom - 58), 25, _DIM)
    blit_text(screen, "只读 · 查看不会解锁图鉴",
              (frame.right - 56, frame.bottom - 58), 25, _AMBER_DIM,
              anchor="topright")
    result.update({"rows": rows, "list": left, "selected": selected})
    result.update(draw_archive_tabs(screen, "codex", mouse=mouse, cy=154))
    return result


# ---------------------------------------------------------------- 首次遭遇弹窗
def draw_codex_intro(screen, entry, t=0.0, position=1, total=1):
    """绘制首次遭遇介绍弹窗，返回 ``{"confirm": Rect}``。

    调用方负责在确认后才收录；这里只是只读展示，不推进任何状态。
    """
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((3, 7, 13, 214))
    screen.blit(overlay, (0, 0))
    panel_rect = pygame.Rect(350, 190, 1860, 1060)
    pulse = 0.04 + 0.012 * math.sin(t * 2.4)
    glow(screen, panel_rect.centerx, panel_rect.centery, 980, _AMBER, pulse)
    pygame.draw.rect(screen, (10, 16, 25), panel_rect, border_radius=22)
    pygame.draw.rect(screen, _AMBER, panel_rect, 3, border_radius=22)
    T.corners(screen, panel_rect.inflate(-24, -24), _AMBER_DIM, 34, 3)

    x0, y0 = panel_rect.x, panel_rect.y
    blit_text(screen, "> NEW ENEMY // 首次遭遇", (x0 + 58, y0 + 42), 27,
              _AMBER, mono=True)
    blit_text(screen, "新敌人  %d / %d" % (position, total),
              (panel_rect.right - 58, y0 + 42), 27, _AMBER_DIM,
              anchor="topright")
    T.dotted(screen, (x0 + 56, y0 + 100), (panel_rect.right - 56, y0 + 100),
             T.UI_AMBER_X, 10, 4, 2)

    preview = pygame.Rect(x0 + 58, y0 + 142, 712, 690)
    pygame.draw.rect(screen, _INK, preview, border_radius=18)
    pygame.draw.rect(screen, _BORDER, preview, 2, border_radius=18)
    clip = screen.get_clip()
    screen.set_clip(preview.inflate(-6, -6))
    for k in range(-620, 1400, 60):
        pygame.draw.line(screen, (15, 25, 37),
                         (preview.x + k, preview.y),
                         (preview.x + k - 560, preview.bottom), 1)
    screen.set_clip(clip)
    tint=_rank_color(entry.rank)
    glow(screen,*preview.center,330,tint,.22)
    for rad in (250,295):
        pygame.draw.circle(screen,dim(tint,.24),preview.center,rad,2)
    T.corners(screen,preview.inflate(-16,-16),tint,34,3)
    draw_entry_preview(screen, entry, preview.inflate(-32, -32), t)
    rank = rank_label(entry)
    rank_color = _rank_color(entry.rank)
    blit_text(screen, rank, (preview.x, preview.bottom + 26), 31,
              rank_color, bold=True)
    blit_text(screen, entry.kind, (preview.right, preview.bottom + 29), 25,
              _DIM, mono=True, anchor="topright")

    tx = x0 + 832
    tw = panel_rect.right - 58 - tx
    blit_text(screen, entry.name, (tx - 4, y0 + 142), 62, _WHITE, bold=True)
    blit_text(screen, "敌人图鉴 · 首次遭遇介绍", (tx, y0 + 228), 29,
              _AMBER_DIM)
    y = y0 + 306
    blit_text(screen, "> 它是什么", (tx, y), 29, _AMBER, bold=True)
    y += 54
    h1 = _draw_wrap(screen, entry.intro, (tx, y), 36, _WHITE, tw, 57)
    y += h1 + 36
    T.dotted(screen, (tx, y), (tx + tw, y), T.UI_AMBER_X, 10, 4, 2)
    y += 36
    blit_text(screen, "> 怎么应对", (tx, y), 29, _CYAN, bold=True)
    y += 54
    _draw_wrap(screen, entry.response, (tx, y), 36, (232, 238, 246), tw, 57)

    btn = pygame.Rect(panel_rect.right - 58 - 470, panel_rect.bottom - 138,
                      470, 80)
    pygame.draw.rect(screen, (17, 36, 48), btn, border_radius=16)
    pygame.draw.rect(screen, _CYAN, btn, 3, border_radius=16)
    glow(screen, btn.centerx, btn.centery, 290, _CYAN, 0.08)
    blit_text(screen, "收录并继续  ENTER", btn.center, 30, _WHITE, bold=True,
              anchor="center")
    blit_text(screen, "确认后加入图鉴；重复遭遇不再提示",
              (x0 + 58, panel_rect.bottom - 108), 27, _DIM)
    return {"confirm": btn}


@lru_cache(12)
def _boss_plate(bid, edge):
    from .new_boss_art import ROOT
    file = "grok_boss_portrait.png" if bid=="grok_rival" else "captcha_boss_portrait.png"
    try:
        src = pygame.image.load(str(ROOT / file))
    except (OSError, pygame.error):
        from .boss_intro import BossIntroOverlay
        src = BossIntroOverlay()._procedural_portrait(bid)
    return pygame.transform.smoothscale(src, src.get_rect().fit((0,0,edge,edge)).size)
