# -*- coding: utf-8 -*-
"""独立 DeepSeek 新手教学层状态机混入模块（不触碰正式远征存档与正式关卡）。"""
import pygame

from memory_run.const import W, H, WHITE, CYAN, AMBER, GREEN, DIM, blit_text, panel, dim
from memory_run.content.tutorial_stage import (
    TUTORIAL_WELCOME, TUTORIAL_LESSONS, make_lesson_level,
)
from memory_run.platform import audio
from memory_run.run.runstate import RunState
from memory_run.ui import dialogue_ui
from memory_run.ui import redesign as R


class AppTutorialMixin:
    """为 App 提供独立 3 课 DeepSeek 新手教学层与首次启动欢迎对话浮窗。"""

    def _init_tutorial_state(self):
        self.tutorial_mode = False
        self.tutorial_phase = ""      # "welcome" | "pre" | "battle" | "post" | "done"
        self.tutorial_idx = 0
        self.tutorial_line = 0
        self.tutorial_ui = {}

    def maybe_open_first_run_welcome(self):
        """桌面端首次进入标题界面时弹出 DeepSeek 欢迎浮窗（无头测试不阻塞）。"""
        if self.headless:
            return False
        if self.manual is None or getattr(self.manual, "tutorial_prompted", False):
            return False
        self.manual.mark_tutorial_prompted()
        self.tutorial_mode = False
        self.tutorial_phase = "welcome"
        self.tutorial_line = 0
        return True

    def start_tutorial_stage(self, lesson_idx=0):
        """进入独立新手教学层（使用 DeepSeek 自机，不覆盖正式远征存档）。"""
        self.tutorial_mode = True
        self.tutorial_idx = max(0, min(len(TUTORIAL_LESSONS) - 1, int(lesson_idx)))
        self.tutorial_phase = "pre"
        self.tutorial_line = 0
        self.map_state = None
        self.runtime_session = None
        self.shop_session = None
        self.guardian_prompt = None
        self.girl_id = "deepseek"
        self.state = "tutorial_stage"
        self.unlock_manual("CONTROLS_CORE", toast=False)
        return True

    def _start_tutorial_lesson_battle(self):
        lesson = TUTORIAL_LESSONS[self.tutorial_idx]
        level = make_lesson_level(self.tutorial_idx)
        self.run = RunState(
            tutorial=False, seed=100 + self.tutorial_idx,
            girl_id="deepseek", level=level, deck_keys=list(lesson["deck"]),
        )
        for rc in lesson.get("dead_cells") or ():
            self.run.deck.grid.dead.add(tuple(rc))
        self.run.refs = 3
        self.tutorial_phase = "battle"
        self.start_battle()
        return True

    def _on_tutorial_battle_finished(self):
        b = self.battle
        if b is None:
            return
        if b.state == "clear":
            audio.play("clear")
            self.tutorial_phase = "post"
            self.tutorial_line = 0
            self.state = "tutorial_stage"
            if self.tutorial_idx == 0:
                self.unlock_manual("GC_CASCADE")
            elif self.tutorial_idx == 1:
                self.unlock_manual("CARD_COMBAT")
            elif self.tutorial_idx >= len(TUTORIAL_LESSONS) - 1:
                self.unlock_manual("QUALITY_CRASH")
                if self.manual is not None:
                    self.manual.mark_tutorial_done()
            return
        # 教学关内若意外阵亡：温和鼓励并满血重开本课，零挫败感
        audio.play("ui")
        self.notice = "DeepSeek：没关系！我把本课状态重置好了，再试一次吧～"
        self.notice_t = 3.2
        self._start_tutorial_lesson_battle()

    def leave_tutorial_stage(self, to_entry=False):
        self.tutorial_mode = False
        self.tutorial_phase = ""
        self.battle = None
        if to_entry:
            self.open_entry()
        else:
            self.state = "title"

    def tutorial_hud_tip(self):
        if not self.tutorial_mode or self.tutorial_phase != "battle":
            return ""
        lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, self.tutorial_idx))]
        return str(lesson.get("hud_tip") or "")

    # ------------------------------------------------------------ 标题首次欢迎浮窗
    def draw_tutorial_welcome(self):
        if self.tutorial_phase != "welcome":
            return
        lines = TUTORIAL_WELCOME
        idx = max(0, min(len(lines) - 1, int(self.tutorial_line)))
        line = lines[idx]
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((4, 8, 15, 168))
        self.screen.blit(ov, (0, 0))
        dialogue_ui.draw_pilot_stage(
            self.screen, girl_id="deepseek", cx=560, foot_y=1140,
            max_h=820, active=True, with_whale=True, t=self.t,
        )
        is_last = (idx >= len(lines) - 1)
        choices = (
            [
                ("start_tut", "进入新手教学层（推荐 · 约 2 分钟）", CYAN),
                ("skip_tut", "直接进入游戏（随时可在标题重开教学）", AMBER),
            ]
            if is_last else None
        )
        self.tutorial_ui = dialogue_ui.draw_avg_box(
            self.screen,
            speaker=line["speaker"],
            text=line["text"],
            t=self.t,
            accent=CYAN,
            tag=line.get("tag", ""),
            progress="%d / %d" % (idx + 1, len(lines)),
            choices=choices,
            skip_label="直接进游戏",
            next_label=None if is_last else "点击 / Space 继续",
            mouse=self._mouse_pos(),
        )

    def ev_tutorial_welcome(self, ev):
        lines = TUTORIAL_WELCOME
        is_last = (self.tutorial_line >= len(lines) - 1)
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("ui")
                self.tutorial_phase = ""
                return True
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                audio.play("ui")
                if not is_last:
                    self.tutorial_line += 1
                else:
                    self.start_tutorial_stage(0)
                return True
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            ui = self.tutorial_ui or {}
            skip_r = ui.get("skip")
            if skip_r is not None and skip_r.collidepoint(ev.pos):
                audio.play("ui")
                self.tutorial_phase = ""
                return True
            for key, rect in (ui.get("choices") or []):
                if rect.collidepoint(ev.pos):
                    audio.play("select")
                    if key == "start_tut":
                        self.start_tutorial_stage(0)
                    else:
                        self.tutorial_phase = ""
                    return True
            if not is_last:
                audio.play("ui")
                self.tutorial_line += 1
            return True
        return True

    # ------------------------------------------------------------ 独立教学层场景
    def draw_tutorial_stage(self):
        lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, self.tutorial_idx))]
        screen = self.screen
        screen.blit(R.background("runtime"), (0, 0))
        # 顶部教学课程进度条
        bar = pygame.Rect(140, 42, W - 280, 74)
        panel(screen, bar, fill=(8, 17, 29), line=dim(CYAN, 0.55), radius=20, width=2, alpha=224)
        blit_text(screen, "TUTORIAL SANDBOX  //  独立新手教学层",
                  (bar.x + 30, bar.y + 22), 12, CYAN, mono=True, bold=True, anchor="midleft")
        blit_text(screen, lesson["title"], (bar.x + 30, bar.y + 50), 25, WHITE,
                  bold=True, anchor="midleft")
        # 课程节点 1-2-3 指示
        for i in range(len(TUTORIAL_LESSONS)):
            cx = bar.right - 220 + i * 74
            cy = bar.centery
            done = i < self.tutorial_idx or (i == self.tutorial_idx and self.tutorial_phase == "post")
            cur = (i == self.tutorial_idx)
            col = GREEN if done else (CYAN if cur else (70, 92, 112))
            pygame.draw.circle(screen, (14, 28, 42), (cx, cy), 19)
            pygame.draw.circle(screen, col, (cx, cy), 19, 3 if cur else 2)
            blit_text(screen, str(i + 1), (cx, cy), 17, WHITE if (cur or done) else DIM,
                      bold=True, mono=True, anchor="center")

        seq = (lesson["pre_dialogue"] if self.tutorial_phase == "pre"
               else lesson["post_dialogue"])
        idx = max(0, min(len(seq) - 1, int(self.tutorial_line)))
        line = seq[idx]

        # 舞台立绘：左侧 DeepSeek + 小蓝鲸，右侧本课核心示范敌人（复用真实敌人图集）
        dialogue_ui.draw_pilot_stage(
            screen, girl_id="deepseek", cx=560, foot_y=1140,
            max_h=820, active=True, with_whale=True, t=self.t,
        )
        enemy_kind = line.get("enemy")
        if enemy_kind:
            dialogue_ui.draw_enemy_showcase(
                screen, enemy_kind, cx=1860, cy=560, size=310,
                accent=AMBER, active=True, t=self.t,
            )
            tag_box = pygame.Rect(1690, 770, 340, 48)
            panel(screen, tag_box, fill=(10, 18, 28), line=dim(AMBER, 0.72), radius=12, width=1, alpha=230)
            blit_text(screen, "本课核心敌人  ·  %s" % enemy_kind,
                      tag_box.center, 18, AMBER, bold=True, mono=True, anchor="center")

        is_last = (idx >= len(seq) - 1)
        is_final_post = (self.tutorial_phase == "post"
                         and self.tutorial_idx >= len(TUTORIAL_LESSONS) - 1)
        choices = None
        if is_last:
            if self.tutorial_phase == "pre":
                choices = [
                    ("go_battle", "开始第 %d 课实战演练" % lesson["step"], CYAN),
                    ("exit_tut", "退出教学返回标题", (150, 168, 188)),
                ]
            elif is_final_post:
                choices = [
                    ("go_entry", "开启正式远征（第一层 · 运行时层）", GREEN),
                    ("exit_tut", "返回标题界面", CYAN),
                ]
            else:
                choices = [
                    ("next_lesson", "进入第 %d 课" % (lesson["step"] + 1), CYAN),
                    ("exit_tut", "先回标题（稍后继续）", (150, 168, 188)),
                ]

        self.tutorial_ui = dialogue_ui.draw_avg_box(
            screen,
            speaker=line["speaker"],
            text=line["text"],
            t=self.t,
            accent=GREEN if self.tutorial_phase == "post" else CYAN,
            tag=line.get("tag", ""),
            progress="%d / %d" % (idx + 1, len(seq)),
            choices=choices,
            skip_label="跳过对话" if not is_last else "退出教学",
            next_label=None if is_last else "点击 / Space 下一句",
            mouse=self._mouse_pos(),
        )

    def ev_tutorial_stage(self, ev):
        lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, self.tutorial_idx))]
        seq = (lesson["pre_dialogue"] if self.tutorial_phase == "pre"
               else lesson["post_dialogue"])
        is_last = (self.tutorial_line >= len(seq) - 1)
        is_final_post = (self.tutorial_phase == "post"
                         and self.tutorial_idx >= len(TUTORIAL_LESSONS) - 1)

        def _trigger_primary():
            if self.tutorial_phase == "pre":
                audio.play("gcstart")
                self._start_tutorial_lesson_battle()
            elif is_final_post:
                audio.play("gcstart")
                self.leave_tutorial_stage(to_entry=True)
            else:
                audio.play("select")
                self.tutorial_idx += 1
                self.tutorial_phase = "pre"
                self.tutorial_line = 0

        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("ui")
                self.leave_tutorial_stage(to_entry=False)
                return
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                if not is_last:
                    audio.play("ui")
                    self.tutorial_line += 1
                else:
                    _trigger_primary()
                return
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            ui = self.tutorial_ui or {}
            skip_r = ui.get("skip")
            if skip_r is not None and skip_r.collidepoint(ev.pos):
                audio.play("ui")
                if not is_last:
                    self.tutorial_line = len(seq) - 1
                else:
                    self.leave_tutorial_stage(to_entry=False)
                return
            for key, rect in (ui.get("choices") or []):
                if rect.collidepoint(ev.pos):
                    if key in ("go_battle", "next_lesson", "go_entry"):
                        _trigger_primary()
                    else:
                        audio.play("ui")
                        self.leave_tutorial_stage(to_entry=False)
                    return
            if not is_last:
                audio.play("ui")
                self.tutorial_line += 1
