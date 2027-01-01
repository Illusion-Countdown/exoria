# -*- coding: utf-8 -*-
"""手牌：底部自然弧形弯曲、轻微倾角并叠放交叉的手持排布（支持 1–5 张手牌）。"""
from .render_deps import *
from memory_run.ui import theme as T
from memory_run.ui import application_ui

# 2K 逻辑坐标：全局统一竖版实体卡牌比例（约 5:7），自然弧形弯曲并叠放交叉
CARD_W, CARD_H = 188, 248
SIDE_X = 162          # 基础相邻手牌水平中心距（< CARD_W 形成自然重叠交叉）
BASE_Y = 1094         # 中心基准线（弧顶，底部留出舒适空间，不遮挡战场）
LIFT = 44             # 选中卡上抬高度
HOVER_LIFT = 20       # 悬停卡微抬高度
ARC_DROP = 6.0       # 每偏离中心 1 格的二次弧线下沉像素
FAN_DEG = 6.2         # 每偏离中心 1 格的倾角（度）
SWAP_TIME = 0.20      # 换牌滑动时长（秒）
SPAWN_TIME = 0.26     # 抽到新卡从下方飘入的时长
SPAWN_STAGGER = 0.035 # 多张同时入场时的错开间隔
SPAWN_Y = H + 60      # 入场起点：屏幕下方


def _actor_fade():
    # 白色 RGB 保留原色，仅对角色周边的卡牌透明度做柔和过渡。
    mask = pygame.Surface((244, 248), pygame.SRCALPHA)
    mask.fill((255, 255, 255, 255))
    for inset in range(40):
        pygame.draw.rect(mask, (255, 255, 255, 255 - 6 * inset),
                         mask.get_rect().inflate(-2*inset, -2*inset), border_radius=44)
    return mask


