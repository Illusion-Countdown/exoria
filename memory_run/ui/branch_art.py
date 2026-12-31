"""Layer-specific scenery and visual markers. Scene owns all gameplay."""
from functools import lru_cache
import pygame as pg
from .showcase import ROOT, sheet
from memory_run.const import W,H,dim,blit_text

KINDS = "start battle boss guardian event shop reward punishment".split()


@lru_cache(6)
def scenery(name, violet=False):
    if name == "branches":
        name = "application_bus" if violet else "runtime_bus"
    try:
        src=pg.image.load(str(ROOT/(name+".png")))
    except (OSError,pg.error):
        return None
    image=pg.transform.smoothscale(src,(W,H)).convert()
    shade=pg.Surface((W,H),pg.SRCALPHA)
    for y in range(H):
        edge=max(0,1-min(y,H-y)/240)
        pg.draw.line(shade,(3,9,21,int(188*edge)),(0,y),(W,y))
    image.blit(shade,(0,0))
    return image


@lru_cache(160)
def glyph(kind, size):
    """Vector stamps on a 96-unit grid. Same silhouette in legend and world."""
    if kind not in KINDS:
        return None
    img = pg.Surface((96, 96), pg.SRCALPHA)
    draw = pg.draw
    ink = [(71,230,255), (255,85,92), (255,59,159), (255,187,64),
           (82,175,255), (255,159,54), (55,241,172), (204,101,255)][KINDS.index(kind)]
    dark = (5,15,33)
    light = tuple(180+v//4 for v in ink)

    def path(points, color=ink, weight=6):
        draw.lines(img, color, False, points, weight)

    def face(points, color=ink):
        draw.polygon(img, color, points)

    if kind == "start":  # cursor / dispatch
        face([(13,14),(87,43),(56,54),(41,84)])
        face([(13,14),(87,43),(56,54)], light)
        path([(22,23),(55,54)], dark, 4)
    elif kind == "battle":  # hostile process
        for x in (8,78):
            draw.rect(img, ink, (x,37,10,27), border_radius=3)
        face([(21,33),(34,20),(62,20),(75,33),(75,64),(60,77),(36,77),(21,64)])
        face([(24,36),(48,43),(72,36),(66,56),(30,56)],dark)
        path([(32,44),(41,48)],light)
        path([(55,48),(64,44)],light)
        path([(42,66),(54,66)],dark,5)
    elif kind == "boss":  # invasive core and split bus
        for f in (1,-1):
            path([(48+38*f,15),(48+31*f,40),(48+18*f,51)],ink,10)
            path([(48+38*f,71),(48+34*f,57),(48+21*f,51)],ink,7)
        face([(48,14),(73,48),(48,84),(23,48)])
        draw.circle(img,dark,(48,48),15)
        draw.circle(img,light,(48,48),8)
    elif kind == "guardian":
        face([(48,6),(83,21),(78,60),(48,88),(18,60),(13,21)])
        face([(48,15),(74,26),(69,56),(48,77),(27,56),(22,26)],dark)
        draw.circle(img,light,(48,40),11)
        draw.rect(img,ink,(43,45,11,17))
    elif kind == "event":  # live shell
        draw.rect(img,ink,(9,17,78,62),6,9)
        path([(12,31),(83,31)],ink,4)
        path([(26,42),(39,54),(26,66)],light,7)
        path([(48,64),(69,64)],light)
    elif kind == "shop":  # chip dispenser
        draw.rect(img,ink,(17,12,62,71),6,7)
        for x in (29,45,61):
            draw.rect(img,light,(x,24,8,19))
        path([(14,51),(82,51)],ink)
        draw.rect(img,light,(33,62,30,9),border_radius=3)
    elif kind == "reward":
        face([(48,7),(87,28),(48,49),(9,28)],light)
        face([(10,36),(44,55),(44,89),(10,69)],ink)
        face([(86,36),(52,55),(52,89),(86,69)],dim(ink,.72))
        path([(37,28),(59,28)],dark)
        path([(48,19),(48,37)],dark)
    else:  # checksum fault
        path([(14,40),(32,11),(64,11),(80,37)],ink,7)
        path([(81,53),(65,83),(33,83),(16,57)],ink,7)
        face([(51,19),(26,53),(45,53),(37,78),(70,39),(51,39)],light)
        path([(6,46),(26,46)],ink,5)
        path([(69,46),(90,46)],ink,5)
    return pg.transform.smoothscale(img,(size,size))


def icon(dst,kind,x,y,r,color,width=2):
    img = glyph(kind,max(18,round(r*1.84)))
    if img:
        dst.blit(img,img.get_rect(center=(x,y)))
    else:
        from .redesign import draw_type_icon
        draw_type_icon(dst,kind,x,y,r,color,width)


def header(dst,x,y,w,col):
    for side,sign in ((x+25,1),(x+w-25,-1)):
        pg.draw.line(dst,dim(col,.55),(side,y+3),(side+sign*68,y+3),3)
    pg.draw.line(dst,dim(col,.28),(x+32,y+161),(x+w-32,y+161),1)


def route_bar(dst,scene):
    color=scene._theme["primary"]
    box=pg.Rect(850,104,860,44)
    pg.draw.rect(dst,(6,19,35),box,border_radius=18)
    total=len(scene.map.commits)
    done=len(scene.map.cleared)
    blit_text(dst,"已通过  %02d / %02d"%(done,total),(box.left+28,126),18,color,bold=True,anchor="midleft")
    step=464/max(1,total)
    for i in range(total):
        pg.draw.rect(dst,color if i<done else (43,69,92),(box.x+197+i*step,121,max(2,step-3),10),border_radius=2)
    blit_text(dst,"可达分支  %02d"%len(scene.map.reachable()),(box.right-28,126),18,(220,243,255),anchor="midright")


@lru_cache(4)
def district(index):
    atlas=sheet("networks" if index>=4 else "districts")
    if atlas is None:
        return None
    w,h=atlas.get_width()//2,atlas.get_height()//2
    y,x=divmod(index%4,2)
    frame=atlas.subsurface((x*w+3,y*h+3,w-6,h-6))
    image=pg.transform.smoothscale(frame,(W,H)).convert()
    if index in (2,3):
        shade=pg.Surface((W,H),pg.SRCALPHA)
        for i in range(H):
            opacity=180 if index==2 else 125
            pg.draw.line(shade,(3,8,20,round(opacity*min(1,1.5-i/H))),(0,i),(W,i))
        image.blit(shade,(0,0))
    return image

_GROUPS = {
    4: "RETRY_THIRTEEN LOOP_I_NO_GF CYCLER_MUTUAL RECURSION_DIG EXPIRED_ROLLBACK LAST_STACK_FRAME L2_SESSION_EXPIRED L2_AUDIT_LOG L2_CONTRACT_ARCHIVE L2_WEBHOOK_LOOP",
    5: "LAST_FREE_CELL ECNU_RB_TREE PAGE_FAULT GC_EVE ORPHAN_RETURN L2_KEEPALIVE_POOL L2_SERVICE_DISCOVERY L2_CANARY_RELEASE",
    6: "RACE_WINDOW MINIMAX_TRADE GROK_CHALLENGE L2_GROK_SABOTAGE L2_MINIMAX_STUDIO ROOT_CLOCK_TOWER L2_TRAFFIC_MIRROR",
    7: "HOT_SWAP PLUGIN_EXPANSION DIBAGE_CLUE_L1 UNSIGNED_PATCH L2_SKYPORT_CRANES L2_FORGE_OVERCLOCK L2_ZERO_DOWNTIME",
    1: "CACHE_AVALANCHE LOH_PINNED L2_POPUP_STORM L2_CIRCUIT_BREAKER L2_RATE_LIMITER"
}
_SETS = {"EV_"+key: n for n, keys in _GROUPS.items() for key in keys.split()}


def setting(content, alarm):
    return _SETS.get((content or {}).get("id"), int(alarm))


@lru_cache(8)
def vignette(kind):
    atlas=sheet("sectors")
    if atlas is None or kind not in KINDS:
        return None
    row,col=divmod(KINDS.index(kind),2)
    w,h=atlas.get_width()//2, atlas.get_height()//4
    frame=atlas.subsurface((col*w+4,row*h+4,w-8,h-8))
    image=pg.transform.smoothscale(frame,(548,210)).convert()
    tint=pg.Surface(image.get_size(),pg.SRCALPHA)
    for i in range(210):
        pg.draw.line(tint,(5,14,26,int(225-135*min(1,i/44,(209-i)/50))),(0,i),(548,i))
    image.blit(tint,(0,0))
    return image
