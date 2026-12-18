# -*- coding: utf-8 -*-
"""程序化生成 2.5D 标题场景的分层背景（开发/原型用）。

运行时只加载 assets/menu/title_room_*.png；本脚本不是游戏依赖，
只在需要重画原型时用 Pillow 运行。
"""
from __future__ import annotations

import math
import pathlib
import random

from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "menu"
W, H = 2560, 1440
PADX, PADY = 96, 64
SS = 2
LW, LH = W + 2 * PADX, H + 2 * PADY
SW, SH = LW * SS, LH * SS


def tx(x):
    return int(round((x + PADX) * SS))


def ty(y):
    return int(round((y + PADY) * SS))


def tw(v):
    return max(1, int(round(v * SS)))


def B(x0, y0, x1, y1):
    return [tx(x0), ty(y0), tx(x1), ty(y1)]


def P(points):
    return [(tx(x), ty(y)) for x, y in points]


def C(rgb, a=255):
    return (rgb[0], rgb[1], rgb[2], a)


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient_rgb(w, h, stops):
    """stops = [(0.0, (r,g,b)), ..., (1.0, (r,g,b))]."""
    g = Image.new("RGB", (8, 512))
    d = ImageDraw.Draw(g)
    for yy in range(512):
        t = yy / 511.0
        for i in range(len(stops) - 1):
            if stops[i][0] <= t <= stops[i + 1][0]:
                a, b = stops[i][1], stops[i + 1][1]
                k = (t - stops[i][0]) / max(1e-6, stops[i + 1][0] - stops[i][0])
                col = lerp_color(a, b, k)
                break
        else:
            col = stops[-1][1]
        d.line([(0, yy), (8, yy)], fill=col)
    return g.resize((w, h), Image.Resampling.BILINEAR)


def paste_grad(img, box, stops):
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    img.paste(gradient_rgb(w, h, stops), (x0, y0))


def new_layer():
    return Image.new("RGBA", (SW, SH), (0, 0, 0, 0))


def composite(base, layer):
    return Image.alpha_composite(base.convert("RGBA"), layer)


def blur(layer, radius):
    return layer.filter(ImageFilter.GaussianBlur(tw(radius)))


def ellipse(d, x0, y0, x1, y1, fill=None, outline=None, width=1):
    d.ellipse(B(x0, y0, x1, y1), fill=fill, outline=outline, width=tw(width))


def rect(d, x0, y0, x1, y1, fill=None, outline=None, width=1, radius=0):
    box = B(x0, y0, x1, y1)
    if radius:
        d.rounded_rectangle(box, radius=tw(radius), fill=fill, outline=outline,
                            width=tw(width))
    else:
        d.rectangle(box, fill=fill, outline=outline, width=tw(width))


def line(d, points, fill, width=1):
    d.line(P(points), fill=fill, width=tw(width), joint="curve")


def poly(d, points, fill=None, outline=None, width=1):
    d.polygon(P(points), fill=fill, outline=outline, width=tw(width))


def rrect(d, x0, y0, x1, y1, radius, fill=None, outline=None, width=1):
    d.rounded_rectangle(B(x0, y0, x1, y1), radius=tw(radius), fill=fill,
                        outline=outline, width=tw(width))


