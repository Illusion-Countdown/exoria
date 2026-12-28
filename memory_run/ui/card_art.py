# -*- coding: utf-8 -*-
"""卡面徽记：16 张牌的矢量卡图。

没有额外位图素材，和主角/敌人不同，卡牌图形按终端风格用几何线条画出来。
图形会被缓存成小 Surface，卡面、卡牌详情、状态 HUD 共用。
"""
import math

import pygame

from memory_run.const import WHITE, mix

_CACHE = {}


def _c(color, alpha):
    return (color[0], color[1], color[2], max(0, min(255, int(alpha))))


def _draw_scissors(s, c, w, r, hi):
    # 两条剪刀臂 + 两个指环
    for sx in (-1, 1):
        cx, cy = sx * r * 0.28, r * 0.55
        pygame.draw.circle(s, _c(c, 235), (int(r + cx), int(r + cy)),
                           int(r * 0.18), w)
        pygame.draw.line(s, _c(c, 255),
                         (r + sx * r * 0.18, r + r * 0.39),
                         (r + sx * r * 0.55, r - r * 0.58), w + 1)
    pygame.draw.line(s, _c(hi, 190), (r - r * 0.12, r + r * 0.22),
                     (r + r * 0.12, r + r * 0.22), max(2, w - 1))


def _draw_sweep(s, c, w, r, hi):
    for k, rad in enumerate((0.46, 0.70, 0.94)):
        rr = int(r * rad * 1.45)
        arc = pygame.Rect(r - rr, int(r + r * 0.25) - rr, rr * 2, rr * 2)
        pygame.draw.arc(s, _c(c, 220 - k * 25), arc,
                        math.radians(200), math.radians(340),
                        w + (1 if k == 0 else 0))
    for sx in (-1, 1):
        pygame.draw.line(s, _c(c, 210),
                         (r + sx * r * 0.80, r + r * 0.10),
                         (r + sx * r * 0.92, r - r * 0.12), w)


def _draw_slice(s, c, w, r, hi):
    for off, alpha in ((-0.34, 255), (0.12, 205)):
        pygame.draw.line(s, _c(c, alpha),
                         (r + (off - 0.16) * r, r - r * 0.66),
                         (r + (off + 0.16) * r, r + r * 0.66), w + 1)
    pygame.draw.line(s, _c(hi, 180), (r - r * 0.58, r + r * 0.15),
                     (r + r * 0.58, r - r * 0.15), max(2, w - 1))


def _draw_compress(s, c, w, r, hi):
    # 四个向心的箭头
    for sx, sy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        if sx:
            a = (r + sx * r * 0.86, r)
            b = (r + sx * r * 0.34, r)
            pygame.draw.line(s, _c(c, 255), a, b, w)
            for d in (-1, 1):
                pygame.draw.line(s, _c(c, 255), b,
                                 (r + sx * r * 0.58, r + d * r * 0.20), w)
        else:
            a = (r, r + sy * r * 0.86)
            b = (r, r + sy * r * 0.34)
            pygame.draw.line(s, _c(c, 255), a, b, w)
            for d in (-1, 1):
                pygame.draw.line(s, _c(c, 255), b,
                                 (r + d * r * 0.20, r + sy * r * 0.58), w)
    pts = [(r, r - r * 0.24), (r + r * 0.24, r),
           (r, r + r * 0.24), (r - r * 0.24, r)]
    pygame.draw.polygon(s, _c(hi, 200), pts, max(2, w - 1))


