# -*- coding: utf-8 -*-
"""#294 引用图硬链视觉（纯程序化，不用贴图）。

硬链（STRONG 引用）是引用图里真正计入 refcount 的承重边。这里把它从
“细虚线 + 小方点”升级成双轨硬链：低亮度宽底 + 两条平行实轨 + 顺向流动
箭头 + 明确的终点箭头。弱引用/功能边仍走原来的低对比虚线分支。

本模块只消费调用方传入的边、points 与只读颜色，不修改任何图/战斗字段；
不新增事件、不读取规则判定、不加载纹理。hover 由调用方传 ``hovered``。
"""
import math

import pygame

from memory_run.const import WHITE, GOLD, clamp, dim, mix, with_alpha
from memory_run.core.model import STRONG

# 两条实轨离中心线的距；2K 下两条亮轨之间留 ~2px 暗槽。
RAIL_OFFSET = 2.4
# 硬链外围的暗底宽、中心暗槽宽。
RIBBON_W = 10
CHANNEL_W = 5


def _pts_int(pts):
    return [(int(round(x)), int(round(y))) for x, y in pts]


def offset_polyline(pts, distance):
    """沿折线法线平行偏移；两端用邻接段切线，足够让曲线保持等距。"""
    count = len(pts)
    if count < 2:
        return list(pts)
    out = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == count - 1:
            dx, dy = x - pts[i - 1][0], y - pts[i - 1][1]
        else:
            dx = pts[i + 1][0] - pts[i - 1][0]
            dy = pts[i + 1][1] - pts[i - 1][1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        out.append((x + nx * distance, y + ny * distance))
    return out


def sample_polyline(pts, frac):
    """按弧长采样，返回 (x, y, 单位切线 ux, uy)。"""
    if not pts:
        return 0.0, 0.0, 1.0, 0.0
    count = len(pts)
    if count == 1:
        return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
    frac = clamp(float(frac), 0.0, 1.0)
    lengths = [
        math.hypot(pts[i + 1][0] - pts[i][0],
                   pts[i + 1][1] - pts[i][1])
        for i in range(count - 1)
    ]
    total = sum(lengths)
    if total < 0.001:
        return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
    want = total * frac
    acc = 0.0
    for i, seg in enumerate(lengths):
        if acc + seg >= want or i == count - 2:
            k = (want - acc) / max(seg, 0.001) if seg else 0.0
            k = clamp(k, 0.0, 1.0)
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            return (ax + dx * k, ay + dy * k, dx / length, dy / length)
        acc += seg
    return float(pts[-1][0]), float(pts[-1][1]), 1.0, 0.0


def _triangle(surf, color, tip, ux, uy, length, half):
    """实心终点箭头。tip 是箭头顶点，朝 (ux, uy) 指。"""
    px, py = -uy, ux
    bx, by = tip[0] - ux * length, tip[1] - uy * length
    pygame.draw.polygon(surf, color, [
        (int(round(tip[0])), int(round(tip[1]))),
        (int(round(bx + px * half)), int(round(by + py * half))),
        (int(round(bx - px * half)), int(round(by - py * half))),
    ])


def _flow_mark(surf, pts, frac, col, span=0.072, held=False):
    """一枚顺向流动的短亮段 + 前向尖头，替代旧的小方点。"""
    tail = sample_polyline(pts, frac - span)
    head = sample_polyline(pts, frac)
    x0, y0 = tail[0], tail[1]
    x1, y1, ux, uy = head
    bright = mix(col, WHITE, 0.58 if held else 0.45)
    # 暗底让亮芯在交叉的引用线之上仍可读。
    pygame.draw.line(surf, dim(col, 0.55), (x0, y0), (x1, y1), 5)
    pygame.draw.line(surf, bright, (x0, y0), (x1, y1), 2)
    tip = (x1 + ux * 4.0, y1 + uy * 4.0)
    _triangle(surf, bright, tip, ux, uy, 9.0, 5.0)


def _anchor_diamond(surf, color, x, y, size=4.0):
    """硬链的起点插口：小菱形，和流动箭头一起把方向说清楚。"""
    pygame.draw.polygon(surf, (8, 14, 20), [
        (int(x), int(y - size - 2)), (int(x + size + 2), int(y)),
        (int(x), int(y + size + 2)), (int(x - size - 2), int(y)),
    ])
    pygame.draw.polygon(surf, color, [
        (int(x), int(y - size)), (int(x + size), int(y)),
        (int(x), int(y + size)), (int(x - size), int(y)),
    ])


def draw_hardlink(surf, b, e, pts, col, *, ox=0.0, oy=0.0,
                  hovered=False, held=False, gate_locked=False,
                  binding=False, t_now=0.0):
    """画一条 STRONG 硬链；其余 kind 返回 False 交给旧分支。

    pts 已是屏幕坐标。只读 ``e.flow`` / ``e.src`` / ``e.dst`` 和
    ``b.time``；不写任何状态。``held`` 是玩家持有的硬链（LINK/窃取）。
    """
    if getattr(e, "kind", None) != STRONG or len(pts) < 2:
        return False
    points = [(float(x), float(y)) for x, y in pts]
    icol = _pts_int(points)
    moving = float(getattr(b, "time", t_now) or 0.0)
    accent = mix(col, WHITE, 0.34) if hovered else col

    # hover：先铺一层更宽、更亮的柔光；不遮挡其他节点/线。
    if hovered:
        pygame.draw.lines(surf, with_alpha(mix(col, WHITE, 0.18), 105),
                          False, icol, 18)

    # 承重带：低亮宽底 -> 暗槽 -> 两条平行实轨。
    pygame.draw.lines(surf, dim(accent, 0.20), False, icol, RIBBON_W)
    pygame.draw.lines(surf, dim(accent, 0.43), False, icol, CHANNEL_W)
    rail_col = (mix(col, WHITE, 0.44) if hovered
                else dim(accent, 0.82))
    if held:
        rail_col = mix(rail_col, WHITE, 0.13)
    left = offset_polyline(points, RAIL_OFFSET)
    right = offset_polyline(points, -RAIL_OFFSET)
    pygame.draw.lines(surf, rail_col, False, _pts_int(left), 2)
    pygame.draw.lines(surf, rail_col, False, _pts_int(right), 2)

    # 两枚朝目的地的流动亮段；方向、动势都在线上可见。
    flow0 = float(getattr(e, "flow", 0.0) or 0.0)
    speed = 0.33 if held else 0.22
    # 避开节点盖住的起终点，只在可见中段循环。
    for k in range(2):
        u = (flow0 + moving * speed + k * 0.5) % 1.0
        _flow_mark(surf, points, 0.11 + u * 0.78, col,
                   held=bool(held))

    # 起点：菱形锚；终点：加粗三角形箭头。原版小三角只有 ~9px，太细。
    dx = points[-1][0] - points[-2][0]
    dy = points[-1][1] - points[-2][1]
    dlen = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dlen, dy / dlen
    dst_r = max(0.0, float(getattr(e.dst, "r", 0.0) or 0.0))
    tip = (e.dst.x + ox - ux * (dst_r + 4.0),
           e.dst.y + oy - uy * (dst_r + 4.0))
    arrow_col = mix(col, WHITE, 0.30 if hovered else 0.12)
    _triangle(surf, dim(col, 0.55), tip, ux, uy, 16.5, 8.5)
    _triangle(surf, arrow_col, tip, ux, uy, 13.5, 6.5)

    sdx = points[1][0] - points[0][0]
    sdy = points[1][1] - points[0][1]
    sdlen = math.hypot(sdx, sdy) or 1.0
    sux, suy = sdx / sdlen, sdy / sdlen
    sr = max(0.0, float(getattr(e.src, "r", 0.0) or 0.0))
    ax = e.src.x + ox + sux * (sr + 5.0)
    ay = e.src.y + oy + suy * (sr + 5.0)
    _anchor_diamond(surf, mix(rail_col, WHITE, 0.28), ax, ay, 4.0)
    if hovered and not gate_locked and not binding:
        # hover 独有：中段白色菱形准星；锁定边/役使边保留自己的中段图标。
        mx, my, _mux, _muy = sample_polyline(points, 0.5)
        pygame.draw.polygon(surf, (7, 14, 20), [
            (int(mx), int(my - 15)), (int(mx + 15), int(my)),
            (int(mx), int(my + 15)), (int(mx - 15), int(my)),
        ])
        pygame.draw.polygon(surf, mix(accent, WHITE, 0.34), [
            (int(mx), int(my - 10)), (int(mx + 10), int(my)),
            (int(mx), int(my + 10)), (int(mx - 10), int(my)),
        ], 2)
    return True


def draw_target_overlay(surf, e, ox=0.0, oy=0.0):
    """CUT 划线选中的引用边：金色瞄准包边 + 顺向小箭头，盖在硬链之上。"""
    if not getattr(e, "alive", True):
        return False
    pts = [(x + ox, y + oy) for x, y in e.points(20)]
    if len(pts) < 2:
        return False
    icol = _pts_int(pts)
    pygame.draw.lines(surf, with_alpha(GOLD, 72), False, icol, 14)
    pygame.draw.lines(surf, dim(GOLD, 0.95), False, icol, 3)
    # 白色小锯齿/箭头让“这次会被剪中”与 hover 柔光不一样。
    for frac in (0.26, 0.62):
        x, y, ux, uy = sample_polyline(pts, frac)
        _triangle(surf, mix(GOLD, WHITE, 0.55), (x + ux * 4, y + uy * 4),
                  ux, uy, 10.0, 5.0)
    return True


def draw_hover_aura(surf, pts, col, width=3):
    """非 STRONG 边（弱引用/功能边）的 hover：只亮点中段 + 菱形准星。

    不能整条加粗成硬链，否则会破坏弱引用“轻/脆”的强度语义。
    """
    if len(pts) < 2:
        return
    a = sample_polyline(pts, 0.42)
    b = sample_polyline(pts, 0.58)
    bright = mix(col, WHITE, 0.38)
    pygame.draw.line(surf, dim(col, 0.50), a[:2], b[:2], max(4, width + 2))
    pygame.draw.line(surf, bright, a[:2], b[:2], max(2, width))
    mx, my, _ux, _uy = sample_polyline(pts, 0.5)
    pygame.draw.polygon(surf, (7, 14, 20), [
        (int(mx), int(my - 11)), (int(mx + 11), int(my)),
        (int(mx), int(my + 11)), (int(mx - 11), int(my)),
    ])
    pygame.draw.polygon(surf, bright, [
        (int(mx), int(my - 7)), (int(mx + 7), int(my)),
        (int(mx), int(my + 7)), (int(mx - 7), int(my)),
    ], 2)


def cut_feedback(fx, e):
    """硬链被剪中的瞬时弱点：沿原曲线中点的小环，不改 Battle 的结算。"""
    if getattr(e, "kind", None) != STRONG:
        return
    pts = e.points(16)
    if len(pts) < 2:
        return
    mx, my = pts[len(pts) // 2]
    fx.add_ring(mx, my, 3, 25, e.color, 0.24, 2)
    fx.add_parts(mx, my, e.color, 4, 105, 0.22, 1.6)
