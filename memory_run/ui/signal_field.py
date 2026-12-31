"""Luminous bus traces behind UI, baked once per palette."""
from functools import lru_cache
from math import sin, cos
import random

import pygame as pg
from memory_run.const import W, H

PALETTES = {
    "runtime": ((51, 203, 244), (87, 114, 246)),
    "application": ((193, 117, 254), (255, 149, 94)),
    "market": ((247, 167, 71), (130, 94, 210)),
    "cleared": ((63, 248, 187), (67, 144, 255)),
    "lost": ((255, 77, 104), (135, 73, 211)),
}


def tone(c, k):
    return tuple(int(v*k) for v in c)


def wave(x, lane, bank):
    u = x/W
    phase = lane/32
    y = 210 + 94*sin(5.3*u+phase*1.8) + 160*cos(4*u+phase) + lane*5
    return int(H-y if bank else y)


@lru_cache(4)
def field(style):
    a, b = PALETTES.get(style, PALETTES["runtime"])
    layer = pg.Surface((W,H))
    haze = pg.Surface((256,144))
    for x,y,c,r in [(24,36,a,108), (217,115,b,120), (171,6,b,74), (78,149,a,85)]:
        pad = pg.Surface((r*2,r*2))
        for i in range(r,0,-1):
            pg.draw.circle(pad,tone(c,.21*(1-i/r)**2),(r,r),i)
        haze.blit(pad,(x-r,y-r),special_flags=pg.BLEND_RGB_ADD)
    pg.transform.smoothscale(haze,(W,H),layer)
    rng = random.Random(2701)
    for bank,c in enumerate((a,b)):
        for lane in range(32):
            pts = [(x,wave(x,lane,bank)) for x in range(0,W+12,12)]
            col = tone(c,.31 if lane%9 == 0 else .105+.044*sin(lane*.8))
            pg.draw.aalines(layer,col,False,pts)
            for _ in range(3):
                x,y = rng.choice(pts)
                pg.draw.rect(layer,tone(c, rng.uniform(.19,.68)),(x,y,5,5))
        for i in range(9):
            y = 440 + i*36
            x = 90 + i*12
            route = [(0,y), (x,y), (x+90,y+90), (x+175,y+90)]
            if bank:
                route = [(W-u,H-v) for u,v in route]
            pg.draw.lines(layer,tone(c,.17),False,route,2)
            pg.draw.circle(layer,tone(c,.36),route[-1],5,2)
    for _ in range(520):
        x,y = rng.randrange(W),rng.randrange(H)
        col = a if x+y < 2000 else b
        layer.fill(tone(col,rng.uniform(.07,.5)),(x,y,2,2))
    return layer


def overlay(screen, style="runtime"):
    screen.blit(field(style), (0,0), special_flags=pg.BLEND_RGB_ADD)


def paint(screen, style="runtime"):
    screen.fill((6,14,29))
    overlay(screen,style)


def flow(screen, t, style="runtime"):
    for bank,col in enumerate(PALETTES.get(style, PALETTES["runtime"])):
        for i in range(7):
            lane = (i%4)*9
            x = int((i*477 + (t*(42+6*i))*(-1 if bank else 1))%W)
            y = wave(x,lane,bank)
            pg.draw.rect(screen, tone(col,.58), (x,y,5,5))

