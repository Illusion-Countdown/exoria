# -*- coding: utf-8 -*-
"""实时分步教学引导器（真·战斗时停 + 暗幕聚光灯精确锁定 + 动态箭头 + 极简一句话提示）。

特点：
- 聚光灯实时读取地图相机坐标（_node_screen）与整备/商店/战斗实时布局，精确锁定目标绝不跑偏；
- 非指向区域统一拉黑变暗（强聚光灯效果），高亮目标区保持 100% 清晰且支持直接点击操作；
- 每次只讲 1 句超短大白话，彻底告别专有名词堆砌与大段文字墙。
"""
import math
from pathlib import Path
import pygame

from memory_run.const import (
    W, H, WHITE, CYAN, GOLD, GREEN, RED, DIM,
    blit_text, text_w, panel, glow, dim, mix,
)
from memory_run.ui import rich_text

_DEEPSEEK_PORTRAIT_PATH = Path(__file__).resolve().parents[2] / "assets" / "deepseek" / "portrait.png"
_PORTRAIT_CACHE = {}


def load_deepseek_mini(target_h=196):
    """加载并裁剪 DeepSeek（大肥鱼）上半身立绘，缩放到指定高度并缓存，供教学提示框与首次欢迎弹窗使用。"""
    key = int(target_h)
    if key in _PORTRAIT_CACHE:
        return _PORTRAIT_CACHE[key]
    if not _DEEPSEEK_PORTRAIT_PATH.is_file():
        _PORTRAIT_CACHE[key] = None
        return None
    try:
        raw = pygame.image.load(str(_DEEPSEEK_PORTRAIT_PATH))
        rw, rh = raw.get_size()
        # 裁取头部+上半身（约前 52% 高度），避免缩小后只剩一细条全身看不清表情
        crop_h = max(1, int(rh * 0.52))
        bust = raw.subsurface(pygame.Rect(0, 0, rw, crop_h)).copy()
        scale = key / float(crop_h)
        tw = max(1, int(round(rw * scale)))
        surf = pygame.transform.smoothscale(bust, (tw, key))
        if pygame.display.get_surface() is not None:
            try:
                surf = surf.convert_alpha()
            except Exception:
                pass
        _PORTRAIT_CACHE[key] = surf
        return surf
    except Exception:
        _PORTRAIT_CACHE[key] = None
        return None


