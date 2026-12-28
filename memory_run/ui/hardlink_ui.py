# -*- coding: utf-8 -*-
"""#294 引用图硬链视觉（纯程序化，不用贴图）。

硬链（STRONG 引用）是引用图里真正计入 refcount 的承重边。升级为赛博能量母线外观：
外层柔光护套 + 装甲暗槽 + 两条高对比并行光轨 + 等距导流横档 + 顺向三枚发光脉冲箭
+ 起点六角插口 + 终点双层能量箭簇；悬停与 CUT 锁定均提供清晰的战术准星与高光反馈。

本模块只消费调用方传入的边、points 与只读颜色，不修改任何图/战斗字段；
不新增事件、不读取规则判定、不加载纹理。hover 由调用方传 ``hovered``。
"""
import math

import pygame

from memory_run.const import WHITE, GOLD, clamp, dim, mix, with_alpha
from memory_run.core.model import STRONG

# 两条实轨离中心线的距；2K 下形成清晰的双轨数据母线与中槽。
RAIL_OFFSET = 3.0
# 硬链外围装甲带宽、中心能量暗槽宽。
RIBBON_W = 12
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


def _polyline_lengths(pts):
    lengths = [
        math.hypot(pts[i + 1][0] - pts[i][0],
                   pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    ]
    return lengths, sum(lengths)


def _sample_with_lengths(pts, lengths, total, frac):
    if not pts:
        return 0.0, 0.0, 1.0, 0.0
    count = len(pts)
    if count == 1 or total < 0.001:
        return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
    frac = clamp(float(frac), 0.0, 1.0)
    want = total * frac
    acc = 0.0
    for i, seg in enumerate(lengths):
        if acc + seg >= want or i == count - 2:
            k = (want - acc) / max(seg, 0.001) if seg else 0.0
            k = clamp(k, 0.0, 1.0)
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            length = seg if seg > 0.001 else (math.hypot(dx, dy) or 1.0)
            return (ax + dx * k, ay + dy * k, dx / length, dy / length)
        acc += seg
    return float(pts[-1][0]), float(pts[-1][1]), 1.0, 0.0


def sample_polyline(pts, frac):
    """按弧长采样，返回 (x, y, 单位切线 ux, uy)。"""
    if not pts:
        return 0.0, 0.0, 1.0, 0.0
    if len(pts) == 1:
        return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
    lengths, total = _polyline_lengths(pts)
    return _sample_with_lengths(pts, lengths, total, frac)


def _triangle(surf, color, tip, ux, uy, length, half):
    """实心终点箭头。tip 是箭头顶点，朝 (ux, uy) 指。"""
    px, py = -uy, ux
    bx, by = tip[0] - ux * length, tip[1] - uy * length
    pygame.draw.polygon(surf, color, [
        (int(round(tip[0])), int(round(tip[1]))),
        (int(round(bx + px * half)), int(round(by + py * half))),
        (int(round(bx - px * half)), int(round(by - py * half))),
    ])


def _chevron_head(surf, color, tip, ux, uy, length, half, notch=0.36):
    """燕尾形高能箭头：比平底三角更有赛博方向锐度。"""
    px, py = -uy, ux
    bx, by = tip[0] - ux * length, tip[1] - uy * length
    nx, ny = tip[0] - ux * (length * (1.0 - notch)), tip[1] - uy * (length * (1.0 - notch))
    pygame.draw.polygon(surf, color, [
        (int(round(tip[0])), int(round(tip[1]))),
        (int(round(bx + px * half)), int(round(by + py * half))),
        (int(round(nx)), int(round(ny))),
        (int(round(bx - px * half)), int(round(by - py * half))),
    ])


def _flow_packet(surf, pts, lengths, total, frac, col, span=0.075, held=False, hovered=False):
    """顺向流动的能量脉冲数据包：外晕 + 亮芯 + 燕尾箭头。"""
    tail = _sample_with_lengths(pts, lengths, total, frac - span)
    mid = _sample_with_lengths(pts, lengths, total, frac - span * 0.42)
    head = _sample_with_lengths(pts, lengths, total, frac)
    x0, y0 = tail[0], tail[1]
    xm, ym = mid[0], mid[1]
    x1, y1, ux, uy = head
    bright = mix(col, WHITE, 0.72 if (held or hovered) else 0.56)
    core = mix(col, WHITE, 0.90)
    # 柔光底轨 + 渐亮能量芯
    pygame.draw.line(surf, dim(col, 0.62), (x0, y0), (x1, y1), 6)
    pygame.draw.line(surf, bright, (x0, y0), (xm, ym), 2)
    pygame.draw.line(surf, core, (xm, ym), (x1, y1), 3)
    tip = (x1 + ux * 5.0, y1 + uy * 5.0)
    _chevron_head(surf, bright, tip, ux, uy, 11.0, 5.5, notch=0.30)


def _anchor_socket(surf, color, core_col, x, y, size=5.5):
    """硬链起点六角能量插口：暗装甲外框 + 亮环 + 白热中心针。"""
    outer = []
    inner = []
    for k in range(6):
        ang = k * math.pi / 3.0
        ca, sa = math.cos(ang), math.sin(ang)
        outer.append((int(round(x + ca * (size + 2.2))), int(round(y + sa * (size + 2.2)))))
        inner.append((int(round(x + ca * size)), int(round(y + sa * size))))
    pygame.draw.polygon(surf, (7, 13, 20), outer)
    pygame.draw.polygon(surf, color, inner, 2)
    pygame.draw.circle(surf, core_col, (int(round(x)), int(round(y))), max(2, int(size * 0.42)))


def draw_hardlink(surf, b, e, pts, col, *, ox=0.0, oy=0.0,
                  hovered=False, held=False, gate_locked=False,
                  binding=False, t_now=0.0):
    """画一条 STRONG 硬链（赛博双轨能量母线）；其余 kind 返回 False 交给旧分支。

    pts 已是屏幕坐标。只读 ``e.flow`` / ``e.src`` / ``e.dst`` 和
    ``b.time``；不写任何状态。``held`` 是玩家持有的硬链（LINK/窃取）。
    """
    if getattr(e, "kind", None) != STRONG or len(pts) < 2:
        return False
    points = [(float(x), float(y)) for x, y in pts]
    icol = _pts_int(points)
    lengths, total = _polyline_lengths(points)
    moving = float(getattr(b, "time", t_now) or 0.0)
    pulse = 0.5 + 0.5 * math.sin(moving * 5.2 + float(getattr(e, "flow", 0.0) or 0.0) * 6.0)
    accent = mix(col, WHITE, 0.36) if hovered else col

    # hover：先铺一层外扩柔光护套与高亮外框；不遮挡其他节点/线。
    if hovered:
        pygame.draw.lines(surf, dim(mix(col, WHITE, 0.22), 0.42), False, icol, 22)
        pygame.draw.lines(surf, dim(mix(col, WHITE, 0.48), 0.72), False, icol, 16)

    # 1. 承重母线护套：柔和外暗晕 -> 装甲深底 -> 内能量暗槽
    pygame.draw.lines(surf, dim(accent, 0.16), False, icol, RIBBON_W + 4)
    pygame.draw.lines(surf, (7, 13, 20), False, icol, RIBBON_W - 2)
    pygame.draw.lines(surf, dim(accent, 0.36 + 0.10 * pulse), False, icol, CHANNEL_W)

    # 2. 等距导流横档（每隔 ~38px 一枚金属能量扣，让硬链极具机械/电路辨识度）
    if total > 56.0:
        rungs = min(9, max(2, int(total // 42.0)))
        rung_col = mix(accent, WHITE, 0.30 if hovered else 0.12)
        rung_half = RAIL_OFFSET + 2.4
        for idx in range(1, rungs + 1):
            frac = 0.12 + 0.76 * (idx / float(rungs + 1))
            rx, ry, ux, uy = _sample_with_lengths(points, lengths, total, frac)
            nx, ny = -uy * rung_half, ux * rung_half
            pygame.draw.line(surf, rung_col,
                             (int(round(rx - nx)), int(round(ry - ny))),
                             (int(round(rx + nx)), int(round(ry + ny))), 2)

    # 3. 两条高对比并行主光轨
    rail_col = (mix(col, WHITE, 0.52) if hovered
                else mix(dim(accent, 0.88), WHITE, 0.08 * pulse))
    if held:
        rail_col = mix(rail_col, WHITE, 0.18)
    left = offset_polyline(points, RAIL_OFFSET)
    right = offset_polyline(points, -RAIL_OFFSET)
    pygame.draw.lines(surf, rail_col, False, _pts_int(left), 2)
    pygame.draw.lines(surf, rail_col, False, _pts_int(right), 2)

    # 4. 三枚顺向流动的高能数据包；速度随 held/hovered 提升
    flow0 = float(getattr(e, "flow", 0.0) or 0.0)
    speed = 0.38 if (held or hovered) else 0.25
    packet_count = 3 if total >= 160.0 else 2
    for k in range(packet_count):
        u = (flow0 + moving * speed + k / float(packet_count)) % 1.0
        _flow_packet(surf, points, lengths, total, 0.11 + u * 0.78, col,
                     held=bool(held), hovered=bool(hovered))

    # 5. 终点：双层燕尾高能箭簇（暗装甲外廓 + 亮主翼 + 白热内尖）
    dx = points[-1][0] - points[-2][0]
    dy = points[-1][1] - points[-2][1]
    dlen = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dlen, dy / dlen
    dst_r = max(0.0, float(getattr(e.dst, "r", 0.0) or 0.0))
    tip = (e.dst.x + ox - ux * (dst_r + 3.5),
           e.dst.y + oy - uy * (dst_r + 3.5))
    arrow_col = mix(col, WHITE, 0.38 if hovered else (0.16 + 0.10 * pulse))
    _chevron_head(surf, (8, 14, 22), (tip[0] + ux * 2.0, tip[1] + uy * 2.0),
                  ux, uy, 20.0, 10.5, notch=0.34)
    _chevron_head(surf, arrow_col, tip, ux, uy, 16.5, 8.0, notch=0.34)
    _triangle(surf, mix(col, WHITE, 0.78), (tip[0] - ux * 2.0, tip[1] - uy * 2.0),
              ux, uy, 7.5, 3.2)

    # 6. 起点：六角能量插口
    sdx = points[1][0] - points[0][0]
    sdy = points[1][1] - points[0][1]
    sdlen = math.hypot(sdx, sdy) or 1.0
    sux, suy = sdx / sdlen, sdy / sdlen
    sr = max(0.0, float(getattr(e.src, "r", 0.0) or 0.0))
    ax = e.src.x + ox + sux * (sr + 6.0)
    ay = e.src.y + oy + suy * (sr + 6.0)
    _anchor_socket(surf, mix(rail_col, WHITE, 0.25), mix(col, WHITE, 0.80), ax, ay, 5.2)

    # 7. hover 独有：中段战术菱形准星 + 两侧锁定翼（锁定/役使边保留各自图标）
    if hovered and not gate_locked and not binding:
        mx, my, mux, muy = _sample_with_lengths(points, lengths, total, 0.5)
        nx, ny = -muy, mux
        rad = 15 + int(round(2 * pulse))
        pygame.draw.polygon(surf, (7, 14, 20), [
            (int(mx), int(my - rad)), (int(mx + rad), int(my)),
            (int(mx), int(my + rad)), (int(mx - rad), int(my)),
        ])
        pygame.draw.polygon(surf, mix(accent, WHITE, 0.55), [
            (int(mx), int(my - 10)), (int(mx + 10), int(my)),
            (int(mx), int(my + 10)), (int(mx - 10), int(my)),
        ], 2)
        for sign in (-1.0, 1.0):
            bx, by = mx + nx * sign * 19.0, my + ny * sign * 19.0
            pygame.draw.line(surf, mix(accent, WHITE, 0.72),
                             (int(bx - mux * 7), int(by - muy * 7)),
                             (int(bx + mux * 7), int(by + muy * 7)), 2)
    return True


def draw_target_overlay(surf, e, ox=0.0, oy=0.0):
    """CUT 划线选中的引用边：金白双轨瞄准锁定 + 剪断十字标，盖在硬链之上。"""
    if not getattr(e, "alive", True):
        return False
    pts = [(x + ox, y + oy) for x, y in e.points(20)]
    if len(pts) < 2:
        return False
    icol = _pts_int(pts)
    lengths, total = _polyline_lengths(pts)
    pygame.draw.lines(surf, dim(GOLD, 0.45), False, icol, 16)
    pygame.draw.lines(surf, GOLD, False, icol, 4)
    pygame.draw.lines(surf, mix(GOLD, WHITE, 0.72), False, icol, 2)
    for frac in (0.24, 0.50, 0.74):
        x, y, ux, uy = _sample_with_lengths(pts, lengths, total, frac)
        _chevron_head(surf, mix(GOLD, WHITE, 0.72), (x + ux * 5, y + uy * 5),
                      ux, uy, 12.0, 6.0, notch=0.30)
    # 中点金色剪切十字标
    mx, my, _ux, _uy = _sample_with_lengths(pts, lengths, total, 0.5)
    pygame.draw.circle(surf, (18, 14, 6), (int(mx), int(my)), 12)
    pygame.draw.circle(surf, mix(GOLD, WHITE, 0.55), (int(mx), int(my)), 12, 2)
    pygame.draw.line(surf, WHITE, (int(mx - 6), int(my - 6)), (int(mx + 6), int(my + 6)), 2)
    pygame.draw.line(surf, WHITE, (int(mx + 6), int(my - 6)), (int(mx - 6), int(my + 6)), 2)
    return True


def draw_hover_aura(surf, pts, col, width=3):
    """非 STRONG 边（弱引用/功能边）的 hover：只亮点中段 + 菱形准星。

    不能整条加粗成硬链，否则会破坏弱引用“轻/脆”的强度语义。
    """
    if len(pts) < 2:
        return
    lengths, total = _polyline_lengths(pts)
    a = _sample_with_lengths(pts, lengths, total, 0.42)
    b = _sample_with_lengths(pts, lengths, total, 0.58)
    bright = mix(col, WHITE, 0.38)
    pygame.draw.line(surf, dim(col, 0.50), a[:2], b[:2], max(4, width + 2))
    pygame.draw.line(surf, bright, a[:2], b[:2], max(2, width))
    mx, my, _ux, _uy = _sample_with_lengths(pts, lengths, total, 0.5)
    pygame.draw.polygon(surf, (7, 14, 20), [
        (int(mx), int(my - 11)), (int(mx + 11), int(my)),
        (int(mx), int(my + 11)), (int(mx - 11), int(my)),
    ])
    pygame.draw.polygon(surf, bright, [
        (int(mx), int(my - 7)), (int(mx + 7), int(my)),
        (int(mx), int(my + 7)), (int(mx - 7), int(my)),
    ], 2)


def cut_feedback(fx, e):
    """硬链被剪中的瞬时回弹特效：沿原曲线中点绽放能量环与断链火花，不改 Battle 结算。"""
    if getattr(e, "kind", None) != STRONG:
        return
    pts = e.points(16)
    if len(pts) < 2:
        return
    mid = len(pts) // 2
    mx, my = pts[mid]
    # 保持最后一条环的圆心/颜色契约（hardlink_ui_test 校验）
    fx.add_parts(mx, my, mix(e.color, WHITE, 0.45), 8, 175, 0.28, 2.0)
    fx.add_parts(mx, my, e.color, 6, 120, 0.34, 1.8)
    if mid >= 2 and mid + 2 < len(pts):
        fx.add_spark(pts[mid - 2], pts[mid + 2], mix(e.color, WHITE, 0.65), 0.22, 3)
    fx.add_ring(mx, my, 4, 34, e.color, 0.28, 3)
