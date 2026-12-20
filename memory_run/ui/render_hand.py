# -*- coding: utf-8 -*-
"""手牌：底部三张弧形排布，换牌时卡片真正滑动过去。"""
from .render_deps import *
from memory_run.ui import theme as T
from memory_run.ui import application_ui

# 2K 逻辑坐标（1920 基准 × 4/3）
CARD_W, CARD_H = 264, 152
SIDE_X = 340          # 两侧卡与中心卡的水平间距
BASE_Y = 1140         # 中间卡顶部基准线
LIFT = 34             # 选中卡上抬
SWAP_TIME = 0.20      # 换牌滑动时长（秒）
SPAWN_TIME = 0.26     # 抽到新卡从下方飘入的时长
SPAWN_STAGGER = 0.035 # 多张同时入场时的错开间隔
SPAWN_Y = H + 40      # 入场起点：屏幕下方


class HandMixin:
    def _slot_targets(self, b):
        cx = W // 2
        order = b.hand_order()          # [选中, 下一张, 上一张]
        spots = (
            (cx - CARD_W // 2, BASE_Y - LIFT, True),
            (cx + SIDE_X - CARD_W // 2, BASE_Y + LIFT, False),
            (cx - SIDE_X - CARD_W // 2, BASE_Y + LIFT, False),
        )
        return tuple(
            (order[i], spec[0], spec[1], spec[2])
            for i, spec in enumerate(spots) if i < len(order)
        )

    def _hand_state(self):
        if not hasattr(self, "_hand_anim_state"):
            self._hand_anim_state = {}
        return self._hand_anim_state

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
        entries = []
        for (idx, card), tx, ty, selected in self._slot_targets(b):
            key = getattr(card, "uid", None) if card is not None else None
            if key is None:
                key = ("slot", idx)
            e = state.get(key)
            if e is None:
                # 新卡：从屏幕下方飘上来（按槽位错开一点）
                e = state[key] = {"x": float(tx), "y": float(SPAWN_Y),
                                  "sx": float(tx), "sy": float(SPAWN_Y),
                                  "tx": float(tx), "ty": float(ty),
                                  "t0": now + idx * SPAWN_STAGGER,
                                  "spawn": True}
            if (e["tx"], e["ty"]) != (float(tx), float(ty)):
                # 目标变了：从当前显示位置出发，快速滑过去
                e["sx"], e["sy"] = e["x"], e["y"]
                e["tx"], e["ty"] = float(tx), float(ty)
                e["t0"] = now
                e["spawn"] = False
            dur = SPAWN_TIME if e.get("spawn") else SWAP_TIME
            k = clamp((now - e["t0"]) / dur, 0.0, 1.0)
            if k >= 1.0:
                e["spawn"] = False
            ease = 1.0 - (1.0 - k) ** 3
            e["x"] = e["sx"] + (e["tx"] - e["sx"]) * ease
            e["y"] = e["sy"] + (e["ty"] - e["sy"]) * ease
            entries.append((idx, card, int(round(e["x"])), int(round(e["y"])),
                            selected))

        # 先画两张侧牌，再画选中的，保证选中压在上面
        for idx, card, x, y, selected in sorted(entries, key=lambda it: it[4]):
            rect = pygame.Rect(x, y, CARD_W, CARD_H)
            hover = bool(card) and rect.collidepoint(mouse)
            selected = selected and not getattr(b, "reading", False)
            if card is None:
                T.dashed_rect(screen, rect, T.UI_AMBER_X)
                T.txt_px(screen, "EMPTY", (rect.centerx, rect.centery), 10,
                         T.UI_AMBER_X, anchor="center", mono=True)
            else:
                T.card_face(screen, rect, card, selected=selected, hover=hover,
                            text_scale=1.25)
                if selected:
                    T.txt_px(screen, "SELECTED",
                             (rect.centerx, rect.y - 10), 8, T.UI_AMBER,
                             anchor="midbottom", mono=True, bloom=0.3)
                # 槽位编号
                bx, by = rect.x + 19, rect.y - 24
                pygame.draw.rect(screen, (9, 8, 6), (bx - 12, by - 11, 24, 22))
                pygame.draw.rect(screen, T.UI_AMBER if selected else T.UI_AMBER_L,
                                 (bx - 12, by - 11, 24, 22), 1)
                T.txt_px(screen, str(idx + 1), (bx, by), 10,
                         T.UI_WHITE if selected else T.UI_AMBER_M,
                         anchor="center", mono=True)
            if idx in blocked:
                age = now - app_fx["lock_t"].get(idx, -1.0)
                flash = max(0.0, 1.0 - age / 0.45) if age >= 0 else 0.0
                application_ui.draw_locked_slot(
                    screen, rect, idx, now, flash=flash)
            elif idx in app_fx["restore_t"]:
                age = now - app_fx["restore_t"][idx]
                if 0.0 <= age < 0.55:
                    application_ui.draw_restored_slot(
                        screen, rect, 1.0 - age / 0.55)
            self.hand_rects.append((rect, ("slot", idx), card))

        T.txt(screen, "1/2/3 选牌   SHIFT 上一张   SPACE 下一张   G 弃牌   "
                      "左键划线 CUT   右键 WRITE",
              (W // 2, H - 64), 13, T.UI_AMBER_L, anchor="midtop")
        # FOCUS
        T.txt_px(screen, "FOCUS", (W - 381, H - 121), 13, T.UI_AMBER_L, mono=True)
        T.seg_bar(screen, W - 381, H - 96, 279, b.focus / max(1, b.focus_max),
                  PURPLE, segs=10, h=9)
        T.txt(screen, "中键减速  ·  E 冲刺", (W - 39, H - 64), 13,
              T.UI_AMBER_X, anchor="topright", mono=True)
