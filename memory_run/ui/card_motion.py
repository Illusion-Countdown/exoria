"""Short, world-space card animations. Draw beneath targets and incoming fire."""
from collections import deque
from math import cos, sin, tau
import pygame as pg


class CardMotion:
    def __init__(self):
        self.casts = deque(maxlen=6)
        self.cuts = deque(maxlen=10)

    def cast(self, key, point, radius, upgraded=False):
        self.casts.append((0., (key, tuple(point), round(radius), upgraded)))

    def cut(self, edge):
        self.cuts.append((0., tuple(edge.points(17))))

    def update(self, dt):
        for queue, duration in ((self.casts, .74), (self.cuts, .42)):
            for _ in range(len(queue)):
                t, data = queue.popleft()
                t += dt / duration
                if t < 1:
                    queue.append((t, data))

    def draw(self, dst, cam):
        ox, oy = cam
        for t, pts in self.cuts:
            # Retract both halves along the actual curved reference.
            a = int(8*(1-t)**2)
            ink = (int(91-68*t), int(233-165*t), int(248-160*t))
            for half in (pts, pts[::-1]):
                path = [(x+ox,y+oy) for x,y in half[:a+1]]
                if len(path)>1:
                    pg.draw.lines(dst, ink, False, path, 3)
                pg.draw.circle(dst, ink, path[-1], max(1,int(7*(1-t))),2)
            x,y = pts[8]
            for sign in (-1,1):
                px,py=x+ox+sign*48*t,y+oy-sign*62*t
                pg.draw.lines(dst,ink,False,[(px-15,py+5),(px-5,py+5),(px+8,py-11)],3)
        for t,(key,(x,y),r,up) in self.casts:
            size = 2*r+64
            rect = pg.Rect(0,0,size,size)
            rect.center=(round(x+ox),round(y+oy))
            if not dst.get_clip().colliderect(rect):
                continue
            img = pg.Surface(rect.size, pg.SRCALPHA)
            draw_cast(img,key,r,up,t)
            img.set_alpha(round(240*min(1,(1-t)*2)))
            dst.blit(img,rect)


def draw_cast(img,key,r,up,t):
    c = r+32
    k = 1-(1-t)**3

    def at(a,d):
        return round(c+cos(a)*d),round(c+sin(a)*d)

    def arc(col,angle,length,d,width):
        pg.draw.lines(img,col,False,[at(angle+length*i/24,d) for i in range(25)],width)

    white = (226,252,255)
    if key == "TIMESTOP":
        # Crystal clock with two arrested hands.
        d = r*(.78+.22*k)
        for i in range(60):
            a = i*tau/60
            major = i%5==0
            pg.draw.line(img,white if major else (93,169,234),at(a,d),at(a,d-(19 if major else 7)),4 if major else 2)
        for i in range(4):
            arc((98,207,255),i*tau/4+.05,1.44,d+8,3)
        for a,l in ((-1.57,.85),(-2.52,.62)):
            pg.draw.line(img,white,at(a,.24*d),at(a,d*l),4)
        if up:
            for i in range(12):
                a=i*tau/12
                pg.draw.polygon(img,white,[at(a,d+23),at(a-.024,d+10),at(a+.024,d+10)])
    elif key == "FULL_GC":
        # Memory blocks converge into a square collector.
        for i in range(32 if up else 20):
            a=i*2.4
            d=r*(.2+.8*(1-t)**2)*(.64+.36*(i%5)/4)
            px,py=at(a,d)
            pg.draw.line(img,(25,146,127),at(a,d+23), (px,py),2)
            pg.draw.rect(img,(121,255,181),(px-5,py-5,10,10),2)
        for i in range(4):
            a=i*tau/4+.785+k*.65
            d=r*(.74-.45*k)
            pg.draw.lines(img,white,False,[at(a-.38,d*.78),at(a,d),at(a+.38,d*.78)],4)
    elif key == "COMPRESS":
        # Accelerating tachometer and exhaust ports.
        for i in range(35):
            a=2.36+i*.138
            col=(255,105,65) if i>25 else (255,197,66)
            pg.draw.line(img,col if i<=k*34 else (108,73,63),at(a,r-17),at(a,r),5)
        a=2.36+4.69*k
        pg.draw.polygon(img,white,[at(a,r+9),at(a-.09,r-34),at(a+.09,r-34)])
        for side in (-1,1):
            for i in range(5 if up else 3):
                x,y=c+side*(r+6),c+50-i*22-50*k
                pg.draw.lines(img,(255,164,63),False,[(x-10,y+9),(x,y),(x+10,y+9)],4)
    elif key == "SWEEP":
        for i in range(4 if up else 3):
            a = tau*i/(4 if up else 3)+k*3.7
            for j in range(8):
                arc((44+j*19,170+j*11,132+j*14),a+j*.17,.18,r*(.65+.05*j),2+j)
            pg.draw.line(img,white,at(a+1.36,r*.74),at(a+1.36,r),4)
            arc((65,236,179),a,1.35,r,2)
    elif key == "OVERDRIVE":
        for i in range(12 if up else 8):
            a=tau*i/(12 if up else 8)
            d=r*(.32+.68*k)
            pg.draw.polygon(img,(255,108,44),[at(a-.032,d-20),at(a,d),at(a+.032,d-20),at(a,d-52)])
            arc((255,186,72),a+.06,.32,r,3)
            pg.draw.line(img,white,at(a,d-16),at(a,d+6),2)
    elif key == "SHIELD":
        # Faceted barrier locks around the caster.
        for i in range(6):
            a = tau*(i+.5)/6
            d = r*(.72+.28*k)
            pg.draw.lines(img,(98,169,255),False,
                          [at(a-.49,d),at(a+.49,d)],5)
            pg.draw.line(img,white,at(a,d*.85),at(a,d*.95),4)
            if up:
                arc((148,222,255),a-.32,.64,r+6,2)
    elif key == "HEAL":
        for i in range(8 if up else 6):
            a = i*tau/(8 if up else 6)
            x,y = at(a,r*(1.08-.47*k))
            y -= round(38*t)
            pg.draw.rect(img,(81,255,157),(x-4,y-13,8,26))
            pg.draw.rect(img,white,(x-13,y-4,26,8))
    elif key == "REGEN":
        # Twin helices of buffered health rising by the player's sides.
        for side in (-1,1):
            for j in range(12):
                phase = (j/12+t)%1
                x = c+side*round(r*.8+19*sin(phase*tau*2-t*tau))
                y = c+round((.5-phase)*r*2)
                pg.draw.circle(img,(59,249,196),(x,y),round((8 if up else 6)*(1-phase))+1)
    elif key == "RECHARGE":
        for i in range(5 if up else 4):
            a = i*tau/(5 if up else 4)-tau/4
            for j in range(3):
                d = r*(.82+.12*j-.32*k)
                pg.draw.lines(img,white if j==0 else (49,222,245),False,
                              [at(a-.16,d+12),at(a,d),at(a+.16,d+12)],5)
    elif key == "LOSSY":
        # Tiles of the damaged memory sector fragment at the blast point.
        for i in range(26 if up else 18):
            a = i*2.40
            x,y = at(a,r*k*(.5+.5*(i%4)/3))
            side = max(3,int((1-t)*(12+i%3*6)))
            pg.draw.rect(img,(255,98,49) if i%3 else (255,213,96),
                         (x-side//2,y-side//2,side,side),3)
