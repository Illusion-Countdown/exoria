"""Short world-space hit marks. No gameplay clocks or RNG are consumed."""
import math
from collections import deque
import pygame as pg


class Marks:
    def __init__(self):
        self.active = deque(maxlen=12)

    def emit(self, pos, claude, cast_color=None):
        duration = .44 if cast_color else .31
        self.active.append((tuple(pos), claude, cast_color, duration, duration))

    def update(self, dt):
        for _ in range(len(self.active)):
            pos, hero, tint, life, duration = self.active.popleft()
            if life > dt:
                self.active.append((pos, hero, tint, life-dt, duration))

    def draw(self, dst, cam):
        for (x,y), warm, tint, life, duration in self.active:
            t = 1-life/duration
            k = 1-(1-t)**3
            radius = (49+63*k) if tint else (14+55*k)
            ink = tint or ((255,181,60) if warm else (65,216,255))
            layer = pg.Surface((264,264), pg.SRCALPHA)
            def point(angle, r):
                return (round(132+math.cos(angle)*r),round(132+math.sin(angle)*r))
            for i in range(6 if warm else 4):
                a = i*math.tau/(6 if warm else 4) + (.55*k if warm else -.34*k)
                if warm:
                    # Two facets of a folded leaf.
                    base = point(a,radius-13)
                    tip = point(a+.17,radius+17)
                    pg.draw.polygon(layer,ink,[base,point(a-.09,radius+2),tip])
                    pg.draw.polygon(layer,(255,238,172),[base,point(a+.19,radius),tip])
                else:
                    arc = [point(a+j*.08,radius) for j in range(10)]
                    pg.draw.lines(layer,ink,False,arc,3)
                    pg.draw.lines(layer,(194,248,255),False,arc[:4],2)
                    px,py=point(a+.97,radius+11)
                    pg.draw.rect(layer,ink,(px-3,py-3,7,7),2)
                if tint:
                    pg.draw.lines(layer,(241,250,255),False,
                                  [point(a+d,radius-19) for d in (-.14,0,.14)],2)
            layer.set_alpha(round(240*(1-t*t)))
            dst.blit(layer,(round(x+cam[0])-132,round(y+cam[1])-132))

