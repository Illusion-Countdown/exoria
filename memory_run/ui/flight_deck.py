"""Pilot-specific etched tactical surfaces. All large layers are baked once."""
from functools import lru_cache
from math import cos, sin, tau
import pygame as pg

ICE = (88, 223, 255)
HONEY = (255, 191, 93)


def engrave(dst, warm):
    w, h = dst.get_size()
    cx, cy = w//2, h//2
    layer = pg.Surface((w,h))
    outer = (42,26,14) if warm else (5,32,45)
    inner = (19,12,6) if warm else (3,14,19)
    def polar(a, r):
        return round(cx+r*cos(a)), round(cy+r*sin(a))

    # Interrupted brass dial or sonar array. The gaps keep it distinct from hit areas.
    for i in range(120):
        a = tau*i/120
        if i%10 in (0,1):
            continue
        pg.draw.line(layer,outer,polar(a,478),polar(a,496 if i%5==0 else 485),3)
        for radius in (464,504):
            pg.draw.aaline(layer,inner,polar(a,radius),polar(a+tau/120,radius))
    for i in range(12):
        a = i*tau/12
        if warm:
            for side in (-1,1):
                pg.draw.aalines(layer,inner,False,[polar(a,158),polar(a+side*.178,307),
                                polar(a+side*.11,378),polar(a,443)])
        else:
            for radius in (235,340,425):
                pg.draw.aalines(layer,inner,False,[polar(a+.033*j,radius) for j in range(12)])
    # Offset optical fibres and illuminated connector banks on the perimeter.
    for side in (-1,1):
        for j in range(16):
            line=[]
            for t in range(0,h+6,6):
                u=t/h
                x=125+18*j+114*sin(7*u+j*.12)+72*sin(4*u+j*.22)
                line.append((round(cx+side*(cx-x)), t))
            pg.draw.aalines(layer,outer if j%5==0 else inner,False,line)
            pg.draw.circle(layer,outer,line[(43*j+17)%len(line)],4)
        for i in range(18):
            x = 6 if side==-1 else w-29
            y = 152+63*i
            pg.draw.rect(layer,outer,(x,y,23,49),2,border_radius=4)
            for pin in range(4):
                pg.draw.rect(layer,inner,(x+4,y+6+pin*10,15,5))
    dst.blit(layer,(0,0),special_flags=pg.BLEND_RGB_ADD)


@lru_cache(24)
def plate(w,h,accent):
    s=pg.Surface((w,h),pg.SRCALPHA)
    pts=[(0,17),(17,0),(w-1,0),(w-1,h-18),(w-18,h-1),(0,h-1)]
    pg.draw.polygon(s,(5,15,30,225),pts)
    pg.draw.lines(s,(*accent,120),True,pts,2)
    pg.draw.lines(s,accent,False,[(1,37),(1,17),(17,1),(94,1)],3)
    pg.draw.lines(s,accent,False,[(w-62,h-2),(w-18,h-2),(w-2,h-18)],2)
    for i in range(4):
        x=w-76+i*15
        pg.draw.line(s,(*accent,180),(x,6),(x+5,0),4)
    return s

