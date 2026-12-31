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

    def from_target(self, key, target, player, upgraded):
        from memory_run.battle.constants import ws
        from memory_run.content.card_defs import STASIS_RADIUS, CORRODE_RADIUS
        if key in ("ECC","DEFRAG","CASCADE_ECHO","MULTICAST"):
            self.cast(key,(player.x,player.y),128,upgraded)
        elif key in ("STASIS_TRAP","CORRODE") and target is not None:
            radius = STASIS_RADIUS if key=="STASIS_TRAP" else CORRODE_RADIUS
            self.cast(key,target[:2],ws(radius),upgraded)
        elif key in ("STRIKE","BIND","MARK_NULL","OVERDUE") and target:
            node = target[0] if isinstance(target,(tuple,list)) else target
            if hasattr(node,"x"):
                self.cast(key,(node.x,node.y),max(68,node.r+32),upgraded)
        elif key=="SLICE" and target:
            edges = target if isinstance(target,list) else [target]
            for edge in edges[:3 if upgraded else 2]:
                if hasattr(edge,"points") and not edge.alive:
                    self.cast(key,edge.points(17)[8],70,upgraded)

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
    elif key in ("STASIS_TRAP","CORRODE"):
        frost = key=="STASIS_TRAP"
        col = (139,226,255) if frost else (203,115,250)
        for i in range(12):
            a = tau*i/12 + (.25 if frost else -.5)*k
            arc(col,a,.37,r,4 if up else 3)
            if frost:
                pg.draw.lines(img,white,False,[at(a-.06,r),at(a,r*(.91-.12*k)),at(a+.06,r)],3)
            else:
                pg.draw.circle(img,col,at(a,r*(.5+.36*k)),5+i%4,3)
    elif key in ("BITCRUSH","AEGIS_BASH"):
        d = r*(.42+.58*k)
        if key=="BITCRUSH":
            for i in range(-6,7):
                y = round(d*i/7)
                x = round((d*d-y*y)**.5)
                for sign in (-1,1):
                    px = c+sign*x
                    pg.draw.line(img,(255,196,75),(px,c+y),(px-sign*min(x,22+i%5*12),c+y),6 if up else 4)
        else:
            for scale in (1,.79):
                pg.draw.lines(img,(89,182,255),True,[at(i*tau/6,d*scale) for i in range(6)],6 if up else 4)
    elif key in ("MARK_NULL","STRIKE","BIND","OVERDUE"):
        col = {"MARK_NULL":(72,244,255),"STRIKE":(255,182,52),
               "BIND":(198,120,255),"OVERDUE":(255,102,68)}[key]
        d = r*(1.13-.36*k)
        for i in range(4):
            a = i*tau/4
            if key=="STRIKE":
                pg.draw.line(img,col,at(a+.7,d),at(a+.7,d*.2),6 if up else 4)
            elif key=="MARK_NULL":
                pg.draw.lines(img,col,False,[at(a-.31,d),at(a,d*.73),at(a+.31,d)],4)
            elif key=="BIND":
                arc(col,a+k*2,1.19,d,5)
                pg.draw.circle(img,white,at(a+k*2,d),6)
            else:
                for j in range(4):
                    b = a+j*.36
                    pg.draw.line(img,col,at(b,d),at(b,d*.77),4)
                pg.draw.line(img,white,at(k*tau,d),at(k*tau,d*.50),4)
    elif key in ("ECC","DEFRAG"):
        for i in range(16):
            a = tau*i/16
            x,y = at(a,r*(1-.33*k))
            if key=="DEFRAG":
                x += round((c+(i%4-1.5)*42-x)*k)
                y += round((c+(i//4-1.5)*42-y)*k)
            pg.draw.rect(img,(83,246,183),(x-10,y-10,20,20),4 if up else 2)
            if key=="ECC" and i%2==0:
                pg.draw.line(img,white,(x-5,y),(x+5,y),3)
                pg.draw.line(img,white,(x,y-5),(x,y+5),3)
    elif key=="CASCADE_ECHO":
        for i in range(3):
            arc((77,255,218),0,tau,r*(.28+.7*((t+i/3)%1)),4 if up else 2)
    elif key=="MULTICAST":
        for i in range(3):
            a = i*tau/3+k*.8
            pg.draw.lines(img,(255,185,52),False,[at(a-.17,r*.75),at(a,r),at(a+.17,r*.75)],6)
            pg.draw.line(img,white,at(a,r*.43),at(a,r*.87),3)
    elif key=="SLICE":
        for sign in (-1,1):
            a = sign*.8
            pg.draw.line(img,(141,255,236),at(a,r*k),at(a+tau/2,r*k),5)
