# -*- coding: utf-8 -*-
"""《EXORIA》主循环与状态机。"""
import argparse
import copy
import math
import os
import random
import sys
import traceback

import pygame

from memory_run.const import *
from memory_run.platform import audio
from memory_run.core.cards import CARD_DEFS
from memory_run.content import (DEFAULT_GIRL_ID, GIRL_BY_ID, TUTORIAL_COUNT,
                                RUN_ROOMS)
from memory_run.content.level_schema import load_levels, enemy_group
from memory_run.core.final_contract import marked_enemy_debt_id
from memory_run.content.content_pools import get_event, get_reward, get_punishment
from memory_run.content.level_catalog import BOSS_FALLBACK_LEVEL, BOSS_LEVEL_CODES
from memory_run.ui import layout as L
from memory_run.ui.battle_factory import create_battle
from memory_run.run.runstate import DEFAULT_DECK, REF_START, RunState
from memory_run.run.mapstate import GOP_START, MERGE_LIMIT, REVERT_LIMIT, JUMP_LIMIT, MapState
from memory_run.run.merge_effects import apply_merge_outcome, roll_merge_outcome
from memory_run.run.shop import ShopSession, infer_shop_segment
from memory_run.run.runtime_flow import RuntimeSession
from memory_run.run.node_scaling import scale_node_content
from memory_run.run import battle_rewards as BR
from memory_run.content.shop_names import shop_name
from memory_run.run.mapsave import (
    SAVE_PATH, SaveError, capture_run, load_map_state, load_session,
    restore_run, save_session as save_map_file,
)
from memory_run.content.enemy_codex import CODEX_ENTRIES, entry_for_kind
from memory_run.run.codex import CodexError, CodexStore
from memory_run.run.manual_store import ManualStore
from memory_run.content.manual_catalog import entry_for_id as manual_entry_for_id
from memory_run.ui import codex_ui
from memory_run.ui import manual_ui
from memory_run.ui import settings_ui
from memory_run.ui import dialogue_ui
from memory_run.ui import loss_popup
from memory_run.ui.app_overlay import AppOverlayMixin
from memory_run.ui.app_tutorial import AppTutorialMixin
from memory_run.ui.window_fx import WindowZoomer
from memory_run.ui import boss_intro
from memory_run.ui.deckui import DeckEditor
from memory_run.ui.warehouse import WarehouseScene
from memory_run.ui.guardian_notice import draw_guardian_notice
from memory_run.ui.entry import draw_entry, layer_for_seed
from memory_run.ui.level_editor_scene import LevelEditorScene
from memory_run.ui.map_redesign import MapSceneRedesign as MapScene
from memory_run.ui.map_scene import node_preview_info
from memory_run.ui import title_scene, startup_scene
from memory_run.ui.render import BattleRenderer
from memory_run.ui.runtime_rooms import draw_runtime_session
from memory_run.ui import reward_picker
from memory_run.ui.shopui import draw_shop_v2
from memory_run.ui.settlement_scene import draw_settlement
from memory_run.ui import objective_ui
from memory_run.ui.screens import (
    draw_title, draw_help, draw_pause, draw_end, button, draw_title_bg,
    draw_shop, draw_level_select, draw_card_select,
)

TITLE = "EXORIA"

# BOSS_LEVEL_CODES / BOSS_FALLBACK_LEVEL 由 content.level_catalog 统一提供；
# 保留本模块导入名 BOSS_LEVEL_CODES 供既有测试与调用方兼容。


