# -*- coding: utf-8 -*-
"""战斗 HUD：终端风格。

- 顶部只保留区域/房间、计时、进度、HP/WORK/QUAL/REF
- 左侧是内存网格（形态不变，只换外框与文字）
- 右侧是卡牌详情/提示浮窗
- 用牌时左上角浮现牌面；大字用像素字
"""
from .render_deps import *
from .flight_deck import plate, ICE, HONEY
from memory_run.ui import theme as T
from memory_run.content import TUTORIAL_COUNT, RUN_ROOMS
from memory_run.ui import card_art
from memory_run.ui import application_ui
from memory_run.ui import refstorm_ui
from memory_run.ui import final_boss_ui
from memory_run.ui import twin_cat_art
from memory_run.ui import objective_ui
from memory_run.ui import mutator_ui
from memory_run.content.card_defs import (
    card_effective_work, card_effective_uses, card_effective_desc,
)


def used_work_cells(work_used, cells):
    """把工作内存占用换算成格子数；只要还有未恢复的点就至少占 1 格。"""
    cells = max(1, int(cells))
    try:
        used = math.ceil(max(0.0, float(work_used)) - 1e-9)
    except (TypeError, ValueError):
        used = 0
    return max(0, min(cells, int(used)))


def draw_work_cells(dst, x, y, w, h, work_used, cells, gap=2):
    """1 点 = 1 格：已用/恢复中的工作内存用琥珀色，剩余可用格用青色。"""
    cells = max(1, int(cells))
    used = used_work_cells(work_used, cells)
    cw = max(1.0, (w - gap * (cells - 1)) / float(cells))
    for i in range(cells):
        bx = int(round(x + i * (cw + gap)))
        col = T.UI_AMBER if i < used else T.UI_CYAN
        pygame.draw.rect(dst, col, (bx, int(y), max(1, int(round(cw))), int(h)))
    return used


def _wrap_t(s, size, maxw):
    """按 T.txt 的实际像素宽度换行（theme.txt 内部会放大字号）。"""
    lines, cur = [], ""
    for ch in str(s):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        test = cur + ch
        if T.txt_w(test, size) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


