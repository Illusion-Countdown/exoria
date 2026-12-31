"""Layer-specific scenery and visual markers. Scene owns all gameplay."""
from functools import lru_cache
import pygame as pg
from .showcase import ROOT, sheet
from memory_run.const import W,H,dim,blit_text

KINDS = "start battle boss guardian event shop reward punishment".split()


@lru_cache(6)
def scenery(name, violet=False):
    try:
        src=pg.image.load(str(ROOT/(name+".png")))
    except (OSError,pg.error):
        return None
    image=pg.transform.smoothscale(src,(W,H)).convert()
    image.fill((214,136,245) if violet else (201,210,227),special_flags=pg.BLEND_RGB_MULT)
    if violet:
        image.fill((20,1,18),special_flags=pg.BLEND_RGB_ADD)
    shade=pg.Surface((W,H),pg.SRCALPHA)
    for y in range(H):
        edge=max(0,1-min(y,H-y)/240)
        pg.draw.line(shade,(3,9,21,int(188*edge)),(0,y),(W,y))
    image.blit(shade,(0,0))
    return image


@lru_cache(160)
def glyph(kind,size):
    atlas=sheet("route_icons")
    if atlas is None or kind not in KINDS:
        return None
    row,col=divmod(KINDS.index(kind),4)
    w,h=atlas.get_size()
    rect=(round(w*col/4)+2,round(h*row/2)+2,w//4-4,h//2-4)
    return pg.transform.smoothscale(atlas.subsurface(rect),(size,size))


def icon(dst,kind,x,y,r,color,width=2):
    img=glyph(kind,max(26,round(r*1.84)))
    if img:
        dst.blit(img,img.get_rect(center=(x,y)),special_flags=pg.BLEND_RGB_ADD)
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
