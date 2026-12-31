"""Cold launch: title card, safety notice, signal convergence into the live menu."""
import math
import os
from pathlib import Path

import pygame

from memory_run.const import W, H, blit_text

NOTICE_AT = 10.0
SIGNAL_AT = NOTICE_AT + 9.0
BOOT_TOTAL = SIGNAL_AT + 3.7
TITLE_LINES = (
    "《转生成AI娘后，本以为终于摆脱了数据结构，",
    "结果睁开眼睛就是一堆野指针和循环引用，",
    "明明连人机验证都让我这个AI通过了，凭什么守门的还说我没有访问权限啊？！》",
)
TAGLINE = "~早知道就以管理员身份运行了！~"
SKIP_LABEL = "Enter  继续      Esc  跳过"
HOME_DIR = Path(__file__).resolve().parents[2] / "assets" / "menu" / "home"
LOGO_PATH = HOME_DIR / "logo_wordmark.png"
FILES = tuple(HOME_DIR.parent / "startup" / f"{key}.png" for key in ("brand","notice","sea"))
_frames = None


def reset_cache():
    global _frames
    _frames = None


def assets_ready():
    from . import title_scene
    return (os.environ.get("REAI_TITLE_STYLE", "scene").lower() != "terminal"
            and LOGO_PATH.is_file() and title_scene.new_assets_ready()
            and all(path.is_file() for path in FILES))


def prepare():
    global _frames
    if _frames is not None:
        return True
    try:
        _frames = tuple(pygame.transform.smoothscale(pygame.image.load(str(path)).convert(),
                                                     (W, H)) for path in FILES)
        return True
    except (pygame.error, OSError):
        return False


def next_stage(t):
    return next((end for end in (NOTICE_AT, SIGNAL_AT) if t < end), BOOT_TOTAL)


def _ease(x):
    x = min(1., max(0., x))
    return x*x*(3-2*x)


def _star(screen, x, y, r):
    pts = [(0,-1.65),(.18,-.23),(1,0),(.18,.23),(0,1.65),(-.18,.23),(-1,0),(-.18,-.23)]
    pygame.draw.polygon(screen, (255,251,226), [(x+a*r,y+b*r) for a,b in pts])


def _signals(screen, t):
    screen.blit(_frames[2], (0,0))
    progress = _ease((t-.16)/1.54)
    expand = _ease((t-1.38)/.38)
    mix = _ease((t-1.9)/1.25)
    for i in range(110):
        pygame.draw.circle(screen, (163,214,248), ((i*529.6)%W,(i*i*204.13-17*t)%H),
                           1+int(math.sin(i+t)>.45))
    for side, col in ((-1,(255,211,141)), (1,(115,234,255))):
        for branch in (-1,1,0):
            def pos(u):
                bend = math.sin(math.pi*min(1,max(0,(u-.23)/.52)))
                return (W/2+side*(1-u)*1333, H/2+side*(205*math.sin(math.tau*u)
                        +87*(1-u))+branch*147*bend)
            dim = tuple(int(c*(.35 if branch else .58)) for c in col)
            pygame.draw.aalines(screen, dim, False, [pos(i/160) for i in range(161)])
            for u in (.23,.46,.75):
                pygame.draw.circle(screen, col if progress >= u else dim, pos(u), 5 if branch else 11)
            for i in range(36):
                u = progress-i*.008
                if u <= 0:
                    break
                pygame.draw.line(screen, col, pos(u), pos(u-.009), max(1,int((3 if branch else 8)*(1-i/36))))
            _star(screen, *pos(progress), 7 if branch else 18)
    for i, col in enumerate(((183,144,89),(102,173,213),(214,217,219))):
        radius = (62+i*32+expand*127)*1.414
        angles = [.45*i+t*.27+math.pi*(j/2+.25) for j in range(4)]
        pygame.draw.aalines(screen, col, True, [(W/2+radius*math.cos(a), H/2+radius*math.sin(a)) for a in angles])
    if mix:
        from . import title_scene
        layer = pygame.Surface((W,H))
        title_scene.draw_title_scene(layer, t, "deepseek", (W//2,H//2))
        layer.set_alpha(round(255*mix))
        screen.blit(layer,(0,0))
    r = int((25+expand*88-mix*86)*(1-_ease((t-3.18)/.45)))
    if r > 0:
        x, y = W/2-501*mix, H/2-20*mix-204*math.sin(mix*math.pi)
        halo = pygame.Surface((6*r,6*r),pygame.SRCALPHA)
        for i in range(24,0,-1):
            pygame.draw.circle(halo,(111,220,255,int(190*(1-i/24)**2)),(3*r,3*r),max(1,i*r//8))
        screen.blit(halo,(x-3*r,y-3*r))
        _star(screen,x,y,r)


def draw(screen, t):
    if not prepare():
        return False
    if t >= SIGNAL_AT:
        _signals(screen, t-SIGNAL_AT)
    else:
        screen.blit(_frames[int(t >= NOTICE_AT)], (0,0))
        blit_text(screen, SKIP_LABEL, (W-60,H-48), 25, (93,110,135), anchor="midright")
    return True