class HandMixin:
    def _slot_targets(self, b):
        """按手牌槽位自然顺序生成弧形扇面目标：( (idx, card), cx, cy, angle, scale, selected )。"""
        slots = list(getattr(b.hand, "slots", []))
        n = len(slots)
        if n <= 0:
            return ()
        cx_all = W // 2
        sel_idx = int(getattr(b, "selected", 0) or 0)
        reading = bool(getattr(b, "reading", False))
        # 根据手牌数量动态微调水平间距，保证 3/4/5 张都有舒适重叠交叉且不超界
        spacing = {1: 0, 2: 174, 3: 162, 4: 148, 5: 136}.get(n, max(124, int(740 / max(1, n))))
        center_f = (n - 1) / 2.0
        out = []
        for idx, card in enumerate(slots):
            offset = idx - center_f
            is_sel = (idx == sel_idx) and (not reading)
            tx = cx_all + offset * spacing
            arc_y = (offset * offset) * ARC_DROP
            ty = BASE_Y + arc_y - (LIFT if is_sel else 0)
            # 选中牌自动拉正微放大；非选中牌自然向两侧倾倒形成扇形弧线
            angle = 0.0 if is_sel else (-offset * FAN_DEG)
            scale = 1.07 if is_sel else 1.0
            out.append(((idx, card), tx, ty, angle, scale, is_sel))
        return tuple(out)

    def _hand_state(self):
        if not hasattr(self, "_hand_anim_state"):
            self._hand_anim_state = {}
        return self._hand_anim_state

    def _render_card_surface(self, idx, card, selected, hover, blocked,
                             lock_flash, restore_k, now, need_work=0):
        """把单张手牌绘制到带透明边距的离屏 Surface，便于平滑旋转与叠放投影。"""
        pad_x, pad_top, pad_bot = 22, 34, 24
        sw = CARD_W + pad_x * 2
        sh = CARD_H + pad_top + pad_bot
        surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        rect = pygame.Rect(pad_x, pad_top, CARD_W, CARD_H)
        # 立体叠放柔和投影（让交叉叠放层次更清晰自然）
        shadow_rect = rect.move(0, 10 if selected else 6)
        pygame.draw.rect(surf, (0, 0, 0, 138 if selected else 108),
                         shadow_rect.inflate(10, 8), border_radius=12)
        pygame.draw.rect(surf, (0, 0, 0, 72),
                         shadow_rect.inflate(18, 14), border_radius=14)
        if card is None:
            T.dashed_rect(surf, rect, T.UI_AMBER_X)
            T.txt_px(surf, "EMPTY", (rect.centerx, rect.centery), 10,
                     T.UI_AMBER_X, anchor="center", mono=True)
        else:
            T.card_face(surf, rect, card, selected=selected, hover=hover,
                        text_scale=1.25)
            if selected or hover:
                ink = T.UI_RED if need_work > 0 else (T.UI_CYAN if selected else T.UI_AMBER)
                pygame.draw.rect(surf, ink, rect.inflate(6,6), 3, border_radius=13)
                flag = pygame.Rect(rect.right-136,rect.top-26,132,26)
                pygame.draw.rect(surf,(5,16,29,248),flag,border_radius=6)
                pygame.draw.rect(surf,ink,flag,2,border_radius=6)
                status = "缺 %d WORK" % int(need_work) if need_work>0 else ("已选中" if selected else "查看")
                T.txt(surf,status,flag.center,15,ink,anchor="center")
            if need_work > 0:
                veil = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
                veil.fill((6, 8, 12, 84))
                surf.blit(veil, rect.topleft)
            # 槽位编号徽章（嵌在卡面左上缘，与右上 READY/SELECTED 绝不重叠）
            bx, by = rect.x + 18, rect.y - 14
            pygame.draw.rect(surf, (9, 8, 6, 235), (bx - 13, by - 11, 26, 22), border_radius=5)
            pygame.draw.rect(surf, T.UI_AMBER if selected else T.UI_AMBER_L,
                             (bx - 13, by - 11, 26, 22), 1, border_radius=5)
            T.txt_px(surf, str(idx + 1), (bx, by), 14,
                     T.UI_WHITE if selected else T.UI_AMBER_M,
                     anchor="center", mono=True)
        if blocked:
            application_ui.draw_locked_slot(surf, rect, idx, now, flash=lock_flash)
        elif restore_k is not None:
            application_ui.draw_restored_slot(surf, rect, restore_k)
        return surf

    def draw_hand(self, screen, b, mouse):
        state = self._hand_state()
        now = self.t
        blocked = application_ui.blocked_slots(b)
        app_fx = getattr(self, "_app_slot_fx", None)
        if app_fx is None or app_fx.get("battle") is not b:
            app_fx = {"battle": b, "blocked": set(blocked),
                      "lock_t": {}, "restore_t": {}}
            self._app_slot_fx = app_fx
        else:
            prev = app_fx["blocked"]
            if blocked != prev:
                for idx in blocked - prev:
                    app_fx["lock_t"][idx] = now
                for idx in prev - blocked:
                    app_fx["restore_t"][idx] = now
                app_fx["blocked"] = set(blocked)

        targets = self._slot_targets(b)
        # 第一步：先根据近似目标位置确定哪张卡被鼠标悬停（优先选中牌，再按靠中心优先）
        hover_idx = None
        if mouse is not None:
            for (idx, card), tx, ty, _ang, _sc, is_sel in sorted(
                    targets, key=lambda it: (1 if it[5] else 0, it[0][0]), reverse=True):
                if card is None:
                    continue
                approx = pygame.Rect(int(tx - CARD_W / 2), int(ty), CARD_W, CARD_H)
                if approx.collidepoint(mouse):
                    hover_idx = idx
                    break

        entries = []
        for (idx, card), tx, ty, tang, tscale, selected in targets:
            hover = (idx == hover_idx) and (card is not None)
            if hover and not selected:
                ty -= HOVER_LIFT
                tang *= 0.25
                tscale = 1.09
            key = getattr(card, "uid", None) if card is not None else None
            if key is None:
                key = ("slot", idx)
            e = state.get(key)
            if e is None:
                e = state[key] = {
                    "x": float(tx), "y": float(SPAWN_Y),
                    "sx": float(tx), "sy": float(SPAWN_Y),
                    "tx": float(tx), "ty": float(ty),
                    "ang": float(tang), "sang": float(tang), "tang": float(tang),
                    "sc": float(tscale), "ssc": float(tscale), "tsc": float(tscale),
                    "t0": now + idx * SPAWN_STAGGER,
                    "spawn": True,
                }
            if (abs(e["tx"] - float(tx)) > 0.5 or abs(e["ty"] - float(ty)) > 0.5
                    or abs(e["tang"] - float(tang)) > 0.2 or abs(e["tsc"] - float(tscale)) > 0.005):
                e["sx"], e["sy"] = e["x"], e["y"]
                e["sang"], e["ssc"] = e["ang"], e["sc"]
                e["tx"], e["ty"] = float(tx), float(ty)
                e["tang"], e["tsc"] = float(tang), float(tscale)
                e["t0"] = now
                e["spawn"] = False
            dur = SPAWN_TIME if e.get("spawn") else SWAP_TIME
            k = clamp((now - e["t0"]) / dur, 0.0, 1.0)
            if k >= 1.0:
                e["spawn"] = False
            ease = 1.0 - (1.0 - k) ** 3
            e["x"] = e["sx"] + (e["tx"] - e["sx"]) * ease
            e["y"] = e["sy"] + (e["ty"] - e["sy"]) * ease
            e["ang"] = e["sang"] + (e["tang"] - e["sang"]) * ease
            e["sc"] = e["ssc"] + (e["tsc"] - e["ssc"]) * ease
            entries.append((idx, card, e["x"], e["y"], e["ang"], e["sc"], selected, hover))

        # 叠放顺序：普通牌按从左到右交叠，悬停优先于选中，点击区域与绘制顺序一致。
        ordered = sorted(
            entries,
            key=lambda it: (2 if it[7] else (1 if it[6] else 0), it[0]),
        )
        free_cap = b.work_cap() if hasattr(b, "work_cap") else (
            max(8, b.deck.grid.free_count()) + int(getattr(b.run, "max_work_bonus", 0) or 0))
        avail_work = max(0.0, float(free_cap) - float(getattr(b, "work_used", 0.0) or 0.0))
        player = getattr(b, "player_node", None)
        actor = None
        if player is not None:
            ox, oy = getattr(self, "cam_offset", (0, 0))
            if not hasattr(self, "_actor_fade_mask"):
                self._actor_fade_mask = _actor_fade()
            actor = self._actor_fade_mask.get_rect(center=(player.x + ox, player.y + oy - 35))
        for idx, card, cx, top_y, angle, scale, selected, hover in ordered:
            is_blocked = idx in blocked
            lock_flash = 0.0
            restore_k = None
            if is_blocked:
                age = now - app_fx["lock_t"].get(idx, -1.0)
                lock_flash = max(0.0, 1.0 - age / 0.45) if age >= 0 else 0.0
            elif idx in app_fx["restore_t"]:
                age = now - app_fx["restore_t"][idx]
                if 0.0 <= age < 0.55:
                    restore_k = 1.0 - age / 0.55

            need_work = 0
            if card is not None and not is_blocked:
                try:
                    cost = float(b.card_work(card))
                    if cost > avail_work + 1e-4:
                        need_work = max(1, int(math.ceil(cost - avail_work - 1e-6)))
                except Exception:
                    need_work = 0

            cache = getattr(self, "_hand_card_cache", None)
            if cache is None:
                cache = self._hand_card_cache = {}
            rot_surf = None
            can_cache = (not is_blocked and restore_k is None)
            ang_q = round(angle, 1) if abs(angle) > 0.15 else 0.0
            sc_q = round(scale, 2) if abs(scale - 1.0) > 0.005 else 1.0
            ckey = (
                idx,
                getattr(card, "key", None) if card is not None else None,
                bool(getattr(card, "up", False)) if card is not None else False,
                int(getattr(card, "work_discount", 0) or 0) if card is not None else 0,
                need_work, bool(selected), bool(hover), ang_q, sc_q,
                id(getattr(card, "special_def", None)) if card is not None else 0,
            )
            if can_cache:
                rot_surf = cache.get(ckey)
            if rot_surf is None:
                surf = self._render_card_surface(
                    idx, card, selected, hover, is_blocked, lock_flash, restore_k, now,
                    need_work=need_work)
                if ang_q != 0.0 or sc_q != 1.0:
                    rot_surf = pygame.transform.rotozoom(surf, ang_q, sc_q)
                else:
                    rot_surf = surf
                if can_cache:
                    if len(cache) > 64:
                        cache.clear()
                    cache[ckey] = rot_surf
            bob = math.sin(now * 3.0) * 2.5 if (selected and need_work <= 0) else 0.0
            cy = top_y + CARD_H / 2.0 + bob
            dst_rect = rot_surf.get_rect(center=(int(round(cx)), int(round(cy))))
            # 仅淡化遮住角色的卡，鼠标悬停时完整显示，不改缓存与点击范围。
            if actor is not None and not hover and dst_rect.colliderect(actor):
                rot_surf = rot_surf.copy()
                rot_surf.blit(self._actor_fade_mask, (actor.x-dst_rect.x, actor.y-dst_rect.y),
                              special_flags=pygame.BLEND_RGBA_MULT)
            screen.blit(rot_surf, dst_rect.topleft)

            hit_w = int(round(CARD_W * scale))
            hit_h = int(round(CARD_H * scale))
            hit_rect = pygame.Rect(int(round(cx - hit_w / 2.0)),
                                   int(round(cy - hit_h / 2.0)), hit_w, hit_h)
            self.hand_rects.append((hit_rect, ("slot", idx), card))

        n_slots = len(getattr(b.hand, "slots", []))
        key_hint = "/".join(str(i + 1) for i in range(max(1, n_slots)))
        if getattr(b,"special_trial",None):
            T.txt(screen, "WASD 移动   ·   E 冲刺   ·   中键减速",
                  (W // 2,H-44),15,T.UI_WHITE,anchor="midtop")
        else:
            T.txt(screen, "%s 选牌   SHIFT 上一张   SPACE 下一张   G 弃牌   "
                          "左键划线 CUT   右键 WRITE" % key_hint,
                  (W // 2, H - 38), 13, (179, 202, 218), anchor="midtop")
        # FOCUS
        T.txt_px(screen, "FOCUS", (W - 381, H - 108), 13, T.UI_AMBER_L, mono=True)
        T.seg_bar(screen, W - 381, H - 83, 279, b.focus / max(1, b.focus_max),
                  PURPLE, segs=10, h=9)
        T.txt(screen, "中键减速  ·  E 冲刺", (W - 39, H - 38), 13,
              (179, 202, 218), anchor="topright", mono=True)
