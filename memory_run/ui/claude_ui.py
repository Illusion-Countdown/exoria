# -*- coding: utf-8 -*-
"""Claude「未完待续」战斗 UI：顺序提示、副本卡与一步提示（#243）。

只读取 ``ClaudeBattle`` 暴露的状态，不在这里判定命中、出牌、扣费或副本
成功与否。所有可交互矩形沿用 BattleRenderer.hand_rects 机制。
"""
import pygame

from memory_run.const import W, H, GOLD, GREEN, WHITE
from memory_run.ui import theme as T
from . import claude_art


class ClaudeUIMixin:
    # 2K 逻辑坐标；与 D 的试玩版保持同一区域，避免盖住手牌和右侧详情。
    COMBO_RECT = pygame.Rect(40, 1106, 686, 222)
    COPY_RECT = pygame.Rect(1810, 1124, 340, 194)

    @staticmethod
    def _claude_echo_cost(b, card):
        try:
            return int(round(b.card_work(card)))
        except Exception:
            try:
                return int(card.d.get("work", 0))
            except Exception:
                return 0

    @staticmethod
    def _claude_target_hint(card):
        target = getattr(card, "d", {}).get("target")
        return {
            "node": "左键点敌人",
            "edge": "左键划线",
            "area": "左键点区域",
            "self": "左键点战场",
            "dead": "左键点战场",
            "two": "左键选目标",
        }.get(target, "左键选目标")

    @staticmethod
    def _claude_step_label(combo, i):
        word = combo["word"]
        if word[i] == "P":
            return "普攻"
        if i == combo["gold"]:
            return "记牌"
        return "出牌"

    def _claude_near_hint(self, b, combo):
        echo = combo.get("echo")
        if combo.get("reading") and echo is not None:
            return ("副本 · " + echo.name, GREEN)
        if not combo.get("active"):
            return None
        pos = combo["pos"]
        word = combo["word"]
        if pos >= len(word):
            return None
        label = self._claude_step_label(combo, pos)
        color = GOLD if pos == combo["gold"] else WHITE
        return (f"{label}  {pos + 1}/{len(word)}", color)

    # ------------------------------------------------------------ 主入口

    def draw_claude_ui(self, screen, b, mouse):
        """在 draw_hand() 之后调用，登记副本卡/面板的点击矩形。"""
        combo = claude_art.combo_word(b)
        if combo is None:
            return
        if getattr(b, "state", "") not in ("playing", "intro"):
            return
        echo = combo.get("echo")
        rect = getattr(self, "claude_copy_rect", None)
        if echo is not None and rect is not None:
            self.hand_rects.append((rect.copy(), ("echo", 0), echo))
        if echo is not None:
            self.hand_rects.append((self.COPY_RECT.copy(), ("echo", 0), echo))

        if combo.get("active"):
            self._draw_claude_combo(screen, b, combo)
        self._draw_claude_near_hint(screen, b, combo)
        if echo is not None:
            self._draw_claude_copy_panel(screen, b, combo, echo)

    # ------------------------------------------------------------ 顺序提示

    def _draw_claude_combo(self, screen, b, combo):
        r = self.COMBO_RECT
        T.panel_block(screen, r, (8, 7, 6, 214), T.UI_AMBER_M)
        T.txt(screen, "未完待续", (r.x + 24, r.y + 20), 16, GOLD, bold=True,
              bloom=0.25)
        try:
            power = int(round(float(getattr(b, "power", 16.0))))
            interval = float(getattr(b, "interval", 0.38))
            T.txt_px(screen, f"WRITE {power} / {interval:.2f}s",
                     (r.right - 24, r.y + 23), 9, T.UI_AMBER_L,
                     anchor="topright")
        except (TypeError, ValueError):
            pass

        word = combo["word"]
        n = len(word)
        pos = combo["pos"]
        gold = combo["gold"]
        x0 = r.x + 24
        gap = 10
        bw = (r.width - 48 - gap * (n - 1)) // n
        by = r.y + 70
        bh = 66
        for i, ch in enumerate(word):
            done = i < pos
            current = i == pos
            is_gold = i == gold
            if done:
                line = GREEN
                label_col = GREEN
            elif current:
                line = GOLD if is_gold else WHITE
                label_col = line
            elif is_gold:
                line = GOLD
                label_col = GOLD
            else:
                line = T.UI_AMBER_L
                label_col = T.UI_AMBER_M
            fill = (42, 29, 14) if is_gold or current else (14, 11, 8)
            box = pygame.Rect(x0 + i * (bw + gap), by, bw, bh)
            pygame.draw.rect(screen, fill, box)
            pygame.draw.rect(screen, line, box, 4 if current else 2)
            label = self._claude_step_label(combo, i)
            T.txt(screen, label, (box.centerx, box.centery + 1), 14,
                  label_col, anchor="center", bold=current or is_gold)
            if done:
                check = [(box.right - 28, box.y + 16),
                         (box.right - 21, box.y + 23),
                         (box.right - 10, box.y + 9)]
                pygame.draw.lines(screen, GREEN, False, check, 3)
            if is_gold:
                # 金色笔尖：矩形笔尖形状，标出最后一步“记牌”位。
                cx = box.centerx
                tip = (cx, box.y - 3)
                pygame.draw.polygon(screen, GOLD, [
                    (cx - 7, box.y - 19), (cx + 7, box.y - 19),
                    (cx + 2, box.y - 9), tip, (cx - 2, box.y - 9)])
                pygame.draw.line(screen, WHITE, (cx, box.y - 17),
                                 (cx, box.y - 9), 1)
            if current:
                # 下一步：框顶小三角；金位同时保留笔尖，两者都可读。
                if not is_gold:
                    pygame.draw.polygon(screen, line, [
                        (box.centerx, box.y - 12),
                        (box.centerx - 8, box.y - 24),
                        (box.centerx + 8, box.y - 24)])

        recorded = combo.get("recorded")
        if recorded is not None:
            tip = f"已记下 {recorded.name}，继续完成这组"
            tip_col = GREEN
        else:
            tip = "普攻命中 / 出牌成功推进下一步；金色笔尖记下基础牌"
            tip_col = T.UI_AMBER_M
        T.txt(screen, tip, (r.x + 24, r.y + 170), 10, tip_col)

    # ------------------------------------------------------------ 副本

    def _draw_claude_copy_panel(self, screen, b, combo, echo):
        r = self.COPY_RECT
        selected = bool(combo.get("reading"))
        line = GREEN if selected else GOLD
        T.panel_block(screen, r, (10, 8, 6, 222), line)
        pygame.draw.rect(screen, line, (r.x, r.y, 4, r.height))
        T.txt(screen, "续写   /   %02d" % combo.get("played", 0),
              (r.x + 22, r.y + 16), 10, GOLD if echo is not None else T.UI_AMBER_L)
        name = echo.name
        T.txt(screen, name, (r.centerx, r.y + 82), 18, WHITE,
              anchor="center", bold=True)
        cost = self._claude_echo_cost(b, echo)
        T.txt(screen, f"{cost} 费", (r.centerx, r.y + 121), 12,
              T.UI_AMBER_H, anchor="center")
        if selected:
            msg = "已选中 · " + self._claude_target_hint(echo)
            col = GREEN
        else:
            msg = "滚轮 / Q / 点击选中副本"
            col = GOLD
        T.txt(screen, msg, (r.centerx, r.y + 154), 10, col, anchor="center")

    # ------------------------------------------------------------ 一步提示

    def _draw_claude_near_hint(self, screen, b, combo):
        got = self._claude_near_hint(b, combo)
        node = getattr(b, "player_node", None)
        if got is None or node is None:
            return
        label, color = got
        x = int(round(node.x + self.cam_offset[0]))
        y = int(round(node.y + self.cam_offset[1]))
        # 优先放在角色下方，避开从上方来的弹幕和鼠标瞄准线；贴近手牌时
        # 改放到上方。
        if y + 90 < 1110:
            cy = y + 64
        else:
            cy = y - 204
        tw = T.txt_w(label, 11, bold=True)
        pill = pygame.Rect(0, 0, max(96, tw + 30), 36)
        pill.center = (max(120, min(W - 120, x)), cy)
        pygame.draw.rect(screen, (8, 7, 6), pill)
        pygame.draw.rect(screen, color, pill, 2)
        pygame.draw.rect(screen, color, (pill.x, pill.y, 3, pill.h))
        T.txt(screen, label, pill.center, 11, color, anchor="center",
              bold=True)
