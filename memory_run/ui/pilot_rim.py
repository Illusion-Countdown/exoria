"""角色被近身时增加轮廓对比，复用同一帧的透明遮罩。"""
from functools import lru_cache

import pygame


@lru_cache(maxsize=48)
def _rim(frame):
    mask = pygame.mask.from_surface(frame, 120)
    stamp = mask.to_surface(setcolor=(196, 244, 255, 255), unsetcolor=(0, 0, 0, 0))
    surface = pygame.Surface((frame.get_width()+4, frame.get_height()+4), pygame.SRCALPHA)
    for point in ((0, 2), (2, 0), (4, 2), (2, 4)):
        surface.blit(stamp, point)
    surface.blit(stamp, (2, 2), special_flags=pygame.BLEND_RGBA_SUB)
    surface.set_alpha(175)
    return surface


def draw_rim(screen, frame, pos):
    screen.blit(_rim(frame), (pos[0]-2, pos[1]-2))