def paint_background():
    rnd = random.Random(20261217)
    base = Image.new("RGB", (SW, SH), (16, 10, 8))
    d = ImageDraw.Draw(base)

    # 房间：上方暖棕墙、下方木地板
    floor_y = 1000
    paste_grad(base, (0, ty(0), SW, ty(floor_y)),
               [(0.0, (42, 25, 19)), (0.36, (74, 47, 34)),
                (0.78, (144, 94, 64)), (1.0, (128, 82, 58))])
    paste_grad(base, (0, ty(floor_y), SW, SH),
               [(0.0, (104, 63, 42)), (0.42, (85, 50, 34)),
                (1.0, (30, 18, 13))])

    # 木地板透视：板缝从消失点向画面底边发散
    vp = (1260, 620)
    for k in range(-10, 22):
        xb = 1260 + k * 164
        x_floor = vp[0] + (xb - vp[0]) * (floor_y - vp[1]) / (H - vp[1])
        d.line([P([(x_floor, floor_y), (xb, H)])[0],
                P([(x_floor, floor_y), (xb, H)])[1]],
               fill=(53, 30, 19), width=tw(2))
    for yy in (1058, 1120, 1198, 1290, 1398):
        line(d, [(0, yy), (W, yy)], (51, 28, 17), 2)
    # 墙面木线条
    for xx in range(0, 1500, 206):
        line(d, [(xx, 120), (xx, 992)], (88, 55, 39), 2)
    line(d, [(0, 990), (W, 990)], (36, 20, 13), 8)
    line(d, [(0, 1005), (W, 1005)], (160, 106, 71), 3)

    # 顶部的木梁
    paste_grad(base, (0, 0, SW, ty(88)),
               [(0.0, (23, 13, 10)), (1.0, (44, 27, 19))])
    line(d, [(0, 88), (W, 88)], (18, 9, 7), 8)

    # ------------------------------------------------------------ 窗户
    wx0, wy0, wx1, wy1 = 1480, 108, 2352, 806
    ix0, iy0, ix1, iy1 = 1518, 148, 2314, 768
    rect(d, wx0 - 8, wy0 - 8, wx1 + 8, wy1 + 10, (31, 17, 12))
    # 窗外天空：黄昏到暮色
    sky = gradient_rgb(tw(ix1 - ix0), tw(iy1 - iy0),
                       [(0.0, (18, 25, 43)), (0.36, (45, 44, 70)),
                        (0.66, (150, 84, 76)), (0.86, (224, 137, 85)),
                        (1.0, (252, 183, 111))])
    base.paste(sky, (tx(ix0), ty(iy0)))
    wd = ImageDraw.Draw(base)
    # 日落
    ellipse(wd, 1980, 552, 2240, 760, fill=(250, 183, 111))
    ellipse(wd, 1994, 568, 2226, 744, fill=(255, 211, 147))
    # 远近两层城市剪影
    for layer, col, base_y, max_h in (
            (0, (76, 56, 83), 768, 108),
            (1, (36, 27, 43), 768, 168)):
        x = ix0 - 20
        while x < ix1 + 30:
            w = rnd.randint(28, 95)
            h = rnd.randint(max_h // 2, max_h)
            rect(wd, x, base_y - h, x + w, base_y, col)
            if layer == 1:
                for k in range(rnd.randint(1, 3)):
                    lx = x + rnd.randint(8, max(9, w - 12))
                    ly = base_y - h + rnd.randint(14, max(15, h - 22))
                    rect(wd, lx, ly, lx + 7, ly + 10,
                         (245, 185, 112) if rnd.random() < 0.75 else (112, 210, 220))
            x += w + rnd.randint(8, 36)
    line(wd, [(ix0, iy1), (ix1, iy1)], (18, 10, 9), 16)
    # 窗棂：一竖一横
    rect(wd, 1906, iy0, 1936, iy1, (35, 20, 14))
    rect(wd, ix0, 492, ix1, 522, (35, 20, 14))
    # 窗框高光
    rect(wd, 1488, 126, 2344, 134, (119, 74, 47))
    rect(wd, 1488, 782, 2344, 792, (27, 15, 12))
    rect(wd, 1494, 104, 1500, 808, (117, 73, 48))
    # 窗台上的小盆栽
    rect(wd, 1590, 742, 1705, 780, (74, 43, 29))
    ellipse(wd, 1604, 716, 1700, 780, fill=(84, 50, 33))
    for i in range(6):
        a = -1.2 + i * 0.46
        line(wd, [(1650, 730), (1650 + math.cos(a) * 58,
                              730 - math.sin(a) * 62)], (52, 83, 55), 10)
    # 窗帘（左边和右边，半透明暖色褶皱）
    curtain = new_layer()
    cd = ImageDraw.Draw(curtain)
    for side in (0, 1):
        if side == 0:
            cxs = [(1440, 150, 1548, 850), (1462, 150, 1582, 850)]
        else:
            cxs = [(2248, 150, 2390, 850), (2278, 150, 2424, 850)]
        for k, (x0, y0, x1, y1) in enumerate(cxs):
            poly(cd, [(x0, y0), (x1, y0), (x1 - 26, y1), (x0 + 10, y1)],
                 C((65, 42, 30), 190))
            for j in range(5):
                xx = x0 + (x1 - x0) * (j + 0.5) / 5.0
                line(cd, [(xx + 8, y0 + 10), (xx - 8, y1 - 10)],
                     C((134, 88, 45), 70), 3)
    base = composite(base, curtain).convert("RGB")
    d = ImageDraw.Draw(base)

    # 窗光落在地板和墙上的暖色光斑（柔化）
    light = new_layer()
    ld = ImageDraw.Draw(light)
    poly(ld, [(1518, 768), (1900, 768), (2110, 1440), (1270, 1440)],
         (255, 186, 112, 30))
    poly(ld, [(1590, 768), (1970, 768), (2080, 1440), (1510, 1440)],
         (255, 207, 142, 18))
    light = blur(light, 42)
    base = composite(base, light).convert("RGB")
    d = ImageDraw.Draw(base)

    # ------------------------------------------------------------ 左侧书柜
    rect(d, 30, 166, 506, 1008, (38, 21, 14))
    rect(d, 48, 188, 488, 992, (28, 16, 11))
    rect(d, 38, 174, 498, 188, (81, 49, 32))
    line(d, [(48, 188), (48, 992)], (80, 47, 30), 4)
    line(d, [(488, 188), (488, 992)], (23, 12, 9), 4)
    shelf_y = [362, 542, 722, 902]
    for sy in shelf_y:
        rect(d, 48, sy - 12, 488, sy, (85, 52, 34))
        line(d, [(48, sy), (488, sy)], (29, 15, 11), 3)
    # 书、盒子、植物与发光方块
    book_cols = [(114, 46, 38), (32, 72, 82), (52, 49, 91), (148, 91, 44),
                 (34, 70, 55), (100, 65, 38), (53, 44, 39), (160, 123, 79),
                 (66, 42, 72), (32, 76, 96), (126, 63, 38), (72, 82, 54)]
    levels = [(188, 350), (374, 530), (554, 710), (734, 890)]
    for idx, (top, bottom) in enumerate(levels):
        x = 68
        n = rnd.randint(9, 14) if idx != 2 else 8
        for i in range(n):
            if x > 458:
                break
            w = rnd.randint(15, 32)
            h = rnd.randint(88, 138)
            if idx == 2 and i == 5:
                # 留出一点空位放盒子
                x += 68
                if x > 458:
                    break
            col = rnd.choice(book_cols)
            yy = bottom - h
            rrect(d, x, yy, x + w, bottom, 2, col)
            line(d, [(x + 3, yy + 7), (x + w - 3, yy + 7)], (25, 17, 14), 2)
            if rnd.random() < 0.8:
                line(d, [(x + 4, yy + 20), (x + w - 4, yy + 20)],
                     (188, 137, 85), 2)
            x += w + rnd.randint(2, 6)
        if idx == 0:
            # 顶层放一盆垂叶
            rect(d, 352, 294, 432, 350, (75, 46, 30))
            for j in range(8):
                a = -2.5 + j * 0.42
                ex = 392 + math.cos(a) * 52
                ey = 286 + math.sin(a) * 65
                line(d, [(392, 306), (ex, ey)], (56, 91, 55), 8)
                ellipse(d, ex - 14, ey - 7, ex + 14, ey + 7,
                        fill=(61, 100, 58))
        if idx == 1:
            # 一个发光的小内存方块
            rect(d, 404, 416, 462, 474, (24, 27, 32))
            rrect(d, 412, 424, 454, 466, 3, None, (110, 219, 231), 3)
            line(d, [(423, 435), (445, 445)], (139, 239, 244), 3)
            line(d, [(433, 427), (433, 462)], (70, 161, 190), 2)
        if idx == 2:
            # 棋盘盒子
            rect(d, 70, 638, 152, 710, (68, 45, 33))
            rect(d, 76, 644, 146, 704, (116, 76, 48))
            line(d, [(76, 674), (146, 674)], (48, 29, 20), 2)
    # 书柜左边缘垂下的藤蔓
    for i in range(7):
        yy = 180 + i * 79
        xx = 55 + math.sin(i * 0.9) * 25
        ellipse(d, xx - 17, yy - 7, xx + 17, yy + 8, fill=(43, 74, 46))
    # 书柜脚
    rect(d, 55, 994, 126, 1014, (26, 14, 11))
    rect(d, 400, 994, 476, 1014, (26, 14, 11))

    # ------------------------------------------------------------ 中景：画框、边柜、植物
    # 墙上法式画框
    rect(d, 760, 252, 1196, 604, (40, 22, 15))
    rect(d, 784, 276, 1172, 580, (22, 18, 22))
    paste_grad(base, (tx(796), ty(288), tx(1160), ty(568)),
               [(0.0, (20, 36, 42)), (0.55, (27, 45, 44)),
                (1.0, (40, 34, 32))])
    d2 = ImageDraw.Draw(base)
    # 画框里是一张很淡的引用图
    pts = [(850, 350), (1010, 320), (1110, 390), (948, 458), (1048, 524),
           (880, 520)]
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            if (i + j) % 3 == 0:
                line(d2, [pts[i], pts[j]], (72, 118, 120), 2)
    for i, (x, y) in enumerate(pts):
        ellipse(d2, x - 8, y - 8, x + 8, y + 8, fill=(129, 193, 181))
        ellipse(d2, x - 15, y - 15, x + 15, y + 15, outline=(54, 100, 101),
                width=2)
    line(d2, [(812, 252), (812, 604)], (110, 72, 43), 2)
    line(d2, [(1160, 260), (1160, 596)], (28, 15, 11), 3)

    # 边柜
    rect(d, 566, 882, 1398, 1012, (61, 36, 25))
    rect(d, 550, 872, 1414, 900, (108, 68, 44))
    rect(d, 584, 906, 1368, 992, (80, 49, 32))
    for i in range(4):
        xx = 600 + i * 193
        rrect(d, xx, 912, xx + 164, 982, 4, (92, 58, 37))
        rrect(d, xx + 16, 928, xx + 148, 966, 2, (70, 43, 29))
        ellipse(d, xx + 75, 944, xx + 91, 960, fill=(174, 121, 66))
    line(d, [(566, 1002), (1398, 1002)], (32, 17, 12), 7)
    # 边柜上的书堆、唱片机
    rect(d, 620, 824, 822, 870, (44, 28, 21))
    rect(d, 640, 812, 808, 838, (66, 43, 31))
    ellipse(d, 680, 792, 800, 838, fill=(27, 23, 23))
    ellipse(d, 698, 800, 782, 832, fill=(15, 15, 18))
    ellipse(d, 734, 812, 750, 822, fill=(160, 130, 86))
    # 书堆
    for i, col in enumerate(((91, 46, 35), (39, 75, 81), (125, 86, 47))):
        rect(d, 966 - i * 4, 854 - i * 15, 1130 - i * 6, 870 - i * 15, col)
        line(d, [(974, 858 - i * 15), (1122, 858 - i * 15)],
             (190, 151, 99), 2)
    # 边柜上的台灯
    rect(d, 1238, 760, 1270, 872, (46, 30, 22))
    poly(d, [(1182, 760), (1286, 760), (1258, 672), (1210, 672)],
         (135, 84, 47))
    poly(d, [(1208, 758), (1260, 758), (1240, 690), (1226, 690)],
         (246, 174, 103))
    ellipse(d, 1200, 670, 1252, 692, fill=(90, 55, 35))
    # 边柜右侧的盆栽
    poly(d, [(1302, 916), (1362, 916), (1352, 1006), (1314, 1006)],
         (95, 55, 32))
    ellipse(d, 1292, 900, 1374, 932, fill=(115, 69, 39))
    for i in range(9):
        a = -2.7 + i * 0.38
        ex = 1332 + math.cos(a) * (40 + i % 3 * 14)
        ey = 902 - abs(math.sin(a)) * (60 + i % 4 * 18)
        line(d, [(1332, 912), (ex, ey)], (47, 82, 49), 9)
        ellipse(d, ex - 16, ey - 8, ex + 16, ey + 8, fill=(57, 95, 56))

    # 窗边地上的高大绿植
    poly(d, [(1420, 962), (1512, 962), (1498, 1054), (1436, 1054)],
         (81, 46, 30))
    ellipse(d, 1408, 946, 1524, 982, fill=(102, 59, 36))
    for i in range(10):
        a = -2.8 + i * 0.34
        ex = 1466 + math.cos(a) * (58 + i % 3 * 12)
        ey = 936 - abs(math.sin(a)) * (90 + i % 3 * 20)
        line(d, [(1466, 952), (ex, ey)], (42, 76, 46), 10)
        ellipse(d, ex - 18, ey - 9, ex + 18, ey + 9, fill=(55, 92, 53))

    # ------------------------------------------------------------ 吊灯
    lamp_x = 1382
    line(d, [(lamp_x, 0), (lamp_x, 232)], (26, 17, 12), 3)
    poly(d, [(lamp_x - 58, 278), (lamp_x + 58, 278),
             (lamp_x + 28, 222), (lamp_x - 28, 222)], (55, 36, 25))
    poly(d, [(lamp_x - 44, 270), (lamp_x + 44, 270),
             (lamp_x + 20, 230), (lamp_x - 20, 230)], (244, 181, 102))
    ellipse(d, lamp_x - 36, 266, lamp_x + 36, 286, fill=(255, 224, 155))
    line(d, [(lamp_x, 278), (lamp_x, 304)], (86, 54, 33), 3)

    # 暖光：落地灯/吊灯、窗口、地板反光
    glow = new_layer()
    gd = ImageDraw.Draw(glow)
    ellipse(gd, lamp_x - 420, 170, lamp_x + 420, 860, fill=(255, 175, 87, 26))
    ellipse(gd, 1660, 360, 2210, 820, fill=(255, 185, 112, 22))
    ellipse(gd, 1600, 1080, 2200, 1300, fill=(255, 170, 92, 18))
    glow = blur(glow, 110)
    base = composite(base, glow).convert("RGB")
    d = ImageDraw.Draw(base)

    # 右侧椅子（在人物后面）
    chair = new_layer()
    ch = ImageDraw.Draw(chair)
    for xx in (1662, 1718, 1774, 1830, 1886, 1942, 1998, 2054):
        line(ch, [(xx, 736), (xx - 8, 1120)], C((49, 28, 20), 230), 8)
    line(ch, [(1640, 742), (2076, 726)], C((74, 44, 30), 255), 16)
    line(ch, [(1650, 700), (2060, 686)], C((45, 26, 18), 255), 8)
    line(ch, [(1640, 1100), (2068, 1088)], C((39, 22, 16), 255), 12)
    base = composite(base, chair).convert("RGB")
    d = ImageDraw.Draw(base)

    # 左上方暗角，给标题文字留出可读区域
    shade = new_layer()
    sd = ImageDraw.Draw(shade)
    sd.rectangle([0, 0, tx(980), SH], fill=(5, 3, 3, 92))
    sd.rectangle([tx(0), 0, SW, ty(220)], fill=(4, 2, 2, 34))
    shade = blur(shade, 36)
    base = composite(base, shade).convert("RGB")

    base = base.resize((SW, SH), Image.Resampling.LANCZOS)
    # 压缩到最终图层尺寸
    base = base.resize((LW, LH), Image.Resampling.LANCZOS)
    # 细颗粒，避免平涂
    noise = Image.effect_noise((LW, LH), 14).convert("L")
    noise_rgb = ImageOps.colorize(noise, (0, 0, 0), (36, 26, 20))
    base = Image.blend(base, Image.blend(base, noise_rgb, 0.20), 0.22)
    base.save(OUT / "title_room_back.png")


def paint_front():
    rnd = random.Random(20261217)
    layer = new_layer()
    d = ImageDraw.Draw(layer)

    # 木桌面（在人物前面，遮住下半身）
    top = [(1024, 1132), (2456, 1064), (2612, 1202), (954, 1286)]
    poly(d, top, (62, 37, 25))
    poly(d, [(1024, 1122), (2456, 1054), (2612, 1192), (954, 1276)],
         (109, 68, 44))
    poly(d, [(954, 1276), (2612, 1192), (2612, 1244), (954, 1332)],
         (48, 28, 20))
    # 桌面的木纹
    for k in range(18):
        yy = 1092 + k * 8
        line(d, [(980, yy + 22), (2590, yy - 30)], (84, 50, 32), 1)
    line(d, [(1024, 1122), (2456, 1054)], (169, 112, 66), 3)
    # 桌腿/桌体
    poly(d, [(1080, 1300), (1260, 1290), (1238, 1440), (1042, 1440)],
         (38, 22, 16))
    line(d, [(1050, 1300), (1250, 1290)], (86, 51, 32), 4)

    # 桌面上的杯子
    ellipse(d, 1436, 1088, 1554, 1120, fill=(34, 21, 16))
    rrect(d, 1452, 1030, 1536, 1122, 18, (235, 218, 185))
    ellipse(d, 1458, 1038, 1530, 1073, fill=(48, 28, 17))
    ellipse(d, 1470, 1046, 1518, 1068, fill=(87, 49, 27))
    ellipse(d, 1458, 1038, 1530, 1052, fill=(255, 240, 206))
    # 杯把
    arc = B(1476, 1054, 1550, 1110)
    d.arc(arc, 270, 90, fill=(225, 198, 152), width=tw(8))
    # 盘子和吐司
    ellipse(d, 1900, 1064, 2174, 1136, fill=(27, 20, 16))
    ellipse(d, 1910, 1060, 2164, 1122, fill=(206, 200, 184))
    ellipse(d, 1926, 1068, 2148, 1112, fill=(228, 223, 206))
    rrect(d, 1990, 1038, 2104, 1100, 10, (164, 102, 51))
    rrect(d, 2000, 1046, 2094, 1092, 6, (219, 169, 98))
    # 桌上的笔记本 / 电脑：开始游戏的场景热点（先画到独立层，整体向中间挪）
    laplayer = new_layer()
    d_old = d
    d = ImageDraw.Draw(laplayer)
    # 屏幕盖（略带透视的四边形），后面有一圈青色冷光。
    poly(d, [(2226, 908), (2492, 886), (2524, 1080), (2258, 1102)],
         (23, 27, 32))
    poly(d, [(2242, 922), (2478, 902), (2505, 1065), (2269, 1086)],
         (18, 23, 28))
    # 屏幕内容：深色底上的内存引用图与提示符
    poly(d, [(2254, 936), (2468, 918), (2492, 1050), (2276, 1070)],
         (9, 28, 36))
    for (ax, ay, bx, by) in ((2320, 990, 2410, 958), (2410, 958, 2432, 1020),
                             (2432, 1020, 2352, 1046), (2352, 1046, 2320, 990),
                             (2320, 990, 2432, 1020)):
        line(d, [(ax, ay), (bx, by)], (58, 132, 143), 3)
    for (nx, ny) in ((2320, 990), (2410, 958), (2432, 1020), (2352, 1046)):
        ellipse(d, nx - 11, ny - 11, nx + 11, ny + 11, fill=(13, 30, 36))
        ellipse(d, nx - 8, ny - 8, nx + 8, ny + 8, fill=(104, 217, 227))
    line(d, [(2296, 978), (2360, 972)], (255, 219, 150), 4)
    line(d, [(2296, 992), (2380, 985)], (124, 185, 125), 3)
    # 高光与暖色环境反光
    line(d, [(2226, 908), (2492, 886)], (151, 108, 67), 5)
    line(d, [(2492, 886), (2524, 1080)], (85, 115, 119), 3)
    line(d, [(2242, 922), (2269, 1086)], (70, 55, 43), 2)
    # 键盘底座
    poly(d, [(2200, 1094), (2518, 1060), (2566, 1148), (2146, 1196)],
         (35, 31, 32))
    poly(d, [(2220, 1104), (2504, 1074), (2540, 1136), (2176, 1177)],
         (52, 43, 40))
    for k in range(5):
        x0 = 2228 + k * 58
        y0 = 1108 + k * 6
        line(d, [(x0, y0), (x0 - 36, y0 + 34)], (104, 83, 65), 2)
    for k in range(4):
        y0 = 1128 + k * 12
        line(d, [(2218, y0), (2526, y0 - 32)], (113, 90, 69), 2)
    # 很淡的屏幕冷光
    glow_layer = new_layer()
    gg = ImageDraw.Draw(glow_layer)
    ellipse(gg, 2260, 920, 2510, 1100, fill=(94, 213, 226, 28))
    glow_layer = blur(glow_layer, 46)
    d = d_old

    # 前景：右下角的大叶植物
    for i in range(9):
        a = -2.2 + i * 0.33
        x0 = 2510 + math.cos(a) * 130
        y0 = 1420 + math.sin(a) * 190
        poly(d, [(x0 - 24, y0 + 30), (x0 - 30, y0 - 105),
                 (x0 + 10, y0 - 180), (x0 + 35, y0 - 80),
                 (x0 + 48, y0 + 20)], (22, 47, 34, 245))
        line(d, [(x0 + 8, y0 + 18), (x0 + 10, y0 - 150)],
             (45, 81, 54), 3)
        line(d, [(x0 + 8, y0 - 20), (x0 - 28, y0 - 58)], (26, 60, 41), 2)
    # 左下角几片叶子
    for i in range(4):
        a = -0.45 + i * 0.22
        x0 = 10 + i * 36
        y0 = 1440 - i * 30
        poly(d, [(x0 - 25, y0), (x0 - 20, y0 - 128),
                 (x0 + 28, y0 - 172), (x0 + 45, y0 - 90),
                 (x0 + 22, y0)], (27, 47, 31, 240))
    # 桌上方的柔和反光
    hi = new_layer()
    hd = ImageDraw.Draw(hi)
    ellipse(hd, 1320, 1030, 2100, 1280, fill=(255, 180, 103, 24))
    hi = blur(hi, 64)
    layer = composite(layer, hi)
    shifted_glow = new_layer()
    shifted_glow.paste(glow_layer, (-1140 * SS, 0))
    layer = composite(layer, shifted_glow)
    shifted_laptop = new_layer()
    shifted_laptop.paste(laplayer, (-1140 * SS, 0))
    layer = composite(layer, shifted_laptop)

    layer = layer.resize((SW, SH), Image.Resampling.LANCZOS)
    layer = layer.resize((LW, LH), Image.Resampling.LANCZOS)
    layer.save(OUT / "title_room_front.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    paint_background()
    paint_front()
    print("saved", OUT / "title_room_back.png")
    print("saved", OUT / "title_room_front.png")


if __name__ == "__main__":
    main()
