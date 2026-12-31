"""Animated silhouettes behind guardian portraits, confined to the intro overlay."""
from functools import lru_cache
from math import cos, sin, tau

import pygame


@lru_cache(6)
def aura(a, b):
    # Low resolution radial light, enlarged once per guardian.
    src = pygame.Surface((180, 160), pygame.SRCALPHA)
    for r in range(80, 0, -1):
        k = 1 - r / 80
        color = tuple(round(x * k + y * (1-k)) for x, y in zip(a, b))
        pygame.draw.circle(src, (*color, round(212 * k**1.65)), (90, 80), r)
    return pygame.transform.smoothscale(src, (1530, 1360))


def draw(dst, key, cx, cy, t, vis, a, b):
    if vis < .03:
        return
    light = aura(a, b)
    light.set_alpha(round(vis * 255))
    dst.blit(light, light.get_rect(center=(cx, cy)))
    def point(r, theta):
        return (round(cx + r*cos(theta)), round(cy + r*sin(theta)))

    def line(color, points, opacity, width=2):
        pygame.draw.lines(dst, (*color, round(opacity*vis)), False, points, width)

    def node(pos, color, size):
        x, y = pos
        pygame.draw.polygon(dst, (*color, round(210*vis)),
                            [(x-size,y), (x,y-size), (x+size,y), (x,y+size)])

    # Data shards stream outwards from the portrait.
    for i in range(74):
        u = (i * .618034 + t * (.14 + .03*(i % 4))) % 1
        x, y = point(340 + u * 380, i * 2.37)
        color = a if i % 3 else b
        side = 3 + i % 11
        pygame.draw.rect(dst, (*color, int(190*vis*(1-u))),
                         (x,y,side,side), 2 if i % 4 else 0)

    if key == "captcha_vault":
        for i in range(9):
            x, y = cx-483 + i%3*326, cy-483 + i//3*326
            active = i == int(t*5)*7 % 9
            col = b if active else a
            pygame.draw.rect(dst, (*col, round((180 if active else 65)*vis)),
                             (x,y,310,310), 6 if active else 2, border_radius=26)
        y = cy - 495 + int(t*580) % 990
        line(b, [(cx-540,y), (cx+540,y)], 184, 4)
    elif key == "twin_cat":
        for sign, color in [(-1, a), (1, b)]:
            def orbit(theta):
                return (cx+620*cos(theta), cy+sign*309*cos(theta)+234*sin(theta))
            line(color, [orbit(i*tau/160) for i in range(161)], 132, 3)
            angle = t*sign*2.6
            for i in range(25):
                line(color, [orbit(angle-sign*(i+j)*.027) for j in (0,1)],
                     230-9*i, 8-i//4)
            node(orbit(angle), (248,252,255), 18)
    elif key == "refstorm":
        for j in range(4):
            start = j*tau/4 + t*.42
            chain = [point(300+i*8, start+i*.021) for i in range(42)]
            line(a, chain, 144, 3)
            for i in range(0, 40, 4):
                node(chain[i], b, 6)
            node(chain[-1], a, 26)
            node(chain[-1], b, 12)
    elif key == "grok_rival":
        for sign in (-1, 1):
            for offset in (0, 24, 40):
                dx = sign * (475 + offset + (1-vis)*250)
                line(a if offset else b, [(cx-dx,cy-490), (cx+dx,cy+490)],
                     88 if offset else 190, 4 if offset else 12)
    else:
        count = 3 if key == "gc_core" else 6
        for j in range(count):
            angle = t*.32 + j*tau/count
            line(a, [point(552, angle), point(552, angle + tau/count)], 125, 3)
            node(point(552, angle), b, 19)
            node(point(552, angle), (255,255,255), 7)

    for i in range(96):
        angle = i*tau/96 - t*.12
        major = i % 8 == 0
        line(b if major else a, [point(504, angle), point(536 if major else 514, angle)],
             190 if major else 88, 5 if major else 2)
    for i in range(6):
        ang = i*tau/6 + t*.37
        line(a if i%2 else b, [point(490, ang + j*.024) for j in range(35)], 147, 3)

