"""Printed traces for the tactical plane. Render once into Renderer.bg."""
import pygame


def etch(dst):
    w, h = dst.get_size()
    # A cold pool of light, with violet falloff near the I/O banks.
    wash = pygame.Surface((192, 108))
    for r in range(105, 0, -1):
        f = (1-r/106)**1.35
        pygame.draw.circle(wash, (int(5*f), int(26*f), int(38*f)), (96, 48), r)
    edge = pygame.Surface(wash.get_size())
    for x, y in ((0, 24), (192, 72)):
        for r in range(56, 0, -1):
            f = (1-r/56)**1.6
            pygame.draw.circle(edge, (int(32*f), int(23*f), int(60*f)), (x, y), r)
    wash.blit(edge, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    dst.blit(pygame.transform.smoothscale(wash, (w, h)), (0,0), special_flags=pygame.BLEND_RGB_ADD)
    # Avoid a hard edge at the midline. Each bank routes to its own vias.
    for sx in (1, -1):
        for sy in (1, -1):
            def xy(u, v):
                return (u if sx == 1 else w-u, v if sy == 1 else h-v)

            for bank in range(3):
                for i in range(7):
                    y = 130 + 213*bank + i*15
                    x = 382 - 100*bank + i*13
                    end = x+180+(i*41+bank*31)%136
                    ink = (21, 49, 66) if i%3 else (26, 66, 84)
                    path = [xy(0,y), xy(x,y), xy(x+90,y-90), xy(end,y-90)]
                    pygame.draw.lines(dst, ink, False, path, 2)
                    pygame.draw.circle(dst, ink, path[-1], 6, 2)
                for i in range(12):
                    x = 44 + i*17
                    pygame.draw.line(dst, (26, 58, 77), xy(x,y+26), xy(x+10,y+16), 4)
            for i in range(8):
                x = 720 + 26*i
                y = 116 + (i%4)*21
                path = [xy(x,0), xy(x,y), xy(x+86,y+86), xy(x+86,y+132)]
                pygame.draw.lines(dst, (21, 47, 64), False, path, 2)
                pygame.draw.circle(dst, (25, 61, 79), path[-1], 5)
            # Recessed rails at the two sides.
            for x in (12, 31):
                pygame.draw.line(dst, (23, 56, 75), xy(x,0), xy(x,h//2), 3)
            for i in range(18):
                y = 28+i*39
                pygame.draw.line(dst, (25, 90, 112) if i%4 else (43, 134, 148),
                                 xy(21,y), xy(21,y+22), 6)

