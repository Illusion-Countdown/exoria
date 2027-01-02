# -*- coding: utf-8 -*-
"""最终 BOSS 三阶段（Mark / Sweep / Compact）的战斗逻辑。

本模块只维护战斗状态、节点和结算；视觉与正式数值由 B/C 后续接入。
所有技能参数均为占位，P1/P2 使用内容层配置，P3 使用接口契约中的占位值。
"""
from .deps import *
from memory_run.core.final_contract import (
    FINAL_BOSS_KIND, FINAL_MARK_KIND, FINAL_CURSOR_KIND,
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
    FINAL_P1_PROJECTION, FINAL_P1_SUMMON_MARKS,
    FINAL_P1_CLEAR_ECHOES, FINAL_P1_CLEARED,
    FINAL_MARK_SLOTS, FINAL_MARK_LAYOUT, FINAL_MARK_MAX_HP, FINAL_MARK_UNITS,
    FINAL_BOSS_DEFAULT_POS, FINAL_CURSOR_DEFAULT_POS,
    FinalMarkState,
)
from memory_run.content.final_boss import load_p1_mark_encounter
from memory_run.content.final_sweep import load_p2_sweep_config
from memory_run.content.card_defs import FINAL_CUT_TOKEN_DEF


class FinalBossMixin:
    P3_SKILLS = (
        "pulse_shot", "footprint_blast", "short_volley", "reserved_zone",
        "reference_pull", "reference_aftershock", "boundary_check",
        "radial_barrage", "snapshot_replay", "refill_protocol",
    )
    P3_ACTIVE_SKILLS = (
        "pulse_shot", "footprint_blast", "short_volley", "reserved_zone",
        "reference_pull", "reference_aftershock", "boundary_check",
        "radial_barrage", "snapshot_replay",
    )
    # 试玩难度与 AI 节拍调优：防止追击锁死/栈震饿死/P3 后排技能轮不到。
    FINAL_P2_ACTION_REST = 0.55
    FINAL_P2_START_REST = 0.65
    FINAL_P2_QUAKE_WINDUP_S = 1.15
    FINAL_P2_QUAKE_RECOVER_S = 0.80
    FINAL_P2_RUSH_COOLDOWN = 9.5
    FINAL_P2_RUSH_CHASE_SPEED = 400.0
    FINAL_P2_RUSH_CHASE_ACCEL = 135.0
    FINAL_P2_RUSH_CHASE_MAX_SPEED = 680.0
    FINAL_P2_RUSH_MAX_CHASE_S = 5.2
    FINAL_P2_CHASE_SPEED = 165.0
    FINAL_P3_PULL_SPEED = 490.0
    FINAL_P3_PULL_ACCEL = 200.0
    FINAL_P3_PULL_MAX_SPEED = 820.0
    FINAL_P3_ACTION_REST = 0.35
    FINAL_P3_START_REST = 0.45
    FINAL_P3_FIRST_CD = 0.65
    FINAL_P3_CAST_CD = 0.88
    FINAL_P3_WEAK_RATE = 0.42
    FINAL_P3_DAMAGE_SCALE = 1.20
    FINAL_P3_WINDUP_SCALE = 1.10
    FINAL_P3_SUMMON_COUNT = 3
    FINAL_REFILL_HEAL_RATE = 48.0
    FINAL_REFILL_PCT_P2 = 0.038
    FINAL_REFILL_PCT_P3 = 0.050
    FINAL_MARK_COLLISION_TIME = 0.45
    # P1 投影→扫描→召唤标记 的演出时间（A 的状态时钟）。
    FINAL_P1_PROJECTION_S = 1.35
    FINAL_P1_SUMMON_S = 1.20
    # P3 弹幕与技能参数。
    FINAL_P3_PULSE_WINDUP_S = 0.30
    FINAL_P3_PULSE_SHOTS = 28
    FINAL_P3_PULSE_INTERVAL_S = 0.13
    FINAL_P3_PULSE_SPEED = 700.0
    FINAL_P3_PULSE_DAMAGE = 5.5
    FINAL_P3_FOOTPRINT_COUNT = 6
    FINAL_P3_FOOTPRINT_GAP_S = 0.38
    FINAL_P3_FOOTPRINT_DELAY_S = 0.85
    FINAL_P3_AFTERSHOCK_RADII = (140, 250, 370)
    FINAL_P3_AFTERSHOCK_DELAYS = (0.85, 0.80, 0.85)
    FINAL_P3_BOUNDARY_THICK = 44
    FINAL_P3_BOUNDARY_SPEED_X = 380.0
    FINAL_P3_BOUNDARY_SPEED_Y = 250.0
    FINAL_P3_SHORT_WINDUP_S = 0.85
    FINAL_P3_RADIAL_WINDUP_S = 0.75
    FINAL_P3_RADIAL_WAVES = 3
    FINAL_P3_RADIAL_WAVE_GAP_S = 0.35
    FINAL_P3_RADIAL_SPEED = 260.0
    FINAL_CUT_PERIODS = {
        FINAL_PHASE_SWEEP: 12.0,
        FINAL_PHASE_COMPACT: 9.0,
    }
    FINAL_CUT_TOKEN_MAX = 2

    # ------------------------------------------------------------ 构建 / 转场
    def final_pos(self, p):
        return PLAY.x + float(p[0]) * PLAY.w, PLAY.y + float(p[1]) * PLAY.h

    def final_mark_unit_hp(self, mark):
        """返回单个标记 1 格耐久对应的真实 HP（随正式局 mark_scale 等比缩放）。"""
        if mark is None:
            return 100.0
        role = mark.data.get("final_role")
        units = max(1, int(FINAL_MARK_UNITS.get(role, 1) or 1))
        max_hp = float(getattr(mark, "max_hp", 0.0) or FINAL_MARK_MAX_HP.get(role, 100.0))
        return max(1.0, max_hp / float(units))

    def final_refill_heal_rate(self, boss=None, phase=None):
        """连接回血标记时的实时每秒回血量：按 Boss 最大血量百分比大幅提升（P2 3.8%/s，P3 5.0%/s）。"""
        boss = boss or getattr(self, "final_boss", None)
        phase = phase or (self.final_state.phase if getattr(self, "final_state", None) else FINAL_PHASE_SWEEP)
        max_hp = float(getattr(boss, "max_hp", 0.0) or 0.0)
        pct = self.FINAL_REFILL_PCT_P3 if phase == FINAL_PHASE_COMPACT else self.FINAL_REFILL_PCT_P2
        base = self.FINAL_REFILL_HEAL_RATE * (1.25 if phase == FINAL_PHASE_COMPACT else 1.0)
        return max(base, max_hp * pct)

    def final_sync_mark_states(self):
        """把 node.data 中的 HUD 字段同步到稳定的 FinalMarkState。"""
        boss = self.final_boss
        for slot, mark in self.final_marks.items():
            state = self.final_state.marks.get(slot)
            if state is None:
                continue
            state.hp = max(0.0, float(mark.hp))
            state.max_hp = float(mark.max_hp)
            state.alive = (bool(mark.alive)
                           and not bool(mark.data.get("final_destroyed", False)))
            state.linked = bool(boss is not None and mark.alive
                                and self.graph.between(boss, mark, STRONG))
            state.protected = bool(mark.alive and self.final_mark_protected(mark))
            state.final_lockout = float(mark.data.get("final_lockout", 0.0) or 0.0)
            state.final_mark_iframe = float(
                mark.data.get("final_mark_iframe", 0.0) or 0.0)
            state.final_refill_protocol = float(
                mark.data.get("final_refill_protocol", 0.0) or 0.0)
            state.final_refill_used = bool(
                mark.data.get("final_refill_used", False))
            state.final_destroyed = bool(
                mark.data.get("final_destroyed", False))

    def final_sync_ui_state(self):
        """刷新只读 HUD 汇总；B 可每帧读取 final_state 而不解析 node.data。"""
        state = self.final_state
        boss = self.final_boss
        state.mark_collisions = [dict(c) for c in
                                 getattr(self, "final_mark_collisions", [])]
        state.debt_count = int(self.run.final_debt.unresolved_count())
        if boss is not None:
            state.linked_mark_count = int(self.final_linked_mark_count())
            state.boss_shield_mult = float(self.final_boss_damage_mult(boss))
            if not boss.data.get("final_action"):
                boss.data.pop("final_warning", None)
            state.warning = dict(boss.data.get("final_warning") or {})
        self.final_sync_mark_states()

    def final_set_p1_state(self, state, duration=0.0, next_state=""):
        """切换 P1 状态并为 B 留下绝对时间和持续时间。"""
        now = float(self.time)
        duration = max(0.0, float(duration))
        self.final_state.p1_state = state
        self.final_state.p1_state_started = now
        self.final_state.p1_state_duration = duration
        self.final_state.p1_state_ends = now + duration if duration > 0 else 0.0
        self.final_state.p1_state_next = next_state or ""
        self.final_p1_state_t = duration
        if self.final_boss is not None:
            self.final_boss.data["final_p1_state"] = state
        self.bus.emit(events.BATTLE_FINAL_P1_STATE_ENTERED,
                      state=state, phase=self.final_state.phase,
                      started_at=now, duration=duration,
                      ends_at=(now + duration) if duration > 0 else None,
                      next_state=next_state or None)

    def final_emit_marks_spawned(self):
        self.bus.emit(events.BATTLE_FINAL_MARKS_SPAWNED,
                      marks=[{"slot": m.data["final_slot"],
                              "role": m.data["final_role"],
                              "node_id": str(m.uid)}
                             for m in self.final_marks.values()])

    def final_emit_p1_hostiles_spawned(self):
        if self.final_cursor is not None:
            self.bus.emit(events.BATTLE_FINAL_CURSOR_SPAWNED,
                          node=self.final_cursor)
        for node in self.graph.nodes:
            source = node.data.get("final_echo_source")
            if source is not None:
                self.bus.emit(events.BATTLE_FINAL_ECHO_SPAWNED, node=node,
                              source=source,
                              elite=bool(node.data.get("final_echo_elite")))

    def _final_mark_node(self, spec, max_hp):
        x, y = self.final_pos(spec["p"])
        n = Node(spec["kind"], x, y, spec.get("name") or spec.get("id", ""),
                 hp=max_hp, r=ws(26))
        n.hostile = False
        n.targetable = False
        n.immortal = True
        n.collectible = False
        n.data.update({
            "final_mark": True,
            "final_slot": spec["slot"],
            "final_role": spec["role"],
            "final_hp": max_hp,
            "final_max_hp": max_hp,
            "dormant": True,
            "linked": False,
            "gc_exempt": True,
        })
        return n

    def build_final_room(self):
        cfg = load_p1_mark_encounter()
        self.final_cfg = cfg
        self.final_hazards = []
        self.final_mark_collisions = []
        self.final_reserved = None
        self.final_pull_edge = None
        self.final_player_edge = None
        self.final_boss = None
        self.final_cursor = None
        self.final_marks = {}
        self.final_state.active = True
        self.final_state.phase = FINAL_PHASE_MARK
        self.final_state.p1_state = "projection"
        self.final_state.marks = {}
        self.final_state.echo_ids = []
        g = self.graph
        spec = cfg["boss"]
        bx, by = self.final_pos(spec["p"])
        boss = Node(spec["kind"], bx, by, spec.get("name") or "梁文峰",
                    hp=1.0, r=ws(40))
        boss.hostile = False
        boss.targetable = False
        boss.immortal = True
        boss.collectible = False
        boss.data.update({
            "final_boss": True,
            "final_phase": FINAL_PHASE_MARK,
            "final_p1_state": "projection",
            "final_appearance": "projection",
        })
        g.add_node(boss)
        self.by_id = {}
        self.final_boss = boss
        for mspec in cfg["marks"]:
            slot = mspec["slot"]
            role = mspec["role"]
            max_hp = float(FINAL_MARK_MAX_HP[role])
            mark = self._final_mark_node(mspec, max_hp)
            g.add_node(mark)
            self.final_marks[slot] = mark
            self.final_state.marks[slot] = FinalMarkState(
                slot=slot, role=role, node_id=str(mark.uid),
                hp=max_hp, max_hp=max_hp, linked=False, alive=True)
            self.final_state.marks[slot].node_id = str(mark.uid)
        cspec = cfg["cursor"]
        cx, cy = self.final_pos(cspec["p"])
        cursor = Node(cspec["kind"], cx, cy, cspec.get("name") or "游标",
                      hp=float(cspec["hp"]), r=ws(cspec["radius_design"]))
        cursor.hostile = True
        cursor.targetable = True
        cursor.data.update({"final_cursor": True,
                            "final_move_speed": float(cspec["move_speed_design"]),
                            "final_attack_range": float(cspec["attack_range_design"]),
                            "final_attack_damage": float(cspec["attack_damage"]),
                            "final_attack_interval": float(cspec["attack_interval_s"])})
        cursor.timers["atk"] = float(cspec["attack_interval_s"])
        g.add_node(cursor)
        self.final_cursor = cursor
        self.final_state.cursor_id = str(cursor.uid)
        echo_cfg = cfg.get("echo", {})
        ratio = float(echo_cfg.get("hp_ratio", 0.45))
        hp_scale = self.enemy_hp_scale() if hasattr(self, "enemy_hp_scale") else 1.0
        cands = self.run.final_debt.echo_candidates(rng=self.run.rng)
        total_echoes = len(cands)
        cols = min(5, max(1, total_echoes))
        for i, rec in enumerate(cands):
            kind = rec.kind
            if kind not in NODE_COLOR or kind in ("ROOT",):
                continue
            base_hp = float(DEFAULT_HP.get(kind, 40.0))
            hp = max(1.0, round(base_hp * ratio * max(1.0, hp_scale * 0.72)))
            row = i // cols
            col_idx = i % cols
            row_count = min(cols, total_echoes - row * cols)
            span = 0.66 if row_count > 1 else 0.0
            frac_x = 0.50 if row_count <= 1 else (0.17 + span * (col_idx / float(row_count - 1)))
            ex = PLAY.x + frac_x * PLAY.w
            ey = PLAY.y + (0.50 + 0.14 * row) * PLAY.h
            node = Node(kind, ex, ey, "ECHO.%s.%d" % (kind, i + 1),
                        hp=hp, r=ws(24))
            if kind in ("RUNNER",):
                node.r = ws(20)
            elif kind in ("BRUTE",):
                node.r = ws(34)
            elif kind in ("SPLITTER", "GATE"):
                node.r = ws(32)
            elif kind in APP_ENEMY_RADIUS:
                node.r = ws(APP_ENEMY_RADIUS[kind])
            node.hostile = True
            node.targetable = True
            node.immortal = True
            node.collectible = False
            node.timers["atk"] = self.run.rng.uniform(1.5, 2.6)
            node.timers["special"] = self.run.rng.uniform(2.0, 4.5)
            node.timers["phase"] = 0.0
            node.data.update({
                "final_echo_source": rec.node_id,
                "final_echo_elite": bool(rec.elite),
                "final_echo_attack_scale": float(echo_cfg.get("attack_scale", 0.5)),
                "weak_mark": False,
                "barrier_used": False,
            })
            self._init_enemy_data(node)
            g.add_node(node)
            self.final_state.echo_ids.append(str(node.uid))
        # 玩家节点；最终房间没有公开关卡 ROOT。
        self.player_node = Node("PLAYER", PLAY.centerx, PLAY.bottom - ws(120),
                                self.run.girl.get("name", "PLAYER"), hp=self.hp,
                                r=PLAYER_R)
        self.player_node.immortal = True
        self.player_node.collectible = False
        self.player_node.hostile = False
        self.player_node.targetable = True
        g.add_node(self.player_node)
        g.player = self.player_node
        self.root = None
        self.extra_waves = []
        self.init_deepseek_whale()
        self.bus.emit(events.BATTLE_FINAL_PHASE_ENTERED, phase=FINAL_PHASE_MARK)
        self.final_set_p1_state(FINAL_P1_PROJECTION,
                                self.FINAL_P1_PROJECTION_S,
                                FINAL_P1_SUMMON_MARKS)
        self.final_sync_ui_state()

    def final_enter_p2(self):
        cfg = load_p2_sweep_config()
        self.final_cfg = cfg
        boss = self.final_boss
        boss.hostile = True
        boss.targetable = True
        boss.immortal = True
        boss.collectible = False
        boss.name = "梁文峰"
        b_scale = self.boss_hp_scale() if hasattr(self, "boss_hp_scale") else 1.0
        # 正式远征最终守卫专属加强：全面拉高梁文峰三阶段血量，防止成型构筑秒杀
        if b_scale > 1.0:
            b_scale = min(56.0, b_scale * 1.65)
        boss.hp = boss.max_hp = float(round(float(cfg["boss"]["hp"]) * b_scale))
        boss.r = ws(cfg["boss"]["radius_design"])
        boss.x, boss.y = self.final_pos(cfg["boss"]["p"])
        boss.data.update({
            # HUD 顶部 Boss 血条只认 data["boss"]；P1 是投影，进入 P2 才亮血条。
            "boss": "final_boss",
            "final_phase": FINAL_PHASE_SWEEP,
            "final_appearance": "entity",
            "final_action": None,
            "final_action_t": 0.0,
            "final_stage": "",
            "final_hit_done": 0,
            "final_target_x": boss.x,
            "final_target_y": boss.y,
            "final_cd": {"contact_combo": 0.0, "stack_quake": 0.0,
                         "jmp_dash": 0.0, "row_scan": 0.0,
                         "address_rush": 0.0, "mark_attach": 0.0},
            "final_roll_t": 0.0,
            "final_attach_cd": 0.0,
            "final_short_t": {},
            "final_skill": None,
            "final_skill_t": None,
            "final_p2_rest_t": self.FINAL_P2_START_REST,
            "final_p2_last_skill": None,
            "final_p2_combo_streak": 0,
        })
        for mark in self.final_marks.values():
            mark.hostile = False
            mark.targetable = False
            mark.data["dormant"] = False
            mark.data["linked"] = False
        for state in self.final_state.marks.values():
            state.linked = False
        self.final_state.phase = FINAL_PHASE_SWEEP
        self.final_set_p1_state(FINAL_P1_CLEARED)
        boss.data.pop("final_warning", None)
        self.bus.emit(events.BATTLE_FINAL_P1_CLEARED)
        self.bus.emit(events.BATTLE_FINAL_PHASE_CHANGED,
                      from_phase=FINAL_PHASE_MARK, to_phase=FINAL_PHASE_SWEEP)
        self.bus.emit(events.BATTLE_FINAL_PHASE_ENTERED, phase=FINAL_PHASE_SWEEP)
        self.final_grant_cut_card("sweep")
        self.final_cut_period_t = self.FINAL_CUT_PERIODS[FINAL_PHASE_SWEEP]
        self.final_sync_ui_state()

    def final_enter_p3(self):
        boss = self.final_boss
        boss.x, boss.y = self.final_pos(FINAL_BOSS_DEFAULT_POS)
        boss.hp = boss.max_hp
        boss.hp = boss.max_hp * 0.30
        boss.hostile = True
        boss.targetable = True
        boss.immortal = True
        boss.collectible = False
        boss.name = "梁文峰"
        boss.data.update({
            "boss": "final_boss",
            "final_phase": FINAL_PHASE_COMPACT,
            "final_appearance": "entity",
            "final_action": None,
            "final_action_t": 0.0,
            "final_stage": "",
            "final_skill": None,
            "final_cd": {},
            "final_weak": False,
            "final_short_t": {},
            "final_p3_rest_t": self.FINAL_P3_START_REST,
            "final_p3_cd": self.FINAL_P3_FIRST_CD,
            "final_p3_bag": [],
            "final_p3_last_skill": None,
            "final_p3_first_cast": True,
            "final_p3_cast_count": 0,
            "final_p3_seen_skills": [],
            "final_radial_pattern": 0,
        })
        self.final_state.phase = FINAL_PHASE_COMPACT
        self.final_state.p1_state = FINAL_P1_CLEARED
        self.final_reserved = None
        self.final_hazards = []
        self.final_mark_collisions = []
        self.final_player_edge = None
        self.final_pull_edge = None
        boss.data.pop("final_warning", None)
        self.final_state.warning = {}
        b_scale = self.boss_hp_scale() if hasattr(self, "boss_hp_scale") else 1.0
        mark_scale = (min(16.0, b_scale * 1.15) if b_scale > 1.0 else 1.0)
        for slot, mark in self.final_marks.items():
            mark.hp = mark.max_hp = float(round(float(FINAL_MARK_MAX_HP[mark.data["final_role"]]) * mark_scale))
            mark.hostile = True
            mark.targetable = True
            mark.immortal = True
            mark.collectible = False
            mark.data.update({
                "final_hp": mark.hp,
                "final_mark_iframe": 0.0,
                "final_lockout": 0.0,
                "final_linked": False,
                "final_refill_used": False,
                "final_refill_protocol": 0.0,
            })
            state = self.final_state.marks[slot]
            state.hp = state.max_hp = mark.max_hp
            state.alive = True
            state.linked = False
            state.protected = False
            self.final_link_mark(mark)
        self.bus.emit(events.BATTLE_FINAL_PHASE_CHANGED,
                      from_phase=FINAL_PHASE_SWEEP, to_phase=FINAL_PHASE_COMPACT)
        self.bus.emit(events.BATTLE_FINAL_PHASE_ENTERED, phase=FINAL_PHASE_COMPACT)
        self.final_grant_cut_card("compact")
        self.final_cut_period_t = self.FINAL_CUT_PERIODS[FINAL_PHASE_COMPACT]
        self.final_sync_ui_state()

    # ------------------------------------------------------------ 试炼临时牌
    def final_cut_token_count(self):
        """当前同时拥有的应急单剪数量（手牌 + 待领取队列）。"""
        in_hand = sum(1 for c in self.hand.slots
                      if c is not None and getattr(c, "is_token", False))
        return in_hand + getattr(self, "final_cut_pending", 0)

    def final_grant_cut_card(self, tag):
        """阶段/周期发放应急单剪；同时拥有上限 2，手牌满则排队。"""
        tag = str(tag)
        grants = getattr(self, "final_cut_grants", None)
        if grants is None:
            grants = self.final_cut_grants = set()
        if tag in grants:
            return None
        if self.final_cut_token_count() >= self.FINAL_CUT_TOKEN_MAX:
            return None
        grants.add(tag)
        self.final_cut_pending = getattr(self, "final_cut_pending", 0) + 1
        card = self.final_take_pending_cut()
        if card is not None:
            self.toast("获得「应急单剪」：临时牌，不耗内存，仅一次", 2.8)
            self.bus.emit(events.BATTLE_NOTICE, player=self.player_node,
                          msg="获得「应急单剪」：临时牌，不耗内存，仅一次")
        else:
            self.toast("应急单剪待领取：腾出一个手牌槽", 2.8)
            self.bus.emit(events.BATTLE_NOTICE, player=self.player_node,
                          msg="应急单剪待领取：腾出一个手牌槽")
        return card

    def final_take_pending_cut(self):
        """有空槽时把排队中的应急单剪加入手牌；由 draw_one 优先调用。"""
        if getattr(self, "final_cut_pending", 0) <= 0:
            return None
        if self.hand.free_slots() <= 0:
            return None
        card = Card("CUT", special_def=FINAL_CUT_TOKEN_DEF)
        where = self.hand.add(card)
        if where is None:
            return None
        self.final_cut_pending -= 1
        self.bus.emit(events.BATTLE_DRAW, player=self.player_node, card=card)
        return card

    def final_update_cut_period(self, dt):
        """P2/P3 期间按周期再发应急单剪（手牌满会自动排队）。"""
        phase = self.final_state.phase
        period = self.FINAL_CUT_PERIODS.get(phase)
        if period is None:
            return
        timer = getattr(self, "final_cut_period_t", None)
        if timer is None:
            timer = period
        timer -= dt
        while timer <= 0.0:
            self.final_cut_period_seq = getattr(
                self, "final_cut_period_seq", 0) + 1
            self.final_grant_cut_card(
                "period:%s:%d" % (phase, self.final_cut_period_seq))
            timer += period
        self.final_cut_period_t = timer

    # ------------------------------------------------------------ 查询 / 辅助
    def final_mark_by_role(self, role):
        for mark in self.final_marks.values():
            if mark.alive and mark.data.get("final_role") == role:
                return mark
        return None

    def final_mark_linked(self, role):
        mark = self.final_mark_by_role(role)
        if mark is None:
            return False
        return bool(self.graph.between(self.final_boss, mark, STRONG))

    def final_link_mark(self, mark):
        if mark is None or not mark.alive:
            return False
        if self.graph.between(self.final_boss, mark, STRONG):
            return False
        limit = 4 if self.final_state.phase == FINAL_PHASE_COMPACT else 3
        if len([m for m in self.final_marks.values()
                if m.alive and self.graph.between(self.final_boss, m, STRONG)]) >= limit:
            return False
        e = self.graph.add_edge(self.final_boss, mark, STRONG, unique=False)
        if e is not None:
            mark.data["final_linked"] = True
            mark.data["linked"] = True
            self.final_state.marks[mark.data["final_slot"]].linked = True
            return True
        return False

    def final_break_mark_links(self, lockout=10.0):
        for mark in self.final_marks.values():
            if not mark.alive:
                continue
            for e in list(self.graph.incoming(mark, STRONG)):
                if e.src is self.final_boss:
                    self.graph.remove_edge(e)
            mark.data["final_linked"] = False
            mark.data["linked"] = False
            mark.data["final_lockout"] = max(
                float(mark.data.get("final_lockout", 0.0) or 0.0), lockout)
            slot = mark.data.get("final_slot")
            if slot in self.final_state.marks:
                self.final_state.marks[slot].linked = False

    def final_linked_mark_count(self):
        return sum(1 for mark in self.final_marks.values()
                   if mark.alive and self.graph.between(self.final_boss, mark, STRONG))

    def final_mark_protected(self, mark):
        r = self.final_reserved
        if not r:
            return False
        return (r["x"] <= mark.x <= r["x"] + r["w"]
                and r["y"] <= mark.y <= r["y"] + r["h"])

    def final_refill_alive(self):
        mark = self.final_mark_by_role("REFILL")
        return mark is not None and mark.alive

    def final_boss_damage_mult(self, boss):
        mult = 1.0
        if self.final_mark_linked("WRITE_PROTECT"):
            mult *= 0.55
        return mult

    def final_overclock_mult(self):
        return 1.20 if self.final_mark_linked("OVERCLOCK") else 1.0

    def final_overclock_rate_mult(self):
        return 1.25 if self.final_mark_linked("OVERCLOCK") else 1.0

    # ------------------------------------------------------------ 伤害 / 切边 hooks
    def final_damage_pre(self, n, dmg, source=None):
        """返回调整后的伤害；None 表示这次伤害被最终 BOSS 规则免疫。"""
        if not getattr(self, "final_state", None) or not self.final_state.active:
            return dmg
        phase = self.final_state.phase
        if n is self.player_node:
            return dmg
        if n.kind == FINAL_MARK_KIND:
            if phase != FINAL_PHASE_COMPACT:
                return None
            if n.data.get("final_mark_iframe", 0.0) > 0:
                return None
            if self.final_mark_protected(n):
                return None
            n.data["final_mark_iframe"] = 0.35
            return dmg
        if n is self.final_boss:
            if phase == FINAL_PHASE_MARK:
                return None
            dmg *= self.final_boss_damage_mult(n)
            if phase == FINAL_PHASE_COMPACT and self.final_refill_alive():
                floor = n.max_hp * 0.30
                dmg = max(0.0, min(dmg, n.hp - floor))
            return dmg
        return dmg

    def final_cleanup_after_defeat(self):
        """梁文峰三阶段死亡后立刻清除所有存活信标、召唤小怪、危险区与弹幕，确保战斗正常胜利结算。"""
        self.final_hazards = []
        self.final_mark_collisions = []
        self.final_reserved = None
        if self.final_pull_edge is not None:
            self.graph.remove_edge(self.final_pull_edge)
            self.final_pull_edge = None
        if self.final_player_edge is not None:
            self.graph.remove_edge(self.final_player_edge)
            self.final_player_edge = None
        self.projectiles = []
        for slot, mark in list(self.final_marks.items()):
            if mark.alive:
                mark.hp = 0.0
                mark.alive = False
                mark.hostile = False
                mark.targetable = False
                mark.data["final_hp"] = 0.0
                mark.data["final_destroyed"] = True
                mark.data["linked"] = False
                mark.data["final_linked"] = False
                self.graph.remove_node(mark)
            if slot in self.final_state.marks:
                self.final_state.marks[slot].hp = 0.0
                self.final_state.marks[slot].alive = False
                self.final_state.marks[slot].linked = False
        for node in list(self.graph.nodes):
            if node is self.final_boss or node is self.player_node or node.kind == "ROOT":
                continue
            if node.alive and node.hostile:
                node.hp = 0.0
                node.alive = False
                node.hostile = False
                self.graph.remove_node(node)
        self.final_sync_ui_state()

    def final_damage_after(self, n, source=None):
        """在 hp 扣除后调用；返回 True 表示已接管死亡（不调用普通 kill_node）。"""
        if not getattr(self, "final_state", None) or not self.final_state.active:
            return False
        if n.kind == FINAL_MARK_KIND:
            slot = n.data.get("final_slot")
            if slot in self.final_state.marks:
                self.final_state.marks[slot].hp = max(0.0, n.hp)
                self.final_state.marks[slot].alive = n.hp > 0
            n.data["final_hp"] = max(0.0, n.hp)
        if n is self.final_boss and n.hp <= 0:
            phase = self.final_state.phase
            if phase == FINAL_PHASE_SWEEP:
                self.final_enter_p3()
                return True
            if phase == FINAL_PHASE_COMPACT:
                n.hp = 0.0
                self.final_state.active = False
                self.final_cleanup_after_defeat()
                self.bus.emit(events.BATTLE_FINAL_BOSS_DEFEATED, node=n)
                self.kill_node(n, source=source or "final")
                self.check_clear()
                return True
        return False

    def final_on_node_killed(self, n, source=None):
        if not getattr(self, "final_state", None) or not self.final_state.active:
            return
        if n.kind == FINAL_MARK_KIND and self.final_state.phase == FINAL_PHASE_COMPACT:
            self.final_mark_destroyed(n)
        elif n.data.get("final_echo_source") is not None:
            self.final_state.echo_ids = [i for i in self.final_state.echo_ids
                                         if i != str(n.uid)]
            self.run.final_debt.mark_cleared(n.data["final_echo_source"])
            self.bus.emit(events.BATTLE_FINAL_ECHO_CLEARED, node=n,
                          source=n.data.get("final_echo_source"))
            self.final_sync_ui_state()
        elif n.kind == FINAL_CURSOR_KIND:
            self.final_state.cursor_id = ""

    def final_mark_destroyed(self, mark):
        if mark.data.get("final_destroyed"):
            return
        mark.data["final_destroyed"] = True
        slot = mark.data.get("final_slot")
        role = mark.data.get("final_role")
        if slot in self.final_state.marks:
            st = self.final_state.marks[slot]
            st.alive = False
            st.hp = 0.0
            st.linked = False
        for e in list(self.graph.incoming(mark, STRONG)):
            if e.src is self.final_boss:
                self.graph.remove_edge(e)
        pct = {"REFILL": 0.12, "WRITE_PROTECT": 0.06,
               "SHORT_SPAWN": 0.04, "OVERCLOCK": 0.06}.get(role, 0.04)
        boss = self.final_boss
        collision = None
        if boss is not None and boss.alive:
            duration = float(self.FINAL_MARK_COLLISION_TIME)
            collision = {
                "slot": slot, "role": role, "node_id": str(mark.uid),
                "start_x": float(mark.x), "start_y": float(mark.y),
                "target_x": float(boss.x), "target_y": float(boss.y),
                "x": float(mark.x), "y": float(mark.y),
                "t": duration, "duration": duration, "progress": 0.0,
                "damage": float(boss.max_hp * pct),
            }
            self.final_mark_collisions.append(collision)
        self.bus.emit(events.BATTLE_FINAL_MARK_DESTROYED,
                      node=mark, role=role, slot=slot, collision=collision)
        if not any(s.alive for s in self.final_state.marks.values()):
            boss.data["final_weak"] = True
            self.bus.emit(events.BATTLE_FINAL_WEAKENED, node=boss)
        self.final_sync_ui_state()

    def final_update_mark_collisions(self, dt):
        """归零标记的碎块飞向 Boss；到达前不扣血，到达才结算。"""
        if not getattr(self, "final_mark_collisions", None):
            return
        boss = self.final_boss
        frame_dt = max(0.0, float(dt))
        staying = []
        for collision in self.final_mark_collisions:
            duration = max(1e-6, float(collision.get("duration", 0.0)))
            collision["t"] = max(0.0, float(collision.get("t", 0.0)) - frame_dt)
            progress = min(1.0, max(0.0, 1.0 - collision["t"] / duration))
            collision["progress"] = progress
            collision["x"] = collision["start_x"] + (
                collision["target_x"] - collision["start_x"]) * progress
            collision["y"] = collision["start_y"] + (
                collision["target_y"] - collision["start_y"]) * progress
            if collision["t"] > 0:
                staying.append(collision)
                continue
            if boss is not None and boss.alive:
                boss.hp = max(1.0, boss.hp - collision["damage"])
        self.final_mark_collisions = staying

    def final_on_edge_cut(self, e):
        if not getattr(self, "final_state", None) or not self.final_state.active:
            return
        boss = self.final_boss
        phase = self.final_state.phase
        if e.src is boss and e.dst is self.player_node:
            if phase == FINAL_PHASE_SWEEP:
                boss.stun = max(boss.stun, 1.5)
                boss.data["final_action"] = None
                boss.data["final_stage"] = ""
                boss.data["final_p2_rest_t"] = max(
                    boss.data.get("final_p2_rest_t", 0.0),
                    self.FINAL_P2_ACTION_REST)
                self.final_player_edge = None
                self.final_break_mark_links(10.0)
                self.projectiles = []
                self.bus.emit(events.BATTLE_FINAL_BOSS_STUNNED,
                              node=boss, duration=1.5)
            elif phase == FINAL_PHASE_COMPACT:
                self.final_player_edge = None
                self.final_pull_edge = None
                boss.data["final_action"] = None
                boss.data["final_stage"] = ""
                boss.data["final_p3_rest_t"] = max(
                    boss.data.get("final_p3_rest_t", 0.0),
                    self.FINAL_P3_ACTION_REST)
            return
        if e.src is boss and e.dst.kind == FINAL_MARK_KIND:
            mark = e.dst
            if phase == FINAL_PHASE_SWEEP:
                mark.data["final_linked"] = False
                mark.data["linked"] = False
                mark.data["final_lockout"] = 10.0
                slot = mark.data.get("final_slot")
                if slot in self.final_state.marks:
                    self.final_state.marks[slot].linked = False
            elif phase == FINAL_PHASE_COMPACT:
                mark.data["final_linked"] = False
                mark.data["linked"] = False
                mark.data["final_lockout"] = 5.0
                mark.data["final_refill_protocol"] = 0.0
                slot = mark.data.get("final_slot")
                if slot in self.final_state.marks:
                    self.final_state.marks[slot].linked = False
                unit_hp = self.final_mark_unit_hp(mark)
                mark.hp = max(0.0, mark.hp - unit_hp)
                mark.data["final_hp"] = mark.hp
                mark.data["final_mark_iframe"] = 0.35
                if slot in self.final_state.marks:
                    self.final_state.marks[slot].hp = mark.hp
                if mark.hp <= 0:
                    self.kill_node(mark, source="cut")

    # ------------------------------------------------------------ update
    def final_advance_p1_intro(self, dt):
        """推进 P1 的限时演出状态；clear_echoes 没有固定结束点。"""
        remaining = max(0.0, float(dt))
        while remaining > 0:
            state = self.final_state.p1_state
            if state not in (FINAL_P1_PROJECTION, FINAL_P1_SUMMON_MARKS):
                return
            left = max(0.0, float(getattr(self, "final_p1_state_t", 0.0)))
            if left > remaining:
                self.final_p1_state_t = left - remaining
                return
            remaining -= left
            if state == FINAL_P1_PROJECTION:
                self.final_set_p1_state(
                    FINAL_P1_SUMMON_MARKS, self.FINAL_P1_SUMMON_S,
                    FINAL_P1_CLEAR_ECHOES)
                self.final_emit_marks_spawned()
            elif state == FINAL_P1_SUMMON_MARKS:
                self.final_set_p1_state(FINAL_P1_CLEAR_ECHOES)
                self.final_emit_p1_hostiles_spawned()
                return

    def final_update(self, dt):
        if not getattr(self, "final_state", None) or not self.final_state.active:
            return
        if self.final_state.phase == FINAL_PHASE_MARK:
            self.final_advance_p1_intro(dt)
            if (self.final_state.p1_state == FINAL_P1_CLEAR_ECHOES
                    and not any(n.alive and n.hostile
                                for n in self.graph.nodes)):
                self.final_enter_p2()
            else:
                self.final_sync_ui_state()
            return
        self.final_update_cut_period(dt)
        self.final_update_hazards(dt)
        self.final_update_mark_collisions(dt)
        for mark in self.final_marks.values():
            if not mark.alive:
                continue
            if mark.data.get("final_mark_iframe", 0.0) > 0:
                mark.data["final_mark_iframe"] = max(
                    0.0, mark.data["final_mark_iframe"] - dt)
            if mark.data.get("final_lockout", 0.0) > 0:
                mark.data["final_lockout"] = max(
                    0.0, mark.data["final_lockout"] - dt)
        if self.final_state.phase == FINAL_PHASE_SWEEP:
            self.final_p2_update(dt)
        elif self.final_state.phase == FINAL_PHASE_COMPACT:
            self.final_p3_update(dt)
        self.final_sync_ui_state()

    def final_p2_update(self, dt):
        boss = self.final_boss
        if self.final_mark_linked("REFILL"):
            heal_rate = self.final_refill_heal_rate(boss, FINAL_PHASE_SWEEP)
            boss.hp = min(boss.max_hp, boss.hp + heal_rate * dt)
        mark = self.final_mark_by_role("SHORT_SPAWN")
        if mark is not None and self.graph.between(boss, mark, STRONG):
            t = mark.data.get("final_short_t", 1.0) - dt
            if t <= 0:
                t = 6.0
                if not any(n.alive and n.data.get("final_source_mark") == mark.uid
                           for n in self.graph.nodes):
                    self.final_spawn_short(mark)
            mark.data["final_short_t"] = t

    def final_p3_update(self, dt):
        boss = self.final_boss
        if self.final_refill_alive() and self.final_mark_linked("REFILL"):
            heal_rate = self.final_refill_heal_rate(boss, FINAL_PHASE_COMPACT)
            boss.hp = min(boss.max_hp, boss.hp + heal_rate * dt)
        mark = self.final_mark_by_role("SHORT_SPAWN")
        if mark is not None and self.graph.between(boss, mark, STRONG):
            t = mark.data.get("final_short_t", 1.0) - dt
            if t <= 0:
                t = 6.0
                if not any(n.alive and n.data.get("final_source_mark") == mark.uid
                           for n in self.graph.nodes):
                    self.final_spawn_short(mark)
            mark.data["final_short_t"] = t
        # 断开的标记 5 秒后从断口补齐连接。
        for mark in self.final_marks.values():
            if not mark.alive:
                continue
            if mark.data.get("final_lockout", 0.0) <= 0 and \
                    not self.graph.between(boss, mark, STRONG):
                self.final_link_mark(mark)
        # 回填协议：回血标记最后 1 格时，连接完整则补 1 格；CUT 即撤。
        refill = self.final_mark_by_role("REFILL")
        if refill is not None:
            refill_unit = self.final_mark_unit_hp(refill)
            if (refill.data.get("final_refill_protocol", 0.0) > 0
                    and not self.graph.between(boss, refill, STRONG)):
                refill.data["final_refill_protocol"] = 0.0
            if (refill.hp <= refill_unit and not refill.data.get("final_refill_used")
                    and refill.data.get("final_refill_protocol", 0.0) <= 0
                    and self.graph.between(boss, refill, STRONG)):
                refill.data["final_refill_protocol"] = 1.0
            t = refill.data.get("final_refill_protocol", 0.0)
            if t > 0:
                t -= dt
                if t <= 0:
                    if self.graph.between(boss, refill, STRONG):
                        refill.hp = min(refill.max_hp, refill.hp + refill_unit)
                        refill.data["final_refill_used"] = True
                        refill.data["final_hp"] = refill.hp
                        self.final_state.marks["top"].hp = refill.hp
                    t = 0.0
                refill.data["final_refill_protocol"] = t
        if self.final_reserved:
            r = self.final_reserved
            r["t"] -= dt
            r["tick"] -= dt
            if r["tick"] <= 0:
                r["tick"] = 0.5
                if self.final_point_in_rect(self.player_node, r):
                    self.damage_player(
                        4.0 * self.FINAL_P3_DAMAGE_SCALE, force=True)
            if r["t"] <= 0:
                self.final_reserved = None

    def final_point_in_rect(self, n, r):
        return (r["x"] <= n.x <= r["x"] + r["w"]
                and r["y"] <= n.y <= r["y"] + r["h"])

    def _final_boundary_hit(self, h):
        """判断扫屏激光墙当前是否命中玩家（安全缺口内不受伤）。"""
        side = h.get("side", "left")
        gap = float(h.get("gap", 0.22))
        gc = float(h.get("gap_center", 0.5))
        thick = float(h.get("thickness", ws(self.FINAL_P3_BOUNDARY_THICK)))
        pos = float(h.get("pos", 0.0))
        p = self.player_node
        if side in ("left", "right"):
            start = PLAY.x + pos if side == "left" else PLAY.right - pos - thick
            in_band = (start - p.r) <= p.x <= (start + thick + p.r)
            center_y = PLAY.y + PLAY.h * gc
            in_gap = abs(p.y - center_y) <= PLAY.h * gap
            return in_band and not in_gap
        start = PLAY.y + pos if side == "top" else PLAY.bottom - pos - thick
        in_band = (start - p.r) <= p.y <= (start + thick + p.r)
        center_x = PLAY.x + PLAY.w * gc
        in_gap = abs(p.x - center_x) <= PLAY.w * gap
        return in_band and not in_gap

    def final_update_hazards(self, dt):
        for h in list(self.final_hazards):
            # 扫屏激光：处于 sweep 态时以较慢速度横穿战场。
            if h.get("kind") == "boundary" and h.get("stage") == "sweep":
                side = h.get("side", "left")
                thick = float(h.get("thickness", ws(self.FINAL_P3_BOUNDARY_THICK)))
                speed = float(h.get("speed", wf(
                    self.FINAL_P3_BOUNDARY_SPEED_X if side in ("left", "right")
                    else self.FINAL_P3_BOUNDARY_SPEED_Y)))
                h["pos"] = float(h.get("pos", 0.0)) + speed * dt
                if not h.get("hit_done") and self._final_boundary_hit(h):
                    h["hit_done"] = True
                    if h.get("damage", 0.0) > 0:
                        self.damage_player(h["damage"], force=True)
                span = PLAY.w if side in ("left", "right") else PLAY.h
                if h["pos"] >= span - thick * 0.5:
                    if h in self.final_hazards:
                        self.final_hazards.remove(h)
                continue

            h["t"] -= dt
            if h["t"] > 0:
                continue
            if h.get("kind") == "pulse_shot":
                # 连续发射高速单个直飞弹幕（不带追踪）。
                boss = self.final_boss
                if boss is None or not boss.alive:
                    self.final_hazards.remove(h)
                    continue
                shots_left = int(h.get("shots_left", 1))
                interval = max(0.04, float(h.get("interval", self.FINAL_P3_PULSE_INTERVAL_S)))
                fired = 0
                while h["t"] <= 1e-9 and shots_left > 0:
                    if h.get("first_shot", True):
                        ang = float(h.get("facing", 0.0))
                        h["first_shot"] = False
                    else:
                        ang = math.atan2(
                            self.player_node.y - boss.y,
                            self.player_node.x - boss.x) + self.run.rng.uniform(-0.03, 0.03)
                    self.projectiles.append(Projectile(
                        boss.x, boss.y,
                        math.cos(ang) * h["speed"],
                        math.sin(ang) * h["speed"],
                        h["projectile_radius"], h["damage"],
                        h.get("color", CYAN)))
                    shots_left -= 1
                    fired += 1
                    h["t"] += interval
                if fired:
                    self.bus.emit(events.BATTLE_ENEMY_SHOT, node=boss)
                h["shots_left"] = shots_left
                if shots_left <= 0 and h in self.final_hazards:
                    self.final_hazards.remove(h)
                continue
            if h.get("kind") == "footprint_trail":
                self.final_hazards.append({
                    "kind": "footprint",
                    "x": self.player_node.x, "y": self.player_node.y,
                    "r": h["r"], "t": h["delay"], "total_t": h["delay"],
                    "damage": h["damage"],
                })
                self.final_hazards.remove(h)
                continue
            if h.get("kind") == "snapshot_capture":
                self.final_hazards.append({
                    "kind": "snapshot",
                    "x": self.player_node.x, "y": self.player_node.y,
                    "r": h["r"], "t": h["delay"], "total_t": h["delay"],
                    "damage": h["damage"],
                })
                self.final_hazards.remove(h)
                continue
            if h.get("kind") == "short_volley":
                positions = h.get("positions")
                if positions:
                    for pos in positions:
                        self.final_spawn_short(pos=pos)
                else:
                    for _ in range(int(h.get("count", self.FINAL_P3_SUMMON_COUNT))):
                        self.final_spawn_short(pos=(h["x"], h["y"]))
                self.final_hazards.remove(h)
                continue
            if h.get("kind") == "radial_barrage":
                for a in h.get("angles", []):
                    self.projectiles.append(Projectile(
                        h["x"], h["y"], math.cos(a) * h["speed"],
                        math.sin(a) * h["speed"], h["projectile_radius"],
                        h["damage"], h.get("color", TEAL)))
                self.bus.emit(events.BATTLE_ENEMY_SHOT,
                              node=self.final_boss)
                self.final_hazards.remove(h)
                continue
            if h.get("kind") == "boundary":
                # 预警结束：进入扫屏移动态，并在起始边界立刻做首帧命中检测。
                h["stage"] = "sweep"
                h["pos"] = 0.0
                h["t"] = 0.0
                side = h.get("side", "left")
                thick = float(h.get("thickness", ws(self.FINAL_P3_BOUNDARY_THICK)))
                hit = self._final_boundary_hit(h)
                if hit and h.get("damage", 0.0) > 0:
                    h["hit_done"] = True
                    self.damage_player(h["damage"], force=True)
                if side == "top":
                    fx, fy = PLAY.centerx, PLAY.y + thick * 0.5
                elif side == "bottom":
                    fx, fy = PLAY.centerx, PLAY.bottom - thick * 0.5
                elif side == "left":
                    fx, fy = PLAY.x + thick * 0.5, PLAY.centery
                else:
                    fx, fy = PLAY.right - thick * 0.5, PLAY.centery
                self.bus.emit(events.BATTLE_EXPLODE, x=fx, y=fy,
                              radius=int(thick * 1.4), color=CYAN, dud=not hit)
                continue
            hit = False
            if h.get("rect"):
                hit = self.final_point_in_rect(self.player_node, h)
            else:
                hit = vdist(self.player_node.x, self.player_node.y,
                            h["x"], h["y"]) <= h.get("r", 0)
            if hit and h.get("damage", 0.0) > 0:
                self.damage_player(h["damage"], force=True)
                if h.get("stun", 0.0) > 0:
                    self.player_stun = max(getattr(self, "player_stun", 0.0),
                                           h["stun"])
            if h.get("kind") == "reference_aftershock":
                # 1 段放完且未眩晕命中玩家时，才生成下一段的预警 UI。
                next_stages = list(h.get("next_stages") or [])
                if not hit and next_stages and self.final_boss is not None and self.final_boss.alive:
                    nr, nt = next_stages.pop(0)
                    self.final_hazards.append({
                        "kind": "reference_aftershock",
                        "group": h.get("group", "aftershock"),
                        "stage": int(h.get("stage", 1)) + 1,
                        "x": self.final_boss.x, "y": self.final_boss.y,
                        "r": nr, "t": nt, "total_t": nt,
                        "damage": h["damage"], "stun": h.get("stun", 1.5),
                        "next_stages": next_stages,
                    })
            if h.get("rect"):
                fx = float(h.get("x", 0.0)) + float(h.get("w", 0.0)) * 0.5
                fy = float(h.get("y", 0.0)) + float(h.get("h", 0.0)) * 0.5
            else:
                fx, fy = float(h.get("x", 0.0)), float(h.get("y", 0.0))
            col = {
                "stack_quake": RED,
                "footprint": AMBER,
                "reference_aftershock": MAGENTA,
                "snapshot": GOLD,
            }.get(h.get("kind"), MAGENTA)
            self.bus.emit(events.BATTLE_EXPLODE, x=fx, y=fy,
                          radius=int(h.get("r", ws(120))),
                          color=col, dud=not hit)
            if h in self.final_hazards:
                self.final_hazards.remove(h)

    # ------------------------------------------------------------ P1 / P2 / P3 敌方更新
    def final_update_cursor(self, n, dt):
        if n.data.get("final_cursor") is None:
            return
        self._walk_toward(n, dt, float(n.data.get("final_move_speed", 100.0)),
                          stop=ws(120))
        self.enemy_attack(n, dt, float(n.data.get("final_attack_interval", 2.2)),
                          180, float(n.data.get("final_attack_damage", 4.0)), GOLD)

    def final_short_spawn_pos(self, mark=None):
        boss = self.final_boss
        if boss is None:
            return None
        ang = (mark.uid if mark is not None else 1) * 1.7
        x = clamp(boss.x + math.cos(ang) * ws(170), PLAY.x + ws(40),
                  PLAY.right - ws(40))
        y = clamp(boss.y + math.sin(ang) * ws(170), PLAY.y + ws(40),
                  PLAY.bottom - ws(40))
        return x, y

    def final_spawn_short(self, mark=None, pos=None):
        boss = self.final_boss
        if boss is None:
            return None
        if pos is None:
            pos = self.final_short_spawn_pos(mark)
            if pos is None:
                return None
        x, y = pos
        n = Node("SHORT", x, y, "FINAL.SHORT", hp=12.0, r=ws(18))
        n.hostile = True
        n.targetable = True
        n.immortal = True
        n.collectible = False
        n.data["final_source_mark"] = mark.uid if mark is not None else None
        self._init_enemy_data(n)
        self.graph.add_node(n)
        return n

    def final_update_boss(self, n, dt):
        if n is not self.final_boss or not self.final_state.active:
            return
        if self.final_state.phase == FINAL_PHASE_SWEEP:
            self.final_p2_boss_ai(n, dt)
        elif self.final_state.phase == FINAL_PHASE_COMPACT:
            if not n.data.get("final_action") and \
                    n.data.get("final_p3_rest_t", 0.0) > 0.0:
                n.data["final_p3_rest_t"] = max(
                    0.0, n.data["final_p3_rest_t"] - dt)
                return
            was_action = n.data.get("final_action") is not None
            self.final_p3_boss_ai(n, dt)
            if was_action and n.data.get("final_action") is None:
                n.data["final_p3_rest_t"] = self.FINAL_P3_ACTION_REST

    def final_p2_boss_ai(self, boss, dt):
        cd = boss.data.setdefault("final_cd", {})
        cd_dt = dt * self.final_overclock_rate_mult()
        for k in list(cd):
            cd[k] = max(0.0, cd[k] - cd_dt)
        # 持续推进栈震判定计时，避免在 rest/动作间被永久冻结。
        if boss.data.get("final_roll_t", 0.0) > 0.0:
            boss.data["final_roll_t"] = max(
                0.0, boss.data["final_roll_t"] - dt)
        rest = boss.data.get("final_p2_rest_t", 0.0)
        if rest > 0.0:
            boss.data["final_p2_rest_t"] = max(0.0, rest - dt)
            return
        action = boss.data.get("final_action")
        if action:
            self.final_p2_advance_action(boss, action, dt)
            if boss.data.get("final_action") is None:
                boss.data["final_p2_rest_t"] = self.FINAL_P2_ACTION_REST
            return
        dx = self.player_node.x - boss.x
        dy = self.player_node.y - boss.y
        d = math.hypot(dx, dy) or 1.0
        last = boss.data.get("final_p2_last_skill")
        linked = self.final_linked_mark_count()
        attach_ready = (linked < 3 and cd.get("mark_attach", 0) <= 0
                        and self.final_attach_candidate() is not None)
        # 场上 0 连接时优先尽快挂起第一条标记，避免远程拉扯全程看不到挂载。
        if linked == 0 and attach_ready and d > ws(175):
            self.final_p2_start_action(boss, "mark_attach")
            return
        # 远距离优先寻址突袭；若上一招已是它或它在 CD，则用跳转突进拉近。
        if d >= ws(400) and cd.get("address_rush", 0) <= 0 and last != "address_rush":
            self.final_p2_start_action(boss, "address_rush")
            return
        if ws(210) <= d <= ws(650) and cd.get("jmp_dash", 0) <= 0:
            self.final_p2_start_action(boss, "jmp_dash")
            return
        if d >= ws(400) and cd.get("address_rush", 0) <= 0:
            self.final_p2_start_action(boss, "address_rush")
            return
        if d <= ws(250) and cd.get("row_scan", 0) <= 0 and last != "row_scan":
            self.final_p2_start_action(boss, "row_scan")
            return
        if attach_ready:
            self.final_p2_start_action(boss, "mark_attach")
            return
        # 栈震防饿死：连续普攻后保底触发，其余按 #146 频率（40% / 0.50s）判定。
        if d <= ws(210) and cd.get("stack_quake", 0) <= 0:
            streak = int(boss.data.get("final_p2_combo_streak", 0))
            if streak >= 1:
                boss.data["final_roll_t"] = 0.50
                self.final_p2_start_action(boss, "stack_quake")
                return
            if boss.data.get("final_roll_t", 0.0) <= 0.0:
                boss.data["final_roll_t"] = 0.50
                if self.run.rng.random() < 0.40:
                    self.final_p2_start_action(boss, "stack_quake")
                    return
        if d <= ws(250) and cd.get("row_scan", 0) <= 0:
            self.final_p2_start_action(boss, "row_scan")
            return
        if d <= ws(175) and cd.get("contact_combo", 0) <= 0:
            self.final_p2_start_action(boss, "contact_combo")
            return
        # 追击：比旧值 95 略快，能逐步压进中近距离，但仍明显慢于玩家（268）。
        if d > ws(105):
            speed = wf(self.FINAL_P2_CHASE_SPEED)
            boss.x += dx / d * speed * dt
            boss.y += dy / d * speed * dt
            boss.x = clamp(boss.x, PLAY.x + ws(30), PLAY.right - ws(30))
            boss.y = clamp(boss.y, PLAY.y + ws(30), PLAY.bottom - ws(30))

    def final_attach_candidate(self):
        boss = self.final_boss
        marks = [m for m in self.final_marks.values()
                 if m.alive and not self.graph.between(boss, m, STRONG)
                 and m.data.get("final_lockout", 0.0) <= 0]
        if not marks:
            return None
        if boss.hp <= boss.max_hp * 0.60:
            refill = next((m for m in marks if m.data.get("final_role") == "REFILL"), None)
            if refill is not None:
                return refill
        roles = ("WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK")
        pool = [m for m in marks if m.data.get("final_role") in roles]
        if not pool:
            pool = marks
        return self.run.rng.choice(pool)

    def final_p2_start_action(self, boss, key):
        now = float(self.time)
        facing = math.atan2(self.player_node.y - boss.y,
                            self.player_node.x - boss.x)
        boss.data["final_facing"] = facing
        hazard_start = len(self.final_hazards)
        start_x, start_y = boss.x, boss.y
        boss.data["final_skill"] = key
        boss.data["final_skill_t"] = self.time
        boss.data["final_action"] = key
        boss.data["final_p2_last_skill"] = key
        if key == "contact_combo":
            boss.data["final_p2_combo_streak"] = int(
                boss.data.get("final_p2_combo_streak", 0)) + 1
        else:
            boss.data["final_p2_combo_streak"] = 0
        boss.data["final_stage"] = "windup"
        boss.data["final_hit_done"] = 0
        boss.data.pop("final_attach_target", None)
        boss.data["final_attach_target_id"] = ""
        if key == "contact_combo":
            boss.data["final_action_t"] = self.run.rng.uniform(0.85, 0.98)
        elif key == "stack_quake":
            boss.data["final_action_t"] = (
                self.FINAL_P2_QUAKE_WINDUP_S + self.FINAL_P2_QUAKE_RECOVER_S)
            self.final_hazards.append({
                "kind": "stack_quake", "x": boss.x, "y": boss.y,
                "r": ws(180), "t": self.FINAL_P2_QUAKE_WINDUP_S,
                "total_t": self.FINAL_P2_QUAKE_WINDUP_S,
                "damage": 12.0 * self.final_overclock_mult(),
                "stun": 1.2,
            })
        elif key == "jmp_dash":
            boss.data["final_action_t"] = 0.72
            boss.data["final_target_x"] = self.player_node.x
            boss.data["final_target_y"] = self.player_node.y
        elif key == "row_scan":
            boss.data["final_action_t"] = 1.25
        elif key == "address_rush":
            boss.data["final_action_t"] = self.run.rng.uniform(0.65, 0.80)
            boss.data["final_target_x"] = self.player_node.x
            boss.data["final_target_y"] = self.player_node.y
            # 从起手就进冷却：即使玩家剪断连接打断，也不能立刻再次寻址突袭。
            boss.data.setdefault("final_cd", {})["address_rush"] = \
                self.FINAL_P2_RUSH_COOLDOWN
            edge = self.graph.add_edge(boss, self.player_node, STRONG, unique=False)
            self.final_player_edge = edge
            self.bus.emit(events.BATTLE_FINAL_ADDRESS_LINK, node=boss, edge=edge)
        elif key == "mark_attach":
            boss.data["final_action_t"] = 0.80
            target = self.final_attach_candidate()
            boss.data["final_attach_target"] = target
            boss.data["final_attach_target_id"] = (
                str(target.uid) if target is not None else "")
        shapes = [self.final_warning_shape_for_hazard(h)
                  for h in self.final_hazards[hazard_start:]]
        if key == "contact_combo":
            for at in (now + float(boss.data["final_action_t"]),
                       now + float(boss.data["final_action_t"]) + 0.45):
                shapes.append({
                    "kind": "cone", "x": boss.x, "y": boss.y,
                    "radius": ws(145), "half_angle": 0.50,
                    "facing": facing, "at": at,
                    "damage": 4.0 * self.final_overclock_mult(),
                })
        elif key == "jmp_dash":
            shapes.append({
                "kind": "line", "start": [start_x, start_y],
                "end": [float(boss.data["final_target_x"]),
                        float(boss.data["final_target_y"])],
                "width": 2.0 * (boss.r + PLAYER_R + ws(45)),
                "impact_radius": boss.r + PLAYER_R + ws(45),
                "at": now + float(boss.data["final_action_t"]),
            })
        elif key == "row_scan":
            shapes.append({
                "kind": "cone", "x": boss.x, "y": boss.y,
                "radius": ws(250), "half_angle": 1.10,
                "facing": facing, "at": now + float(boss.data["final_action_t"]),
                "damage": 8.0 * self.final_overclock_mult(),
            })
        elif key == "address_rush":
            shapes.append({
                "kind": "fan", "x": boss.x, "y": boss.y,
                "facing": facing, "count": 5, "spread": 0.25,
                "angles": [facing + (i - 2) * 0.25 for i in range(5)],
                "speed": wf(750), "projectile_radius": ws(8),
                "damage": 3.0 * self.final_overclock_mult(),
                "at": now + float(boss.data["final_action_t"]),
            })
        warning = {
            "skill": key, "phase": FINAL_PHASE_SWEEP, "started_at": now,
            "facing": facing, "shapes": shapes,
        }
        if key == "mark_attach":
            target = boss.data.get("final_attach_target")
            warning["target"] = None if target is None else {
                "id": str(target.uid), "slot": target.data.get("final_slot"),
                "role": target.data.get("final_role"),
                "x": float(target.x), "y": float(target.y),
                "at": now + float(boss.data["final_action_t"]),
            }
        boss.data["final_warning"] = warning
        self.final_state.warning = warning
        self.bus.emit(events.BATTLE_FINAL_SKILL, node=boss, skill=key,
                      phase=FINAL_PHASE_SWEEP, warning=warning)

    def final_p2_advance_action(self, boss, key, dt):
        tkey = "final_action_t"
        boss.data[tkey] -= dt
        if key == "contact_combo":
            if boss.data["final_stage"] == "windup" and boss.data[tkey] <= 0:
                self.final_hit_cone(boss, ws(145), 0.50, 4.0)
                boss.data["final_hit_done"] = 1
                boss.data["final_stage"] = "gap"
                boss.data[tkey] = 0.45
            elif boss.data["final_stage"] == "gap" and boss.data[tkey] <= 0:
                self.final_hit_cone(boss, ws(145), 0.50, 4.0)
                boss.data["final_cd"]["contact_combo"] = self.run.rng.uniform(2.2, 2.8)
                boss.data["final_action"] = None
        elif key == "jmp_dash":
            if boss.data["final_stage"] == "windup" and boss.data[tkey] <= 0:
                boss.data["final_stage"] = "dash"
                boss.data[tkey] = 0.0
            elif boss.data["final_stage"] == "dash":
                dx = boss.data["final_target_x"] - boss.x
                dy = boss.data["final_target_y"] - boss.y
                d = math.hypot(dx, dy) or 1.0
                step = wf(1050) * dt
                if d <= step:
                    boss.x, boss.y = boss.data["final_target_x"], boss.data["final_target_y"]
                    boss.data["final_stage"] = "recover"
                    boss.data[tkey] = 0.55
                else:
                    boss.x += dx / d * step
                    boss.y += dy / d * step
                if vdist(boss.x, boss.y, self.player_node.x, self.player_node.y) <= \
                        boss.r + PLAYER_R + ws(45):
                    self.damage_player(6.0 * self.final_overclock_mult(), force=True)
                    self.final_knockback(ws(40))
                    boss.data["final_stage"] = "recover"
                    boss.data[tkey] = 0.55
            elif boss.data["final_stage"] == "recover":
                if boss.data[tkey] <= 0:
                    boss.data["final_cd"]["jmp_dash"] = 6.5
                    boss.data["final_action"] = None
        elif key == "row_scan":
            if boss.data[tkey] <= 0:
                self.final_hit_cone(boss, ws(250), 1.10, 8.0)
                self.final_knockback(ws(55))
                boss.data["final_cd"]["row_scan"] = 8.5
                boss.data["final_action"] = None
        elif key == "stack_quake":
            if boss.data[tkey] <= 0:
                boss.data["final_cd"]["stack_quake"] = 6.5
                boss.data["final_action"] = None
        elif key == "mark_attach":
            if boss.data[tkey] <= 0:
                # 目标在起手时就已锁定，B 可以在 0.8s 前摇里高亮它；
                # 到点若仍有效才真正连接，不在命中帧偷偷换目标。
                mark = boss.data.get("final_attach_target")
                if (mark is not None and mark.alive
                        and not self.graph.between(boss, mark, STRONG)
                        and mark.data.get("final_lockout", 0.0) <= 0
                        and self.final_linked_mark_count() < 3):
                    self.final_link_mark(mark)
                    boss.data["final_cd"]["mark_attach"] = 9.0
                boss.data["final_action"] = None
        elif key == "address_rush":
            if boss.data["final_stage"] == "windup" and boss.data[tkey] <= 0:
                self.final_fan_shot(boss)
                boss.data["final_stage"] = "delay"
                boss.data[tkey] = 0.55
            elif boss.data["final_stage"] == "delay" and boss.data[tkey] <= 0:
                if self.final_player_edge is None or not self.final_player_edge.alive:
                    boss.data["final_action"] = None
                    return
                boss.data["final_stage"] = "chase"
                boss.data[tkey] = self.FINAL_P2_RUSH_MAX_CHASE_S
                boss.data["final_chase_elapsed"] = 0.0
            elif boss.data["final_stage"] == "chase":
                edge = self.final_player_edge
                if edge is None or not edge.alive:
                    boss.data["final_action"] = None
                    return
                if boss.data[tkey] <= 0:
                    # 追击超时安全退出，防止玩家风筝导致 Boss 永久卡在 chase。
                    self.graph.remove_edge(edge)
                    self.final_player_edge = None
                    boss.data["final_stage"] = "recover"
                    boss.data[tkey] = 0.45
                    return
                dx = self.player_node.x - boss.x
                dy = self.player_node.y - boss.y
                d = math.hypot(dx, dy) or 1.0
                elapsed = float(boss.data.get("final_chase_elapsed", 0.0))
                chase_spd = min(
                    self.FINAL_P2_RUSH_CHASE_MAX_SPEED,
                    self.FINAL_P2_RUSH_CHASE_SPEED
                    + self.FINAL_P2_RUSH_CHASE_ACCEL * elapsed)
                boss.data["final_chase_elapsed"] = elapsed + dt
                boss.x += dx / d * wf(chase_spd) * dt
                boss.y += dy / d * wf(chase_spd) * dt
                boss.x = clamp(boss.x, PLAY.x + ws(30), PLAY.right - ws(30))
                boss.y = clamp(boss.y, PLAY.y + ws(30), PLAY.bottom - ws(30))
                if d <= boss.r + PLAYER_R + ws(25):
                    self.damage_player(6.0 * self.final_overclock_mult(), force=True)
                    self.player_stun = max(getattr(self, "player_stun", 0.0), 0.25)
                    self.graph.remove_edge(edge)
                    self.final_player_edge = None
                    self.final_hazards.append({
                        "kind": "stack_quake", "x": boss.x, "y": boss.y,
                        "r": ws(180), "t": 0.4,
                        "damage": 10.0 * self.final_overclock_mult(),
                        "stun": 1.0,
                    })
                    boss.data["final_stage"] = "recover"
                    boss.data[tkey] = 0.45
            elif boss.data["final_stage"] == "recover" and boss.data[tkey] <= 0:
                boss.data["final_cd"]["address_rush"] = self.FINAL_P2_RUSH_COOLDOWN
                boss.data["final_action"] = None

    def final_warning_shape_for_hazard(self, h):
        """把一条实际结算用的 hazard 转成 B 可读的几何快照。"""
        now = float(self.time)
        at = now + max(0.0, float(h.get("t", 0.0)))
        kind = str(h.get("kind") or "")
        if kind == "boundary":
            return {
                "kind": "boundary", "side": h.get("side", "left"),
                "gap": float(h.get("gap", 0.22)),
                "thickness": float(h.get("thickness", ws(150))),
                "at": at,
            }
        if kind == "pulse_shot":
            return {
                "kind": "fan", "x": float(h["x"]), "y": float(h["y"]),
                "facing": float(h.get("facing", 0.0)),
                "angles": list(h.get("angles", [])),
                "speed": float(h.get("speed", wf(420))),
                "projectile_radius": float(h.get("projectile_radius", ws(6))),
                "damage": float(h.get("damage", 0.0)), "at": at,
            }
        if kind == "radial_barrage":
            return {
                "kind": "radial", "x": float(h["x"]), "y": float(h["y"]),
                "angles": list(h.get("angles", [])),
                "safe_angles": list(h.get("safe_angles", [])),
                "speed": float(h.get("speed", wf(260))),
                "projectile_radius": float(h.get("projectile_radius", ws(6))),
                "damage": float(h.get("damage", 0.0)), "at": at,
            }
        if kind == "short_volley":
            return {
                "kind": "summon", "x": float(h["x"]), "y": float(h["y"]),
                "count": int(h.get("count", self.FINAL_P3_SUMMON_COUNT)),
                "radius": ws(18), "at": at,
            }
        if h.get("rect"):
            return {
                "kind": "rect", "x": float(h["x"]), "y": float(h["y"]),
                "w": float(h["w"]), "h": float(h["h"]), "at": at,
            }
        return {
            "kind": "circle", "hazard_kind": kind,
            "x": float(h.get("x", 0.0)), "y": float(h.get("y", 0.0)),
            "radius": float(h.get("r", 0.0)), "at": at,
            "damage": float(h.get("damage", 0.0)),
            "stun": float(h.get("stun", 0.0)),
        }

    def final_hit_cone(self, boss, radius, half_angle, damage):
        dx = self.player_node.x - boss.x
        dy = self.player_node.y - boss.y
        d = math.hypot(dx, dy) or 1.0
        if d <= radius + self.player_node.r:
            ang = math.atan2(dy, dx)
            # 朝向必须是起手瞬间锁定的方向，不能在命中帧跟踪玩家。
            face = boss.data.get("final_facing")
            if face is None:
                face = ang
            if abs((ang - face + math.pi) % math.tau - math.pi) <= half_angle or d <= boss.r:
                self.damage_player(damage * self.final_overclock_mult(), force=True)

    def final_knockback(self, dist):
        dx = self.player_node.x - self.final_boss.x
        dy = self.player_node.y - self.final_boss.y
        d = math.hypot(dx, dy) or 1.0
        self.player_node.x = clamp(self.player_node.x + dx / d * dist,
                                   PLAY.x + ws(16), PLAY.right - ws(16))
        self.player_node.y = clamp(self.player_node.y + dy / d * dist,
                                   PLAY.y + ws(16), PLAY.bottom - ws(16))

    def final_fan_shot(self, boss):
        ang = math.atan2(self.player_node.y - boss.y, self.player_node.x - boss.x)
        for i in range(5):
            a = ang + (i - 2) * 0.25
            self.projectiles.append(Projectile(
                boss.x, boss.y, math.cos(a) * wf(750), math.sin(a) * wf(750),
                ws(8), 3.0 * self.final_overclock_mult(), GOLD))
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=boss)

    # ------------------------------------------------------------ P3
    def final_p3_skill_eligible(self, boss, key):
        """过滤当前空转/无意义的技能，避免白白浪费一整轮施法窗口。"""
        if key == "refill_protocol":
            refill = self.final_mark_by_role("REFILL")
            return bool(
                refill is not None and refill.alive
                and refill.hp <= self.final_mark_unit_hp(refill)
                and not refill.data.get("final_refill_used")
                and refill.data.get("final_refill_protocol", 0.0) <= 0.0
                and self.graph.between(boss, refill, STRONG))
        if key == "reserved_zone":
            return (self.final_reserved is None
                    and any(m.alive for m in self.final_marks.values()))
        if key == "short_volley":
            alive_shorts = sum(
                1 for n in self.graph.nodes
                if n.alive and n.kind == "SHORT")
            return alive_shorts < 4
        if key == "reference_pull":
            d = vdist(self.player_node.x, self.player_node.y, boss.x, boss.y)
            return d > boss.r + PLAYER_R + ws(90)
        return True

    def final_p3_pick_skill(self, boss):
        """情境加权 + 抽袋保底：前 4 招内必现引用余震与边界检查，全技能高频轮换。"""
        if self.final_p3_skill_eligible(boss, "refill_protocol"):
            return "refill_protocol"
        bag = boss.data.setdefault("final_p3_bag", [])
        seen = boss.data.setdefault("final_p3_seen_skills", [])
        cast_no = int(boss.data.get("final_p3_cast_count", 0))
        boss.data["final_p3_cast_count"] = cast_no + 1
        if boss.data.get("final_p3_first_cast", False):
            boss.data["final_p3_first_cast"] = False
            if not bag:
                bag[:] = [k for k in self.P3_ACTIVE_SKILLS if k != "pulse_shot"]
            if "pulse_shot" not in seen:
                seen.append("pulse_shot")
            return "pulse_shot"
        # 前 4 招保底安排「引用余震」「放射弹幕」「边界检查」，确保短时长实战也必见全部招牌技。
        if cast_no == 1 and "reference_aftershock" not in seen:
            picked = "reference_aftershock"
            if picked in bag:
                bag.remove(picked)
            seen.append(picked)
            return picked
        if cast_no == 2 and "radial_barrage" not in seen:
            picked = "radial_barrage"
            if picked in bag:
                bag.remove(picked)
            seen.append(picked)
            return picked
        if cast_no == 3 and "boundary_check" not in seen:
            picked = "boundary_check"
            if picked in bag:
                bag.remove(picked)
            seen.append(picked)
            return picked
        eligible = [k for k in bag if self.final_p3_skill_eligible(boss, k)]
        if not eligible:
            # 弹幕高频压力：新一轮抽袋中脉冲点射与放射弹幕各多放 1 份。
            bag[:] = list(self.P3_ACTIVE_SKILLS) + ["pulse_shot", "radial_barrage"]
            eligible = [k for k in bag if self.final_p3_skill_eligible(boss, k)]
        if not eligible:
            return "pulse_shot"
        last = boss.data.get("final_p3_last_skill")
        pool = [k for k in eligible if k != last] or eligible
        d = vdist(self.player_node.x, self.player_node.y, boss.x, boss.y)
        alive_marks = sum(1 for m in self.final_marks.values() if m.alive)
        weights = []
        for k in pool:
            w = 1.0
            if k in ("reference_aftershock", "boundary_check", "radial_barrage"):
                w = 2.0
            if d <= ws(240):
                if k in ("reference_aftershock", "radial_barrage"):
                    w = 2.8
                elif k == "footprint_blast":
                    w = 1.8
            elif d >= ws(400):
                if k in ("reference_pull", "boundary_check", "pulse_shot", "snapshot_replay"):
                    w = 2.6
            if alive_marks >= 2 and k == "reserved_zone":
                w = max(w, 2.2)
            weights.append(w)
        total = sum(weights)
        r = self.run.rng.uniform(0.0, total)
        picked = pool[-1]
        acc = 0.0
        for k, w in zip(pool, weights):
            acc += w
            if r <= acc:
                picked = k
                break
        if picked in bag:
            bag.remove(picked)
        if picked not in seen:
            seen.append(picked)
        return picked

    def final_p3_boss_ai(self, boss, dt):
        action = boss.data.get("final_action")
        if action == "reference_pull":
            self.final_p3_advance_pull(boss, dt)
            return
        if action:
            boss.data["final_action_t"] = max(
                0.0, boss.data.get("final_action_t", 0.0) - dt)
            if boss.data["final_action_t"] <= 0:
                boss.data["final_action"] = None
            return
        cd = boss.data.setdefault("final_p3_cd", self.FINAL_P3_FIRST_CD)
        if boss.data.get("final_weak"):
            # 虚弱期平滑降速（约 2.2× 变慢），修复 60 FPS 下门控导致 468s 停手的 bug。
            rate = self.FINAL_P3_WEAK_RATE
        else:
            rate = self.final_overclock_rate_mult()
        cd -= dt * rate
        if cd > 0:
            boss.data["final_p3_cd"] = cd
            return
        boss.data["final_p3_cd"] = self.FINAL_P3_CAST_CD
        key = self.final_p3_pick_skill(boss)
        boss.data["final_p3_last_skill"] = key
        self.final_use_p3_skill(key)

    def _final_radial_pattern(self, boss, facing):
        """按 #147 演示图轮换 4 种可读放射弹幕形态（首次固定两缺口环）。"""
        idx = int(boss.data.get("final_radial_pattern", 0)) % 4
        boss.data["final_radial_pattern"] = idx + 1
        if idx == 0:
            angles = [i * math.tau / 16 for i in range(16) if i not in (0, 8)]
            safe = [0.0, math.pi]
        elif idx == 1:
            # 十字四缺口环
            angles = [i * math.tau / 16 for i in range(16) if i not in (0, 4, 8, 12)]
            safe = [0.0, math.pi * 0.5, math.pi, math.pi * 1.5]
        elif idx == 2:
            # 朝向玩家的宽扇半环（背后留大安全区）
            angles = [facing + (i - 5) * (math.tau / 22.0) for i in range(11)]
            safe = [(facing + math.pi) % math.tau]
        else:
            # 偏转两缺口环
            rot = math.tau / 32.0
            angles = [(i * math.tau / 16 + rot) % math.tau for i in range(16)
                      if i not in (2, 10)]
            safe = [(2 * math.tau / 16 + rot) % math.tau,
                    (10 * math.tau / 16 + rot) % math.tau]
        return angles, safe

    def final_use_p3_skill(self, key):
        if not self.final_state.active or self.final_state.phase != FINAL_PHASE_COMPACT:
            return False
        boss = self.final_boss
        boss.data["final_skill"] = key
        boss.data["final_skill_t"] = self.time
        boss.data["final_action"] = key
        boss.data["final_action_t"] = 0.35
        facing = math.atan2(self.player_node.y - boss.y,
                            self.player_node.x - boss.x)
        boss.data["final_facing"] = facing
        hazard_start = len(self.final_hazards)
        if key == "pulse_shot":
            # 高速单个直飞弹幕连续点射（约 3.6 秒、24 发，不带追踪）。
            boss.data["final_action_t"] = 1.1
            dmg = (self.FINAL_P3_PULSE_DAMAGE * self.final_overclock_mult()
                   * self.FINAL_P3_DAMAGE_SCALE)
            self.final_hazards.append({
                "kind": "pulse_shot", "x": boss.x, "y": boss.y,
                "t": self.FINAL_P3_PULSE_WINDUP_S,
                "shots_left": self.FINAL_P3_PULSE_SHOTS,
                "interval": self.FINAL_P3_PULSE_INTERVAL_S,
                "first_shot": True,
                "angles": [facing], "facing": facing,
                "speed": wf(self.FINAL_P3_PULSE_SPEED),
                "projectile_radius": ws(6), "damage": dmg, "color": CYAN,
            })
        elif key == "footprint_blast":
            px, py = self.player_node.x, self.player_node.y
            dmg = 8.0 * self.final_overclock_mult() * self.FINAL_P3_DAMAGE_SCALE
            delay = self.FINAL_P3_FOOTPRINT_DELAY_S
            self.final_hazards.append({
                "kind": "footprint", "x": px, "y": py,
                "r": ws(140), "t": delay, "total_t": delay,
                "damage": dmg,
            })
            # 共 6 段足迹爆破：每隔 0.38s 在玩家新位置补放 1 圈。
            for i in range(1, self.FINAL_P3_FOOTPRINT_COUNT):
                self.final_hazards.append({
                    "kind": "footprint_trail",
                    "t": i * self.FINAL_P3_FOOTPRINT_GAP_S,
                    "r": ws(140), "delay": delay, "damage": dmg,
                })
        elif key == "short_volley":
            count = self.FINAL_P3_SUMMON_COUNT
            base_ang = math.atan2(self.player_node.y - boss.y,
                                  self.player_node.x - boss.x)
            positions = []
            for i in range(count):
                ang = base_ang + (i - (count - 1) / 2.0) * 0.65
                sx = clamp(boss.x + math.cos(ang) * ws(170),
                           PLAY.x + ws(40), PLAY.right - ws(40))
                sy = clamp(boss.y + math.sin(ang) * ws(170),
                           PLAY.y + ws(40), PLAY.bottom - ws(40))
                positions.append((sx, sy))
            cx = sum(p[0] for p in positions) / len(positions)
            cy = sum(p[1] for p in positions) / len(positions)
            boss.data["final_action_t"] = self.FINAL_P3_SHORT_WINDUP_S
            self.final_hazards.append({
                "kind": "short_volley", "x": cx, "y": cy,
                "positions": positions,
                "t": self.FINAL_P3_SHORT_WINDUP_S,
                "count": count,
            })
        elif key == "reserved_zone":
            candidates = [m for m in self.final_marks.values() if m.alive]
            chosen = self.run.rng.sample(candidates, min(len(candidates),
                                                        self.run.rng.randint(1, 2))) \
                if candidates else []
            if chosen:
                xs = [m.x for m in chosen]
                ys = [m.y for m in chosen]
                self.final_reserved = {
                    "x": min(xs) - ws(90), "y": min(ys) - ws(90),
                    "w": max(xs) - min(xs) + ws(180),
                    "h": max(ys) - min(ys) + ws(180),
                    "t": 6.0, "tick": 0.0,
                }
        elif key == "reference_pull":
            edge = self.graph.add_edge(boss, self.player_node, STRONG, unique=False)
            self.final_pull_edge = edge
            self.final_player_edge = edge
            boss.data["final_action"] = "reference_pull"
            boss.data["final_stage"] = "windup"
            boss.data["final_action_t"] = self.FINAL_P3_WINDUP_SCALE
        elif key == "reference_aftershock":
            # 逐段出现 UI：先放 1 段，放完且未眩晕玩家后再出现 2 段、3 段（范围更大）。
            r0, r1, r2 = [ws(v) for v in self.FINAL_P3_AFTERSHOCK_RADII]
            t0, t1, t2 = self.FINAL_P3_AFTERSHOCK_DELAYS
            self.final_hazards.append({
                "kind": "reference_aftershock", "group": "aftershock",
                "stage": 1,
                "x": boss.x, "y": boss.y, "r": r0,
                "t": t0, "total_t": t0,
                "damage": 10.0 * self.final_overclock_mult()
                * self.FINAL_P3_DAMAGE_SCALE,
                "stun": 1.5,
                "next_stages": [(r1, t1), (r2, t2)],
            })
        elif key == "boundary_check":
            # 连续在四边界生成多道带安全缺口的激光墙，以较慢速度向对边扫过。
            thick = ws(self.FINAL_P3_BOUNDARY_THICK)
            dmg = 9.0 * self.final_overclock_mult() * self.FINAL_P3_DAMAGE_SCALE
            for i, side in enumerate(("top", "right", "bottom", "left")):
                gc = 0.50 if i == 0 else self.run.rng.uniform(0.30, 0.70)
                spd = wf(self.FINAL_P3_BOUNDARY_SPEED_X if side in ("left", "right")
                         else self.FINAL_P3_BOUNDARY_SPEED_Y)
                self.final_hazards.append({
                    "kind": "boundary", "side": side,
                    "stage": "warn", "pos": 0.0,
                    "speed": spd, "thickness": thick,
                    "t": 0.60 + i * 0.95,
                    "gap": 0.22, "gap_center": gc,
                    "hit_done": False,
                    "damage": dmg,
                })
        elif key == "radial_barrage":
            angles, safe_angles = self._final_radial_pattern(boss, facing)
            boss.data["final_action_t"] = (
                self.FINAL_P3_RADIAL_WINDUP_S
                + self.FINAL_P3_RADIAL_WAVE_GAP_S * (self.FINAL_P3_RADIAL_WAVES - 1))
            dmg = 5.0 * self.final_overclock_mult() * self.FINAL_P3_DAMAGE_SCALE
            for wave in range(self.FINAL_P3_RADIAL_WAVES):
                rot = wave * (math.tau / 32.0)
                w_angles = [(a + rot) % math.tau for a in angles] if wave > 0 else angles
                w_safe = [(a + rot) % math.tau for a in safe_angles] if wave > 0 else safe_angles
                self.final_hazards.append({
                    "kind": "radial_barrage", "x": boss.x, "y": boss.y,
                    "t": self.FINAL_P3_RADIAL_WINDUP_S + wave * self.FINAL_P3_RADIAL_WAVE_GAP_S,
                    "angles": w_angles, "safe_angles": w_safe,
                    "followup": wave > 0,
                    "speed": wf(self.FINAL_P3_RADIAL_SPEED), "projectile_radius": ws(6),
                    "damage": dmg, "color": TEAL,
                })
        elif key == "snapshot_replay":
            dmg = 12.0 * self.final_overclock_mult() * self.FINAL_P3_DAMAGE_SCALE
            delay = 1.2 * self.FINAL_P3_WINDUP_SCALE
            self.final_hazards.append({
                "kind": "snapshot", "x": self.player_node.x,
                "y": self.player_node.y, "r": ws(120),
                "t": delay, "damage": dmg,
            })
            # 0.55s 后补拍第二张位置快照，贴合 #147 多段快照体验。
            self.final_hazards.append({
                "kind": "snapshot_capture",
                "t": 0.55, "r": ws(120), "delay": delay, "damage": dmg,
            })
        elif key == "refill_protocol":
            refill = self.final_mark_by_role("REFILL")
            if (refill is not None and refill.hp <= self.final_mark_unit_hp(refill)
                    and not refill.data.get("final_refill_used")
                    and self.graph.between(boss, refill, STRONG)):
                refill.data["final_refill_protocol"] = 1.0
                boss.data["final_action_t"] = 1.0
        shapes = [self.final_warning_shape_for_hazard(h)
                  for h in self.final_hazards[hazard_start:]
                  if h.get("kind") not in ("footprint_trail", "snapshot_capture")
                  and not (h.get("kind") == "pulse_shot" and h.get("aim_live"))
                  and not (h.get("kind") == "radial_barrage" and h.get("followup"))]
        if key == "reserved_zone" and self.final_reserved:
            r = self.final_reserved
            shapes.append({
                "kind": "rect", "x": r["x"], "y": r["y"],
                "w": r["w"], "h": r["h"], "at": self.time,
                "expires_at": self.time + float(r.get("t", 0.0)),
                "tick_interval": 0.5,
            })
        elif key == "reference_pull":
            shapes.append({
                "kind": "pull", "x": boss.x, "y": boss.y,
                "target_x": self.player_node.x,
                "target_y": self.player_node.y,
                "at": self.time + self.FINAL_P3_WINDUP_SCALE,
                "duration": 2.0, "speed": wf(self.FINAL_P3_PULL_SPEED),
                "stop_radius": boss.r + PLAYER_R + ws(40),
            })
        elif key == "refill_protocol":
            refill = self.final_mark_by_role("REFILL")
            if refill is not None and refill.data.get(
                    "final_refill_protocol", 0.0) > 0:
                shapes.append({
                    "kind": "mark_protocol", "role": "REFILL",
                    "id": str(refill.uid), "slot": "top",
                    "x": float(refill.x), "y": float(refill.y),
                    "at": self.time + float(
                        refill.data["final_refill_protocol"]),
                })
        warning = {
            "skill": key, "phase": FINAL_PHASE_COMPACT,
            "started_at": float(self.time), "facing": facing,
            "shapes": shapes,
        }
        boss.data["final_warning"] = warning
        self.final_state.warning = warning
        self.bus.emit(events.BATTLE_FINAL_SKILL, node=boss, skill=key,
                      phase=FINAL_PHASE_COMPACT, warning=warning)
        return True

    def final_p3_advance_pull(self, boss, dt):
        boss.data["final_action_t"] = boss.data.get("final_action_t", 0.0) - dt
        edge = self.final_pull_edge
        if edge is None or not edge.alive:
            boss.data["final_action"] = None
            self.final_pull_edge = None
            return
        if boss.data.get("final_stage") == "windup":
            if boss.data["final_action_t"] <= 0:
                boss.data["final_stage"] = "pull"
                boss.data["final_action_t"] = 2.0
                boss.data["final_pull_elapsed"] = 0.0
            return
        dx = boss.x - self.player_node.x
        dy = boss.y - self.player_node.y
        d = math.hypot(dx, dy) or 1.0
        if d <= boss.r + PLAYER_R + ws(40) or boss.data["final_action_t"] <= 0:
            self.graph.remove_edge(edge)
            self.final_pull_edge = None
            self.final_player_edge = None
            boss.data["final_action"] = None
            return
        elapsed = float(boss.data.get("final_pull_elapsed", 0.0))
        pull_spd = min(
            self.FINAL_P3_PULL_MAX_SPEED,
            self.FINAL_P3_PULL_SPEED + self.FINAL_P3_PULL_ACCEL * elapsed)
        boss.data["final_pull_elapsed"] = elapsed + dt
        self.player_node.x = clamp(
            self.player_node.x + dx / d * wf(pull_spd) * dt,
            PLAY.x + ws(16), PLAY.right - ws(16))
        self.player_node.y = clamp(
            self.player_node.y + dy / d * wf(pull_spd) * dt,
            PLAY.y + ws(16), PLAY.bottom - ws(16))