def _draw_ecc(s, c, w, r, hi):
    # 纠错码：断开的方框里一个校验勾
    for x0, y0, x1, y1 in (
            (r - r * 0.76, r - r * 0.76, r - r * 0.34, r - r * 0.76),
            (r - r * 0.76, r - r * 0.76, r - r * 0.76, r + r * 0.76),
            (r + r * 0.76, r - r * 0.76, r + r * 0.76, r + r * 0.76),
            (r - r * 0.76, r + r * 0.76, r + r * 0.76, r + r * 0.76)):
        pygame.draw.line(s, _c(c, 180), (x0, y0), (x1, y1), max(2, w - 1))
    pygame.draw.lines(s, _c(hi, 255), False,
                      [(r - r * 0.38, r + r * 0.03),
                       (r - r * 0.08, r + r * 0.34),
                       (r + r * 0.48, r - r * 0.32)], w + 1)
    for x, y in ((r - 0.60 * r, r - 0.52 * r), (r - 0.38 * r, r - 0.52 * r),
                 (r + 0.48 * r, r + 0.50 * r)):
        pygame.draw.circle(s, _c(c, 190), (int(x), int(y)), max(2, w // 2))


def _draw_lossy(s, c, w, r, hi):
    # 爆裂 + 掉落的像素块
    pts = []
    for i in range(16):
        ang = -math.pi / 2 + i * math.pi / 8
        rad = r * (0.88 if i % 2 == 0 else 0.40)
        pts.append((r + math.cos(ang) * rad, r + math.sin(ang) * rad * 0.78))
    pygame.draw.polygon(s, _c(c, 235), pts, w)
    px = r + r * 0.45
    py = r + r * 0.42
    q = int(r * 0.20)
    pygame.draw.rect(s, (10, 8, 6, 240), (int(px), int(py), q, q))
    pygame.draw.rect(s, _c(hi, 200), (int(px), int(py), q, q), max(1, w - 1))


def _draw_heal(s, c, w, r, hi):
    # 十字 + 心跳折线
    bar = r * 0.20
    pygame.draw.rect(s, _c(c, 235), (r - bar, r - r * 0.62, bar * 2, r * 1.24),
                     border_radius=2)
    pygame.draw.rect(s, _c(c, 235), (r - r * 0.62, r - bar, r * 1.24, bar * 2),
                     border_radius=2)
    pygame.draw.lines(s, _c(hi, 235), False,
                      [(r - r * 0.86, r + r * 0.20),
                       (r - r * 0.30, r + r * 0.20),
                       (r - r * 0.12, r + r * 0.02),
                       (r + r * 0.08, r + r * 0.38),
                       (r + r * 0.27, r + r * 0.12),
                       (r + r * 0.86, r + r * 0.12)], max(2, w - 1))


def _draw_shield(s, c, w, r, hi):
    pts = [(r - r * 0.62, r - r * 0.70),
           (r, r - r * 0.86),
           (r + r * 0.62, r - r * 0.70),
           (r + r * 0.62, r + r * 0.04),
           (r + r * 0.36, r + r * 0.52),
           (r, r + r * 0.82),
           (r - r * 0.36, r + r * 0.52),
           (r - r * 0.62, r + r * 0.04)]
    pygame.draw.polygon(s, _c(c, 200), [(int(x), int(y)) for x, y in pts], w)
    pygame.draw.lines(s, _c(hi, 220), False,
                      [(r - r * 0.25, r - r * 0.12),
                       (r, r + r * 0.18),
                       (r + r * 0.25, r - r * 0.12)], max(2, w - 1))
    pygame.draw.line(s, _c(hi, 180), (r, r - r * 0.56),
                     (r, r + r * 0.50), max(1, w - 2))


def _draw_regen(s, c, w, r, hi):
    # 回环箭头 + 十字
    rw = int(r * 1.2)
    arc = pygame.Rect(r - rw, r - rw, rw * 2, rw * 2)
    pygame.draw.arc(s, _c(c, 235), arc, math.radians(35), math.radians(300),
                    w + 1)
    ax = r + math.cos(math.radians(22)) * r * 1.22
    ay = r + math.sin(math.radians(22)) * r * 1.22
    pygame.draw.polygon(s, _c(c, 235),
                        [(ax + r * 0.22, ay - r * 0.03),
                         (ax - r * 0.12, ay - r * 0.18),
                         (ax - r * 0.04, ay + r * 0.15)])
    pygame.draw.line(s, _c(hi, 220), (r - r * 0.30, r),
                     (r + r * 0.30, r), max(2, w - 1))
    pygame.draw.line(s, _c(hi, 220), (r, r - r * 0.30),
                     (r, r + r * 0.30), max(2, w - 1))


def _draw_strike(s, c, w, r, hi):
    # 瞄准环 + 直击箭
    pygame.draw.circle(s, _c(c, 210), (r, r), int(r * 0.56), w)
    for ang in (0, 90, 180, 270):
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        pygame.draw.line(s, _c(c, 230),
                         (r + ca * r * 0.58, r + sa * r * 0.58),
                         (r + ca * r * 0.92, r + sa * r * 0.92),
                         max(2, w - 1))
    pygame.draw.line(s, _c(hi, 240), (r - r * 0.46, r + r * 0.46),
                     (r + r * 0.46, r - r * 0.46), w + 1)
    pygame.draw.polygon(s, _c(hi, 240),
                        [(r + r * 0.46, r - r * 0.46),
                         (r + r * 0.15, r - r * 0.45),
                         (r + r * 0.45, r - r * 0.15)])


def _draw_corrode(s, c, w, r, hi):
    # 破口圆环 + 腐蚀气泡
    for a0, a1 in ((20, 100), (140, 200), (240, 320)):
        rr = int(r * 0.64)
        pygame.draw.arc(s, _c(c, 220), (r - rr, r - rr, rr * 2, rr * 2),
                        math.radians(a0), math.radians(a1), w)
    pygame.draw.lines(s, _c(hi, 200), False,
                      [(r - r * 0.32, r + r * 0.42),
                       (r - r * 0.12, r + r * 0.22),
                       (r + r * 0.08, r + r * 0.48),
                       (r + r * 0.30, r + r * 0.18)], max(2, w - 1))
    for x, y, rad in ((-0.34, -0.36, 0.12), (0.28, -0.20, 0.09),
                      (0.18, 0.38, 0.08)):
        pygame.draw.circle(s, _c(c, 235),
                           (int(r + r * x), int(r + r * y)), int(r * rad), w)


def _draw_recharge(s, c, w, r, hi):
    pygame.draw.rect(s, _c(c, 220),
                     (int(r - r * 0.58), int(r - r * 0.52),
                      int(r * 1.08), int(r * 1.12)), max(2, w),
                     border_radius=3)
    pygame.draw.rect(s, _c(c, 220),
                     (int(r - r * 0.18), int(r - r * 0.72),
                      int(r * 0.36), int(r * 0.18)), border_radius=2)
    pygame.draw.lines(s, _c(hi, 245), False,
                      [(r + r * 0.15, r - r * 0.33),
                       (r - r * 0.16, r + r * 0.05),
                       (r + r * 0.06, r + r * 0.05),
                       (r - r * 0.10, r + r * 0.40)], max(2, w + 1))


def _draw_bind(s, c, w, r, hi):
    for sx in (-1, 1):
        rr = pygame.Rect(int(r + sx * r * 0.28 - r * 0.28),
                         int(r - r * 0.42), int(r * 0.56), int(r * 0.84))
        pygame.draw.ellipse(s, _c(c, 230), rr, w)
    pygame.draw.line(s, _c(hi, 230), (r - r * 0.30, r),
                     (r + r * 0.30, r), max(2, w - 1))


def _draw_overdue(s, c, w, r, hi):
    pygame.draw.circle(s, _c(c, 220), (r, r + r * 0.08), int(r * 0.68), w)
    pygame.draw.line(s, _c(hi, 235), (r, r + r * 0.08),
                     (r, r - r * 0.40), max(2, w - 1))
    pygame.draw.line(s, _c(hi, 235), (r, r + r * 0.08),
                     (r + r * 0.34, r + r * 0.22), max(2, w - 1))
    pygame.draw.rect(s, _c(c, 230),
                     (int(r - r * 0.16), int(r - r * 0.88),
                      int(r * 0.32), int(r * 0.12)), border_radius=2)
    pygame.draw.line(s, _c(c, 230), (r, r - r * 0.76),
                     (r, r - r * 0.62), max(2, w - 1))


def _draw_full_gc(s, c, w, r, hi):
    for k in range(3):
        a0 = math.radians(20 + k * 120)
        a1 = a0 + math.radians(78)
        rr = int(r * 0.64)
        pygame.draw.arc(s, _c(c, 225 - k * 20),
                        (r - rr, r - rr, rr * 2, rr * 2), a0, a1, w + 1)
        ax = r + math.cos(a1) * r * 0.64
        ay = r + math.sin(a1) * r * 0.64
        pygame.draw.polygon(s, _c(c, 235),
                            [(ax, ay),
                             (ax - r * 0.16, ay + r * 0.10),
                             (ax + r * 0.12, ay + r * 0.18)])
    pygame.draw.circle(s, _c(hi, 230), (r, r), int(r * 0.16), w)


def _draw_timestop(s, c, w, r, hi):
    pygame.draw.circle(s, _c(c, 220), (r, r), int(r * 0.72), w)
    for sx in (-1, 1):
        x = r + sx * r * 0.22
        pygame.draw.rect(s, _c(hi, 235),
                         (int(x - r * 0.09), int(r - r * 0.34),
                          int(r * 0.18), int(r * 0.68)), border_radius=2)
    for ang in (40, 140, 220, 320):
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        pygame.draw.line(s, _c(c, 180),
                         (r + ca * r * 0.82, r + sa * r * 0.82),
                         (r + ca * r * 0.98, r + sa * r * 0.98),
                         max(2, w - 2))


def _draw_mark_null(s, c, w, r, hi):
    # 空指针 Ø 靶环 + 断裂箭头
    pygame.draw.circle(s, _c(c, 225), (r, r), int(r * 0.56), w)
    pygame.draw.line(s, _c(hi, 250), (r - r * 0.62, r + r * 0.62),
                     (r + r * 0.62, r - r * 0.62), w + 1)
    pygame.draw.circle(s, _c(hi, 235), (int(r), int(r)), max(2, int(r * 0.14)))


def _draw_cascade_echo(s, c, w, r, hi):
    # 同心共振波纹 + 闪电节点
    for rad, alpha in ((0.34, 240), (0.60, 195), (0.86, 145)):
        pygame.draw.circle(s, _c(c, alpha), (int(r), int(r)), int(r * rad), max(2, w - 1))
    pygame.draw.lines(s, _c(hi, 245), False,
                      [(r - r * 0.12, r - r * 0.44), (r + r * 0.16, r - r * 0.04),
                       (r - r * 0.10, r + r * 0.04), (r + r * 0.14, r + r * 0.46)], w)


def _draw_multicast(s, c, w, r, hi):
    # 一分三并行分叉光束
    origin = (r - r * 0.68, r)
    for dy in (-0.56, 0.0, 0.56):
        end = (r + r * 0.66, r + r * dy)
        pygame.draw.line(s, _c(hi if dy == 0 else c, 235), origin, end, w)
        pygame.draw.circle(s, _c(hi, 240), (int(end[0]), int(end[1])), max(2, int(r * 0.11)))
    pygame.draw.circle(s, _c(hi, 245), (int(origin[0]), int(origin[1])), max(3, int(r * 0.14)))


def _draw_overdrive(s, c, w, r, hi):
    # 过载倾泻：星芒爆发 + 能量核心
    pts = []
    for i in range(12):
        ang = -math.pi / 2 + i * math.pi / 6
        rad = r * (0.90 if i % 2 == 0 else 0.44)
        pts.append((r + math.cos(ang) * rad, r + math.sin(ang) * rad))
    pygame.draw.polygon(s, _c(c, 235), pts, w)
    pygame.draw.circle(s, _c(hi, 240), (int(r), int(r)), int(r * 0.24))


def _draw_bitcrush(s, c, w, r, hi):
    # 降采样像素块矩阵
    cell = int(r * 0.36)
    for gx, gy, filled in ((-1, -1, True), (0, -1, False), (1, -1, True),
                           (-1, 0, False), (0, 0, True), (1, 0, False),
                           (-1, 1, True), (0, 1, True), (1, 1, False)):
        bx = int(r + gx * cell - cell // 2)
        by = int(r + gy * cell - cell // 2)
        rect = pygame.Rect(bx + 2, by + 2, cell - 4, cell - 4)
        if filled:
            pygame.draw.rect(s, _c(hi if (gx == 0 and gy == 0) else c, 215), rect, border_radius=2)
        else:
            pygame.draw.rect(s, _c(c, 165), rect, max(1, w - 1), border_radius=2)


def _draw_defrag(s, c, w, r, hi):
    # 整齐归位方阵 + 向上脉冲
    q = int(r * 0.28)
    for ix in range(-1, 2):
        for iy in range(-1, 2):
            rx = int(r + ix * (q + 4) - q // 2)
            ry = int(r + iy * (q + 4) - q // 2)
            pygame.draw.rect(s, _c(hi if iy == -1 else c, 220), (rx, ry, q, q),
                             0 if iy == -1 else max(1, w - 1), border_radius=2)


def _draw_aegis_bash(s, c, w, r, hi):
    # 盾牌 + 向外震荡环
    _draw_shield(s, c, w, r, hi)
    for rad in (0.78, 0.96):
        rr = int(r * rad)
        pygame.draw.arc(s, _c(hi, 210), (r - rr, r - rr, rr * 2, rr * 2),
                        math.radians(-40), math.radians(40), max(2, w - 1))
        pygame.draw.arc(s, _c(hi, 210), (r - rr, r - rr, rr * 2, rr * 2),
                        math.radians(140), math.radians(220), max(2, w - 1))


def _draw_stasis_trap(s, c, w, r, hi):
    # 断点八角陷阱 + 中心红点
    pts = []
    for i in range(6):
        ang = math.radians(30 + i * 60)
        pts.append((r + math.cos(ang) * r * 0.72, r + math.sin(ang) * r * 0.72))
    pygame.draw.polygon(s, _c(c, 225), pts, w)
    pygame.draw.circle(s, _c(hi, 245), (int(r), int(r)), int(r * 0.22))


_DRAW = {
    "CUT": _draw_scissors, "SWEEP": _draw_sweep, "SLICE": _draw_slice,
    "MARK_NULL": _draw_mark_null, "CASCADE_ECHO": _draw_cascade_echo,
    "COMPRESS": _draw_compress, "ECC": _draw_ecc, "LOSSY": _draw_lossy,
    "MULTICAST": _draw_multicast, "OVERDRIVE": _draw_overdrive,
    "BITCRUSH": _draw_bitcrush, "DEFRAG": _draw_defrag,
    "HEAL": _draw_heal, "SHIELD": _draw_shield, "REGEN": _draw_regen,
    "STRIKE": _draw_strike, "CORRODE": _draw_corrode,
    "AEGIS_BASH": _draw_aegis_bash, "STASIS_TRAP": _draw_stasis_trap,
    "RECHARGE": _draw_recharge, "BIND": _draw_bind,
    "OVERDUE": _draw_overdue, "FULL_GC": _draw_full_gc,
    "TIMESTOP": _draw_timestop,
}


def emblem_surface(key, size, color):
    """返回该卡牌的徽记 Surface；未知卡牌返回一个简洁菱形。"""
    size = max(12, int(size))
    key = str(key)
    color = tuple(color[:3])
    cache_key = (key, size, color)
    hit = _CACHE.get(cache_key)
    if hit is not None:
        return hit
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    r = size * 0.39
    center = size // 2
    hi = mix(color, WHITE, 0.55)
    w = max(2, int(round(size * 0.055)))
    # 很淡的底光，避免徽记浮在黑底上
    pygame.draw.circle(surf, _c(color, 18), (center, center), int(r * 1.20))
    fn = _DRAW.get(key)
    if fn is None:
        pygame.draw.polygon(surf, _c(color, 235),
                            [(center, center - int(r * 0.8)),
                             (center + int(r * 0.7), center),
                             (center, center + int(r * 0.8)),
                             (center - int(r * 0.7), center)], w)
    else:
        # 所有 _draw_* 函数以 (r, r) 为局部中心绘制；先绘到临时层再平移到 (center, center)，确保与底光和卡框绝对居中对齐
        icon_s = pygame.Surface((size, size), pygame.SRCALPHA)
        fn(icon_s, color, w, r, hi)
        off = int(round(center - r))
        surf.blit(icon_s, (off, off))
    _CACHE[cache_key] = surf
    return surf


def draw_emblem(dst, key, cx, cy, size, color):
    surf = emblem_surface(key, size, color)
    dst.blit(surf, surf.get_rect(center=(int(round(cx)), int(round(cy)))))
