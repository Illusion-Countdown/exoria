"""Visuals for the Git route, card bus and exchange counter."""
from functools import lru_cache
from math import cos, sin, tau
import pygame as pg
from memory_run.const import blit_text, glow, dim
from .showcase import illustration, stage

D = pg.draw


def traces(dst, area, ink, count=5):
    """Mirrored signal paths ending in solder pads."""
    for edge, sign in ((area.left, 1), (area.right, -1)):
        for i in range(count):
            y = area.centery + (i-count//2)*11
            x = edge + sign * (16 + (i%3)*13)
            k = -1 if i < count//2 else 1
            end = (x+sign*int(area.w*(.083+.026*(i%3))), y+18*k)
            D.lines(dst, ink, False, [(edge,y),(x,y),(x+sign*18,y+18*k),end], 2)
            D.circle(dst, ink, end, 4, 2)


@lru_cache(48)
def _projection(radius, color, major):
    # Recessed contact pad and vertical light shafts, locked to world coordinates.
    r = radius
    c = 3*r
    pad = pg.Surface((6*r,6*r),pg.SRCALPHA)
    height = round(r*(1.94 if major else 1.25))
    for i in range(height):
        f = i/height
        width = round(r*(.8+.4*f))
        D.line(pad, (*color,round((17 if major else 9)+f*f*32)),
               (c-width,c+i),(c+width,c+i))
    for dx in (-.92,-.64,.64,.92):
        D.line(pad, (*color,108),(c+dx*r,c),(c+dx*r*1.25,c+height),2)
    for j in range(3):
        w = round((2.4+j*.63)*r)
        rect = pg.Rect(0,0,w,round(w*.38))
        rect.center = (c,c+height)
        D.ellipse(pad,(*color,158-j*49),rect,3 if j==0 else 2)
    return pad


def uplink(dst, x, y, t, application, exit_port):
    """Feed data into the start socket and return it to the far server."""
    w,h = dst.get_size()
    ox,oy = (w*.91,h*.20) if exit_port else (w*.085,h*.79)
    col = (255,185,101) if application else (52,223,255)
    if abs(ox-x)>w*.28:
        return
    for strand in range(-4,5):
        pts = []
        for i in range(51):
            f = i/50
            sweep = sin(f*tau*.5)
            px = ox+(x-ox)*f+strand*7*sweep+sin(f*tau)*35
            py = oy+(y-oy)*f*f*(3-2*f)+strand*4*sweep
            pts.append((px,py))
        D.aalines(dst,dim(col,.68 if strand==0 else .34),False,pts)
        if strand%3==0:
            i = int((t*.42+strand*.23)%1*50)
            px,py = pts[50-i if exit_port else i]
            glow(dst,int(px),int(py),18,col,.7)
            D.circle(dst,col,(px,py),3)


def landing(dst,x,y,r,col,major):
    pad = _projection(r,tuple(col),major)
    dst.blit(pad,pad.get_rect(center=(x,y)))
    if major:
        glow(dst,int(x),int(y+1.9*r),int(2.7*r),col,.32)


@lru_cache(128)
def _socket(r, color, active, kind):
    """Distinct outlines at small zoom, without identical chip pins."""
    c = 2*r
    tile = pg.Surface((4*r, 4*r), pg.SRCALPHA)
    ink = dim(color, .96 if active or kind in ("boss", "guardian") else .68)
    sides, rotation = {"battle": (6, 0), "shop": (8, .5), "reward": (6, .5),
                       "punishment": (4, 0), "boss": (8, 0), "guardian": (6, .5),
                       "event": (4, .5)}.get(kind, (32, 0))
    radius = r * (1.45 if sides == 4 else 1.26)
    def rim(scale, fill, width=0):
        points = [(round(c + radius*scale*cos(tau*(i+rotation)/sides)),
                   round(c + radius*scale*sin(tau*(i+rotation)/sides))) for i in range(sides)]
        D.polygon(tile, fill, points, width)
    rim(1, (6, 16, 34))
    rim(1, ink, max(2, r//17))
    rim(.88, dim(ink,.45), max(1, r//26))
    return tile


def node(dst,x,y,r,color,kind,active,t,head):
    tile = _socket(round(r), tuple(color), active, kind)
    dst.blit(tile,tile.get_rect(center=(x,y)))


def pilot(dst, rect, gid, accent):
    art = stage(gid,rect.w,rect.h)
    if art is None:
        return False
    dst.blit(art,rect)
    for x,k in ((rect.left,1),(rect.right-1,-1)):
        for y,d in ((rect.top,1),(rect.bottom-1,-1)):
            D.lines(dst, accent, False, [(x+36*k,y),(x,y),(x,y+26*d)], 3)
        for i in range(10):
            y = rect.centery-90+20*i
            D.line(dst,dim(accent,.58),(x,y),(x+k*(13 if i%3==0 else 5),y),2)
    return True


@lru_cache(64)
def chip(key,size):
    img = illustration(key,size,False)
    if img:
        img = img.copy()
        img.set_alpha(66)
    return img


def bus(dst,rect,cards,accent):
    x,y,w,h=rect
    D.line(dst, dim(accent,.34),(x,y),(rect.right,y),1)
    blit_text(dst,"战斗牌组   /   %02d"%len(cards),(x,y+31),20,(220,240,255),bold=True,anchor="midleft")
    blit_text(dst,"MEMORY   •   LIVE",(rect.right,y+31),14,accent,mono=True,anchor="midright")
    slots=[]
    if not cards:
        return slots
    shown=cards[:8]
    extra = len(cards) - len(shown)
    available = w - 126 if extra else w
    cw = min(154, (available - 14 * (len(shown) - 1)) // len(shown))
    for i,card in enumerate(shown):
        box=pg.Rect(x+i*(cw+14),y+56,cw,80)
        slots.append((box,card))
        image=illustration(card.key,box.size,False)
        if image:
            dst.blit(image,box)
        D.rect(dst,dim(accent,.52),box,1,border_radius=6)
        D.line(dst,accent,(box.x+8,box.bottom),(box.x+25,box.bottom),3)
    if extra:
        box = pg.Rect(rect.right - 112, y + 56, 112, 80)
        D.rect(dst, (12, 25, 42), box, border_radius=8)
        blit_text(dst, "另有 %d 张" % extra, box.center, 17, accent, bold=True, anchor="center")
    return slots


def rack(dst, area, rects, gold):
    top=min(r.top for r in rects)
    if top-area.top>125:
        cy = top-92
        traces(dst,pg.Rect(area.x,cy-40,area.w,80),dim(gold,.32))
        blit_text(dst,"交易终端    /    EXCHANGE",(area.centerx,cy),21,gold,bold=True,anchor="center")
    for i,r in enumerate(rects):
        glow(dst,r.centerx,r.centery,int(r.w*.84),gold,.085)
        D.line(dst,dim(gold,.52),(r.left+6,r.bottom+10),(r.right-6,r.bottom+10),2)
        D.line(dst,gold,(r.centerx-23,r.bottom+10),(r.centerx+23,r.bottom+10),4)


@lru_cache(1)
def market():
    from .showcase import ROOT
    try:
        img=pg.image.load(str(ROOT/"market.png"))
    except (OSError,pg.error):
        return None
    return pg.transform.smoothscale(img,(2560,1440))


@lru_cache(32)
def artifact(i,size):
    from .showcase import sheet
    atlas=sheet("rewards")
    if atlas is None:
        return None
    w,h=atlas.get_size()
    row,col=divmod(i,4)
    x,y=round(w*col/4),round(h*row/2)
    tile=atlas.subsurface((x+2,y+2,round(w/4)-5,round(h/2)-5))
    icon=pg.transform.smoothscale(tile,(size,size))
    # Compensate for the sheet's midnight base before additive light compositing.
    icon.fill((6,7,28),special_flags=pg.BLEND_RGB_SUB)
    return icon


def reward(dst,kind,cx,cy,size):
    index={"max_hp":0,"hp":0,"speed":1,"memory":2,"memory_cells":2,
           "backpack_capacity":2,"hand_limit":2,"shards":4,"write_power":5,
           "write_damage_pct":5,"work_cap":6,"work_regen":6,"work_regen_pct":6,
           "card_work_discount":6,"jump":7,"repair_dead":7}.get(kind)
    if index is None and ("card" in kind or kind=="deck"):
        index=3
    if index is None:
        return False
    img=artifact(index,int(size))
    if not img:
        return False
    dst.blit(img,img.get_rect(center=(cx,cy)),special_flags=pg.BLEND_RGB_ADD)
    return True


def overview(dst, r, scene, selected):
    """Project actual commit coordinates, including branches outside the viewport."""
    from .redesign import TYPE_COLOR
    coords = scene._norm
    if not coords:
        return
    pg.draw.rect(dst,(7,18,33),r,border_radius=12)
    pg.draw.rect(dst,(36,72,95),r,1,border_radius=12)
    active=(101,245,212)
    def at(cid):
        x,y=coords[cid]
        return round(r.x+18+(r.w-36)*x),round(r.y+14+(r.h-28)*y)

    for edge in scene.map._links():
        a,b=edge["from"],edge["to"]
        if a not in coords or b not in coords:
            continue
        ink=active if a in scene.map.cleared and b in scene.map.cleared else (61,91,117)
        if selected in (a,b):
            pg.draw.line(dst,(255,204,109) if a==selected else (135,206,250),at(a),at(b),3)
        else:
            D.aaline(dst,ink,at(a),at(b))
    for cid in coords:
        if cid not in scene.map.commits:
            continue
        ink=TYPE_COLOR.get(scene.map.commits[cid].get("type"),active)
        p=at(cid)
        D.circle(dst,ink,p,5 if cid==selected else 3)
        if cid==selected:
            D.circle(dst,(243,252,255),p,10,2)
        if cid==scene.map.head:
            D.circle(dst,active,p,7,2)