class TutorialCoach:
    """轻量级分步教学提示队列，挂载在 App 上跨地图/战斗/整备/商店/事件统一工作。"""

    def __init__(self):
        self.queue = []        # [{"group", "tag", "text", "hint", "freeze", "accent", "target", "slash"}]
        self.seen = set()
        self.ui = {}
        self.graduated = False  # 通关短教学层后的祝贺弹窗
        self._mask_surf = None
        self._mask_sig = None
        self._grad_veil = None

    @property
    def active(self):
        return bool(self.queue) or bool(self.graduated)

    @property
    def current(self):
        return self.queue[0] if self.queue else None

    @property
    def frozen(self):
        if self.graduated:
            return True
        cur = self.current
        return bool(cur and cur.get("freeze", False))

    def reset(self):
        self.queue.clear()
        self.seen.clear()
        self.ui = {}
        self.graduated = False

    def push_steps(self, group_id, steps):
        """按组入队若干极简小步；同一组不重复弹出。"""
        if group_id in self.seen:
            return False
        self.seen.add(group_id)
        total = len(steps)
        for idx, raw in enumerate(steps):
            item = dict(raw)
            item.setdefault("group", group_id)
            item["step_idx"] = idx + 1
            item["step_total"] = total
            self.queue.append(item)
        return True

    def sync_live_step(self, live_key, step):
        """实时同步当前步骤的强聚焦指引：key 变化时立即替换非时停提示，不阻塞操作且绝不残留旧卡片。"""
        if not step:
            return False
        if self.queue and self.queue[0].get("freeze"):
            return False
        if self.queue and self.queue[0].get("_live_key") == live_key:
            return False
        item = dict(step)
        item["_live_key"] = live_key
        item.setdefault("step_idx", 1)
        item.setdefault("step_total", 1)
        self.queue = [item] + [q for q in self.queue if q.get("freeze")]
        return True

    def advance(self):
        if self.queue:
            self.queue.pop(0)
            return True
        return False

    def clear_group(self, group_id=None):
        if group_id is None:
            self.queue.clear()
        else:
            self.queue = [q for q in self.queue if q.get("group") != group_id]

    def _map_node_rect(self, app, cid):
        ms = getattr(app, "map_scene", None)
        if ms is None or not hasattr(ms, "_node_screen"):
            return None
        try:
            # 若右侧节点详情抽屉已展开且选中了该节点，直接把聚光灯切到右侧动作按钮，绝不穿透抽屉误框底图节点
            if getattr(ms, "right_open", False) and getattr(ms, "selected", None) == cid:
                rects = getattr(ms, "_action_rects", None) or {}
                for act in ("enter", "merge", "revert"):
                    if act in rects and rects[act] is not None:
                        return rects[act].inflate(16, 12)
            x, y = ms._node_screen(cid)
            r = int(max(58, round(68 * float(getattr(ms, "zoom", 1.0) or 1.0))))
            return pygame.Rect(int(x) - r, int(y) - r, r * 2, r * 2)
        except Exception:
            return None

    def _resolve_target_rect(self, spec, app):
        """把逻辑目标标识解析为屏幕上的精确高亮矩形 (Rect) 或 None。"""
        if spec is None:
            return None
        if isinstance(spec, pygame.Rect):
            return spec
        if isinstance(spec, (tuple, list)) and len(spec) == 4:
            return pygame.Rect(spec)
        if isinstance(spec, str) and spec.startswith("map_node:"):
            cid = spec.split(":", 1)[1]
            return self._map_node_rect(app, cid)
        if isinstance(spec, str) and spec.startswith("map_action:"):
            act_key = spec.split(":", 1)[1]
            ms = getattr(app, "map_scene", None)
            if ms is not None:
                rects = getattr(ms, "_action_rects", None) or {}
                r = rects.get(act_key)
                if r is not None:
                    return r.inflate(16, 12)
            return None
        if spec == "shop_shards":
            # 商店右上角金色 SHARDS 碎片余额区
            return pygame.Rect(W - 58 - 476, 86, 210, 96)
        if spec in ("shop_card", "shop_plugin", "shop_tuning"):
            want_kind = spec.split("_", 1)[1]
            sess = getattr(app, "shop_session", None)
            if sess is not None:
                for i, it in enumerate(getattr(sess, "items", ()) or ()):
                    if isinstance(it, dict) and it.get("kind") == want_kind:
                        r = (getattr(app, "ui", None) or {}).get(i)
                        if r is not None:
                            return r.inflate(14, 14)
            return pygame.Rect(668, 224, W - 750, 760)
        if spec == "shop_refresh":
            r = (getattr(app, "ui", None) or {}).get("refresh")
            return r.inflate(14, 12) if r is not None else None
        if spec == "shop_back":
            r = (getattr(app, "ui", None) or {}).get("back")
            return r.inflate(14, 12) if r is not None else None
        if isinstance(spec, str) and spec.startswith("room_opt:"):
            try:
                idx = int(spec.split(":", 1)[1])
            except ValueError:
                idx = 0
            opts = (getattr(app, "ui", None) or {}).get("options")
            if isinstance(opts, list) and 0 <= idx < len(opts):
                return opts[idx].inflate(14, 10)
            return None
        if spec == "map_next":
            m = getattr(app, "map_state", None)
            if m is not None and hasattr(m, "reachable"):
                cands = [cid for cid in m.reachable() if cid not in getattr(m, "cleared", ())]
                if cands:
                    cands.sort(key=lambda c: (m.commits.get(c, {}).get("rank", 0), c))
                    return self._map_node_rect(app, cands[0])
            return None
        if spec == "map_branch":
            m = getattr(app, "map_state", None)
            if m is not None:
                for cid in ("t3b", "t4b", "t3a", "t4a"):
                    if cid in m.commits and cid not in getattr(m, "cleared", ()):
                        r = self._map_node_rect(app, cid)
                        if r is not None:
                            return r
            return None
        if spec == "map_head":
            m = getattr(app, "map_state", None)
            if m is not None and getattr(m, "head", None):
                return self._map_node_rect(app, m.head)
            return None
        if spec == "map_top_hud":
            return pygame.Rect(24, 10, 680, 74)
        if spec == "battle_root_link" and app.battle is not None:
            b = app.battle
            for e in getattr(b.graph, "edges", ()):
                if e.alive and e.kind == "STRONG" and e.src is b.root and e.dst and e.dst.alive:
                    mx = int((e.src.x + e.dst.x) * 0.5)
                    my = int((e.src.y + e.dst.y) * 0.5)
                    return pygame.Rect(mx - 95, my - 58, 190, 116)
        if spec == "battle_necro_bullet" and app.battle is not None:
            for p in getattr(app.battle, "projectiles", ()):
                if getattr(p, "necro", False):
                    return pygame.Rect(int(p.x) - 58, int(p.y) - 58, 116, 116)
            for n in getattr(app.battle.graph, "nodes", ()):
                if n.alive and n.kind == "LEAK":
                    return pygame.Rect(int(n.x) - 66, int(n.y) - 66, 132, 132)
        if spec == "battle_player" and app.battle is not None:
            pn = app.battle.player_node
            return pygame.Rect(int(pn.x) - 70, int(pn.y) - 70, 140, 140)
        if spec == "battle_work_memory":
            # 精确框住左侧「内存矩阵」+「WORK 可用/上限」进度条（x=41, y=201, w=351）
            return pygame.Rect(34, 194, 366, 306)
        if spec == "battle_dead_grid":
            # 精确框住左侧 5×5 内存小格（红叉坏死格所在地）
            return pygame.Rect(52, 238, 328, 206)
        if spec == "battle_quality_bar":
            # 精确框住右上角 QUAL 画质条（x=2083..2515, y=48..84）
            return pygame.Rect(2064, 40, 468, 52)
        if spec == "battle_special_hud":
            # 特殊玩法顶部中央倒计时/进度横条
            return pygame.Rect(W // 2 - 280, 12, 560, 114)
        if spec == "battle_hand":
            return pygame.Rect(W // 2 - 420, H - 255, 840, 236)
        if spec == "prep_vault" and getattr(app, "editor", None) is not None:
            return pygame.Rect(app.editor._warehouse_rect.x + 24, app.editor._warehouse_rect.y + 84,
                               app.editor._warehouse_rect.w - 48, 390)
        if spec == "prep_grid" and getattr(app, "editor", None) is not None:
            return pygame.Rect(app.editor._memory_rect.x + 24, app.editor._memory_rect.y + 86, 540, 500)
        if spec == "prep_merge" and getattr(app, "editor", None) is not None:
            mr = getattr(app.editor, "_merge_rect", None)
            if mr is not None and mr.w > 0:
                return mr.inflate(16, 16)
            return pygame.Rect(466, 756, 384, 92)
        if spec == "prep_stats" and getattr(app, "editor", None) is not None:
            cr = app.editor._char_rect
            return pygame.Rect(cr.x + 12, cr.y + 506, cr.w - 24, 558)
        if spec == "prep_plugins" and getattr(app, "editor", None) is not None:
            return app.editor._plugin_rect.inflate(-8, -8)
        if spec == "prep_plugin_vault" and getattr(app, "editor", None) is not None:
            return app.editor._item_bay_rect.inflate(-8, -8)
        if spec == "prep_back":
            return pygame.Rect(46, 1280, 330, 88)
        if spec == "shop_shelf":
            return pygame.Rect(668, 224, W - 750, 760)
        return None

    def _draw_spotlight_mask(self, screen, target_rect, accent, t, is_frozen=True):
        """极速 BLEND_RGB_MULT 聚光灯（0.37ms/帧，比 alpha 叠加快 17 倍）：非指向区域瞬间压黑，目标区 100% 透亮。"""
        # 时停压黑更深（保留约 26% 亮度），非时停引导保留约 34% 亮度
        shade = (64, 68, 80) if is_frozen else ((82, 86, 98) if target_rect is not None else None)
        if shade is not None:
            if target_rect is None:
                screen.fill(shade, None, pygame.BLEND_RGB_MULT)
            else:
                r = target_rect.clip(pygame.Rect(0, 0, W, H))
                for strip in (
                    pygame.Rect(0, 0, W, r.top),
                    pygame.Rect(0, r.bottom, W, H - r.bottom),
                    pygame.Rect(0, r.top, r.left, r.h),
                    pygame.Rect(r.right, r.top, W - r.right, r.h),
                ):
                    if strip.w > 0 and strip.h > 0:
                        screen.fill(shade, strip, pygame.BLEND_RGB_MULT)
        if target_rect is not None:
            pulse = int(4 + 5 * math.sin(t * 6.0))
            hi = target_rect.inflate(pulse * 2, pulse * 2)
            glow(screen, target_rect.centerx, target_rect.centery,
                 max(target_rect.w, target_rect.h) // 2 + 56, accent, 0.26)
            pygame.draw.rect(screen, accent, hi, 4, border_radius=20)
            pygame.draw.rect(screen, WHITE, target_rect.inflate(2, 2), 2, border_radius=16)
            # 醒目跳动指示箭头（紧贴聚光灯边缘指向目标）
            bob = int(math.sin(t * 7.2) * 7)
            if target_rect.top > 110:
                ax, ay = target_rect.centerx, target_rect.top - 22 + bob
                pygame.draw.polygon(screen, accent, [(ax - 18, ay - 20), (ax + 18, ay - 20), (ax, ay + 4)])
                pygame.draw.polygon(screen, WHITE, [(ax - 18, ay - 20), (ax + 18, ay - 20), (ax, ay + 4)], 2)
            else:
                ax, ay = target_rect.centerx, target_rect.bottom + 22 - bob
                pygame.draw.polygon(screen, accent, [(ax - 18, ay + 20), (ax + 18, ay + 20), (ax, ay - 4)])
                pygame.draw.polygon(screen, WHITE, [(ax - 18, ay + 20), (ax + 18, ay + 20), (ax, ay - 4)], 2)

    def _place_card_near(self, target_rect, cw, ch, is_frozen):
        """把极简提示卡贴近聚光灯目标摆放（绝不遮挡目标，也不死板停在正中间）。"""
        if target_rect is None:
            return pygame.Rect(W // 2 - cw // 2, 148 if not is_frozen else (H - ch - 140), cw, ch)
        # 1) 优先放在目标正上方或正下方，水平对齐目标中心并夹紧在屏幕内
        cx = max(48, min(W - cw - 48, target_rect.centerx - cw // 2))
        if target_rect.top >= ch + 115:
            cy = target_rect.top - ch - 52
            return pygame.Rect(cx, cy, cw, ch)
        if H - target_rect.bottom >= ch + 90:
            cy = target_rect.bottom + 52
            return pygame.Rect(cx, cy, cw, ch)
        # 2) 上下空间不足（例如右侧长面板 prep_stats）→ 贴放在目标左侧或右侧
        cy = max(120, min(H - ch - 72, target_rect.centery - ch // 2))
        if target_rect.left >= cw + 64:
            return pygame.Rect(target_rect.left - cw - 42, cy, cw, ch)
        if W - target_rect.right >= cw + 64:
            return pygame.Rect(target_rect.right + 42, cy, cw, ch)
        return pygame.Rect(W // 2 - cw // 2, 130, cw, ch)

    def draw(self, screen, app, t=0.0, mouse=None):
        """绘制当前教学浮窗/强暗幕聚光灯，返回交互按钮字典。"""
        self.ui = {}
        if self.graduated:
            return self._draw_graduation(screen, t, mouse=mouse)
        cur = self.current
        if cur is None:
            return self._draw_exit_pill(screen, mouse=mouse)

        is_frozen = bool(cur.get("freeze", False))
        accent_key = cur.get("accent", "cyan")
        accent = {"cyan": CYAN, "gold": GOLD, "green": GREEN, "danger": (255, 92, 134)}.get(accent_key, CYAN)
        target_rect = self._resolve_target_rect(cur.get("target"), app)
        self._draw_spotlight_mask(screen, target_rect, accent, t, is_frozen=is_frozen)

        # 划线演示：在蓝线中央画一条动态金色斜划箭头
        if cur.get("slash") and target_rect is not None:
            phase = (t * 1.4) % 1.0
            sx1, sy1 = target_rect.left + 16, target_rect.top + 16
            sx2, sy2 = target_rect.right - 16, target_rect.bottom - 16
            px = int(sx1 + (sx2 - sx1) * phase)
            py = int(sy1 + (sy2 - sy1) * phase)
            pygame.draw.line(screen, dim(GOLD, 0.55), (sx1, sy1), (sx2, sy2), 3)
            pygame.draw.line(screen, GOLD, (sx1, sy1), (px, py), 5)
            pygame.draw.circle(screen, WHITE, (px, py), 8)
            pygame.draw.circle(screen, GOLD, (px, py), 13, 2)

        # 实时强聚焦卡（_live_key 且非时停）无需额外假按钮，直接点高亮区域即可操作
        has_btn = is_frozen or not bool(cur.get("_live_key"))
        portrait = load_deepseek_mini(206 if is_frozen else 178)
        has_art = portrait is not None
        art_pad = 152 if has_art else 0
        cw = (980 if has_art else 880)
        ch = 242 if is_frozen else (204 if has_btn else 168)
        card = self._place_card_near(target_rect, cw, ch, is_frozen)
        panel(screen, card, fill=(9, 18, 30), line=accent, radius=20, width=3 if is_frozen else 2, alpha=248)
        pygame.draw.rect(screen, accent, (card.x + 24, card.y + 2, card.w - 48, 4), border_radius=2)

        # 大肥鱼（DeepSeek）缩小半身立绘：自然立在提示框左侧，头顶微出框更有对话陪伴感
        if portrait is not None:
            px = card.x + 12
            py = card.bottom - portrait.get_height() - 4
            glow(screen, px + portrait.get_width() // 2, card.centery, 110, accent, 0.16)
            screen.blit(portrait, (px, py))

        tx = card.x + 26 + art_pad
        tw = card.right - 30 - tx
        tag = cur.get("tag") or ("时停提示" if is_frozen else "操作提示")
        step_txt = "%d / %d" % (cur.get("step_idx", 1), cur.get("step_total", 1))
        if is_frozen:
            badge = pygame.Rect(tx, card.y + 20, 152, 34)
            panel(screen, badge, fill=(22, 44, 62), line=accent, radius=10, width=1, alpha=240)
            blit_text(screen, "⏸ 时停教学", badge.center, 18, accent, bold=True, anchor="center")
            blit_text(screen, tag, (badge.right + 16, badge.centery), 20, (196, 222, 240), bold=True, anchor="midleft")
        else:
            blit_text(screen, "● " + tag, (tx, card.y + 30), 20, accent, bold=True, anchor="midleft")
        if cur.get("step_total", 1) > 1 or is_frozen:
            blit_text(screen, step_txt, (card.right - 30, card.y + 30), 19, dim(accent, 0.92),
                      bold=True, mono=True, anchor="midright")

        body_y = card.y + (72 if is_frozen else 60)
        rich_text.draw_rich_wrap(
            screen, cur.get("text", ""), (tx, body_y),
            30 if is_frozen else 27, (246, 251, 255), tw,
            lh=44 if is_frozen else 40, accent=accent, shadow=1,
        )

        if has_btn:
            btn_lbl = cur.get("btn") or ("知道了 · 继续  (Space / 点击)" if is_frozen else "下一步")
            bw = min(390, int(text_w(btn_lbl, 21, bold=True)) + 58)
            bh = 48 if is_frozen else 44
            btn = pygame.Rect(card.right - 30 - bw, card.bottom - bh - 16, bw, bh)
            hov = mouse is not None and btn.collidepoint(mouse)
            panel(screen, btn, fill=(22, 46, 64) if hov else (14, 28, 42),
                  line=WHITE if hov else accent, radius=12, width=2 if hov else 1, alpha=244)
            blit_text(screen, btn_lbl, btn.center, 21 if is_frozen else 19,
                      WHITE if hov else mix(accent, WHITE, 0.35), bold=True, anchor="center")
            if cur.get("hint"):
                blit_text(screen, cur["hint"], (tx, btn.centery), 18,
                          (176, 204, 224), anchor="midleft")
            self.ui["next"] = btn
        elif cur.get("hint"):
            blit_text(screen, cur["hint"], (tx, card.bottom - 24), 17,
                      (176, 204, 224), anchor="midleft")
        self.ui["card"] = card
        self.ui["target"] = target_rect
        self.ui.update(self._draw_exit_pill(screen, mouse=mouse))
        return self.ui

    def _draw_exit_pill(self, screen, mouse=None):
        # 放在右上顶栏正下方，彻底避开「1/2 运行时层」文字
        er = pygame.Rect(W - 248, 94, 212, 46)
        hov = mouse is not None and er.collidepoint(mouse)
        panel(screen, er, fill=(34, 18, 26) if hov else (12, 20, 32),
              line=(255, 118, 138) if hov else (78, 102, 126), radius=12, width=1, alpha=228)
        blit_text(screen, "跳过 / 退出教学", er.center, 19,
                  WHITE if hov else (204, 222, 238), bold=True, anchor="center")
        self.ui["exit_tutorial"] = er
        return {"exit_tutorial": er}

    def _draw_graduation(self, screen, t, mouse=None):
        screen.fill((46, 50, 62), None, pygame.BLEND_RGB_MULT)
        rect = pygame.Rect(W // 2 - 510, H // 2 - 240, 1020, 480)
        glow(screen, rect.centerx, rect.centery, 540, GREEN, 0.14)
        panel(screen, rect, fill=(9, 20, 32), line=GREEN, radius=24, width=3, alpha=248)
        pygame.draw.rect(screen, GREEN, (rect.x + 30, rect.y + 3, rect.w - 60, 4), border_radius=2)
        blit_text(screen, "TUTORIAL COMPLETE  //  教学短层通关",
                  (rect.centerx, rect.y + 50), 19, GREEN, bold=True, mono=True, anchor="center")
        blit_text(screen, "恭喜！全部核心玩法都上手啦",
                  (rect.centerx, rect.y + 108), 44, WHITE, bold=True, anchor="center")
        rich_text.draw_rich_wrap(
            screen,
            "你已经亲手玩过右键普攻、工作内存、剪蓝线、领牌合成 ++、15 级属性、插件装配、商店、分支 MERGE/REVERT、特殊躲弹试炼、躲坏死弹与纠错修格。\n"
            "正式冒险中随时按【H】可翻看手册与图鉴，祝你远征顺利！",
            (rect.x + 68, rect.y + 180), 26, (232, 244, 254), rect.w - 136,
            lh=42, accent=CYAN,
        )
        b1 = pygame.Rect(rect.centerx - 375, rect.bottom - 104, 355, 64)
        b2 = pygame.Rect(rect.centerx + 20, rect.bottom - 104, 355, 64)
        for key, br, lbl, col in (
            ("go_entry", b1, "开启正式林海远征！", GREEN),
            ("exit_tutorial", b2, "先返回标题界面", CYAN),
        ):
            hov = mouse is not None and br.collidepoint(mouse)
            panel(screen, br, fill=(20, 46, 54) if hov else (13, 26, 38),
                  line=WHITE if hov else col, radius=14, width=2, alpha=244)
            blit_text(screen, lbl, br.center, 24, WHITE if hov else col, bold=True, anchor="center")
            self.ui[key] = br
        return self.ui