class HudMixin:
    def draw_ui(self, screen, b, mouse):
        # #346：屏幕最外缘画质暗角、极其猫安全区/引力表现；HUD 随后绘制，
        # 保持清晰，且不遮挡战场中央弹幕。
        twin_cat_art.draw_screen_fx(
            screen, b, float(getattr(self, "t", 0.0) or 0.0),
            getattr(self, "cam_offset", (0, 0)))
        self.draw_top(screen, b, mouse)
        objective_ui.draw_hud(screen, b)
        mutator_ui.draw_hud(screen, b)
        final_boss_ui.draw_hud(screen, b)
        trial = getattr(b,"special_trial",None)
        if not trial:
            self.draw_memory(screen, b)
            self.draw_status(screen, b)
        else:
            self._left_hud_end = 164
        self.draw_hand(screen, b, mouse)
        self.draw_claude_ui(screen, b, mouse)
        if not trial or (b.toast_t > 0 and b.toast_msg != b.room.get("hint")):
            self.draw_hint(screen, b, mouse)
        self.draw_last_cast(screen, b)
        self.draw_banner(screen, b)
        # 低血量危险心跳边晕（<= 30% HP 时柔和红边脉冲提示，复用表面零分配）
        if b.state == "playing" and b.max_hp > 0 and (b.hp / float(b.max_hp)) <= 0.30:
            danger = 1.0 - max(0.0, b.hp / float(b.max_hp)) / 0.30
            pulse = 0.45 + 0.55 * abs(math.sin(float(getattr(self, "t", 0.0) or 0.0) * 4.2))
            alpha = int(clamp(28 + 56 * danger * pulse, 18, 88))
            band = 24
            top_s = getattr(self, "_hud_danger_top", None)
            if top_s is None:
                top_s = pygame.Surface((W, band))
                top_s.fill((220, 42, 56))
                self._hud_danger_top = top_s
            side_s = getattr(self, "_hud_danger_side", None)
            if side_s is None:
                side_s = pygame.Surface((band, H - band * 2))
                side_s.fill((220, 42, 56))
                self._hud_danger_side = side_s
            top_s.set_alpha(alpha)
            side_s.set_alpha(alpha)
            screen.blit(top_s, (0, 0))
            screen.blit(top_s, (0, H - band))
            screen.blit(side_s, (0, band))
            screen.blit(side_s, (W - band, band))
        if getattr(self, "tutorial_tip", ""):
            from . import rich_text
            tip = str(self.tutorial_tip)
            tw = min(1480, max(620, int(text_w(tip, 19, bold=True)) + 76))
            tr = pygame.Rect(W // 2 - tw // 2, 110, tw, 52)
            T.panel_block(screen, tr, (7, 20, 34, 238), T.UI_CYAN)
            pygame.draw.rect(screen, T.UI_CYAN, (tr.x + 2, tr.y + 8, 5, tr.h - 16), border_radius=2)
            line_w = int(text_w(tip, 19, bold=True))
            rich_text.draw_rich_line(
                screen, tip, (tr.centerx - line_w // 2, tr.centery - 12),
                19, T.UI_WHITE, bold=False, accent=T.UI_CYAN, shadow=1,
            )
        elif not trial and getattr(self, "rookie_guide", False) and b.state == "playing" and b.time < 24.0:
            gr = pygame.Rect(41, self._left_hud_end, 396, 158)
            if gr.bottom > 1130:
                return
            T.panel_block(screen, gr, (8, 16, 26, 206), T.UI_CYAN)
            T.txt_px(screen, "> QUICK_START", (gr.x + 16, gr.y + 12), 11, T.UI_CYAN, mono=True)
            tips = [
                "① 左键划过青色连线：剪断引用触发 GC",
                "② 右键 WRITE 补伤 · 1-5/滚轮选牌",
                "③ E 冲刺躲弹 · 中键慢放 · H 看手册",
            ]
            for i, line in enumerate(tips):
                blit_text(screen, line, (gr.x + 16, gr.y + 44 + i * 34), 15, T.UI_WHITE)

    # ------------------------------------------------------------ 顶部

    def draw_top(self, screen, b, mouse=None):
        accent = HONEY if getattr(b.run,"girl_id",None)=="claude" else ICE
        screen.blit(plate(512,125,accent),(26,4))
        screen.blit(plate(482,138,accent),(2051,4))
        r = b.room
        zone = b.run.zone_name
        layer = getattr(b, "expedition_layer", None)
        label = "> ZONE.%02d" % max(1, b.run.zone)
        if layer and b.run.zone == 0:
            label = "> LAYER.%02d" % layer
            zone = "运行时层" if layer == 1 else "应用层"
        T.txt_px(screen, label, (45, 7), 10,
                 T.UI_AMBER_L, mono=True)
        T.txt(screen, zone, (45, 32), 18, accent, bloom=0.3)
        caption = (final_boss_ui.phase_caption(b)
                   if final_boss_ui.is_final(b)
                   else f"{r['code']} · {r['title']}")
        caption_size = 11
        while caption_size>8 and T.px_surface(caption,caption_size).get_width()>476:
            caption_size -= 1
        if T.px_surface(caption,caption_size).get_width()>476:
            caption = caption[:28]+"…"
        T.txt(screen, caption, (45, 83), caption_size, (190,217,233))

        # 顶部中央统一简洁战术条：计时 + WAVE + P1 标记（去掉冗余的 STEP 01/37，与目标条不撞车）
        if not getattr(b,"special_trial",None):
            mm = int(b.time // 60)
            ss = int(b.time % 60)
            has_obj = objective_ui.state_of(b) is not None
            cx_mid = (W // 2 + 124) if has_obj else (W // 2)
            screen.blit(plate(485,95,accent),(cx_mid-206,5))
            T.txt(screen, f"{mm:02d}:{ss:02d}", (cx_mid - 108, 48), 30,
                  T.UI_AMBER_H, mono=True, bloom=0.35, anchor="center")

            # 波次与标记紧邻计时右侧，合并为一个轻盈整体
            wave_total = b.wave_index + len(b.extra_waves)
            if b.wave_wait > 0:
                wtxt = "WAVE %d/%d · %.1fs" % (
                    b.wave_index + 1, max(wave_total, 1), b.wave_wait)
                wcol = T.UI_AMBER
            else:
                wtxt = "WAVE %d/%d" % (b.wave_index, max(wave_total, 1))
                wcol = T.UI_AMBER_M
            sep_s = pygame.Surface((2, 42), pygame.SRCALPHA)
            sep_s.fill((160, 138, 96, 86))
            screen.blit(sep_s, (cx_mid - 26, 26))
            T.txt_px(screen, wtxt, (cx_mid - 4, 34), 13, wcol, mono=True, anchor="midleft")
            marked = sum(1 for n in b.graph.hostiles()
                         if n.data.get("marked"))
            if marked:
                T.txt_px(screen, "BOSS P1 标记 ×%d" % marked,
                         (cx_mid - 4, 66), 12, GOLD, mono=False, bloom=0.30, anchor="midleft")
            elif b.erase_streak:
                T.txt_px(screen, f"CASCADE ×{b.erase_streak}",
                         (cx_mid - 4, 66), 12, T.UI_GREEN, mono=True, anchor="midleft")

        # 右上：去重后只保留 HP / QUAL / REF（WORK 已在左侧 MEMORY_GRID 实时展示，不再重复）
        q = b.quality()
        qcol = T.UI_GREEN if q >= 75 else (T.UI_AMBER if q >= 50 else T.UI_RED)
        hp_col = T.UI_RED if b.hp < b.max_hp * 0.35 else (255, 120, 74)
        crash_active = float(getattr(b, "crash_t", 0.0) or 0.0) >= 0.8
        if crash_active:
            crash_pulse = 0.5 + 0.5 * math.sin(
                float(getattr(b, "time", 0.0) or 0.0) * 11.0)
            crash_col = mix(T.UI_RED, (255, 232, 212),
                            0.12 + 0.48 * crash_pulse)
            hp_col = qcol = crash_col
        rows = (
            ("HP", b.hp / max(1, b.max_hp), f"{int(b.hp)}/{int(b.max_hp)}", hp_col, 12),
            ("QUAL", q / 100.0, f"{int(q)}%", qcol, 10),
        )
        for i, (label, frac, val, col, segs) in enumerate(rows):
            y = 14 + i * 42
            T.txt_px(screen, label, (2083, y + 2), 13, T.UI_AMBER_L, mono=True)
            T.seg_bar(screen, 2170, y, 224, frac, col, segs=segs, h=14)
            T.txt(screen, val, (2515, y), 13, T.UI_WHITE, mono=True,
                  anchor="topright")
        twin_cat_art.draw_quality_link(screen, b, 2170, 56, 224, 14, q)
        if crash_active:
            twin_cat_art.draw_crash_bar_fx(
                screen, b, ((2170, 14, 224, 14), (2170, 56, 224, 14)))
        # 顶部可点击的暂停按钮（半透明精致玻璃风格，与全局统一）
        pr = pygame.Rect(1914, 18, 128, 46)
        self.pause_rect = pr
        hov = mouse is not None and pr.collidepoint(mouse)
        ps = pygame.Surface((pr.w, pr.h), pygame.SRCALPHA)
        pygame.draw.rect(ps, (28, 34, 44, 210) if hov else (10, 15, 22, 148),
                         ps.get_rect(), border_radius=12)
        pygame.draw.rect(ps, (T.UI_AMBER if hov else T.UI_AMBER_L) + (210 if hov else 120,),
                         ps.get_rect(), 2 if hov else 1, border_radius=12)
        screen.blit(ps, pr.topleft)
        ix, iy = pr.x + 20, pr.centery - 8
        pygame.draw.rect(screen, T.UI_WHITE if hov else T.UI_AMBER, (ix, iy, 4, 16), border_radius=1)
        pygame.draw.rect(screen, T.UI_WHITE if hov else T.UI_AMBER, (ix + 9, iy, 4, 16), border_radius=1)
        blit_text(screen, "暂停", (pr.x + 48, pr.centery), 16,
                  T.UI_WHITE if hov else T.UI_AMBER_H, bold=True, anchor="midleft")
        from memory_run.run.runstate import REF_MAX
        ref_count = int(getattr(b.run, "refs", 0) or 0)
        ref_slots = max(REF_MAX, ref_count)
        ref_label_col = T.UI_AMBER_L if ref_count > 0 else RED
        T.txt_px(screen, "REF", (2083, 100), 13, ref_label_col, mono=True)
        for i in range(ref_slots):
            cx = 2195 + i * 29
            on = i < ref_count
            if on:
                pygame.draw.rect(screen, T.UI_AMBER, (cx - 7, 98, 14, 16), border_radius=2)
            else:
                pygame.draw.rect(screen, T.UI_AMBER_X, (cx - 7, 98, 14, 16), border_radius=2)
                pygame.draw.rect(screen, ref_label_col, (cx - 7, 98, 14, 16), 1, border_radius=2)
        ref_hint = "免死就绪" if ref_count > 0 else "无免死"
        T.txt(screen, ref_hint, (2195 + ref_slots * 29 + 6, 98), 12,
              T.UI_AMBER_H if ref_count > 0 else RED, mono=False)
        if getattr(b, "active_merge_tags", None):
            mtxt = "MERGE · " + " / ".join(b.active_merge_tags[:2])
            T.txt(screen, mtxt, (2515, 130), 12,
                  GOLD, mono=False, anchor="topright")

        # Boss 血条
        boss = next((n for n in b.graph.nodes
                     if n.alive and n.data.get("boss")), None)
        if boss:
            bw = 896
            bx = W // 2 - bw // 2
            if boss.data.get("boss") == "twin_cat":
                twin_cat_art.draw_hud(screen, b, bx, bw)
            else:
                T.txt(screen, boss.name, (bx, 165), 13, T.UI_AMBER_M, mono=True)
                T.seg_bar(screen, bx, 189, bw,
                          clamp(boss.hp / max(1, boss.max_hp), 0, 1),
                          MAGENTA, segs=24, h=9)
                if boss.data.get("boss") == "gc" and boss.data.get("invuln"):
                    label = "IMMUNE · 拆掉三根塔架"
                else:
                    label = f"{int(boss.hp)}/{int(boss.max_hp)}"
                T.txt(screen, label, (bx + bw, 165), 13, T.UI_WHITE, mono=True,
                      anchor="topright")
                if final_boss_ui.is_final_boss(b, boss):
                    final_boss_ui.draw_boss_bar(screen, b, boss, bx, bw)
                else:
                    refstorm_ui.draw_hud(screen, b, bx, bw, boss=boss)
        application_ui.draw_contract_hud(screen, b)

    # ------------------------------------------------------------ 左侧内存块

    def draw_memory(self, screen, b):
        x, y, w, h = 41, 201, 351, 391
        accent = HONEY if getattr(b.run,"girl_id",None)=="claude" else ICE
        screen.blit(plate(w,h,accent),(x,y))
        grid = b.deck.grid
        T.txt(screen,"内存矩阵", (x+18,y+22),11,accent,bold=True,anchor="midleft")
        T.txt(screen,f"{grid.w}×{grid.h}",(x+128,y+22),10,T.UI_WHITE,anchor="midleft")
        T.txt(screen,f"{len(grid.owner)} / {grid.w*grid.h}",(x+w-18,y+22),11,
              T.UI_WHITE, mono=True,anchor="midright")
        self.mini_grid(screen, pygame.Rect(x + 19, y + 45, w - 39, 189),
                       b.deck.grid, b.work_used)
        free = max(1, b.work_cap() if hasattr(b, "work_cap") else b.deck.grid.free_count())
        used_w = max(0.0, float(getattr(b, "work_used", 0.0) or 0.0))
        avail_w = max(0, min(free, int(math.floor(free - used_w + 1e-6))))
        work_bonus = int(getattr(b.run, "max_work_bonus", 0) or 0)
        work_label = f"WORK {avail_w}/{free}"
        if work_bonus > 0:
            work_label += f" (+{work_bonus})"
        if b.recharge_t > 0:
            work_label += " ×4"
        T.txt(screen, work_label, (x + 19, y + 248), 11,
              T.UI_CYAN, mono=True)
        # 工作内存恢复速率：0.25/s（回充时 1.00/s），让新数值变化一眼可见。
        scale = 4.0 if b.recharge_t > 0 else 1.0
        rate = scale / max(0.01, b.work_regen)
        T.txt(screen, f"+{rate:.2f}/s", (x + w - 19, y + 248), 10,
              T.UI_CYAN, mono=True, anchor="topright")
        # 工作内存条保持 STATUS 同款 10 段进度条；另外 5×5 网格的空闲格
        # 会用琥珀色额外标出已使用/恢复中的工作内存（1 点 = 1 格）。
        T.seg_bar(screen, x + 19, y + 279, w - 39,
                  clamp(1.0 - used_w / float(free), 0.0, 1.0),
                  T.UI_CYAN, segs=10, h=9)
        limit = int(getattr(b, "hand_limit", 3) or 3)
        for i, (label, value) in enumerate((("牌堆", len(b.pile)), ("回收", b.returned),
                                            ("已用", len(b.used)), ("手牌", f"{b.hand.total()}/{limit}"))):
            cx = x + 54 + i*80
            pygame.draw.rect(screen,(16,37,55),(cx-37,y+296,74,56),border_radius=7)
            T.txt(screen, label, (cx, y+309), 9, (166,201,222), anchor="center")
            T.txt(screen, str(value), (cx, y+336), 12, T.UI_WHITE, mono=True, anchor="center")
        if b.run.modules:
            names = " ".join(m["name"] for m in b.run.modules[-3:])
            T.txt(screen, names, (x + 19, y + 361), 13, T.UI_AMBER_L)

    # ------------------------------------------------------------ 状态 / buff

    def _status_rows(self, b):
        """返回 (图标 key, 文本, 剩余秒, 总秒, 颜色)。只读战斗状态。"""
        rows = []
        if b.player_shield > 0:
            rows.append(("SHIELD", "契约壁垒 %d" % int(round(b.player_shield)),
                         b.player_shield_t, 6.0, BLUE))
        if int(getattr(b, "overclock_stacks", 0) or 0) > 0:
            oc = int(b.overclock_stacks)
            rows.append(("STRIKE", "超频 %d/8 (+%d%%伤/+%d%%暴)" % (oc, oc * 12, oc * 4),
                         float(getattr(b, "overclock_t", 0.0)), 7.0, AMBER))
        if hasattr(b, "rogue_card_mult") and b.rogue_card_mult() >= 1.10:
            rows.append(("COMPRESS", "协议增幅 ×%.2f" % b.rogue_card_mult(),
                         1.0, 1.0, GOLD))
        if float(getattr(b, "mutator_dmg_mult", 1.0) or 1.0) > 1.05:
            rows.append(("OVERDRIVE", "算力裂隙 ×%.1f" % float(b.mutator_dmg_mult),
                         1.0, 1.0, MAGENTA))
        if float(getattr(b, "multicast_t", 0.0) or 0.0) > 0:
            rows.append(("MULTICAST", "并行分叉 x3",
                         float(b.multicast_t), 6.0, AMBER))
        if float(getattr(b, "cascade_echo_t", 0.0) or 0.0) > 0:
            rows.append(("CASCADE_ECHO", "级联共振",
                         float(b.cascade_echo_t), 8.0, TEAL))
        if float(getattr(b, "bitcrush_t", 0.0) or 0.0) > 0:
            rows.append(("BITCRUSH", "低码率 +%d%%" % int(round(getattr(b, "bitcrush_bonus", 0.25) * 100)),
                         float(b.bitcrush_t), 6.0, GOLD))
        if int(getattr(b, "gc_next_discount", 0) or 0) > 0:
            rows.append(("CUT", "下张断链 -1 费", 1.0, 1.0, CYAN))
        if b.regen_t > 0:
            rows.append(("REGEN", "缓冲回流 %d/s" % int(round(b.regen_rate)),
                         b.regen_t, 5.0, TEAL))
        if b.compress_t > 0:
            rows.append(("COMPRESS", "管线超频 +%d%%" %
                         (45 if b.compress_up else 35),
                         b.compress_t, 8.0, RED))
        if b.recharge_t > 0:
            rows.append(("RECHARGE", "并行回充 x%.0f" % getattr(b, "recharge_mult", 4.0),
                         b.recharge_t, 6.0, CYAN))
        if b.timestop_t > 0:
            rows.append(("TIMESTOP", "时钟冻结",
                         b.timestop_t, 3.5, MAGENTA))
        return rows

    def draw_status(self, screen, b):
        rows = self._status_rows(b)
        x, y, w = 41, 604, 351
        if (getattr(b, "mutator_state", None) and
                str((getattr(b, "objective_state", None) or {}).get("mode", "ANNIHILATE")).upper() != "ANNIHILATE"):
            y += 66
        self._left_hud_end = y
        if not rows:
            return
        row_h = 46
        h = 34 + row_h * len(rows) + 8
        self._left_hud_end = y+h+12
        screen.blit(plate(w,h,ICE),(x,y))
        T.txt_px(screen, "状态  /  STATUS", (x + 19, y + 7), 10, ICE,
                 mono=True)
        for i, (key, label, remain, total, col) in enumerate(rows):
            ry = y + 36 + i * row_h
            card_art.draw_emblem(screen, key, x + 37, ry + 16, 28, col)
            T.txt(screen, label, (x + 57, ry + 1), 10, T.UI_WHITE)
            duration = "待用" if key=="CUT" else f"{max(0.0, remain):.1f}s"
            T.txt(screen, duration, (x + w - 19, ry + 4),
                  11, T.UI_AMBER_L, mono=True, anchor="topright")
            T.seg_bar(screen, x + 57, ry + 30, w - 76,
                      clamp(remain / max(0.01, total), 0.0, 1.0),
                      col, segs=8, h=6)

    def mini_grid(self, screen, rect, grid, work_used=0.0):
        cw = rect.w / grid.w
        ch = rect.h / grid.h
        from .showcase import illustration
        bounds = {}
        for (r,c), card in grid.owner.items():
            slot = pygame.Rect(rect.x+c*cw,rect.y+r*ch,cw,ch)
            bounds.setdefault(id(card),slot).union_ip(slot)
        free_cells = grid.free_cells()
        marked = set(free_cells[:used_work_cells(work_used, len(free_cells))])
        pygame.draw.rect(screen, (10, 8, 6), rect)
        for r in range(grid.h):
            for c in range(grid.w):
                cell = pygame.Rect(rect.x + c * cw + 1, rect.y + r * ch + 1,
                                   max(1, cw - 2), max(1, ch - 2))
                if (r, c) in grid.dead:
                    pygame.draw.rect(screen, (74, 16, 28), cell)
                    pygame.draw.rect(screen, (255, 76, 126), cell, 1)
                    pygame.draw.line(screen, (255, 92, 128),
                                     (cell.x + 4, cell.y + 4),
                                     (cell.right - 4, cell.bottom - 4), 2)
                    pygame.draw.line(screen, (255, 92, 128),
                                     (cell.right - 4, cell.y + 4),
                                     (cell.x + 4, cell.bottom - 4), 2)
                elif (r, c) in grid.owner:
                    card = grid.owner[(r, c)]
                    pygame.draw.rect(screen, dim(card.color, 0.30), cell)
                    box = bounds[id(card)]
                    tile = illustration(getattr(card,"key",None),box.size,False)
                    if tile:
                        screen.blit(tile,cell,cell.move(-box.x,-box.y))
                    for dr,dc,a,z in ((-1,0,cell.topleft,cell.topright),
                                      (1,0,cell.bottomleft,cell.bottomright),
                                      (0,-1,cell.topleft,cell.bottomleft),
                                      (0,1,cell.topright,cell.bottomright)):
                        if grid.owner.get((r+dr,c+dc)) is not card:
                            pygame.draw.line(screen,card.color,a,z,2)
                elif (r, c) in marked:
                    # 空闲格里的工作内存占用：1 点=1 格，恢复中逐格退回。
                    pygame.draw.rect(screen, dim(T.UI_AMBER, 0.46), cell)
                    pygame.draw.rect(screen, T.UI_AMBER, cell, 2)
                    pygame.draw.line(screen,T.UI_AMBER,(cell.x+4,cell.y+5),(cell.x+11,cell.y+5),3)
                else:
                    pygame.draw.rect(screen, dim(T.UI_CYAN, 0.16), cell)
                    pygame.draw.rect(screen, dim(T.UI_CYAN, 0.72), cell, 1)
        pygame.draw.rect(screen, T.UI_AMBER_X, rect, 1)

    # ------------------------------------------------------------ 右侧提示

    def draw_hint(self, screen, b, mouse):
        hovered = None
        for rect, _where, card in reversed(self.hand_rects):
            if card and rect.collidepoint(mouse):
                hovered = card
                break
        card = hovered
        if b.aim and (b.aim.get("stage", 0) > 0 or b.edge_drag):
            card = b.aim["card"]
        if card:
            self.draw_card_detail(screen, card,
                                  pygame.Rect(W - 643, 153, 595, 377))
            return

        msg = b.toast_msg if b.toast_t > 0 else b.room.get("hint", "")
        if b.state == "clear":
            msg = "这一页内存干净了。"
        elif b.state == "dead":
            msg = "进程没了。回滚快照，别停在原地。"
        if not msg:
            return
        # 常规房间攻略提示仅在开战前 10 秒轻柔浮现并渐隐，避免大块文字常驻遮挡右侧战场；实时 toast 始终清晰显示
        alpha = 255
        if b.toast_t <= 0 and b.state == "playing":
            if b.time > 10.5:
                return
            if b.time > 7.5:
                alpha = int(255 * max(0.0, (10.5 - b.time) / 3.0))
        if alpha <= 8:
            return
        x, y = W - 516, 156
        lines = _wrap_t(msg, 12, 472)[:4]
        h_box = 22 + len(lines) * 28 + 14
        bg = pygame.Surface((494, h_box), pygame.SRCALPHA)
        pygame.draw.rect(bg, (8, 12, 18, int(156 * alpha / 255.0)), bg.get_rect(), border_radius=12)
        bar_c = CYAN if b.toast_t > 0 else T.UI_AMBER
        pygame.draw.rect(bg, bar_c + (int(215 * alpha / 255.0),), (0, 10, 3, h_box - 20), border_radius=2)
        screen.blit(bg, (x, y))
        for i, ln in enumerate(lines):
            T.txt(screen, ln, (x + 16, y + 12 + i * 28), 12,
                  T.UI_WHITE if b.toast_t > 0 else T.UI_AMBER_M, alpha=alpha)

    def draw_card_detail(self, screen, card, rect):
        d = card.d
        eff_work = max(0, int(card_effective_work(card)) - int(getattr(card, "work_discount", 0) or 0))
        eff_uses = int(card_effective_uses(card))
        eff_desc = str(card_effective_desc(card) or d.get("desc", ""))
        from .showcase import illustration
        T.panel_block(screen, rect, (5, 14, 26, 238), d["color"])
        cover = illustration(getattr(card,"key",None),(191,92),False)
        if cover:
            screen.blit(cover, (rect.right-214, rect.y+50))
        pygame.draw.rect(screen, d["color"], (rect.x, rect.y, rect.w, 5))
        T.txt_px(screen, "> CARD_DETAIL", (rect.x + 23, rect.y + 19), 13,
              T.UI_AMBER_L, mono=True)
        T.txt_px(screen, "%s · WORK %d · ×%d" % (
                     RARITY_CN[min(len(RARITY_CN) - 1,
                                   max(0, int(d.get("rarity", 0))))],
                     eff_work, eff_uses),
                 (rect.right - 23, rect.y + 16),
              13, T.UI_AMBER, mono=True, anchor="topright")
        T.txt(screen, d["cn"] + ("++" if card.up else ""),
              (rect.x + 23, rect.y + 48), 27,
              GOLD if card.up else T.UI_WHITE, bloom=0.3)
        T.txt(screen, d["en"] + ("++" if card.up else ""), (rect.x + 23, rect.y + 115), 13, d["color"],
              mono=True)
        T.dotted(screen, (rect.x + 23, rect.y + 151),
                 (rect.right - 23, rect.y + 151), T.UI_AMBER_X, 8, 3)
        y = rect.y + 167
        lines = _wrap_t(eff_desc, 15, rect.w - 46)
        for i, ln in enumerate(lines[:4]):
            T.txt(screen, ln, (rect.x + 23, y + i * 41), 15, (211,229,242))
        T.txt(screen, "目标：" + {"edge": "划一条边", "two": "拖两个对象",
                                "node": "点一个对象", "area": "点一块区域",
                                "self": "自己", "dead": "自动修复"}.get(d["target"], d["target"]),
              (rect.x + 23, rect.bottom - 39), 13, T.UI_AMBER_L)

    # ------------------------------------------------------------ 用牌时左上角牌面

    def draw_last_cast(self, screen, b):
        card = getattr(b.fx, "last_cast_card", None)
        ms = getattr(b.fx, "last_cast_ms", None)
        if card is None or ms is None:
            return
        age = (pygame.time.get_ticks() - ms) / 1000.0
        if age < 0 or age > 1.6:
            return
        a = 255 if age < 0.9 else int(255 * (1.6 - age) / 0.7)
        r = pygame.Rect(W - 268, H - 416, 228, 149)
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        from .showcase import illustration
        art = illustration(getattr(card,"key",None),(224,98),False)
        if art:
            s.fill((4,15,28,233))
            s.blit(art,(2,2))
            pygame.draw.rect(s,card.color,s.get_rect(),2,border_radius=5)
            T.txt(s,card.d["cn"]+("++" if card.up else ""),(114,123),15,T.UI_WHITE,anchor="center")
        else:
            T.card_face(s, pygame.Rect(0, 0, r.w, r.h), card)
        s.set_alpha(a)
        screen.blit(s, r.topleft)
        T.txt_px(screen, "> LAST_CAST", (W - 268, H - 440), 10, T.UI_AMBER_M, mono=True,
              alpha=a)

    # ------------------------------------------------------------ 过渡与提示

    def draw_banner(self, screen, b):
        if b.banner_t > 0 and b.banner:
            a = int(255 * min(1.0, b.banner_t / 0.5))
            twin = getattr(getattr(b, "twin_state", None), "active", False)
            banner_y = 105 if twin else 132
            lines = wrap(b.banner, 13, 980)
            for i, line in enumerate(lines[:2]):
                T.txt(screen, line, (W // 2, banner_y + i * 30), 13, T.UI_WHITE,
                      anchor="midtop", alpha=a, bloom=0.30)
        outcome = None
        if b.state in ("clear", "dead"):
            try:
                outcome = objective_ui.outcome_model(b.objective_state)
            except Exception:
                outcome = None
        if b.state == "clear":
            T.txt(screen, "ROOM CLEARED", (W // 2, 360), 41, T.UI_GREEN,
                  anchor="center", bloom=0.45)
            if b.result:
                T.txt(screen, f"SCORE {b.result.get('score', 0)}",
                      (W // 2, 427), 14, T.UI_WHITE, anchor="center")
            if outcome and outcome.get("kind") == "won":
                T.txt(screen, outcome["detail"],
                      (W // 2, 460 if b.result else 434), 16,
                      outcome["color"], anchor="center", bloom=0.25)
        if b.state == "dead":
            if outcome and outcome.get("kind") == "timeout":
                T.txt(screen, outcome["title"], (W // 2, 360), 43,
                      outcome["color"], anchor="center", bloom=0.45)
                T.txt(screen, outcome["detail"], (W // 2, 432), 16,
                      outcome["color"], anchor="center")
            else:
                T.txt(screen, "SEGFAULT", (W // 2, 360), 43, T.UI_RED,
                      anchor="center", bloom=0.45)
                T.txt(screen, "引用还在，进程没了。", (W // 2, 432), 13,
                      T.UI_AMBER_M, anchor="center")
