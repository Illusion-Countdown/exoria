"""Static portraits shared by the event and shop stages."""
from functools import lru_cache
from pathlib import Path

import pygame

_ASSETS = Path(__file__).resolve().parents[2] / "assets"
_FILES = {
    "死循环信使": "mob_loop_runner.png",
    "变量 i": "mob_var_i.png",
    "双锁门兄弟": "mob_deadlock_twins.png",
    "双环精": "mob_cycler.png",
    "图尔": "npc_turing.png",
    "孤儿封包": "mob_orphan_packet.png",
    "巴菲": "shop_bafei.png",
    "哈希": "shop_hash.png",
    "桑德": "npc_sand.png",
    "思奈普": "npc_snap.png",
    "Qwen": "ai_qwen.png",
    "布隆": "npc_bloom.png",
    "阿帕": "npc_apa.png",
    "黄仁勋": "npc_jensen.png",
    "迪巴格": "npc_dibage.png",
    "MiniMax": "ai_minimax.png",
    "Grok": "ai_grok.png",
    "达里奥": "npc_dario.png",
    "皮查伊": "npc_pichai.png",
    "奥特曼": "npc_altman.png",
    "GLM": "ai_glm.png",
    "GPT": "ai_gpt.png",
}


@lru_cache(maxsize=48)
def _fit(path, width, height):
    try:
        src = pygame.image.load(str(path)).convert_alpha()
    except (OSError, pygame.error):
        return None
    if path.name in ("shop_bafei.png","shop_hash.png"):
        from .showcase import sheet
        duo=sheet("merchants")
        if duo:
            w,h=duo.get_size()
            side=path.name=="shop_hash.png"
            src=pygame.Surface((w,h),pygame.SRCALPHA)
            # The two silhouettes have offset bounds at the tray and skirt.
            mid=round(h*.43)
            for y,hh,cut in ((0,mid,round(w*.48)),(mid,h-mid,round(w*.533))):
                area=pygame.Rect(cut if side else 0,y,w-cut if side else cut,hh)
                src.blit(duo,area,area)
    crew = ("npc_sand.png", "npc_snap.png", "npc_apa.png")
    if path.name in crew:
        from .showcase import sheet
        trio = sheet("craft")
        if trio:
            width_px = trio.get_width() // 3
            src = trio.subsurface((crew.index(path.name)*width_px, 0,
                                   width_px, trio.get_height()))
    area = src.get_bounding_rect(min_alpha=12)
    if not area:
        return None
    rect = area.fit((0, 0, width, height))
    return pygame.transform.smoothscale(src.subsurface(area), rect.size)


# Grok carries an axe above her crown. Allow extra headroom on the shared baseline.
_HEIGHT = {"Qwen": 0.94, "GLM": 0.98, "GPT": 1.0, "Grok": 1.08, "MiniMax": 0.89}


def draw(screen, name, stage, active=True, portrait_top=None, counter=False):
    """Return False when the caller should use its original fallback."""
    ghost = name == "Gemini 残影"
    if ghost:
        base = _ASSETS / "enemies" / "v09" / "twin_cat"
        paths = [base / "flash.png", base / "pro.png"]
    elif name in _FILES:
        paths = [_ASSETS / "npcs" / _FILES[name]]
    else:
        return False
    width = stage.w // len(paths)
    close = portrait_top is not None and not ghost and not paths[0].name.startswith("mob_")
    if close:
        width = 1800
        if name == "布隆":
            # The owl is nearly square. Keep its wings outside the choice column.
            width = 690 if stage.centerx > 2100 else 970
    height = round(stage.h * _HEIGHT.get(name, 1.0))
    if close:
        height = round(1640 * _HEIGHT.get(name,1.0))
    if counter:
        width, height = stage.w, stage.h * 2
    images = [_fit(path, width, height) for path in paths]
    if any(img is None for img in images):
        return False
    for i, img in enumerate(images):
        if ghost or not active:
            img = img.copy()
            if ghost:
                img.set_alpha(180)
            if not active:
                img.fill((160, 170, 185, 255), special_flags=pygame.BLEND_RGBA_MULT)
        center = (stage.x + i * width + width // 2, stage.centery)
        rect = img.get_rect(center=center)
        if name in _HEIGHT:
            rect.bottom = stage.bottom
        if close:
            rect.midtop = (stage.centerx, portrait_top)
            if name == "布隆":
                rect.centery = stage.centery
            elif name == "Grok":
                rect.y = max(110, portrait_top - 135)
        screen.blit(img, rect)
    return True
