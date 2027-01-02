# -*- coding: utf-8 -*-
"""App 覆盖层与全局系统菜单解耦模块（教学手册 / 敌人图鉴 / 全局暂停）。

从 ``ui/app.py`` 抽离高内聚交互，降低主状态机耦合度，保持 ``App`` 对外方法契约不变。
"""
import pygame

from memory_run.const import W, WHITE, CYAN, blit_text, panel
from memory_run.platform import audio
from memory_run.content.enemy_codex import CODEX_ENTRIES, entry_for_kind
from memory_run.content.manual_catalog import entry_for_id as manual_entry_for_id
from memory_run.run.codex import CodexError
from memory_run.ui import codex_ui


class AppOverlayMixin:
    """为 App 提供渐进式教学手册、敌人图鉴与全场景暂停菜单。"""

    # ================================================================ 渐进式教学手册
    def unlock_manual(self, entry_id, toast=True):
        """首次接触某机制时自动纳入手册；toast=True 时弹出右上角非阻塞提示。"""
        if not hasattr(self, "manual") or self.manual is None:
            return False
        if self.manual.unlock(entry_id):
            if toast and not self.headless:
                entry = manual_entry_for_id(entry_id)
                if entry is not None:
                    self.manual_toast_entry = entry
                    self.manual_toast_age = 0.0
            return True
        return False

    def _manual_observe_run(self):
        """按当前运行状态自动收录已接触到的全局机制（插件/MERGE/REVERT/内存扩容）。"""
        if self.run is not None:
            if getattr(self.run, "plugins", None):
                self.unlock_manual("PLUGINS_SETS")
            deck = getattr(self.run, "deck", None)
            if deck is not None and deck.grid.w * deck.grid.h > 20:
                self.unlock_manual("MEMORY_EXPANSION")
        if self.map_state is not None:
            if (int(getattr(self.map_state, "revert_left", 0) or 0) > 0
                    or int(getattr(self.map_state, "merge_left", 0) or 0) > 0):
                self.unlock_manual("REWIND_JUMP")

    def _manual_observe_battle(self):
        b = self.battle
        if b is None:
            return
        if self.run is not None and int(self.run.stats.get("gc", 0) or 0) > 0:
            self.unlock_manual("GC_CASCADE")
        if b.quality() < 75.0 or bool(getattr(b.deck.grid, "dead", ())):
            self.unlock_manual("QUALITY_CRASH")

    def open_manual(self, from_state=None, entry_id=None):
        src = from_state or self.state
        if src == "manual":
            return
        self._cancel_drag(src)
        self.manual_from = src
        self.manual_toast_age = 99.0
        entries = self.manual.unlocked_entries()
        target_id = entry_id or self.manual.latest_unread
        self.manual_sel = 0
        if target_id and entries:
            for i, e in enumerate(entries):
                if e.id == target_id:
                    self.manual_sel = i
                    break
        if entries:
            self.manual.mark_read(entries[self.manual_sel].id)
        self.manual_scroll = max(0, self.manual_sel - 4)
        self.state = "manual"

    def close_manual(self):
        target = self.manual_from if self.manual_from not in (None, "manual") else "title"
        if target == "battle" and self.battle is None:
            target = "map" if self.map_state is not None else "title"
        self.state = target

    def ev_manual(self, ev):
        entries = self.manual.unlocked_entries()
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_h):
                audio.play("ui")
                self.close_manual()
                return
            if entries and ev.key in (pygame.K_UP, pygame.K_w):
                self.manual_sel = max(0, self.manual_sel - 1)
                self.manual.mark_read(entries[self.manual_sel].id)
                self.manual_scroll = min(self.manual_scroll, self.manual_sel)
                audio.play("ui")
                return
            if entries and ev.key in (pygame.K_DOWN, pygame.K_s):
                self.manual_sel = min(len(entries) - 1, self.manual_sel + 1)
                self.manual.mark_read(entries[self.manual_sel].id)
                if self.manual_sel >= self.manual_scroll + 8:
                    self.manual_scroll = self.manual_sel - 7
                audio.play("ui")
                return
        elif ev.type == pygame.MOUSEWHEEL and entries:
            self.manual_scroll = max(0, min(max(0, len(entries) - 1),
                                            self.manual_scroll - int(ev.y)))
            return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self._handle_archive_tab(ev.pos):
                return
            close_r = self.ui.get("close") if isinstance(self.ui, dict) else None
            if close_r is not None and close_r.collidepoint(ev.pos):
                audio.play("ui")
                self.close_manual()
                return
            for idx, rr in (self.ui.get("rows") or []):
                if rr.collidepoint(ev.pos) and 0 <= idx < len(entries):
                    self.manual_sel = idx
                    self.manual.mark_read(entries[idx].id)
                    audio.play("ui")
                    return

    # ================================================================ 敌人图鉴
    def _codex_clear_pending(self):
        """清掉当前战斗的首次介绍队列；不触碰已写入的收录记录。"""
        self.codex_intro = None
        self.codex_intro_queue = []
        self.codex_intro_pos = 0
        self.codex_intro_total = 0

    def _codex_observe_battle(self):
        """只读扫描战场节点，把尚未收录的真实敌人排入首次介绍队列。"""
        battle = self.battle
        if (not self.codex_interactive or battle is None
                or not self.codex.available):
            return
        graph = getattr(battle, "graph", None)
        if graph is None:
            return
        pending = {entry.kind for entry in self.codex_intro_queue}
        if self.codex_intro is not None:
            pending.add(self.codex_intro.kind)
        added = 0
        for node in list(graph.nodes):
            entry = entry_for_kind(getattr(node, "kind", ""))
            if entry is None or self.codex.contains(entry.kind):
                continue
            if entry.kind in pending:
                continue
            self.codex_intro_queue.append(entry)
            pending.add(entry.kind)
            added += 1
        if self.codex_intro is None and self.codex_intro_queue:
            self.codex_intro_total = len(self.codex_intro_queue)
            self.codex_intro_pos = 1
            self.codex_intro = self.codex_intro_queue.pop(0)
        elif added and self.codex_intro is not None:
            self.codex_intro_total += added

    def _codex_confirm_intro(self):
        """确认当前首次介绍：先落盘收录，再展示队列中的下一条。"""
        entry = self.codex_intro
        if entry is None:
            return False
        try:
            newly = self.codex.record(entry.kind)
            audio.play("meta" if newly else "ui")
        except CodexError as exc:
            audio.play("deny")
            self.notice = "图鉴收录失败：%s" % exc
            self.notice_t = 4.0
        self.codex_intro = None
        if self.codex_intro_queue:
            self.codex_intro = self.codex_intro_queue.pop(0)
            self.codex_intro_pos += 1
        else:
            self.codex_intro_pos = 0
            self.codex_intro_total = 0
        return True

    def _codex_total(self):
        tab = getattr(self, "codex_tab", "enemy")
        return codex_ui.codex_item_count(tab)

    def _codex_scroll_to_selected(self):
        total = self._codex_total()
        if total <= 0:
            self.codex_sel = self.codex_scroll = 0
            return
        self.codex_sel = max(0, min(total - 1, int(self.codex_sel)))
        max_scroll = max(0, total - codex_ui.LIST_ROWS)
        if self.codex_sel < self.codex_scroll:
            self.codex_scroll = self.codex_sel
        elif self.codex_sel >= self.codex_scroll + codex_ui.LIST_ROWS:
            self.codex_scroll = self.codex_sel - codex_ui.LIST_ROWS + 1
        self.codex_scroll = max(0, min(max_scroll, int(self.codex_scroll)))

    def open_codex(self, from_state=None, tab="enemy"):
        """打开三合一图鉴查看页（敌人图鉴 / 卡牌图鉴 / 插件图鉴）；只读不改记录。"""
        if from_state is None:
            from_state = "pause" if self.state == "pause" else "title"
        self.codex_from = from_state if from_state in ("title", "pause") else "title"
        self.codex_tab = tab if tab in ("enemy", "card", "plugin") else "enemy"
        self.codex_sel = 0
        if self.codex_tab == "enemy" and self.codex.available:
            for idx, entry in enumerate(CODEX_ENTRIES):
                if self.codex.contains(entry.kind):
                    self.codex_sel = idx
                    break
        self.codex_scroll = 0
        self._codex_scroll_to_selected()
        self.state = "codex"

    def switch_codex_tab(self, tab):
        if tab not in ("enemy", "card", "plugin"):
            return
        if getattr(self, "codex_tab", "enemy") == tab:
            return
        self.codex_tab = tab
        self.codex_sel = 0
        self.codex_scroll = 0
        if tab == "enemy" and self.codex.available:
            for idx, entry in enumerate(CODEX_ENTRIES):
                if self.codex.contains(entry.kind):
                    self.codex_sel = idx
                    break
        self._codex_scroll_to_selected()

    def close_codex(self):
        """返回打开来源：标题回标题，暂停回暂停（战斗仍冻结）。"""
        self.state = self.codex_from if self.codex_from in ("title", "pause") else "title"

    def codex_move(self, delta):
        self.codex_sel += int(delta)
        self._codex_scroll_to_selected()

    def codex_page(self, direction):
        self._codex_scroll_to_selected()
        self.codex_scroll += int(direction) * codex_ui.LIST_ROWS
        total = self._codex_total()
        max_scroll = max(0, total - codex_ui.LIST_ROWS)
        self.codex_scroll = max(0, min(max_scroll, self.codex_scroll))
        self.codex_sel = min(max(0, total - 1), self.codex_scroll)

    def ev_codex_intro(self, ev):
        if not self.codex_intro:
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._codex_confirm_intro()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and getattr(ev, "button", None) == 1:
            rect = self.ui.get("confirm")
            if rect is not None and rect.collidepoint(ev.pos):
                self._codex_confirm_intro()

    def ev_codex(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                audio.play("ui")
                self.close_codex()
            elif ev.key in (pygame.K_LEFT, pygame.K_a):
                order = ("enemy", "card", "plugin")
                cur = getattr(self, "codex_tab", "enemy")
                idx = (order.index(cur) - 1) % len(order) if cur in order else 0
                audio.play("ui")
                self.switch_codex_tab(order[idx])
            elif ev.key in (pygame.K_RIGHT, pygame.K_d):
                order = ("enemy", "card", "plugin")
                cur = getattr(self, "codex_tab", "enemy")
                idx = (order.index(cur) + 1) % len(order) if cur in order else 0
                audio.play("ui")
                self.switch_codex_tab(order[idx])
            elif ev.key in (pygame.K_UP, pygame.K_w):
                audio.play("select")
                self.codex_move(-1)
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                audio.play("select")
                self.codex_move(1)
            elif ev.key == pygame.K_HOME:
                audio.play("select")
                self.codex_sel = 0
                self._codex_scroll_to_selected()
            elif ev.key == pygame.K_END:
                audio.play("select")
                self.codex_sel = max(0, self._codex_total() - 1)
                self._codex_scroll_to_selected()
            elif ev.key == pygame.K_PAGEUP:
                audio.play("select")
                self.codex_page(-1)
            elif ev.key == pygame.K_PAGEDOWN:
                audio.play("select")
                self.codex_page(1)
            return
        if ev.type == pygame.MOUSEWHEEL:
            audio.play("select")
            if getattr(ev, "y", 0) > 0:
                self.codex_page(-1)
            elif getattr(ev, "y", 0) < 0:
                self.codex_page(1)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and getattr(ev, "button", None) == 1:
            if self._handle_archive_tab(ev.pos):
                return
            for tab_key in ("enemy", "card", "plugin"):
                tr = self.ui.get("codex_tab_" + tab_key)
                if tr is not None and tr.collidepoint(ev.pos):
                    audio.play("ui")
                    self.switch_codex_tab(tab_key)
                    return
            back = self.ui.get("back")
            if back is not None and back.collidepoint(ev.pos):
                audio.play("ui")
                self.close_codex()
                return
            for idx, rect in (self.ui.get("rows") or {}).items():
                if rect.collidepoint(ev.pos):
                    audio.play("select")
                    self.codex_sel = int(idx)
                    self._codex_scroll_to_selected()
                    return

    # ------------------------------------------------------------ 游戏设置界面
    def open_settings(self, from_state=None):
        if from_state is None:
            from_state = "pause" if self.state == "pause" else "title"
        self.settings_from = from_state if from_state in ("title", "pause") else "title"
        self.state = "settings"

    def close_settings(self):
        self.state = getattr(self, "settings_from", "title") if getattr(self, "settings_from", "title") in ("title", "pause") else "title"

    def ev_settings(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                audio.play("ui")
                self.close_settings()
            return
        if ev.type != pygame.MOUSEBUTTONDOWN or getattr(ev, "button", None) != 1:
            return
        pos = ev.pos
        st = getattr(self, "settings", None)
        if st is None:
            return
        k = self._hit(pos)
        if k is None:
            return
        if k == "back":
            audio.play("ui")
            self.close_settings()
        elif k == "vol_down":
            v = st.adjust_volume(-10)
            audio.play("select")
            self.notice = "主音量：%d%%" % v
            self.notice_t = 1.4
        elif k == "vol_up":
            v = st.adjust_volume(10)
            audio.play("select")
            self.notice = "主音量：%d%%" % v
            self.notice_t = 1.4
        elif k == "toggle_mute":
            m = st.toggle_mute()
            if not m:
                audio.play("ui")
            self.notice = "已静音" if m else "已恢复声音"
            self.notice_t = 1.4
        elif k == "test_audio":
            audio.play("win", 0.85, gap=0)
            self.notice = "音频测试：主音量 %d%%" % st.volume
            self.notice_t = 1.6
        elif k == "bright_down":
            b = st.adjust_brightness(-5)
            audio.play("ui")
            self.notice = "画面亮度：%d%%" % b
            self.notice_t = 1.4
        elif k == "bright_up":
            b = st.adjust_brightness(5)
            audio.play("ui")
            self.notice = "画面亮度：%d%%" % b
            self.notice_t = 1.4
        elif k == "bright_reset":
            st.data["brightness"] = 100
            st.save()
            audio.play("ui")
            self.notice = "画面亮度已恢复默认 100%"
            self.notice_t = 1.4
        elif k == "toggle_fullscreen":
            audio.play("ui")
            self.toggle_fullscreen()
        elif isinstance(k, str) and k.startswith("dash_"):
            code = k[5:]
            st.set_dash_key(code)
            audio.play("select")
            self.notice = "冲刺键已切换为：%s" % code
            self.notice_t = 1.8
        elif k == "reset_all":
            st.reset_defaults()
            audio.play("ui")
            self.notice = "已恢复全部默认设置"
            self.notice_t = 1.8

    def _handle_archive_tab(self, pos):
        """在教学手册 / 敌人图鉴 / 操作速查之间点击顶部标签无缝切换，并继承原返回来源。"""
        if not isinstance(self.ui, dict):
            return False
        origin = (self.manual_from if self.state == "manual"
                  else (self.codex_from if self.state == "codex"
                        else getattr(self, "help_from", "title")))
        if origin in ("manual", "codex", "help"):
            origin = "title"
        for tkey, target in (("tab_manual", "manual"), ("tab_codex", "codex"), ("tab_help", "help")):
            r = self.ui.get(tkey)
            if r is not None and r.collidepoint(pos):
                if self.state != target:
                    audio.play("ui")
                    if target == "manual":
                        self.open_manual(origin)
                    elif target == "codex":
                        self.open_codex(origin)
                    else:
                        self.help_from = origin
                        self.state = "help"
                return True
        return False

    # ================================================================ 全场景暂停菜单
    def _cancel_drag(self, src):
        # An overlay can receive the release event instead of the battle.
        if src == "deck" and self.editor is not None and self._deck_holding():
            self.editor.key(pygame.K_ESCAPE)
        if src == "battle":
            self.card_press = None
            if self.battle is not None:
                self.battle.edge_drag = None
                self.battle.slash = []

    def open_pause(self, from_state=None):
        """随时进入系统暂停菜单，记录来源界面以便无损恢复。"""
        src = from_state or self.state
        if src == "pause":
            return
        self._cancel_drag(src)
        self.pause_from = src
        self.state = "pause"

    def close_pause(self):
        """退出暂停菜单，恢复到暂停前的界面。"""
        target = getattr(self, "pause_from", "battle") or "battle"
        if target == "battle" and self.battle is None:
            target = "map" if self.map_state is not None else "title"
        self.state = target

    def _global_pause_rect(self):
        """非战斗界面的统一轻量菜单按钮（与透明顶部 HUD 对齐，不遮挡层数）。"""
        if self.state in ("map", "deck"):
            return pygame.Rect(W - 600, 44, 120, 44)
        if self.state in ("shop", "runtime_room"):
            return pygame.Rect(W - 196, 16, 124, 40)
        return None

    def _draw_global_pause_button(self):
        pr = self._global_pause_rect()
        if pr is None:
            return
        if self.state == "shop" and (
                self.shop_sell_open or self.shop_replace_item is not None
                or getattr(self, "shop_tuning_open", False)):
            return
        hov = pr.collidepoint(self._mouse_pos())
        s = pygame.Surface((pr.w, pr.h), pygame.SRCALPHA)
        pygame.draw.rect(s, (22, 34, 48, 200) if hov else (9, 16, 26, 126),
                         s.get_rect(), border_radius=12)
        pygame.draw.rect(s, (CYAN if hov else (106, 146, 174)) + (210 if hov else 96,),
                         s.get_rect(), 1, border_radius=12)
        self.screen.blit(s, pr.topleft)
        ix, iy = pr.x + 18, pr.centery - 7
        pygame.draw.rect(self.screen, WHITE if hov else CYAN, (ix, iy, 4, 14), border_radius=1)
        pygame.draw.rect(self.screen, WHITE if hov else CYAN, (ix + 8, iy, 4, 14), border_radius=1)
        blit_text(self.screen, "菜单", (pr.x + 42, pr.centery), 16,
                  WHITE if hov else (214, 232, 246), bold=True, anchor="midleft")
        if isinstance(self.ui, dict):
            self.ui["global_pause"] = pr

    def ev_pause(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            audio.play("ui")
            self.close_pause()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k is None:
                return
            audio.play("ui")
            if k == "resume":
                self.close_pause()
            elif k == "mute":
                muted = audio.toggle_mute()
                self.notice = "已静音" if muted else "声音已开启"
                self.notice_t = 1.2
            elif k in ("archive", "manual"):
                self.open_manual("pause")
            elif k == "help":
                self.help_from = "pause"
                self.state = "help"
            elif k == "codex":
                self.open_codex("pause")
            elif k == "menu":
                if self.map_state is not None and self.run is not None:
                    if not self.save_map_session():
                        self.notice = "保存失败，已保留当前远征。请检查存储空间或写入权限后重试。"
                        self.notice_t = 5.0
                        audio.play("deny")
                        return
                    self.notice = "当前远征进度已自动保存"
                    self.notice_t = 2.6
                self.guardian_prompt = None
                self.shop_tuning_open = False
                self.shop_sell_open = False
                self.shop_replace_item = None
                self.tutorial_mode = False
                self.tutorial_phase = ""
                self.battle = None
                self.state = "title"
            elif k == "abandon":
                if getattr(self, "tutorial_mode", False):
                    self.leave_tutorial_stage(to_entry=False)
                else:
                    self.run.refs = 0
                    self.end_run(False)