class App(AppOverlayMixin, AppTutorialMixin):
    def __init__(self, fullscreen=False, headless=False, scale=1.0,
                 codex_store=None, codex_path=None, manual_store=None):
        self.headless = headless
        self.scale = float(scale)
        if headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        # 512 样本 @44.1k ≈ 11.6ms：兼容性与延迟的折中
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.fullscreen = fullscreen and not headless
        # 画布固定 2560×1440；窗口只负责等比显示，不切换桌面分辨率。
        if self.fullscreen:
            info = pygame.display.Info()
            size = (info.current_w or W, info.current_h or H)
            flags = pygame.NOFRAME
        else:
            # 窗口模式按屏幕尺寸收缩，避免窗口超出屏幕。
            self.scale = self._fit_scale(self.scale)
            size = (max(1, int(W * self.scale)), max(1, int(H * self.scale)))
            flags = 0
        try:
            self.window = pygame.display.set_mode(size, flags)
        except Exception:
            self.window = pygame.display.set_mode((W, H))
            self.scale = 1.0
            self.fullscreen = False
        # 始终先画到逻辑画布，再由 _present() 等比缩放 + 黑边输出。
        self.canvas = pygame.Surface((W, H))
        self.screen = self.canvas
        self._update_view()
        self.audio_ok = audio.init()
        audio.play("gcstart", 0.38, gap=0)
        self.clock = pygame.time.Clock()
        self.t = 0.0
        self.state = "title"
        self.boot_t = 0.0
        # #307：只在默认场景标题的首次启动播一次冷启动词标；无头、终端标题
        # 和素材缺失都保留原来的直接进标题流程。
        if (not self.headless and startup_scene.assets_ready()
                and startup_scene.prepare()):
            self.state = "boot"
        self.girl_id = DEFAULT_GIRL_ID
        self.levels = load_levels()
        self.level_index = 0
        self.card_counts = {key: 0 for key in CARD_DEFS}
        self.last_deck_keys = []
        self.editor_scene = None
        self.run = None
        self.map_state = None
        self.map_scene = None
        self.guardian_prompt = None
        self._guardian_ack = set()
        self.loss_notice = None
        self.loss_popup_ui = {}
        self.gain_notice = None
        self.gain_popup_ui = {}
        self.runtime_session = None
        self.map_layer_index = 0
        self.battle = None
        self.editor = None
        self.renderer = BattleRenderer()
        self.ui = {}
        self.result = None
        self.reward_options = []
        self.choice_mode = "card"
        self.pending_boss = False
        self.pending_module = False
        self.safehouse = False
        self.shop_items = []
        self.shop_from = "deck"
        self._shop_deck_context = "initial"
        self.shop_session = None
        self.shop_sessions = {}
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_sell_page = 0
        self.shop_tuning_open = False
        self.prep_context = "initial"
        self.settlement = None
        self.settlement_cards = []
        self.settlement_picked = []
        self.death_reason = ""
        self.last_failed_objective = None
        self._finished_handled = False
        self.help_from = "title"
        self.pause_from = "battle"
        self.notice = ""
        self.notice_t = 0.0
        # 正式入口：每次新局自动随机种子，不再在界面暴露手动种子/重掷
        self.entry_seed = random.randrange(1, 10 ** 6)
        self._seed_pinned = False
        self._generated_entry_layer = None
        self.entry_layer = None
        self.entry_placeholder = False
        self.entry_has_save = False
        self.entry_progress = None
        self.entry_save_girl = None
        if not self.audio_ok:
            self.notice = "音频设备不可用；画面与操作不受影响"
            self.notice_t = 4.0
        self.shot_mode = False
        self.card_press = None
        self.window_fx = WindowZoomer(instant=bool(headless))
        self.boss_intro = boss_intro.BossIntroOverlay()
        self._pending_boss_intro = None
        from memory_run.ui import ui_feel
        self.feel = ui_feel.FX
        self.feel.set_instant(bool(headless))
        self._feel_sig = None
        # 敌人图鉴（#292）：记录跨局保存在 save/codex.json。无头模式默认
        # 不弹阻塞式首次介绍、只用内存记录，避免旧的自动化流程被弹窗卡住
        # 或把遭遇写进真实存档；显式传 codex_store / codex_path 即启用完整
        # 交互（本单测试即如此）。真实桌面运行始终启用默认记录文件。
        if codex_store is not None:
            self.codex = codex_store
        elif codex_path is not None:
            self.codex = CodexStore(codex_path)
        elif headless:
            self.codex = CodexStore(None)
        else:
            self.codex = CodexStore()
        self.codex_interactive = bool(
            codex_store is not None or codex_path is not None or not headless)
        self.codex_intro = None
        self.codex_intro_queue = []
        self.codex_intro_pos = 0
        self.codex_intro_total = 0
        self.codex_from = "title"
        self.codex_sel = 0
        self.codex_scroll = 0
        # 渐进式《教学手册》：首次遇到新机制自动收录并提示，未遇机制不提前展示。
        if manual_store is not None:
            self.manual = manual_store
        else:
            self.manual = ManualStore(None if headless else ManualStore().path)
        self.manual_from = "title"
        self.manual_sel = 0
        self.manual_scroll = 0
        self.manual_toast_entry = None
        self.manual_toast_age = 99.0
        self.manual_toast_rect = None
        self._init_tutorial_state()
        self.codex_tab = "enemy"
        self.settings_from = "title"
        self.settings = settings_ui.SettingsStore(persist=not headless)
        if self.state == "title":
            self.maybe_open_first_run_welcome()

    # ================================================================ 流程
    def new_run(self, level=None, deck_keys=None):
        # 兼容旧测试/旧调用：new_run(False) / new_run(True) 都从第一关开始。
        if isinstance(level, bool):
            level = None
        if level is None:
            if not self.levels:
                self.notice = "没有可加载的自定义关卡"
                self.notice_t = 2.0
                return
            level = self.levels[0]
        if self._is_shop_level(level):
            return self.start_shop_level(level)
        if deck_keys is None:
            deck_keys = [key for key, count in self.card_counts.items()
                         for _ in range(count)]
        self.last_deck_keys = list(deck_keys)
        self.run = RunState(level=level, deck_keys=deck_keys,
                            girl_id=self.girl_id)
        self.runtime_session = None
        self.safehouse = False
        self.prep_context = "initial"
        self.start_battle()

    def start_battle(self):
        if not self.run or not self.run.room:
            self.end_run(True)
            return
        self._record_unvisited_final_marked_debts()
        self.run.begin_room()
        self._codex_clear_pending()
        self.battle = create_battle(self.run)
        if self.map_state is not None and not getattr(self, "tutorial_mode", False):
            self.battle.expedition_layer = self.map_layer_index + 1
        self.battle.allow_ref_revive = not bool(getattr(self, "tutorial_mode", False))
        self.state = "battle"
        self._finished_handled = False
        self.result = None
        self.last_failed_objective = None
        self.safehouse = False
        self.card_press = None
        audio.play("gcstart", 0.7)
        self._codex_observe_battle()
        if hasattr(self, "boss_intro"):
            self.boss_intro.skip()
            self._pending_boss_intro = None
            if not self.headless:
                bid = boss_intro.detect_boss_id(self.battle)
                if bid:
                    # 守卫/大 Boss 出场时优先播放登场特写，结束后再展示首次遭遇图鉴介绍
                    self.boss_intro.start(bid)
        self.unlock_manual("REFCOUNT_CUT")
        self.unlock_manual("MEMORY_WORK", toast=False)
        self.unlock_manual("DASH_FOCUS", toast=False)
        self._manual_observe_run()

    def end_run(self, victory):
        self.run.victory = victory
        self.run.ended = True
        self._codex_clear_pending()
        self.battle = None
        self.state = "end"
        audio.play("win" if victory else "death")

    def on_battle_finished(self):
        self._codex_clear_pending()
        if self._finished_handled or not self.battle:
            return
        self._finished_handled = True
        self.card_press = None
        if getattr(self, "tutorial_mode", False):
            self._on_tutorial_battle_finished()
            return
        b = self.battle
        res = b.result or {}
        if res.get("cleared"):
            self.run.hp = max(1, int(b.hp))
            self.result = res
            self.battle = None
            if self.map_state is not None:
                node = self.map_state.commit(self.map_state.head)
                if not node:
                    self.state = "map"
                    return
                if "objective_mode" not in res:
                    # 兼容旧测试/外部直接写入的最小 result：保持原来的立即提交行为。
                    if not self.map_complete():
                        self.notice = self.map_state.last_error or "地图提交失败"
                        self.notice_t = 2.0
                    if node.get("type") == "guardian":
                        self.end_run(True)
                    else:
                        self.state = "map"
                    return
                node_type = node.get("type") or "battle"
                if node_type not in ("battle", "boss", "guardian"):
                    node_type = "battle"
                settlement = BR.make_settlement(
                    res.get("objective_mode") or "ANNIHILATE",
                    node_type, res.get("hp_spent", 0.0),
                    layer_index=self.map_layer_index)
                applied = BR.apply_settlement(self.run, settlement)
                settlement["applied"] = applied
                # 触发运行层战后插件钩子（离线同步回血、清场返现等）
                try:
                    from memory_run.run import plugin_runtime as pr
                    pr.dispatch_hook(self.run, "RUN_ROOM_CLEARED", {
                        "node_type": node_type,
                        "layer": str((self.map_state.data or {}).get("layer") or "runtime"),
                    })
                except Exception:
                    pass
                # 先入账再 complete，使地图回溯快照包含本次奖励。
                if not self.map_state.complete():
                    self.notice = self.map_state.last_error or "地图提交失败"
                    self.notice_t = 2.0
                    self.state = "map"
                    return
                self.settlement = settlement
                self.settlement_picked = []
                self.settlement_cards = (
                    BR.draw_boss_card_choices(self.run,
                                              settlement.get("card_choices", 5))
                    if settlement.get("kind") == "boss" else [])
                self.state = "settlement"
                return
            # 当前自定义关卡没有通关奖励；直接结算。
            self.end_run(True)
        else:
            self.death_reason = b.ending or "hp"
            # 只留给重试页做目标失败文案；HP 归零的 REF 免死已在战中直接触发。
            self.last_failed_objective = b.objective_state
            self.battle = None
            if int(getattr(self.run, "refs", 0) or 0) > 0:
                self.run.refs -= 1
                self.state = "retry"
            else:
                self.end_run(False)

    def _start_next_formal_layer(self):
        """第一层守卫结算后进入第二层：同一 RunState，换成第二层 30 节点新地图。"""
        from memory_run.content import expanded_maps
        try:
            data = expanded_maps.generate_default(self.run.seed, "application")
        except Exception as exc:
            self.notice = "第二层地图生成失败：%s" % exc
            self.notice_t = 3.0
            return False
        self.map_layer_index = int(getattr(self, "map_layer_index", 0)) + 1
        self.settlement = None
        self.settlement_cards = []
        self.settlement_picked = []
        if not self.start_map(data):
            return False
        try:
            from memory_run.run import plugin_runtime as pr
            pr.set_layer_token(self.run, "layer_%d_application" % int(self.map_layer_index))
            pr.dispatch_hook(self.run, "RUN_LAYER_STARTED", {
                "layer": "application", "layer_index": int(self.map_layer_index),
            })
        except Exception:
            pass
        self.unlock_manual("APP_LAYER")
        from memory_run.content import narration as _nar
        self.notice = "进入第二层 · %s｜%s" % (
            expanded_maps.map_name("application", data["map_key"]),
            _nar.ENTER_LAYER2_LINE,
        )
        self.notice_t = 4.5
        audio.play("gcstart")
        return True

    def _finish_settlement(self):
        sd = self.settlement
        if sd is None:
            return
        kind = sd.get("kind")
        if kind == "boss":
            need = int(sd.get("card_pick", 2) or 0)
            if len(self.settlement_picked) < need:
                return
            for i in sorted(self.settlement_picked):
                if 0 <= i < len(self.settlement_cards):
                    self.run.add_card(self.settlement_cards[i])
        elif kind == "guardian_enter_next":
            if self._start_next_formal_layer():
                self.save_map_session()
            return
        elif kind == "guardian_final":
            self.settlement = None
            self.end_run(True)
            return
        if self.map_state is not None:
            try:
                self.map_state.snapshots[self.map_state.head] = self.map_state._snapshot()
            except Exception:
                pass
            self.save_map_session()
        self.settlement = None
        self.settlement_cards = []
        self.settlement_picked = []
        self.state = "map"
        if (not self.headless and self.run is not None
                and getattr(self.run, "needs_prep_redirect", False)
                and self.map_state is not None):
            self.run.needs_prep_redirect = False
            self.open_prep(
                "map",
                "已领取首领卡牌奖励（已标出 NEW）！请拖入左侧内存格装配。",
            )
            self.notice = "已自动打开整备界面，请装配新获得的卡牌"
            self.notice_t = 2.8
        audio.play("ui")

    # ================================================================ 地图
    def start_map(self, map_data, gop=GOP_START):
        """进入 Git 地图；地图数据由 content.map_schema 校验。"""
        if self.run is None:
            raise RuntimeError("start_map 需要先创建 RunState")
        self.map_state = MapState(
            map_data, gop=gop,
            payload_provider=lambda: capture_run(self.run),
            payload_restorer=lambda data: restore_run(self.run, data))
        self.run.map = self.map_state
        self.runtime_session = None
        self.shop_session = None
        self.shop_sessions = {}
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_sell_page = 0
        self.shop_tuning_open = False
        self.guardian_prompt = None
        self._guardian_ack = set()
        self.loss_notice = None
        self.loss_popup_ui = {}
        self.gain_notice = None
        self.gain_popup_ui = {}
        self.state = "map"
        self.unlock_manual("MAP_GIT_NAV")
        if str(((getattr(self.map_state, "data", None) or {}).get("layer")) or "runtime") == "application":
            self.unlock_manual("APP_LAYER")
        if (not self.headless and self.run is not None
                and getattr(self.run, "needs_prep_redirect", False)
                and self.map_state is not None):
            self.run.needs_prep_redirect = False
            self.open_prep(
                "map",
                "已获得新卡牌/插件（已标出 NEW）！请拖入左侧内存格或插件槽装配。",
            )
            self.notice = "已自动打开整备背包，请装配新获得的卡牌 / 插件"
            self.notice_t = 2.8
        self._manual_observe_run()
        return True

    def map_arrive(self, cid):
        return bool(self.map_state and self.map_state.arrive(cid))

    def map_enter(self, cid=None):
        return self.map_state.enter(cid) if self.map_state else None

    def map_enter_node(self, cid=None):
        """展开地图节点：战斗走关卡，事件/奖励打开内容面板，守卫前先播出口事件。"""
        if self.map_state is None:
            return False
        target = self.map_state.head if cid is None else cid
        allow_ok, allow_msg = self.tutorial_allow_map_enter(target)
        if not allow_ok:
            audio.play("deny")
            self.notice = allow_msg
            self.notice_t = 2.6
            self.state = "map"
            return False
        if target in self.map_state.cleared:
            self.notice = "该 commit 已通关: %s" % target
            self.notice_t = 2.0
            self.state = "map"
            return False
        preview = self.map_state.commit(target) or {}
        if (cid is not None and preview.get("type") == "guardian"
                and not getattr(self, "tutorial_mode", False)
                and int(getattr(self.run, "plugin_capacity", 3) or 3) == 3
                and target not in self._guardian_ack):
            # 入口确认：尚未 map_state.enter / 扣任何资源；取消后仍是未挑战节点。
            try:
                title = node_preview_info(preview).get("title")
            except Exception:
                title = None
            self.guardian_prompt = {
                "cid": target,
                "title": (title or preview.get("title") or preview.get("cn")
                          or preview.get("boss") or target),
            }
            audio.play("ui")
            return True
        commit = self.map_state.enter(cid)
        if commit is None:
            return False
        ctype = commit.get("type")
        if ctype == "shop":
            return self.open_map_shop(commit.get("id") or target)
        if commit.get("status") == "placeholder":
            if ctype in ("event", "shop", "reward", "punishment"):
                self.notice = "该房间暂未开放"
                self.notice_t = 2.0
            self.state = "map"
            return True
        map_data = getattr(self.map_state, "data", None) or {}
        is_expanded = bool(map_data.get("expanded"))
        layer_name = str(map_data.get("layer") or "runtime")
        run_seed = int(getattr(self.run, "seed", 0) or 0)
        if ctype == "event":
            if getattr(self, "tutorial_mode", False) and commit.get("event") in ("tut_event", "tut_rest"):
                from memory_run.content.tutorial_stage import TUTORIAL_EVENT, TUTORIAL_REST
                import copy as _cp
                content = _cp.deepcopy(TUTORIAL_EVENT if commit.get("event") == "tut_event" else TUTORIAL_REST)
            else:
                content = get_event(commit.get("event"))
            if content is None:
                self.notice = "缺少事件内容: %s" % commit.get("event")
                self.notice_t = 2.0
                self.state = "map"
                return False
            if is_expanded:
                content = scale_node_content(content, "event", commit=commit,
                                             layer=layer_name, seed=run_seed)
            self.runtime_session = RuntimeSession(
                commit["id"], "event", content,
                complete_node=True, skip_dialogue=bool(self.headless))
            self.state = "runtime_room"
            try:
                from memory_run.run import plugin_runtime as pr
                pr.dispatch_hook(self.run, "MAP_EVENT_ENTERED", {
                    "event_id": commit.get("event") or "", "commit_id": commit["id"],
                })
            except Exception:
                pass
            self.unlock_manual("EVENT_REWARD_PUNISH")
            return True
        if ctype == "reward":
            if getattr(self, "tutorial_mode", False) and commit.get("reward") in ("tut_reward", "tut_reward_side"):
                from memory_run.content.tutorial_stage import TUTORIAL_REWARD, TUTORIAL_REWARD_SIDE
                import copy as _cp
                content = _cp.deepcopy(TUTORIAL_REWARD if commit.get("reward") == "tut_reward" else TUTORIAL_REWARD_SIDE)
            else:
                content = get_reward(commit.get("reward"))
            if content is None:
                self.notice = "缺少奖励内容: %s" % commit.get("reward")
                self.notice_t = 2.0
                self.state = "map"
                return False
            if is_expanded:
                content = scale_node_content(content, "reward", commit=commit,
                                             layer=layer_name, seed=run_seed)
            self.runtime_session = RuntimeSession(commit["id"], "reward", content,
                                                   complete_node=True)
            self.state = "runtime_room"
            self.unlock_manual("EVENT_REWARD_PUNISH")
            return True
        if ctype == "punishment":
            if getattr(self, "tutorial_mode", False) and commit.get("punishment") == "tut_anomaly":
                from memory_run.content.tutorial_stage import TUTORIAL_ANOMALY
                import copy as _cp
                content = _cp.deepcopy(TUTORIAL_ANOMALY)
            else:
                content = get_punishment(commit.get("punishment"))
            if content is None:
                self.notice = "缺少惩罚内容: %s" % commit.get("punishment")
                self.notice_t = 2.0
                self.state = "map"
                return False
            self.runtime_session = RuntimeSession(
                commit["id"], "punishment", content,
                complete_node=True, skip_dialogue=bool(self.headless))
            if getattr(self, "tutorial_mode", False) and commit.get("punishment") == "tut_anomaly":
                self._tut_anomaly_visits = int(getattr(self, "_tut_anomaly_visits", 0) or 0) + 1
                # 第 1 次 100% 失败，REVERT 后第 2 次 100% 逆转成功（界面显示概率保持 30% 不变）
                self.runtime_session._force_anomaly_result = (self._tut_anomaly_visits >= 2)
            self.state = "runtime_room"
            self.unlock_manual("EVENT_REWARD_PUNISH")
            return True
        if ctype == "guardian" and commit.get("event"):
            content = get_event(commit.get("event"))
            if content is not None:
                self.runtime_session = RuntimeSession(
                    commit["id"], "event", content,
                    complete_node=False, exit_event=True,
                    skip_dialogue=bool(self.headless))
                self.state = "runtime_room"
                return True
        if ctype not in ("battle", "boss", "guardian"):
            self.state = "map"
            return True
        if getattr(self, "tutorial_mode", False):
            from memory_run.content.tutorial_stage import tutorial_level_by_code
            level = tutorial_level_by_code(commit.get("level")) or self._level_for_commit(commit)
            if level is not None and level.get("code") == "tut_03":
                # 教学终战确保手牌有「纠错 ECC」且左侧自带 1 个红叉坏死格用于演示修格
                if not any(c.key == "ECC" for c in self.run.deck.cards):
                    self.run.deck.add("ECC", auto=True)
                if not self.run.deck.grid.dead:
                    self.run.add_dead_cells(1)
        else:
            level = self._level_for_commit(commit)
        if level is None:
            self.notice = "缺少战斗关卡: %s" % commit.get("level")
            self.notice_t = 2.0
            return False
        self.run.level = level
        self.start_battle()
        return True

    def _close_guardian_prompt(self):
        self.guardian_prompt = None
        audio.play("ui")

    def _confirm_guardian_challenge(self):
        prompt = self.guardian_prompt
        if not prompt:
            return
        cid = prompt.get("cid")
        self.guardian_prompt = None
        self._guardian_ack.add(cid)
        audio.play("select")
        # 已确认：重新走真正的地图节点进入流程。
        self.map_enter_node(cid)

    def finish_runtime_session(self):
        """结束当前事件/奖励面板；奖励与事件提交节点，出口《歌词》继续进入守卫战。"""
        session = self.runtime_session
        if session is None or not session.can_finish:
            return False
        self.runtime_session = None
        if session.exit_event:
            commit = self.map_state.commit(session.commit_id) if self.map_state else None
            if commit and commit.get("type") == "guardian":
                level = self._level_for_commit(commit)
                if level is None:
                    self.notice = "缺少战斗关卡: %s" % commit.get("level")
                    self.notice_t = 2.0
                    self.state = "map"
                    return False
                self.run.level = level
                self.start_battle()
                return True
        if session.complete_node:
            if not self.map_complete():
                self.notice = (self.map_state.last_error if self.map_state else "") or "地图提交失败"
                self.notice_t = 2.0
        self.state = "map"
        self.unlock_manual("MAP_GIT_NAV")
        if str(((getattr(self.map_state, "data", None) or {}).get("layer")) or "runtime") == "application":
            self.unlock_manual("APP_LAYER")
        if (not self.headless and self.run is not None
                and self.map_state is not None
                and (session.kind in ("event", "reward")
                     or getattr(self.run, "needs_prep_redirect", False))):
            skip_tut_fail = (
                getattr(self, "tutorial_mode", False)
                and session.kind == "punishment"
                and int(getattr(self, "_tut_anomaly_visits", 0) or 0) <= 1
            )
            if not skip_tut_fail:
                had_new = bool(getattr(self.run, "needs_prep_redirect", False))
                self.run.needs_prep_redirect = False
                self.open_prep(
                    "map",
                    "已获得新卡牌/插件（已标出 NEW）！请拖入左侧内存格或插件槽装配。"
                    if had_new else
                    "结算完成！已自动打开整备背包，可调整卡牌排版、合成 ++ 或查看面板。",
                )
                self.notice = ("已自动打开整备背包，请装配新获得的卡牌 / 插件"
                               if had_new else "已自动打开整备背包")
                self.notice_t = 2.8
        self._manual_observe_run()
        return True

    def _level_for_commit(self, commit):
        code = commit.get("level")
        if code:
            for level in self.levels:
                if level.get("code") == code:
                    return level
            return None
        if commit.get("type") in ("boss", "guardian"):
            code = BOSS_LEVEL_CODES.get(commit.get("boss"),
                                        BOSS_FALLBACK_LEVEL)
            for level in self.levels:
                if level.get("code") == code:
                    return level
        for level in self.levels:
            if level.get("boss"):
                return level
        return self.levels[0] if self.levels else None

    def _record_unvisited_final_marked_debts(self):
        """进入层守卫（梁文峰）前，把没走过战斗节点里的 marked 敌人记债。"""
        map_state = self.map_state
        if (map_state is None
                or getattr(self.run, "map", None) is not map_state):
            return 0
        head = map_state.commit(map_state.head) or {}
        if head.get("type") != "guardian":
            return 0
        added = 0
        for cid, commit in map_state.commits.items():
            if commit.get("type") != "battle" or cid in map_state.visited:
                continue
            level = self._level_for_commit(commit)
            if level is None:
                continue
            for wave in [level] + list(level.get("extra_waves") or []):
                for spec in wave.get("nodes", []):
                    if not spec.get("marked"):
                        continue
                    before = len(self.run.final_debt.records)
                    self.run.final_debt.record_unvisited(
                        marked_enemy_debt_id(cid, spec["id"]),
                        spec["kind"],
                        elite=(enemy_group(spec["kind"]) == "elite"),
                        battle_id=cid,
                        echo_allowed=bool(spec.get("echo_candidate", True)))
                    if len(self.run.final_debt.records) > before:
                        added += 1
        return added

    def map_complete(self):
        if not self.map_state or not self.map_state.complete():
            return False
        self.save_map_session()
        return True

    def map_merge(self, target):
        """消耗 1 次 MERGE：跨支线合并连通目标节点，随机掷出合并效应与可选冲突。"""
        if not self.map_state:
            return False
        allow_ok, allow_msg = self.tutorial_allow_map_merge(target)
        if not allow_ok:
            audio.play("deny")
            self.notice = allow_msg
            self.notice_t = 2.6
            return False
        ok, reason = self.map_state.can_merge(target)
        if not ok:
            self.notice = reason or "当前不能 MERGE"
            self.notice_t = 2.0
            return False
        outcome = roll_merge_outcome(self.run.rng) if self.run is not None else None
        if not self.map_state.merge(target, outcome=outcome):
            self.notice = self.map_state.last_error or "MERGE 失败"
            self.notice_t = 2.0
            return False
        summary = apply_merge_outcome(self.run, outcome, target_cid=target) if outcome else ""
        # 同步最新 post-merge 状态到当前节点快照，确保后续 REVERT 回退不会抹掉本次合并与合并收益
        if self.map_state.head in self.map_state.snapshots:
            self.map_state.snapshots[self.map_state.head] = self.map_state._snapshot()
        self.save_map_session()
        self.notice = ("MERGE 成功：" + summary) if summary else (
            "已 MERGE 连通 %s（剩余 %d/%d）"
            % (target, self.map_state.merge_left, MERGE_LIMIT)
        )
        self.notice_t = 3.6
        return True

    def map_revert(self, target=None):
        """消耗 1 次 REVERT：单步撤销刚结算的房间并还原进房前完整快照。"""
        if not self.map_state or not self.map_state.revert(target):
            self.notice = ((self.map_state.last_error if self.map_state else "")
                           or "当前不能 REVERT")
            self.notice_t = 2.0
            return False
        if getattr(self, "tutorial_mode", False):
            self._tut_reverted_once = True
        self.runtime_session = None
        self.shop_session = None
        self.shop_sessions = {}
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_sell_page = 0
        self.shop_tuning_open = False
        self.save_map_session()
        self.notice = "REVERT 已撤销上一步提交并还原快照（剩余 %d/%d）" % (
            self.map_state.revert_left, REVERT_LIMIT)
        self.notice_t = 2.4
        return True

    def map_rewind(self):
        """兼容接口：统一路由到单步 REVERT。"""
        return self.map_revert(None)

    def map_jump(self, target):
        """兼容接口：统一路由到 MERGE 分支合并。"""
        return self.map_merge(target)

    def save_map_session(self):
        if self.map_state is None or getattr(self, "tutorial_mode", False):
            return False
        # 同步当前已打开的商店（库存/刷新剩余）到 MapState，再一起写入存档。
        self.map_state.shop_state = {
            str(k): s.to_dict() for k, s in self.shop_sessions.items()
            if isinstance(s, ShopSession)
        }
        pending_room = None
        if (self.runtime_session is not None
                and not self.runtime_session.can_finish
                and hasattr(self.runtime_session, "to_dict")):
            pending_room = self.runtime_session.to_dict()
        try:
            save_map_file(self.map_state,
                          seed=self.run.seed if self.run else None,
                          layer_index=self.map_layer_index,
                          run=capture_run(self.run) if self.run else None,
                          pending_room=pending_room)
            return True
        except SaveError as exc:
            self.notice = str(exc)
            self.notice_t = 2.0
            return False

    def load_map_session(self, path=None):
        """读取单存档；失败时提示并回标题，不抛出。"""
        try:
            session = load_session(path)
            run = RunState(level=self.levels[0] if self.levels else None,
                           deck_keys=[])
            if isinstance(session.get("run"), dict):
                restore_run(run, session["run"])
            state = load_map_state(
                session,
                payload_provider=lambda: capture_run(run),
                payload_restorer=lambda data: restore_run(run, data))
        except (SaveError, ValueError) as exc:
            self.notice = str(exc)
            self.notice_t = 2.0
            self.state = "title"
            return False
        self.run = run
        if not self.headless:
            self.run.plugins_to_vault_first = True
        # 继续存档按存档角色恢复；回到标题时也保持这个选择。
        self.girl_id = getattr(run, "girl_id", self.girl_id)
        self.run.map = state
        self.map_state = state
        self.runtime_session = None
        self.shop_session = None
        self.shop_sessions = {}
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_sell_page = 0
        self.shop_tuning_open = False
        self.map_layer_index = int(session.get("layer_index", 0))
        # 若上次是在事件/奖励/惩罚房尚未选完选项时保存退出，读档直接恢复该房间继续选择！
        raw_room = session.get("pending_room")
        restored_room = RuntimeSession.from_dict(raw_room) if isinstance(raw_room, dict) else None
        if restored_room is not None:
            self.runtime_session = restored_room
            self.state = "runtime_room"
        else:
            self.state = "map"
        self.unlock_manual("MAP_GIT_NAV")
        if str(((getattr(self.map_state, "data", None) or {}).get("layer")) or "runtime") == "application":
            self.unlock_manual("APP_LAYER")
        if (not self.headless and self.run is not None
                and restored_room is None
                and getattr(self.run, "needs_prep_redirect", False)
                and self.map_state is not None):
            self.run.needs_prep_redirect = False
            self.open_prep(
                "map",
                "已获得新卡牌/插件（已标出 NEW）！请拖入左侧内存格或插件槽装配。",
            )
            self.notice = "已自动打开整备背包，请装配新获得的卡牌 / 插件"
            self.notice_t = 2.8
        self._manual_observe_run()
        return True

    def retry(self):
        self.run.restore_room_snapshot()
        self.run.hp = max(float(self.run.hp), max(24.0, float(self.run.max_hp) * 0.70))
        self.start_battle()

    def finish_room(self, skip_safehouse=False):
        was_boss = self.pending_boss
        self.run.advance()
        if self.run.room is None:
            self.end_run(True)
            return
        if was_boss and not skip_safehouse:
            self.safehouse = True
            self.state = "deck"
            self.editor = DeckEditor(self.run)
            self.prep_context = "initial"
            self.editor.say("安全屋：修坏死格、拖同名卡免费 ++、重排网格、进商店。")
            audio.play("clear")
        else:
            self.start_battle()

    def choose_card(self, idx):
        if idx < 0:
            self.notice = "跳过奖励（不获得碎片）"
        else:
            key = self.reward_options[idx]
            card = self.run.add_card(key)
            if card.anchor:
                self.notice = f"{CARD_DEFS[key]['cn']} 已放进网格"
            else:
                self.notice = f"{CARD_DEFS[key]['cn']} 放不下，进入仓库（安全屋可换）"
            audio.play("meta")
        if self.pending_boss:
            self.choice_mode = "rule"
            self.reward_options = self.run.make_rule_rewards()
            if not self.reward_options:
                self.open_prep("postreward", "所有 Boss 规则已拥有：直接整备。")
                return
            self.state = "rule"
        elif self.pending_module:
            self.choice_mode = "module"
            self.reward_options = self.run.make_module_rewards()
            if not self.reward_options:
                self.open_prep("postreward", "所有增幅已拥有：直接整备。")
                return
            self.state = "module"
        else:
            self.open_prep("postreward", "奖励已入库：先整备，再继续下一关。")
            self.notice = "整备后点「开始战斗」继续"

    def choose_module(self, idx):
        mid = self.reward_options[idx]
        if not self.run.add_module(mid):
            self.notice = "这个增幅已经拥有了"
            return
        audio.play("alias")
        self.open_prep("postreward", "增幅已安装：整备后继续。")

    def choose_rule(self, idx):
        self.run.add_rule(self.reward_options[idx])
        audio.play("meta")
        self.open_prep("postreward", "Boss 规则已生效：整备后继续。")

    def tutorial_next(self):
        if self.run.step + 1 >= TUTORIAL_COUNT:
            self.state = "tutorial_end"
        else:
            self.run.advance()
            self.start_battle()

    def enter_main_run(self):
        self.run.tutorial = False
        self.run.tutorial_done = True
        self.run.step = TUTORIAL_COUNT
        self.run.hp = self.run.max_hp
        self.run.refs = REF_START
        self.run.shards += 1
        self.run.deck.add("ECC", auto=False)
        self.state = "deck"
        self.editor = DeckEditor(self.run)
        self.editor.say("教程奖励：纠错码 ×1，碎片 +1。调整卡组后出发。")

    # ================================================================ 正式入口
    def open_entry(self):
        """进入正式远征入口：若未由测试显式指定种子，则自动刷新随机种子。"""
        if not self._seed_pinned or self.entry_layer is None:
            self.reroll_entry(seed=None)
        self._read_entry_save()
        self.state = "entry"
        return True

    def reroll_entry(self, seed=None):
        """生成新种子与地图；显式传 seed 供自动化测试复现，正常开局传 None 自动随机。"""
        if seed is None:
            prev = int(getattr(self, "entry_seed", 0) or 0)
            nxt = random.randrange(1, 10 ** 6)
            if nxt == prev:
                nxt = (nxt % (10 ** 6 - 1)) + 1
            seed = nxt
            self._seed_pinned = False
        else:
            self._seed_pinned = True
        self.entry_seed = int(seed)
        layer, fallback = layer_for_seed(self.entry_seed)
        self.entry_layer = layer
        self._generated_entry_layer = layer
        self.entry_placeholder = bool(fallback) or layer is None
        return layer is not None

    def _read_entry_save(self):
        """入口只读一次存档信息，避免每帧读盘。"""
        self.entry_has_save = False
        self.entry_progress = None
        self.entry_save_girl = None
        try:
            if not SAVE_PATH.exists():
                return
        except OSError:
            return
        try:
            session = load_session()
        except (SaveError, ValueError):
            return
        self.entry_has_save = True
        data = session.get("map") or {}
        self.entry_progress = {"head": data.get("head", "?"),
                               "gop": data.get("gop", 0)}
        # 存档角色名用于入口的「继续」按钮（D #219）。
        run_data = session.get("run") or {}
        fields = run_data.get("fields") if isinstance(run_data, dict) else None
        gid = fields.get("girl_id") if isinstance(fields, dict) else None
        self.entry_save_girl = GIRL_BY_ID.get(gid) if gid else None

    def start_formal_run(self, seed=None, deck_keys=None):
        """从入口开始正式远征：每次新开一局自动随机生成新种子与地图。"""
        if seed is not None:
            ok = self.reroll_entry(seed=seed)
            self._seed_pinned = False
        elif (self.entry_layer is not None
              and self.entry_layer is not self._generated_entry_layer):
            # 兼容测试直接注入自定义 app.entry_layer 的情形
            ok = True
        elif self._seed_pinned and self.entry_layer is not None:
            ok = True
            self._seed_pinned = False
        else:
            ok = self.reroll_entry(seed=None)
        if not ok or self.entry_layer is None:
            self.notice = "第一层地图不可用：先跑 tools/mapgen_test.py 检查骨架"
            self.notice_t = 3.0
            return False
        if deck_keys is not None:
            starter_deck = list(deck_keys)
        else:
            starter_deck = list(DEFAULT_DECK)
        self.run = RunState(level=self.levels[0] if self.levels else None,
                            deck_keys=starter_deck, girl_id=self.girl_id,
                            seed=self.entry_seed)
        if not self.start_map(self.entry_layer):
            self.notice = "无法进入地图"
            self.notice_t = 2.0
            return False
        from memory_run.content import narration as _nar
        self.notice = _nar.pick_start_narration(self.entry_seed)
        self.notice_t = 4.5
        audio.play("gcstart")
        return True

    def continue_formal_run(self):
        """继续存档；没有存档或读档失败时留在入口。"""
        if not self.entry_has_save:
            self.notice = "没有可继续的远征存档"
            self.notice_t = 2.0
            audio.play("deny")
            return False
        if not self.load_map_session():
            return False
        audio.play("gcstart")
        return True

    # ================================================================ 输入
    def _fit_scale(self, scale):
        """窗口模式下把输出缩放限制在屏幕内；全屏不受影响。"""
        if self.headless:
            return scale
        info = pygame.display.Info()
        if info.current_w > 0 and info.current_h > 0:
            return min(scale, info.current_w / float(W),
                       info.current_h / float(H))
        return scale

    def _update_view(self):
        """计算画布在窗口中的等比缩放尺寸和黑边偏移。"""
        if self.canvas is None:
            self.view_scale = 1.0
            self.view_offset = (0, 0)
            self.view_size = (W, H)
            return
        ww, wh = self.window.get_size()
        s = min(ww / float(W), wh / float(H))
        vw, vh = max(1, int(round(W * s))), max(1, int(round(H * s)))
        self.view_scale = s
        self.view_size = (vw, vh)
        self.view_offset = ((ww - vw) // 2, (wh - vh) // 2)

    def _map_event(self, ev):
        """把窗口坐标映射回 2560×1440 逻辑坐标（扣除黑边）。"""
        if self.canvas is None or not hasattr(ev, "dict"):
            return ev
        data = dict(ev.dict)
        ox, oy = self.view_offset
        if "pos" in data:
            data["pos"] = (int((data["pos"][0] - ox) / self.view_scale),
                           int((data["pos"][1] - oy) / self.view_scale))
        if "rel" in data:
            data["rel"] = (int(data["rel"][0] / self.view_scale),
                           int(data["rel"][1] / self.view_scale))
        return pygame.event.Event(ev.type, data)

    def _mouse_pos(self):
        pos = pygame.mouse.get_pos()
        if self.canvas is None:
            return pos
        ox, oy = self.view_offset
        return (int((pos[0] - ox) / self.view_scale),
                int((pos[1] - oy) / self.view_scale))

    def _present(self):
        if getattr(self, "settings", None) is not None:
            settings_ui.apply_brightness(self.canvas, self.settings.brightness)
        if self.view_offset != (0, 0) or self.view_size != self.window.get_size():
            self.window.fill((0, 0, 0))
        if self.view_size == (W, H):
            self.window.blit(self.canvas, self.view_offset)
        else:
            # 复用缩放缓冲 Surface，避免每帧分配新 Surface（60fps 零额外内存分配）
            buf = getattr(self, "_present_buf", None)
            if buf is None or buf.get_size() != self.view_size:
                buf = pygame.Surface(self.view_size)
                if pygame.display.get_surface() is not None:
                    try:
                        buf = buf.convert()
                    except Exception:
                        pass
                self._present_buf = buf
            pygame.transform.scale(self.canvas, self.view_size, buf)
            self.window.blit(buf, self.view_offset)
        pygame.display.flip()

    def handle_event(self, ev):
        ev = self._map_event(ev)
        if ev.type == pygame.QUIT:
            self.quit()
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not self.headless
                and self.state not in ("boot", "battle") and hasattr(self, "_focus_display")):
            target = self._focus_display
            if (target.rect and target.rect.collidepoint(ev.pos)
                    and self._pointer_sig[0] == self.state and target.kind not in ("disabled", "node", "grab", "preview")):
                self.feel.click_ripple(ev.pos, target.color, .58)
        if self.state == "boot":
            self.ev_boot(ev)
            return
        if self.state == "battle" and getattr(self, "boss_intro", None) and self.boss_intro.active:
            if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1) or (
                    ev.type == pygame.KEYDOWN and ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE)):
                self.boss_intro.skip()
            return
        if self.codex_intro is not None:
            self.ev_codex_intro(ev)
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_F11:
                self.toggle_fullscreen()
                return
            if ev.key == pygame.K_m:
                muted = audio.toggle_mute()
                self.notice = "静音" if muted else "声音已开"
                self.notice_t = 1.2
                return
            if ev.key == pygame.K_F2:
                audio.play("win", 0.8, gap=0)
                self.notice = "音频测试：应听到上行和弦"
                self.notice_t = 1.5
                return
            if ev.key == pygame.K_F3:
                name = audio.next_device()
                self.audio_ok = bool(name)
                self.notice = f"音频输出：{name}" if name else "没有可切换的音频设备"
                self.notice_t = 2.0
                if name:
                    audio.play("select", 0.7, gap=0)
                return
        if self.guardian_prompt is not None:
            self.ev_guardian_prompt(ev)
            return
        if self.gain_notice is not None:
            self.ev_gain_popup(ev)
            return
        if self.loss_notice is not None:
            self.ev_loss_popup(ev)
            return
        if self.ev_tutorial_coach(ev):
            return
        if self.state == "title" and getattr(self, "tutorial_phase", "") == "welcome":
            self.ev_tutorial_welcome(ev)
            return
        if self.state == "tutorial_stage":
            self.ev_tutorial_stage(ev)
            return
        if (ev.type == pygame.KEYDOWN and ev.key == pygame.K_h
                and self.state in ("map", "battle", "deck", "shop", "runtime_room", "settlement", "pause")
                and not self.headless):
            audio.play("ui")
            self.open_manual(self.state)
            return
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                and self.manual_toast_rect is not None
                and self.manual_toast_rect.collidepoint(ev.pos)):
            audio.play("ui")
            target_id = self.manual_toast_entry.id if self.manual_toast_entry else None
            self.open_manual(self.state, entry_id=target_id)
            return
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                and self.state in ("map", "deck", "shop", "runtime_room")
                and isinstance(self.ui, dict)):
            gpr = self.ui.get("global_pause")
            if gpr is not None and gpr.collidepoint(ev.pos):
                audio.play("ui")
                self.open_pause(self.state)
                return
        if self.state == "title":
            self.ev_title(ev)
        elif self.state == "entry":
            self.ev_entry(ev)
        elif self.state == "starter_draft":
            self.ev_starter_draft(ev)
        elif self.state == "help":
            self.ev_help(ev)
        elif self.state == "level":
            self.ev_level(ev)
        elif self.state == "cards":
            self.ev_cards(ev)
        elif self.state == "editor":
            self.ev_editor(ev)
        elif self.state == "deck":
            self.ev_deck(ev)
        elif self.state == "shop":
            self.ev_shop(ev)
        elif self.state == "battle":
            self.ev_battle(ev)
        elif self.state == "pause":
            self.ev_pause(ev)
        elif self.state == "retry":
            self.ev_retry(ev)
        elif self.state == "end":
            self.ev_end(ev)
        elif self.state == "runtime_room":
            self.ev_runtime_room(ev)
        elif self.state == "map":
            self.ev_map(ev)
        elif self.state == "settlement":
            self.ev_settlement(ev)
        elif self.state == "codex":
            self.ev_codex(ev)
        elif self.state == "manual":
            self.ev_manual(ev)
        elif self.state == "settings":
            self.ev_settings(ev)

    def ev_settlement(self, ev):
        if self.settlement is None:
            self.state = "map"
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                sd = self.settlement
                if sd.get("kind") == "boss":
                    if len(self.settlement_picked) >= int(sd.get("card_pick", 2) or 0):
                        audio.play("select")
                        self._finish_settlement()
                    else:
                        audio.play("deny")
                else:
                    audio.play("select")
                    self._finish_settlement()
                return
            if self.settlement.get("kind") == "boss":
                key_idx = {
                    pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3, pygame.K_5: 4,
                    pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2, pygame.K_KP4: 3, pygame.K_KP5: 4,
                }.get(ev.key)
                if key_idx is not None and key_idx < len(self.settlement_cards):
                    need = int(self.settlement.get("card_pick", 2) or 0)
                    if key_idx in self.settlement_picked:
                        self.settlement_picked.remove(key_idx)
                        audio.play("select")
                    elif len(self.settlement_picked) < need:
                        self.settlement_picked.append(key_idx)
                        audio.play("select")
                    else:
                        audio.play("deny")
            return
        if ev.type != pygame.MOUSEBUTTONDOWN or ev.button != 1:
            return
        for idx, rect in (self.ui.get("cards") or {}).items():
            if rect.collidepoint(ev.pos):
                need = int(self.settlement.get("card_pick", 2) or 0)
                if idx in self.settlement_picked:
                    self.settlement_picked.remove(idx)
                    audio.play("select")
                elif len(self.settlement_picked) < need:
                    self.settlement_picked.append(idx)
                    audio.play("select")
                else:
                    audio.play("deny")
                return
        confirm = self.ui.get("confirm")
        if confirm is not None and confirm.collidepoint(ev.pos):
            audio.play("select")
            self._finish_settlement()

    def _poll_gain_notice(self):
        """在非无头模式下弹出「获得新卡牌 / 新插件」展示弹窗。"""
        if self.headless or self.gain_notice is not None or self.run is None:
            return
        if hasattr(self.run, "pop_gain_notice"):
            nxt = self.run.pop_gain_notice()
            if nxt is not None:
                self.gain_notice = nxt

    def ev_gain_popup(self, ev):
        if self.gain_notice is None:
            return
        dismiss = False
        if ev.type == pygame.KEYDOWN and ev.key in (
                pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
            dismiss = True
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            btn = (self.gain_popup_ui or {}).get("confirm")
            if btn is None or btn.collidepoint(ev.pos):
                dismiss = True
        if dismiss:
            audio.play("select")
            self.gain_notice = None
            self.gain_popup_ui = {}
            self._poll_gain_notice()

    def _poll_loss_notice(self):
        """在非无头模式下自动弹出待显示的「撕毁 / 移除」提示窗。"""
        if self.headless or self.loss_notice is not None or self.run is None:
            return
        if hasattr(self.run, "pop_loss_notice"):
            nxt = self.run.pop_loss_notice()
            if nxt is not None:
                self.loss_notice = nxt
                self.unlock_manual("LOSS_AND_SYNTH")

    def ev_loss_popup(self, ev):
        if self.loss_notice is None:
            return
        dismiss = False
        if ev.type == pygame.KEYDOWN and ev.key in (
                pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
            dismiss = True
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            btn = (self.loss_popup_ui or {}).get("confirm")
            if btn is None or btn.collidepoint(ev.pos):
                dismiss = True
        if dismiss:
            audio.play("ui")
            self.loss_notice = None
            self.loss_popup_ui = {}
            self._poll_loss_notice()

    def ev_guardian_prompt(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self._close_guardian_prompt()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button == 3:
                self._close_guardian_prompt()
                return
            if ev.button != 1:
                return
            key = self._hit(ev.pos)
            if key == "guardian_back":
                self._close_guardian_prompt()
            elif key == "guardian_challenge":
                self._confirm_guardian_challenge()

    def _hit(self, pos):
        for key, rect in self.ui.items():
            if hasattr(rect, "collidepoint") and rect.collidepoint(pos):
                return key
        return None

    def ev_title(self, ev):
        hidden = title_scene.is_ui_hidden()
        if ev.type == pygame.KEYDOWN:
            if hidden:
                if ev.key in (pygame.K_p, pygame.K_ESCAPE):
                    title_scene.activate("show_ui", self.t)
                    audio.play("ui")
                return
            if ev.key == pygame.K_ESCAPE:
                # ESC 永不直接退出游戏；退出仅通过点击界面明确的「退出」按钮触发
                return
            if ev.key in (pygame.K_LEFT, pygame.K_a):
                self.girl_id = "claude"
                audio.play("ui")
                return
            if ev.key in (pygame.K_RIGHT, pygame.K_d):
                self.girl_id = "deepseek"
                audio.play("ui")
                return
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.open_entry()
                audio.play("ui")
                return
            if ev.key in (pygame.K_h, pygame.K_TAB):
                title_scene.activate("hints", self.t)
                audio.play("ui")
                return
            if ev.key == pygame.K_p:
                title_scene.activate("hide_ui", self.t)
                audio.play("ui")
                return
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if hidden:
                title_scene.activate("show_ui", self.t)
                audio.play("ui")
                return
            k = self._hit(ev.pos)
            if k is None:
                return
            audio.play("ui")
            if k in ("formal", "gate"):
                self.open_entry()
            elif k == "help":
                self.help_from = "title"
                self.state = "help"
            elif k == "quit":
                self.quit()
            elif k == "codex":
                self.open_codex("title")
            elif k == "settings":
                self.open_settings("title")
            elif k == "tutorial":
                self.start_tutorial_stage(0)
                audio.play("gcstart")
            elif k in ("lamp", "book", "boat", "whale", "hints"):
                title_scene.activate(k, self.t)
            elif k == "show_ui":
                title_scene.activate("show_ui", self.t)
            elif k and k.startswith("girl_"):
                self.girl_id = "claude" if "claude" in k else "deepseek"

    def ev_boot(self, ev):
        """Advance one stage per press. Esc skips the entire sequence."""
        key = ev.key if ev.type == pygame.KEYDOWN else None
        if getattr(ev, "repeat", False):
            return
        click = ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
        if key == pygame.K_ESCAPE:
            self.boot_t = startup_scene.BOOT_TOTAL
        elif click or key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.boot_t = startup_scene.next_stage(self.boot_t)
        else:
            return
        if self.boot_t >= startup_scene.BOOT_TOTAL:
            self.state = "title"
            self.maybe_open_first_run_welcome()

    STARTER_POOL = ("CUT", "STRIKE", "SHIELD", "SWEEP", "HEAL")

    def open_starter_draft(self):
        """进入奖励风格的初始选牌界面：5 张基础牌随机 3 张，自选 2 张出发。"""
        rng = random.Random()
        self.starter_choices = rng.sample(self.STARTER_POOL, 3)
        self.starter_picked = []
        self.state = "starter_draft"

    def _toggle_starter_pick(self, idx):
        choices = list(getattr(self, "starter_choices", []) or [])
        if not (0 <= idx < len(choices)):
            return
        picked = list(getattr(self, "starter_picked", []) or [])
        if idx in picked:
            picked.remove(idx)
            audio.play("ui")
        elif len(picked) < 2:
            picked.append(idx)
            audio.play("select")
        else:
            # 已选 2 张时点第 3 张自动替换最早选中的那张，手感顺滑
            picked.pop(0)
            picked.append(idx)
            audio.play("select")
        self.starter_picked = picked

    def _confirm_starter_draft(self):
        choices = list(getattr(self, "starter_choices", []) or [])
        picked = list(getattr(self, "starter_picked", []) or [])
        if len(picked) != 2:
            audio.play("deny")
            return False
        deck_keys = [choices[i] for i in picked if 0 <= i < len(choices)]
        return self.start_formal_run(deck_keys=deck_keys)

    def ev_starter_draft(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("back")
                self.state = "entry"
                return
            if ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self._toggle_starter_pick(ev.key - pygame.K_1)
                return
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._confirm_starter_draft()
                return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            ui = self.ui if isinstance(self.ui, dict) else {}
            back_r = ui.get("back")
            if back_r is not None and back_r.collidepoint(ev.pos):
                audio.play("back")
                self.state = "entry"
                return
            conf_r = ui.get("confirm")
            if conf_r is not None and conf_r.collidepoint(ev.pos):
                self._confirm_starter_draft()
                return
            for i, cr in (ui.get("cards") or {}).items():
                if cr.collidepoint(ev.pos):
                    self._toggle_starter_pick(int(i))
                    return

    def ev_entry(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("back")
                self.state = "title"
                return
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                audio.play("ui")
                self.open_starter_draft()
                return
            if ev.key == pygame.K_c:
                self.continue_formal_run()
                return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k is None:
                return
            if k == "enter":
                audio.play("ui")
                self.open_starter_draft()
            elif k == "continue":
                audio.play("ui")
                self.continue_formal_run()
            elif k == "back":
                audio.play("back")
                self.state = "title"

    def ev_help(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self._handle_archive_tab(ev.pos):
                return
            if self._hit(ev.pos) == "back":
                audio.play("ui")
                self.state = self.help_from
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_SPACE):
            audio.play("ui")
            self.state = self.help_from

    def ev_level(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            audio.play("ui")
            self.state = "title"
            return
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_UP, pygame.K_DOWN):
            if self.levels:
                step = -1 if ev.key == pygame.K_UP else 1
                self.level_index = (self.level_index + step) % len(self.levels)
                audio.play("select")
            return
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            audio.play("ui")
            level = self.levels[self.level_index] if self.levels else None
            if self._is_shop_level(level):
                self.start_shop_level(level)
                return
            self.card_counts = {key: 0 for key in CARD_DEFS}
            self.state = "cards"
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            audio.play("ui")
            if k == "back":
                self.state = "title"
            elif k == "start":
                level = self.levels[self.level_index] if self.levels else None
                if self._is_shop_level(level):
                    self.start_shop_level(level)
                    return
                self.card_counts = {key: 0 for key in CARD_DEFS}
                self.state = "cards"
            elif k == "editor":
                self.open_editor()
            elif isinstance(k, int) and 0 <= k < len(self.levels):
                self.level_index = k

    def open_editor(self):
        if not self.levels:
            self.notice = "没有可编辑的关卡"
            self.notice_t = 2.0
            return
        self.editor_scene = LevelEditorScene(self.levels[self.level_index])
        self.state = "editor"

    def ev_editor(self, ev):
        if self.editor_scene is None:
            self.state = "level"
            return
        if not self.editor_scene.handle(ev):
            reload_needed = self.editor_scene.reload
            self.editor_scene = None
            if reload_needed:
                self.levels = load_levels()
                self.level_index = min(self.level_index,
                                       max(0, len(self.levels) - 1))
            self.state = "level"

    def ev_cards(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self.state = "level"
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k is None:
                return
            if (isinstance(k, str) and k.startswith("minus_")
                    and self.card_counts.get(k[6:], 0) <= 0):
                audio.play("deny")
                return
            audio.play("ui")
            if k == "back":
                self.state = "level"
            elif k == "start":
                keys = [key for key, count in self.card_counts.items()
                        for _ in range(count)]
                self.new_run(self.levels[self.level_index], keys)
            elif isinstance(k, str) and k.startswith("plus_"):
                key = k[5:]
                if key in self.card_counts:
                    self.card_counts[key] += 1
            elif isinstance(k, str) and k.startswith("minus_"):
                key = k[6:]
                if key in self.card_counts and self.card_counts[key] > 0:
                    self.card_counts[key] -= 1

    def _deck_holding(self):
        ed = self.editor
        return (ed.held is not None
                or getattr(ed, "held_plugin", None) is not None
                or getattr(ed, "held_item", None) is not None)

    def ev_deck(self, ev):
        if ev.type == pygame.MOUSEWHEEL:
            if (isinstance(self.editor, WarehouseScene)
                    and not self._deck_holding()
                    and self.editor._warehouse_rect.collidepoint(self._mouse_pos())):
                if self.editor.scroll_vault(-1 if ev.y > 0 else 1):
                    audio.play("ui")
            return
        if ev.type == pygame.MOUSEMOTION:
            if hasattr(self.editor, "mouse_move"):
                self.editor.mouse_move(ev.pos)
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("ui")
                if self._deck_holding():
                    self.editor.key(ev.key)
                else:
                    self._leave_deck()
                return
            if (isinstance(self.editor, WarehouseScene)
                    and ev.key == pygame.K_s):
                audio.play("ui")
                self.enter_shop("deck")
                return
            self.editor.key(ev.key)
            return
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self._deck_holding():
                had_plugin = getattr(self.editor, "held_plugin", None) is not None
                self.editor.release(ev.pos)
                if getattr(self.editor, "last_merge_ok", False):
                    audio.play("merge_up")
                    if self.map_state is not None:
                        self.save_map_session()
                elif getattr(self.editor, "last_sell_ok", False):
                    audio.play("sell")
                    if self.map_state is not None:
                        self.save_map_session()
                elif had_plugin and self.map_state is not None:
                    self.save_map_session()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN:
            # 右键只用于把拿起的卡/插件/道具放回；不要在持有时触发按钮或开战。
            if ev.button == 3 and self._deck_holding():
                audio.play("ui")
                self.editor.click(ev.pos, 3)
                return
            if ev.button != 1 or self._deck_holding():
                return
            k = self._hit(ev.pos)
            if k == "start":
                self.deck_start()
                return
            if k == "auto":
                audio.play("place")
                self.editor.auto_arrange()
                return
            if k == "repair":
                if (not self.headless and isinstance(self.editor, WarehouseScene)
                        and hasattr(self.editor, "toggle_repair_mode")):
                    on = self.editor.toggle_repair_mode()
                    audio.play("select" if on else "ui")
                else:
                    n = self.run.repair_dead(1, 2)
                    audio.play("meta" if n else "deny")
                    self.editor.say(f"修复 {n} 格" if n else "碎片不足或没有坏死格")
                return
            if k == "shop":
                audio.play("ui")
                self.enter_shop("deck")
                return
            if k == "merge":
                ok = hasattr(self.editor, "merge_one") and self.editor.merge_one()
                audio.play("meta" if ok else "deny")
                if ok and self.map_state is not None:
                    self.save_map_session()
                return
            if k == "upgrade":
                self.editor.say("拖动一张同名基础卡到另一张上即可免费升级 ++")
                return
            if k in ("back", "close_x"):
                audio.play("back")
                self._leave_deck()
                return
            self.editor.click(ev.pos, 1)
            if getattr(self.editor, "last_repair_ok", False):
                audio.play("meta")
                if self.map_state is not None:
                    self.save_map_session()
            if getattr(self.editor, "last_sell_ok", False):
                audio.play("place")
                if self.map_state is not None:
                    self.save_map_session()

    @staticmethod
    def _is_shop_level(level):
        """自定义关卡 = 商店：复用现有 draw_shop，不进入战斗。"""
        return isinstance(level, dict) and level.get("type") == "shop"

    def start_shop_level(self, level):
        """进入商店型自定义关卡；碎片由关卡 ``shards`` 提供。"""
        if not self._is_shop_level(level):
            return False
        self.run = RunState(level=level, deck_keys=[])
        try:
            self.run.shards = max(0, int(level.get("shards", 0)))
        except (TypeError, ValueError):
            self.run.shards = 0
        self.shop_from = "level"
        self.shop_items = self.run.make_shop_items()
        self.state = "shop"
        self.notice = "商店关卡：购买后返回选关"
        self.notice_t = 2.0
        return True

    def _formal_shop_layer(self):
        layer = ""
        if self.map_state is not None and isinstance(self.map_state.data, dict):
            layer = self.map_state.data.get("layer") or ""
        if not layer:
            layer = getattr(self.run, "shop_layer", None) or "runtime"
        return str(layer)

    def _formal_shop_session(self, key, layer, name, segment=None):
        if key not in self.shop_sessions:
            saved = None
            if self.map_state is not None:
                saved = (self.map_state.shop_state or {}).get(key)
            if isinstance(saved, dict):
                self.shop_sessions[key] = ShopSession.from_dict(
                    saved, self.run, map_state=self.map_state, segment=segment)
            else:
                self.shop_sessions[key] = ShopSession(
                    self.run, map_state=self.map_state, layer=layer, name=name,
                    segment=segment)
        return self.shop_sessions[key]

    def enter_shop(self, from_state="deck"):
        """整备/奖励路径打开商店；正式远征走 2×2 新库存，旧流程保留旧货架。"""
        if from_state == "deck" and self.state == "deck":
            if self.editor is not None and self._deck_holding():
                self.editor.key(pygame.K_ESCAPE)
            if self.prep_context == "shop":
                self._leave_deck()
                return
        is_formal = (self.map_state is not None and self.run is not None
                     and getattr(self.run, "map", None) is self.map_state)
        self.shop_replace_item = None
        self.shop_from = from_state
        if from_state == "deck":
            self._shop_deck_context = self.prep_context
        if is_formal:
            layer = self._formal_shop_layer()
            name = shop_name(layer, int(getattr(self.run, "seed", 0) or 0))
            segment = infer_shop_segment(self.map_state)
            self.shop_session = self._formal_shop_session(
                "prep", layer, name, segment=segment)
            self.shop_items = self.shop_session.items
        else:
            self.shop_session = None
            self.shop_items = self.run.make_shop_items()
        self.state = "shop"

    def open_map_shop(self, cid):
        """进入地图上的商店节点：每个节点有独立店名、库存与刷新额度。"""
        if self.map_state is None or self.run is None:
            return False
        commit = self.map_state.commit(cid)
        if not commit or commit.get("type") != "shop":
            return False
        layer = str(commit.get("layer") or self._formal_shop_layer())
        shop_ids = [k for k, c in self.map_state.commits.items()
                    if c.get("type") == "shop"]
        try:
            idx = shop_ids.index(cid)
        except ValueError:
            idx = 0
        name = (str(commit.get("name") or "").strip()
                or shop_name(layer, idx))
        session = self._formal_shop_session(
            "node:%s" % cid, layer, name, segment=commit.get("segment"))
        if getattr(self, "tutorial_mode", False) and cid == "t3a":
            # 教学小店确保碎片充足并固定初始货架含 1 张卡牌 + 1 枚插件
            self.run.shards = max(int(getattr(self.run, "shards", 0) or 0), 30)
            if int(getattr(self, "_tut_shop_step", 0) or 0) == 0 and hasattr(session, "prepare_tutorial_stock"):
                session.prepare_tutorial_stock("initial")
        self.shop_session = session
        self.shop_items = session.items
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_from = "map_shop"
        self.state = "shop"
        try:
            from memory_run.run import plugin_runtime as pr
            pr.dispatch_hook(self.run, "SHOP_OPENED", {"layer": layer})
        except Exception:
            pass
        self.unlock_manual("SHOP_RECYCLE")
        self._manual_observe_run()
        return True

    def _after_shop_change(self):
        if self.shop_session is not None:
            self.shop_items = self.shop_session.items
        if self.map_state is not None and self.run is not None:
            self.save_map_session()

    def _leave_shop(self):
        if self.shop_from == "map_shop":
            self._finish_map_shop()
        elif self.shop_from == "deck" and self.prep_context != self._shop_deck_context:
            self.open_prep(self._shop_deck_context)
        else:
            self.state = self.shop_from

    def _finish_map_shop(self):
        """离开地图商店房：提交当前节点并回到地图。"""
        if (self.map_state is not None
                and self.map_state.head not in self.map_state.cleared):
            if not self.map_complete():
                self.notice = self.map_state.last_error or "地图提交失败"
                self.notice_t = 2.0
        self.shop_replace_item = None
        self.shop_sell_open = False
        self.shop_sell_page = 0
        self.shop_tuning_open = False
        self.shop_session = None
        self.shop_items = []
        self.state = "map"
        if (not self.headless and self.run is not None
                and self.map_state is not None):
            had_new = bool(getattr(self.run, "needs_prep_redirect", False))
            self.run.needs_prep_redirect = False
            self.open_prep(
                "map",
                "已购入新卡牌/插件（已标出 NEW）！请拖入左侧内存格或插件槽装配。"
                if had_new else
                "离开商店！已自动打开整备背包，可随时调整内存格、合成 ++ 或查看面板。",
            )
            self.notice = ("购买完成，已自动打开整备背包方便装配"
                           if had_new else "离开商店，已自动打开整备背包")
            self.notice_t = 2.8

    def _ev_shop_v2(self, ev):
        session = self.shop_session
        if session is None:
            return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            audio.play("ui")
            if self.shop_tuning_open:
                self.shop_tuning_open = False
            elif self.shop_sell_open:
                self.shop_sell_open = False
            elif self.shop_replace_item is not None:
                self.shop_replace_item = None
            else:
                ok_act, msg_act = self.tutorial_allow_shop_action("back")
                if not ok_act:
                    audio.play("deny")
                    self.notice = msg_act
                    self.notice_t = 2.4
                    return True
                self._leave_shop()
            return True
        if not (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1):
            return True
        k = self._hit(ev.pos)
        if self.shop_tuning_open:
            if k == "tuning_close":
                audio.play("ui")
                self.shop_tuning_open = False
                return True
            if isinstance(k, str) and k.startswith("tuning_"):
                tkey = k[len("tuning_"):]
                ok, msg = session.buy_tuning(tkey)
                self.notice = msg
                self.notice_t = 2.2
                audio.play("place" if ok else "deny")
                if ok:
                    if tkey == "memory":
                        self.unlock_manual("MEMORY_EXPANSION")
                    self._after_shop_change()
            return True
        if self.shop_sell_open:
            if k == "sell_close":
                audio.play("ui")
                self.shop_sell_open = False
                return True
            if k == "sell_prev":
                self.shop_sell_page = max(0, self.shop_sell_page - 1)
                audio.play("ui")
                return True
            if k == "sell_next":
                self.shop_sell_page += 1
                audio.play("ui")
                return True
            if isinstance(k, str) and k.startswith("sell_card_"):
                try:
                    ci = int(k.split("_")[-1])
                    card = self.run.deck.cards[ci]
                except (ValueError, IndexError):
                    return True
                ok, msg = session.sell_card(card)
                self.notice = msg
                self.notice_t = 2.0
                audio.play("place" if ok else "deny")
                if ok:
                    self._after_shop_change()
            return True
        if self.shop_replace_item is not None:
            if k == "replace_cancel":
                audio.play("ui")
                self.shop_replace_item = None
                return True
            if isinstance(k, str) and k.startswith("replace_"):
                try:
                    pi = int(k.split("_", 1)[1])
                    replace_id = self.run.plugins[pi]
                except (ValueError, IndexError):
                    return True
                si = next((i for i, it in enumerate(session.items)
                           if it is self.shop_replace_item), None)
                if si is None:
                    self.shop_replace_item = None
                    return True
                ok, msg = session.buy(si, replace_id=replace_id)
                self.notice = msg
                self.notice_t = 2.0
                if ok:
                    self.shop_replace_item = None
                    audio.play("buy")
                    self._after_shop_change()
                else:
                    audio.play("deny")
            return True
        if k == "back":
            ok_act, msg_act = self.tutorial_allow_shop_action("back")
            if not ok_act:
                audio.play("deny")
                self.notice = msg_act
                self.notice_t = 2.4
                return True
            audio.play("back")
            self._leave_shop()
            return True
        if k == "open_prep":
            ok_act, msg_act = self.tutorial_allow_shop_action("open_prep")
            if not ok_act:
                audio.play("deny")
                self.notice = msg_act
                self.notice_t = 2.4
                return True
            audio.play("ui")
            self.open_prep(
                "shop",
                "商店整备：拖卡排版（R 旋转）、拖至屏幕边缘红光区卖卡、修坏死格、同名免费 ++；完成后点「返回商店」。",
            )
            return True
        if k == "expand_shelf":
            ok_act, msg_act = self.tutorial_allow_shop_action("expand_shelf")
            if not ok_act:
                audio.play("deny")
                self.notice = msg_act
                self.notice_t = 2.4
                return True
            ok, msg = session.expand_shelf()
            self.notice = msg
            self.notice_t = 2.6
            audio.play("buy" if ok else "deny")
            if ok:
                self._after_shop_change()
            return True
        if k == "refresh":
            ok_act, msg_act = self.tutorial_allow_shop_action("refresh")
            if not ok_act:
                audio.play("deny")
                self.notice = msg_act
                self.notice_t = 2.4
                return True
            ok, msg = session.refresh()
            self.notice = msg
            self.notice_t = 2.0
            audio.play("place" if ok else "deny")
            if ok:
                self.tutorial_on_shop_action("refresh")
                self._after_shop_change()
            return True
        if isinstance(k, int) and 0 <= k < len(session.items):
            item = session.item_at(k)
            if item is None:
                return True
            ok_act, msg_act = self.tutorial_allow_shop_action("buy", item=item)
            if not ok_act:
                audio.play("deny")
                self.notice = msg_act
                self.notice_t = 2.4
                return True
            if (self.run.shards >= item.get("price", 0)
                    and ShopSession.needs_plugin_replacement(item, self.run)):
                self.shop_replace_item = item
                audio.play("ui")
                return True
            ok, msg = session.buy(k)
            self.notice = msg
            self.notice_t = 2.4
            audio.play("buy" if ok else "deny")
            if ok:
                self.tutorial_on_shop_action("buy", item=item)
                if item.get("kind") == "tuning" and item.get("key") == "memory":
                    self.unlock_manual("MEMORY_EXPANSION")
                self._after_shop_change()
        return True

    def ev_shop(self, ev):
        if self.shop_session is not None:
            self._ev_shop_v2(ev)
            return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            audio.play("ui")
            self.state = self.shop_from
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k == "back":
                audio.play("ui")
                self.state = self.shop_from
                return
            if isinstance(k, int) and 0 <= k < len(self.shop_items):
                ok, msg = self.run.buy_shop_item(self.shop_items[k])
                self.notice = msg
                if ok:
                    self.shop_items.pop(k)
                    audio.play("place")
                else:
                    audio.play("deny")

    def open_prep(self, context, msg=""):
        self.prep_context = context
        self.safehouse = context in ("postreward", "reward")
        self.state = "deck"
        if context in ("map", "map_initial", "shop") and self.map_state is not None:
            self.editor = WarehouseScene(self.run, self.map_state, self.girl_id)
        else:
            self.editor = DeckEditor(self.run)
        if context == "shop":
            self.editor.start_label = "返回商店"
        elif context in ("map", "map_initial"):
            self.editor.start_label = "返回地图"
        else:
            self.editor.start_label = "开始战斗"
        if context in ("map", "map_initial", "shop") and self.map_state is not None:
            self.editor.context_text = "林海远征 · 当前节点 %s" % self.map_state.head
        self.editor.say(msg or "整备：拖卡入网格（按 R 旋转）、同名卡互拖免费升级、修坏死格、拖至屏幕边缘红光区卖卡。")
        self.unlock_manual("DECK_LOADOUT")
        self._manual_observe_run()

    def open_map_prep(self):
        """从正式地图进入整备；只做界面切换，不改地图状态。"""
        if (self.state != "map" or self.map_state is None
                or self.run is None):
            return False
        self.open_prep(
            "map",
            "整备：调整卡组、查看已装插件；完成后点「返回地图」。",
        )
        return True

    def _leave_deck(self):
        """整备界面的返回/ESC：统一校验网格合法性，按打开来源回到对应界面。"""
        if self.prep_context in ("map", "map_initial", "shop", "postreward", "reward") and self.run is not None:
            d = self.run.deck
            if d.grid.free_count() < 1:
                audio.play("deny")
                self.editor.say("网格已经塞满：请至少留 1 个空闲格作为工作内存。")
                return
            if not any(c.anchor for c in d.cards):
                audio.play("deny")
                self.editor.say("内存网格为空：请至少装配 1 张卡牌再离开整备。")
                return
        if self.run is not None:
            if hasattr(self.run, "new_card_uids") and isinstance(self.run.new_card_uids, set):
                self.run.new_card_uids.clear()
            if hasattr(self.run, "new_plugin_ids") and isinstance(self.run.new_plugin_ids, set):
                self.run.new_plugin_ids.clear()
        if self.prep_context == "shop":
            self.prep_context = "initial"
            self.safehouse = False
            self.state = "shop"
            if self.shop_session is not None:
                self.shop_session.reprice_stock()
            if self.map_state is not None:
                self.save_map_session()
            self.notice = "整备完成，已返回商店"
            self.notice_t = 1.6
        elif self.prep_context == "reward":
            self.return_to_reward()
        elif self.prep_context == "postreward":
            self.deck_start()
        elif self.prep_context in ("map", "map_initial"):
            self.prep_context = "initial"
            self.safehouse = False
            self.state = "map"
            if self.map_state is not None:
                self.save_map_session()
        else:
            self.state = "title"

    def return_to_reward(self):
        """从奖励前整备回到正确的奖励类型，而不是一律回 card。"""
        self.prep_context = "initial"
        self.state = {"rule": "rule", "module": "module"}.get(
            self.choice_mode, "reward")

    def deck_start(self):
        d = self.run.deck
        if d.grid.free_count() < 1:
            self.editor.say("网格已经塞满：至少留 1 个空闲格当工作内存。")
            return
        if not any(c.anchor for c in d.cards):
            self.editor.say("网格里没有可抽的卡。")
            return
        if self.run is not None:
            if hasattr(self.run, "new_card_uids") and isinstance(self.run.new_card_uids, set):
                self.run.new_card_uids.clear()
            if hasattr(self.run, "new_plugin_ids") and isinstance(self.run.new_plugin_ids, set):
                self.run.new_plugin_ids.clear()
        if self.prep_context == "shop":
            audio.play("back")
            self._leave_deck()
            return
        if self.prep_context == "reward":
            audio.play("back")
            self.return_to_reward()
            return
        if self.prep_context in ("map", "map_initial"):
            audio.play("back")
            self.prep_context = "initial"
            self.safehouse = False
            self.state = "map"
            self.notice = "整备完成，已返回地图"
            self.notice_t = 1.6
            return
        if self.prep_context == "postreward":
            audio.play("back")
            self.prep_context = "initial"
            self.finish_room(skip_safehouse=True)
            return
        audio.play("gcstart")
        self.start_battle()

    def deck_upgrade(self):
        self.editor.say("升级不花碎片：把一张同名基础卡拖到另一张上，松手即 ++。")

    def ev_battle(self, ev):
        b = self.battle
        if b is None:
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.open_pause("battle")
                return
            b.on_key(ev.key, pygame.key.get_mods())
        elif ev.type == pygame.MOUSEWHEEL:
            if self.card_press is None and not getattr(b, "edge_drag", None):
                b.cycle_card(1 if ev.y < 0 else -1)
            return
        elif ev.type == pygame.MOUSEMOTION:
            world = self.renderer.screen_to_world(ev.pos)
            if self.card_press is not None:
                sx, sy = self.card_press["pos"]
                if abs(ev.pos[0] - sx) + abs(ev.pos[1] - sy) > 8:
                    self.card_press["moved"] = True
                if (self.card_press["moved"]
                        and self.card_press["card"].d["target"] == "edge"
                        and b.edge_drag is None):
                    # 从手牌拖 edge 卡时，从按下点开始划线，松开走 edges_on_path。
                    b.edge_drag = self.card_press["world"]
                    b.slash = [self.card_press["world"]]
            b.on_mouse_move(world)
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            pause_r = getattr(self.renderer, "pause_rect", None)
            if ev.button == 1 and pause_r is not None and pause_r.collidepoint(ev.pos):
                audio.play("ui")
                self.open_pause("battle")
                return
            world = self.renderer.screen_to_world(ev.pos)
            # 按住手牌：倒序遍历保证叠放交叉处优先命中压在顶层的牌
            for rect, where, card in reversed(self.renderer.hand_rects):
                if ev.button == 1 and card is not None and rect.collidepoint(ev.pos):
                    kind, idx = where
                    self.card_press = {"where": kind, "idx": idx or 0,
                                       "card": card, "pos": ev.pos,
                                       "world": world, "moved": False}
                    b.preview_card(kind, idx or 0)
                    b.edge_drag = None
                    b.slash = []
                    audio.play("ui")
                    return
            if ev.button == 3:
                self.card_press = None
                b.drag_active = False
            b.on_mouse_down(world, ev.button, pygame.key.get_mods())
        elif ev.type == pygame.MOUSEBUTTONUP:
            world = self.renderer.screen_to_world(ev.pos)
            if self.card_press is not None:
                press = self.card_press
                self.card_press = None
                b.drag_active = False
                if press["moved"]:
                    over_hand = any(r.collidepoint(ev.pos)
                                    for r, _w, _c in self.renderer.hand_rects)
                    if over_hand or BOTTOM.collidepoint(ev.pos):
                        b.edge_drag = None
                        b.slash = []
                        b.aim_selected()
                    elif press["card"].d["target"] == "edge" and b.edge_drag is not None:
                        b.on_mouse_up(world, 1, pygame.key.get_mods())
                    else:
                        b.drop_card_at(world)
                else:
                    b.aim = None
                    b.select_where(press["where"], press["idx"], immediate=True)
                return
            b.on_mouse_up(world, ev.button, pygame.key.get_mods())

    def ev_choice(self, ev, mode):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if "deck" in self.ui and self.ui["deck"].collidepoint(ev.pos):
                audio.play("ui")
                self.open_prep("reward", "奖励前整备：可调整卡组、修格、进商店；完成后返回奖励。")
                return
            if mode == "card":
                for i, rect in enumerate(self.ui.get("options", [])):
                    if rect.collidepoint(ev.pos):
                        audio.play("ui")
                        self.choose_card(i)
                        return
                if "skip" in self.ui and self.ui["skip"].collidepoint(ev.pos):
                    audio.play("ui")
                    self.choose_card(-1)
                    return
            else:
                for i, rect in enumerate(self.ui.get("options", [])):
                    if rect.collidepoint(ev.pos):
                        if mode == "module":
                            self.choose_module(i)
                        else:
                            self.choose_rule(i)
                        return

    def ev_retry(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k == "retry":
                audio.play("ui")
                self.retry()
            elif k == "giveup":
                audio.play("ui")
                self.run.refs = 0
                self.end_run(False)

    def ev_tutorial_clear(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self._hit(ev.pos) == "next":
                audio.play("ui")
                self.tutorial_next()

    def ev_tutorial_end(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            if k == "run":
                audio.play("gcstart")
                self.enter_main_run()
            elif k == "title":
                self.state = "title"

    def ev_end(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            audio.play("ui")
            self.state = "title"
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            k = self._hit(ev.pos)
            audio.play("ui")
            if k == "again":
                if self.map_state is not None:
                    self.open_entry()
                else:
                    self.new_run(self.levels[self.level_index],
                                 self.last_deck_keys or list(DEFAULT_DECK))
            elif k == "title":
                self.state = "title"

    # ================================================================ 更新
    def update(self, dt):
        self.t += dt
        if self.notice_t > 0:
            self.notice_t -= dt
        if self.manual_toast_age < 10.0:
            self.manual_toast_age += max(0.0, float(dt))
        if hasattr(self, "window_fx"):
            self.window_fx.update(dt)
        if hasattr(self, "feel"):
            self.feel.update(dt)
        if self.state == "boot":
            self.boot_t = min(startup_scene.BOOT_TOTAL,
                              self.boot_t + max(0.0, float(dt)))
            if self.boot_t >= startup_scene.BOOT_TOTAL - 1e-9:
                self.state = "title"
                self.maybe_open_first_run_welcome()
            return
        # 守卫/大 Boss 登场特写优先于首次遭遇图鉴介绍，避免两层弹窗互相遮挡或吞掉输入。
        if (self.state == "battle" and self.battle
                and getattr(self, "boss_intro", None) and self.boss_intro.active):
            self.boss_intro.update(dt)
            return
        # 首次遭遇介绍是阻塞式阅读窗：确认并收录完当前队列前不推进战斗。
        if self.codex_intro is not None:
            return
        self._tutorial_observe()
        if getattr(self, "tutorial_mode", False) and self.tutorial_coach.frozen:
            return
        if self.state == "battle" and self.battle:
            b = self.battle
            if not (b.state == "playing" and b.clock.hitstop > 0):
                b.fx.update(dt)
            inp = self.make_input()
            b.update(dt, inp)
            if b.finished:
                self.on_battle_finished()
            else:
                self._codex_observe_battle()
                self._manual_observe_battle()
        elif self.state == "pause" and self.battle:
            pass

    def make_input(self):
        keys = pygame.key.get_pressed()
        mvx = (1 if keys[pygame.K_d] or keys[pygame.K_RIGHT] else 0) - \
              (1 if keys[pygame.K_a] or keys[pygame.K_LEFT] else 0)
        mvy = (1 if keys[pygame.K_s] or keys[pygame.K_DOWN] else 0) - \
              (1 if keys[pygame.K_w] or keys[pygame.K_UP] else 0)
        dash_pk = (self.settings.dash_pygame_key
                   if getattr(self, "settings", None) is not None else pygame.K_e)
        dash = keys[dash_pk]
        # 按住鼠标中键减速；Shift 已改为切换上一张牌
        plan = pygame.mouse.get_pressed()[1]
        return {"mvx": mvx, "mvy": mvy, "dash": dash,
                "plan": plan,
                "mouse": self.renderer.screen_to_world(self._mouse_pos())}

    # ================================================================ 绘制
    def draw(self):
        if hasattr(self, "window_fx"):
            anchor = None
            prev = getattr(self.window_fx, "_last_key", None)
            if (self.state == "deck" or prev == "deck") and self.map_scene is not None:
                anchor = getattr(self.map_scene, "prep_rect", None)
            self.window_fx.notify(self.state, self.screen, anchor_rect=anchor)
        self.inactive_ui = []
        self.screen.fill((6, 8, 12))
        if self.state == "boot":
            startup_scene.draw(self.screen, self.boot_t)
            self.ui = {}
        elif self.state == "title":
            self.ui = draw_title(self.screen, self.t, self.girl_id,
                                 mouse=self._mouse_pos())
            if "show_ui" not in self.ui and not title_scene.is_ui_hidden():
                teacups = dialogue_ui.draw_title_teacup_buttons(
                    self.screen, self.t,
                    done=bool(self.manual and self.manual.tutorial_done),
                    mouse=self._mouse_pos())
                self.ui["tutorial"] = teacups["tutorial"]
                self.ui["settings"] = teacups["settings"]
            if getattr(self, "tutorial_phase", "") == "welcome":
                self.draw_tutorial_welcome()
        elif self.state == "tutorial_stage":
            self.draw_tutorial_stage()
        elif self.state == "entry":
            self.ui = draw_entry(
                self.screen, self.t, self.girl_id, seed=self.entry_seed,
                layer=self.entry_layer, has_save=self.entry_has_save,
                progress=self.entry_progress,
                placeholder=self.entry_placeholder,
                save_girl=self.entry_save_girl)
        elif self.state == "starter_draft":
            from memory_run.ui import starter_draft_scene
            self.ui = starter_draft_scene.draw_starter_draft(
                self.screen,
                getattr(self, "starter_choices", []),
                getattr(self, "starter_picked", []),
                t=self.t,
                mouse=self._mouse_pos(),
            )
            if self.ui.get("confirm") is None:
                self.inactive_ui.append((starter_draft_scene.confirm_rect(), "选满两张后出发"))
        elif self.state == "help":
            self.ui = draw_help(self.screen, mouse=self._mouse_pos())
        elif self.state == "level":
            self.ui = draw_level_select(self.screen, self.levels,
                                        self.level_index, self.t)
        elif self.state == "cards":
            self.ui = draw_card_select(self.screen, self.card_counts,
                                       self.levels[self.level_index], self.t)
        elif self.state == "editor" and self.editor_scene:
            self.editor_scene.draw(self.screen)
            self.ui = {}
        elif self.state == "deck":
            self.draw_deck()
        elif self.state == "shop":
            if self.shop_session is not None:
                raw = draw_shop_v2(
                    self.screen, self.run, self.shop_session,
                    replace_item=self.shop_replace_item,
                    sell_open=self.shop_sell_open,
                    sell_page=self.shop_sell_page,
                    tuning_open=self.shop_tuning_open,
                    mouse=self._mouse_pos())
                if self.shop_replace_item is not None:
                    self.ui = {}
                    for i, r in enumerate(raw.get("replace") or []):
                        self.ui["replace_%d" % i] = r
                    if raw.get("replace_cancel") is not None:
                        self.ui["replace_cancel"] = raw["replace_cancel"]
                else:
                    self.ui = {
                        "back": raw["back"],
                        "refresh": raw["refresh"],
                        "open_prep": raw["open_prep"],
                        "expand_shelf": raw["expand_shelf"],
                    }
                    for i, r in enumerate(raw["items"]):
                        if r is not None:
                            self.ui[i] = r
            else:
                raw = draw_shop(self.screen, self.run, self.shop_items)
                self.ui = {"back": raw["back"]}
                for i, r in enumerate(raw["items"]):
                    self.ui[i] = r
        elif self.state == "battle":
            self.draw_battle()
            if getattr(self, "boss_intro", None) and self.boss_intro.active:
                self.boss_intro.draw(self.screen)
        elif self.state == "pause":
            src = getattr(self, "pause_from", "battle") or "battle"
            if src == "battle" and self.battle is not None:
                self.draw_battle()
            elif src == "map":
                self.draw_map()
            elif src == "deck" and self.editor is not None:
                self.draw_deck()
            elif src == "runtime_room" and self.runtime_session is not None:
                self.draw_runtime_room()
            elif src == "shop" and self.shop_session is not None:
                draw_shop_v2(self.screen, self.run, self.shop_session,
                             replace_item=self.shop_replace_item,
                             sell_open=self.shop_sell_open,
                             sell_page=self.shop_sell_page,
                             tuning_open=self.shop_tuning_open)
            elif self.battle is not None:
                self.draw_battle()
            else:
                self.screen.fill((7, 9, 13))
            self.ui = draw_pause(
                self.screen, self.t,
                from_state=src,
                has_map=(self.map_state is not None),
                mouse=self._mouse_pos())
        elif self.state == "retry":
            self.draw_retry()
        elif self.state == "end":
            self.ui = draw_end(self.screen, self.run, self.run.victory, self.t,
                               mouse=self._mouse_pos())
        elif self.state == "runtime_room":
            self.draw_runtime_room()
        elif self.state == "map":
            self.draw_map()
        elif self.state == "settlement":
            self.draw_settlement_screen()
        elif self.state == "codex":
            self.ui = codex_ui.draw_codex_panel(
                self.screen, self.codex, self.t, selected=self.codex_sel,
                scroll=self.codex_scroll, mouse=self._mouse_pos(),
                tab=getattr(self, "codex_tab", "enemy"))
        elif self.state == "settings":
            self.ui = settings_ui.draw_settings_screen(
                self.screen, self.settings, self.t,
                fullscreen=bool(getattr(self, "fullscreen", False)),
                mouse=self._mouse_pos())
        elif self.state == "manual":
            self.ui = manual_ui.draw_manual_panel(
                self.screen, self.manual, self.t, selected_index=self.manual_sel,
                scroll=self.manual_scroll, mouse=self._mouse_pos())
        if self.state in ("map", "deck", "shop", "runtime_room"):
            self._draw_global_pause_button()
        self.manual_toast_rect = None
        if (self.state not in ("boot", "manual", "codex", "pause")
                and self.guardian_prompt is None and self.codex_intro is None
                and not (self.state == "shop" and self.shop_replace_item is not None)
                and self.manual_toast_entry is not None
                and self.manual_toast_age <= 5.5):
            self.manual_toast_rect = manual_ui.draw_unlock_toast(
                self.screen, self.manual_toast_entry, self.t, self.manual_toast_age, scene=self.state)
        if self.guardian_prompt is not None:
            layer = "runtime"
            if self.map_state is not None and isinstance(self.map_state.data, dict):
                layer = self.map_state.data.get("layer") or "runtime"
            self.ui = draw_guardian_notice(
                self.screen, self.run, layer,
                guardian_title=self.guardian_prompt.get("title") or "")
        self._poll_gain_notice()
        if self.gain_notice is not None:
            gq_left = len(getattr(self.run, "pending_gain_notices", []) or []) if self.run else 0
            self.gain_popup_ui = loss_popup.draw_gain_popup(
                self.screen, self.gain_notice, self.t, queue_left=gq_left,
                mouse=self._mouse_pos())
        else:
            self._poll_loss_notice()
            if self.loss_notice is not None:
                q_left = len(getattr(self.run, "pending_loss_notices", []) or []) if self.run else 0
                self.loss_popup_ui = loss_popup.draw_loss_popup(
                    self.screen, self.loss_notice, self.t, queue_left=q_left,
                    mouse=self._mouse_pos())
        boss_intro_on = (self.state == "battle"
                         and getattr(self, "boss_intro", None) is not None
                         and getattr(self.boss_intro, "active", False))
        if (getattr(self, "tutorial_mode", False) and self.tutorial_phase == "map"
                and self.state in ("map", "battle", "deck", "shop", "runtime_room")
                and self.gain_notice is None and self.loss_notice is None
                and self.guardian_prompt is None and self.codex_intro is None
                and not boss_intro_on):
            self.tutorial_coach.draw(self.screen, self, self.t, mouse=self._mouse_pos())
        if (self.codex_intro is not None
                and not (self.state == "battle"
                         and getattr(self, "boss_intro", None)
                         and self.boss_intro.active)):
            self.ui = codex_ui.draw_codex_intro(
                self.screen, self.codex_intro, self.t,
                self.codex_intro_pos, max(1, self.codex_intro_total))
        self.draw_notice()
        if audio.is_muted():
            blit_text(self.screen, "MUTED · 按 M 恢复声音", (W // 2, H - 6), 9,
                      AMBER, anchor="midbottom", mono=True)
        elif not self.audio_ok:
            blit_text(self.screen, "NO AUDIO · 按 F2 测试设备", (W // 2, H - 6),
                      9, RED, anchor="midbottom", mono=True)
        if hasattr(self, "feel"):
            self._feel_watch()
            # 仅在非窗口过渡、非地图/暂停状态下允许极少量高权重微震（如 ++ 合成 / 异变逆转）
            win_busy = hasattr(self, "window_fx") and self.window_fx.active
            if not win_busy and self.state in ("deck", "runtime_room"):
                ox, oy = self.feel.shake_offset()
                if ox or oy:
                    self.screen.scroll(ox, oy)
            if self.guardian_prompt is None and self.codex_intro is None:
                self.feel.draw(self.screen)
        if hasattr(self, "window_fx"):
            self.window_fx.compose(self.screen)
        from . import focus
        focus.draw(self)
        self._present()

    def _feel_watch(self):
        """状态差分观察器：不侵入各业务分支，只在关键数值变化的那一帧触发力量感反馈。"""
        run = self.run
        sess = self.runtime_session
        if run is None:
            self._feel_sig = None
            return
        deck = run.deck
        sig = {
            "state": self.state,
            "shards": int(getattr(run, "shards", 0) or 0),
            "cards": len(deck.cards),
            "ups": sum(1 for c in deck.cards if c.up),
            "plugins": len(getattr(run, "plugins", []) or []),
            "phase": getattr(sess, "phase", None) if sess is not None else None,
            "sess": id(sess) if sess is not None else None,
            "slots": int(getattr(run, "shop_slot_count", 0) or 0),
        }
        prev = self._feel_sig
        self._feel_sig = sig
        if prev is None or prev["state"] != sig["state"]:
            return
        m = self._mouse_pos()
        d_sh = sig["shards"] - prev["shards"]
        if sig["ups"] > prev["ups"]:
            self.feel.impact(m, GOLD, 1.25, "++ 合成成功", slash=True)
        elif self.state == "deck" and d_sh > 0 and sig["cards"] < prev["cards"]:
            self.feel.impact(m, (255, 108, 118), 1.05, "+◆%d 碎片" % d_sh)
        elif self.state == "deck" and d_sh < 0:
            self.feel.impact(m, (120, 236, 182), 0.9, "已修复")
        elif self.state == "shop" and d_sh < 0:
            label = "货架扩容！" if sig["slots"] > prev["slots"] else "-◆%d" % (-d_sh)
            self.feel.impact(m, GOLD, 1.0, label)
        if (self.state == "runtime_room" and sess is not None
                and sig["sess"] == prev["sess"] and sig["phase"] != prev["phase"]
                and sig["phase"] == "feedback" and getattr(sess, "anomaly_triggered", False)):
            self.feel.impact((W // 2, H // 2 + 180), GOLD, 1.5, "异变逆转！", slash=True)

    def draw_deck(self):
        if isinstance(self.editor, WarehouseScene):
            self.editor.draw(self.screen, self.t, mouse=self._mouse_pos())
            self.ui = dict(self.editor.buttons)
            return
        if hasattr(self.editor, "mouse_move"):
            self.editor.mouse_move(self._mouse_pos())
        self.editor.draw(self.screen, self.t)
        # 顶部状态条
        blit_text(self.screen, "SAFEHOUSE" if self.safehouse else "PREPARATION",
                  (W - L.sx(30), L.sy(26)), L.ss(10), DIM, mono=True,
                  anchor="topright")
        if self.prep_context in ("map", "map_initial"):
            top_status = (f"林海远征   HP {self.run.hp}/{self.run.max_hp}   "
                          f"REF {self.run.refs}   SHARDS {self.run.shards}")
            zone_label = "地图整备"
        else:
            top_status = (f"STEP {self.run.step + 1:02d}/{max(1, len(self.levels))}   "
                          f"HP {self.run.hp}/{self.run.max_hp}   "
                          f"REF {self.run.refs}   SHARDS {self.run.shards}")
            zone_label = f"{self.run.zone_name}"
        blit_text(self.screen, top_status,
                  (W - L.sx(30), L.sy(44)), L.ss(12), WHITE, mono=True,
                  anchor="topright")
        blit_text(self.screen, zone_label,
                  (W - L.sx(30), L.sy(62)), L.ss(10), CYAN, anchor="topright")
        self.ui = dict(self.editor.buttons)

    def _map_prep_rect(self):
        """地图界面的「整备」按钮（顶部中央留白处）。"""
        return pygame.Rect(W // 2 - L.sx(112), L.sy(26),
                           L.sx(224), L.sy(54))

    def _draw_map_prep_button(self, screen):
        rect = self._map_prep_rect()
        hover = rect.collidepoint(self._mouse_pos())
        fill = (34, 26, 15) if hover else (17, 15, 12)
        line = GOLD if hover else AMBER
        pygame.draw.rect(screen, fill, rect, border_radius=L.ss(24))
        pygame.draw.rect(screen, dim(line, 0.9 if hover else 0.62), rect,
                         L.ss(2), border_radius=L.ss(24))
        blit_text(screen, "整备", rect.center, L.ss(16),
                  WHITE if hover else GOLD, bold=True, anchor="center")

    def draw_map(self):
        """第一层 Git 地图（#131），由 MapScene 绘制。"""
        screen = self.screen
        if self.map_state is None:
            screen.fill((7, 9, 13))
            blit_text(screen, "没有地图数据", (W // 2, H // 2), 24, DIM,
                      anchor="center")
            self.ui = {}
            return
        if self.map_scene is None or self.map_scene.map is not self.map_state:
            self.map_scene = MapScene(
                self.map_state, enter_fn=self.map_enter_node,
                merge_fn=self.map_merge, revert_fn=self.map_revert,
                rewind_fn=self.map_rewind, jump_fn=self.map_jump,
                leave_fn=lambda: setattr(self, "state", "title"),
                run=self.run)
        self.map_scene.draw(screen, self.t, 1 / 60)
        self.ui = {"map_prep": self.map_scene.prep_rect}

    def ev_map(self, ev):
        if self.map_state is None:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self.state = "title"
            return
        if self.map_scene is None or self.map_scene.map is not self.map_state:
            self.map_scene = MapScene(
                self.map_state, enter_fn=self.map_enter_node,
                merge_fn=self.map_merge, revert_fn=self.map_revert,
                rewind_fn=self.map_rewind, jump_fn=self.map_jump,
                leave_fn=lambda: setattr(self, "state", "title"),
                run=self.run)
        prep_rect = getattr(self.map_scene, "prep_rect", None)
        if prep_rect is None:
            try:
                prep_rect = self.map_scene._calc_prep_rect()
            except Exception:
                prep_rect = None
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                and prep_rect is not None and prep_rect.collidepoint(ev.pos)):
            if self.open_map_prep():
                audio.play("ui")
            return
        self.map_scene.handle(ev)

    # ================================================================ 事件 / 奖励面板
    def draw_runtime_room(self):
        session = self.runtime_session
        if session is None:
            self.ui = {}
            self.state = "map"
            return
        self.ui = draw_runtime_session(
            self.screen, session, self.run, self.t, mouse=self._mouse_pos())

    def ev_runtime_room(self, ev):
        """事件 / 奖励 / 惩罚面板输入：鼠标点选项，键盘 1-5 选、Enter 确认/继续、Esc 返回。"""
        session = self.runtime_session
        if session is None:
            self.state = "map"
            return
        if (session.kind == "reward" and session.phase == "choose") or (
                getattr(session, "picker", None) is not None):
            sound = reward_picker.handle(session, self.run, ev, self.ui)
            if sound:
                audio.play(sound)
            return
        linear = session.kind == "event" and session.content.get("structure") == "linear"

        # AVG 前段对话阶段：点击/空格/回车逐句推进，Esc 或跳过按钮直接展开决策选项
        if (not getattr(session, "dialogue_done", True)) and session.phase in ("choose", "intro") and not linear:
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    session.advance_dialogue()
                    audio.play("ui")
                elif ev.key == pygame.K_ESCAPE:
                    session.skip_dialogue()
                    audio.play("ui")
                return
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                skip_r = self.ui.get("dialogue_skip")
                if skip_r is not None and skip_r.collidepoint(ev.pos):
                    session.skip_dialogue()
                    audio.play("ui")
                    return
                box = self.ui.get("dialogue_next")
                if box is None or not box.collidepoint(ev.pos):
                    return
                session.advance_dialogue()
                audio.play("ui")
                return
            return

        if ev.type == pygame.KEYDOWN:
            key = ev.key
            go = key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER)
            if key == pygame.K_ESCAPE:
                if session.kind == "event" and session.phase == "preview":
                    session.cancel_preview()
                    audio.play("ui")
                elif session.can_finish:
                    self.finish_runtime_session()
                    audio.play("select")
                else:
                    audio.play("deny")
                return
            if linear:
                if go:
                    if session.phase == "intro":
                        session.advance_linear()
                        audio.play("ui")
                    elif session.can_finish:
                        self.finish_runtime_session()
                        audio.play("select")
                return
            if session.kind == "punishment":
                if session.phase == "choose":
                    idx_map = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
                               pygame.K_4: 3, pygame.K_KP1: 0, pygame.K_KP2: 1,
                               pygame.K_KP3: 2, pygame.K_KP4: 3}
                    idx = idx_map.get(key)
                    if idx is not None:
                        ok_p, msg_p = self.tutorial_allow_punishment_choice(idx)
                        if not ok_p:
                            audio.play("deny")
                            self.notice = msg_p
                            self.notice_t = 2.4
                            return
                        audio.play("select" if session.choose_punishment(self.run, idx) else "deny")
                elif session.phase == "intro" and go:
                    audio.play("select" if session.confirm_punishment(self.run) else "deny")
                elif session.phase == "feedback" and go:
                    self.finish_runtime_session()
                    audio.play("select")
                return
            if session.kind == "event":
                if session.phase == "choose":
                    idx_map = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
                               pygame.K_4: 3, pygame.K_KP1: 0, pygame.K_KP2: 1,
                               pygame.K_KP3: 2, pygame.K_KP4: 3}
                    idx = idx_map.get(key)
                    if idx is not None:
                        if session.choose(self.run, idx):
                            audio.play("ui")
                        else:
                            audio.play("deny")
                elif session.phase == "preview":
                    if go:
                        if reward_picker.needs_targets(session):
                            audio.play("ui" if reward_picker.advance(session, self.run) else "deny")
                        elif session.confirm_event(self.run):
                            audio.play("select")
                        else:
                            audio.play("deny")
                elif session.phase == "feedback" and go:
                    self.finish_runtime_session()
                    audio.play("select")
                return
            if session.kind == "reward":
                if session.phase == "feedback" and go:
                    self.finish_runtime_session()
                    audio.play("select")
                return

        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            pos = ev.pos
            rep_r = self.ui.get("dialogue_replay")
            if rep_r is not None and rep_r.collidepoint(pos) and session.phase == "choose":
                session.replay_dialogue()
                audio.play("ui")
                return
            options = self.ui.get("options") or []
            for i, rect in enumerate(options):
                if rect.collidepoint(pos):
                    if session.kind == "punishment" and session.phase == "choose":
                        ok_p, msg_p = self.tutorial_allow_punishment_choice(i)
                        if not ok_p:
                            audio.play("deny")
                            self.notice = msg_p
                            self.notice_t = 2.4
                            return
                        audio.play("select" if session.choose_punishment(self.run, i) else "deny")
                    elif session.kind == "reward":
                        audio.play("select" if session.toggle_reward(i) else "deny")
                    elif session.kind == "event" and session.phase == "choose":
                        audio.play("ui" if session.choose(self.run, i) else "deny")
                    return
            confirm = self.ui.get("confirm")
            if confirm is not None and confirm.collidepoint(pos):
                if session.kind == "punishment" and session.phase == "intro":
                    audio.play("select" if session.confirm_punishment(self.run) else "deny")
                elif session.kind == "reward" and session.phase == "choose":
                    if session.reward_ready and session.confirm_reward(self.run):
                        audio.play("select")
                    else:
                        if not session.reward_ready:
                            session.error = "还需要选择 %d 项" % (
                                session.pick - len(session.selected or []))
                        audio.play("deny")
                elif session.kind == "event" and session.phase == "preview":
                    if reward_picker.needs_targets(session):
                        audio.play("ui" if reward_picker.advance(session, self.run) else "deny")
                    elif session.confirm_event(self.run):
                        audio.play("select")
                    else:
                        audio.play("deny")
                return
            back = self.ui.get("back")
            if back is not None and back.collidepoint(pos):
                if session.cancel_preview():
                    audio.play("ui")
                return
            cont = self.ui.get("continue")
            if cont is not None and cont.collidepoint(pos):
                if linear and session.phase == "intro":
                    session.advance_linear()
                    audio.play("ui")
                elif session.can_finish:
                    self.finish_runtime_session()
                    audio.play("select")
                return

    def draw_battle(self):
        mouse = self._mouse_pos()
        self.renderer.tutorial_tip = self.tutorial_hud_tip()
        self.renderer.rookie_guide = (
            not self.renderer.tutorial_tip
            and not self.headless
            and hasattr(self, "manual")
            and self.manual is not None
            and not self.manual.is_unlocked("GC_CASCADE")
        )
        self.renderer.draw(self.screen, self.battle, mouse, 1 / 60)

    def draw_settlement_screen(self):
        layer = "runtime"
        if self.map_state is not None and isinstance(self.map_state.data, dict):
            layer = self.map_state.data.get("layer") or "runtime"
        self.ui = draw_settlement(
            self.screen, self.run, self.settlement or {},
            self.settlement_cards, self.settlement_picked,
            layer=layer, map_state=self.map_state,
            mouse=self._mouse_pos())

    def draw_retry(self):
        screen = self.screen
        screen.fill((7, 9, 13))
        draw_title_bg(screen, self.t)
        offset = (H - L.sy(340)) // 2 - L.sy(190)
        panel(screen, pygame.Rect(W // 2 - L.sx(420), offset + L.sy(190), L.sx(840),
                                  L.sy(340)), (9, 12, 18), (44, 60, 76), 8)
        reason = {"hp": "进程崩溃", "render": "渲染崩溃", "timeout": "时间耗尽",
                  "necro": "内存崩坏", "alias": "别名池死亡",
                  "self": "自毁"}.get(self.death_reason, "进程终止")
        fail = objective_ui.outcome_model(
            getattr(self, "last_failed_objective", None))
        title_y = offset + L.sy(225) if fail and fail.get("kind") == "timeout" else offset + L.sy(240)
        blit_text(screen, reason, (W // 2, title_y), L.ss(42), RED, bold=True,
                  anchor="center")
        if fail and fail.get("kind") == "timeout":
            blit_text(screen, fail["detail"], (W // 2, offset + L.sy(263)),
                      L.ss(14), AMBER, anchor="center")
        blit_text(screen, f"已消耗 1 枚 REF 锚点回滚本房（剩余 REF：{self.run.refs}）",
                  (W // 2, offset + L.sy(300)), L.ss(18), WHITE, anchor="center")
        blit_text(screen, "本房新增的坏死格会重置，生命回复至至少 70%；牌组与插件保留。",
                  (W // 2, offset + L.sy(336)), L.ss(13), DIM, anchor="center")
        if self.death_reason == "render":
            blit_text(screen, "提示：修坏死格、删卡、扩格都会让画质回升。",
                      (W // 2, offset + L.sy(366)), L.ss(13), AMBER, anchor="center")
        if self.death_reason == "necro":
            blit_text(screen, "提示：坏死格 ≥50% 会直接结束本局；ECC 和安全屋能修。",
                      (W // 2, offset + L.sy(366)), L.ss(13), AMBER, anchor="center")
        bw, bgap = L.sx(250), L.sx(20)
        bx = W // 2 - (bw * 2 + bgap) // 2
        self.ui = {
            "retry": button(screen, (bx, offset + L.sy(430), bw, L.sy(52)),
                             "重试本房", CYAN, size=L.ss(18)),
            "giveup": button(screen, (bx + bw + bgap, offset + L.sy(430), bw,
                                      L.sy(52)), "放弃本局", RED, size=L.ss(16)),
        }

    def draw_notice(self):
        if self.notice_t > 0 and self.notice:
            # 轻盈无框渐变提示条，置于顶部 HUD 与主面板之间的留白区，绝不压挡面板边缘
            if self.state == "pause":
                blit_text(self.screen, self.notice, (W // 2, H // 2 + 344),
                          26, AMBER, anchor="center", bold=True, shadow=2)
                return
            if self.state == "battle":
                cy = 104
            elif self.state == "shop":
                cy = H - 36
            else:
                cy = 104
            tw = max(320, min(920, int(text_w(self.notice, 15)) + 72))
            s = pygame.Surface((tw, 34), pygame.SRCALPHA)
            for lx in range(tw):
                f = min(1.0, lx / 56.0, (tw - 1 - lx) / 56.0)
                pygame.draw.line(s, (9, 17, 28, int(210 * (f ** 0.8))), (lx, 0), (lx, 33))
            self.screen.blit(s, (W // 2 - tw // 2, cy - 17))
            blit_text(self.screen, self.notice, (W // 2, cy), 15, (236, 248, 255),
                      anchor="center", shadow=1)

    # ================================================================ 杂项
    def toggle_fullscreen(self):
        if self.headless:
            return
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            info = pygame.display.Info()
            size = (info.current_w or W, info.current_h or H)
            flags = pygame.NOFRAME
        else:
            self.scale = self._fit_scale(self.scale)
            size = (max(1, int(W * self.scale)), max(1, int(H * self.scale)))
            flags = 0
        try:
            self.window = pygame.display.set_mode(size, flags)
        except Exception:
            self.window = pygame.display.set_mode(size)
        self._update_view()

    def quit(self):
        pygame.mouse.set_visible(True)
        pygame.quit()
        sys.exit(0)

    def run_loop(self):
        while True:
            dt = min(0.05, self.clock.tick(60) / 1000.0)
            for ev in pygame.event.get():
                self.handle_event(ev)
            self.update(dt)
            self.draw()

    # ================================================================ 截图
    def make_shots(self, outdir):
        os.makedirs(outdir, exist_ok=True)
        self.state = "title"
        self.draw()
        pygame.image.save(self.screen, os.path.join(outdir, "01_title.png"))
        self.state = "level"
        self.draw()
        pygame.image.save(self.screen, os.path.join(outdir, "02_level.png"))
        self.card_counts = {key: 1 for key in CARD_DEFS}
        self.state = "cards"
        self.draw()
        pygame.image.save(self.screen, os.path.join(outdir, "03_cards.png"))
        self.new_run(self.levels[self.level_index],
                     [key for key in CARD_DEFS])
        for _ in range(170):
            self.battle.fx.update(1 / 60)
            self.battle.update(1 / 60, {"mvx": 0, "mvy": 0,
                                        "mouse": (W // 2, 300)})
        self.draw()
        pygame.image.save(self.screen, os.path.join(outdir, "04_battle.png"))
        self.state = "end"
        self.run.victory = True
        self.draw()
        pygame.image.save(self.screen, os.path.join(outdir, "05_end.png"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--windowed", action="store_true",
                    help="窗口模式；默认无边框全屏")
    ap.add_argument("--fullscreen", action="store_true",
                    help="兼容旧参数；默认已经是无边框全屏")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--shots", action="store_true")
    ap.add_argument("--resolution", choices=("2k", "1080p"),
                    default="2k",
                    help="窗口输出分辨率；2k 为 2560×1440 原生，1080p 为 0.75 等比缩放")
    args = ap.parse_args(argv)
    scale = {"2k": 1.0, "1080p": 0.75}[args.resolution]
    app = App(fullscreen=not args.windowed,
              headless=args.headless, scale=scale)
    if args.shots:
        app.make_shots(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "screenshots"))
        pygame.quit()
        return
    try:
        app.run_loop()
    except SystemExit:
        raise
    except BaseException:
        tb = traceback.format_exc()
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
                    os.path.abspath(__file__)))), "crash.log"),
                    "w", encoding="utf-8") as fh:
                fh.write(tb)
        except Exception:
            pass
        print(tb)
        try:
            pygame.quit()
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
