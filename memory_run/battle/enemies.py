# -*- coding: utf-8 -*-
from .deps import *

class EnemiesMixin:
    def spawn_wave(self):
        if self.wave_left <= 0 or self.room.get("tutorial"):
            return
        hubs = [n for n in self.graph.nodes if n.alive and
                n.kind in ("SENTINEL", "ALLOCATOR", "GC_CORE",
                           "AUDITOR", "KERNEL")]
        parent = hubs[0] if hubs else self.root
        if parent is None:
            return
        danger = int(self.room.get("danger", 1))
        # 协同增援：一个带辐条的 SENTINEL，而不是两隻小怪
        x = clamp(parent.x + self.run.rng.uniform(-90, 90) * WORLD_SCALE,
                  PLAY.x + ws(30), PLAY.right - ws(30))
        y = clamp(parent.y + self.run.rng.uniform(60, 120) * WORLD_SCALE,
                  PLAY.y + ws(30), PLAY.bottom - ws(30))
        e = Node("SENTINEL", x, y, "REINFORCE.ELITE",
                 hp=round((50 + danger * 6) * self.enemy_hp_scale()), r=ws(20))
        e.hostile = True
        e.targetable = True
        e.timers["atk"] = self.run.rng.uniform(0.8, 2.0)
        e.spawn_t = 0.0
        e.born_anim = 0.45
        self.graph.add_node(e)
        self.graph.add_edge(parent, e, STRONG, unique=False)
        self.by_id[f"wave{self.wave_left}"] = e
        self.wave_left -= 1
        self.toast("敌方支援到位：SENTINEL 加入编队", 1.6)
        self.bus.emit(events.BATTLE_REINFORCEMENT, x=x, y=y)

    def update_waves(self, dt):
        if self.state != "playing" or self.wave_left <= 0:
            return
        self.wave_t -= dt
        if self.wave_t <= 0:
            self.spawn_wave()

    def enemy_hp_scale(self):
        """普通战斗按地图深度（danger 1..9）与局内推进大幅抬升中后期敌人 HP，匹配成型构筑。"""
        room = getattr(self, "room", None) or {}
        if room.get("boss"):
            return 1.0
        if "hp_scale" in room and room["hp_scale"] is not None:
            return max(0.5, float(room["hp_scale"]))
        rank = max(1, int(room.get("danger", 1)))
        depth_mult = 1.0 + max(0, rank - 1) * 0.52 + max(0, rank - 3) * 0.42
        rooms = max(0, int(getattr(self.run, "rooms_cleared", 0) or 0))
        bosses = max(0, int(getattr(self.run, "bosses_cleared", 0) or 0))
        prog_mult = (1.0 + 0.14 * rooms) * (1.0 + 0.58 * bosses)
        return min(28.0, depth_mult * prog_mult)

    def enemy_damage_scale(self):
        """普通战斗按地图深度与局内推进抬升中后期敌人攻击压迫感（上限 1.85×）。"""
        room = getattr(self, "room", None) or {}
        if room.get("boss"):
            return 1.0
        if "damage_scale" in room and room["damage_scale"] is not None:
            return max(0.5, float(room["damage_scale"]))
        rank = max(1, int(room.get("danger", 1)))
        depth_dmg = 1.0 + max(0, rank - 1) * 0.065
        rooms = max(0, int(getattr(self.run, "rooms_cleared", 0) or 0))
        bosses = max(0, int(getattr(self.run, "bosses_cleared", 0) or 0))
        prog_dmg = 1.0 + 0.018 * rooms + 0.075 * bosses
        return min(1.85, depth_dmg * prog_dmg)

    def _make_wave_node(self, spec, by_id):
        kind = spec["kind"]
        n = Node(kind, 0, 0, spec.get("name") or kind)
        hp = spec.get("hp")
        base_hp = float(hp if hp is not None else DEFAULT_HP.get(kind, 40))
        if (kind not in ("ROOT", "POPUP", "GC_CORE", "REFSTORM",
                         "AUDITOR", "KERNEL", "TWIN_A", "TWIN_B", "TWIN_SYNC")
                and not spec.get("boss")):
            base_hp = float(round(base_hp * self.enemy_hp_scale()))
        n.hp = n.max_hp = base_hp
        n.data.update({k: v for k, v in spec.items()
                       if k not in ("id", "kind", "p", "name", "hp")})
        n.data["_level_id"] = spec["id"]
        self._init_boss_phase1_mark(n, spec)
        if kind == "ROOT":
            n.immortal = True
            n.collectible = False
            n.hostile = False
            n.targetable = False
            n.r = ws(15)
        elif kind == "BOMB":
            n.r = ws(22)
            n.data["destructor"] = True
        elif kind in ("GC_CORE", "AUDITOR", "KERNEL"):
            n.r = ws(40)
            n.data["boss"] = n.data.get("boss", kind.lower())
            n.collectible = kind == "KERNEL"
            n.immortal = kind != "KERNEL"
        elif kind == "PYLON":
            n.r = ws(24)
        elif kind == "CRAWLER":
            n.r = ws(26)
            n.data["necro"] = True
        elif kind == "ERASER":
            n.r = ws(32)
        elif kind == "RUNNER":
            n.r = ws(20)
        elif kind == "BRUTE":
            n.r = ws(34)
        elif kind == "MARKSMAN":
            n.r = ws(24)
        elif kind == "SHORT":
            n.r = ws(18)
            n.immortal = True
            n.collectible = False
        elif kind == "SPLITTER":
            n.r = ws(32)
            n.data["split_gen"] = 0
        elif kind == "GATE":
            n.r = ws(32)
        elif kind == "LOH":
            n.r = ws(56)
            n.immortal = True
            n.collectible = False
            n.data["pinned"] = True
        elif kind == "POPUP":
            n.r = ws(APP_ENEMY_RADIUS[kind])
            n.immortal = True
            n.collectible = False
        elif kind in APP_ENEMY_RADIUS:
            n.r = ws(APP_ENEMY_RADIUS[kind])
        else:
            n.r = ws(24) if n.max_hp < 100 else ws(28)
        px, py = spec.get("p", (0.5, 0.5))
        n.x = PLAY.x + px * PLAY.w
        n.y = PLAY.y + py * PLAY.h
        n.timers["atk"] = self.run.rng.uniform(1.8, 3.0)
        n.timers["special"] = self.run.rng.uniform(2.0, 5.0)
        n.timers["phase"] = 0.0
        n.data["barrier_used"] = False
        n.born_anim = 0.45
        self._init_enemy_data(n)
        self.graph.add_node(n)
        by_id[spec["id"]] = n
        return n

    def spawn_extra_wave(self):
        if self.state in ("clear", "dead"):
            return
        if not self.extra_waves:
            return
        previous = self.room or {}
        room = self.extra_waves.pop(0)
        # 额外波次只描述 nodes / edges / 等待参数；HUD 与难度仍需要
        # 首波房间的 code / title / danger / hint 等元数据。
        for key in ("code", "title", "cn", "zone", "danger", "boss",
                    "type", "shards", "intro", "hint", "tutorial"):
            if key not in room and key in previous:
                room[key] = previous[key]
        by_id = {}
        wave_nodes = self._vary_formal_specs(
            room["nodes"], wave_index=self.wave_index)
        for spec in wave_nodes:
            self._make_wave_node(spec, by_id)
        for a, b, kind in room["edges"]:
            if a in by_id and b in by_id:
                self.graph.add_edge(by_id[a], by_id[b], kind, unique=False)
        self._mark_gate_locks()
        self.by_id.update(by_id)
        self.root = by_id.get("scope", self.root)
        self.room = room
        self.wave_index += 1
        self.wave_wait = 0.0
        # 多波次换波补给：从已退场牌中回收最多 2 张回牌堆并补抽，避免后波沦为纯右键刮痧。
        recovered = 0
        for card in list(self.used):
            if recovered >= 2:
                break
            if card in self.deck.cards and not getattr(card, "is_token", False):
                self.used.remove(card)
                self.card_uses[card.uid] = max(0, self.card_uses.get(card.uid, 1) - 1)
                self.pile.insert(self.run.rng.randint(0, len(self.pile)), card)
                recovered += 1
        while recovered > 0 and self.hand.free_slots() > 0:
            if self.draw_one() is None:
                break
        self.toast(f"WAVE {self.wave_index} / {self.wave_index + len(self.extra_waves)}", 1.6)

    def update_extra_wave(self, dt):
        if self.wave_wait <= 0:
            return
        self.wave_wait -= dt
        if self.wave_wait <= 0:
            self.spawn_extra_wave()

    def update_enemies(self, dt):
        for n in list(self.graph.nodes):
            if not n.alive or not n.hostile or n.kind == "ROOT":
                continue
            if n.kind in ("TWIN_A", "TWIN_B"):
                # 双子守卫由 TwinCatBossMixin.twin_update 统一驱动。
                continue
            final_state = getattr(self, "final_state", None)
            if (final_state is not None and final_state.active
                    and final_state.phase == "mark"
                    and final_state.p1_state in ("projection", "summon_marks")):
                # P1 投影/扫描/召唤阶段只播演出，游标与回声不提前行动。
                continue
            if self.timestop_t > 0:
                # 全场时停：普通/精英完全冻结；Boss 按 timestop_boss_cutoff 冻住（普通 1.8s / 升级 2.5s）。
                cutoff = float(getattr(self, "timestop_boss_cutoff", 1.7))
                if not n.data.get("boss") or self.timestop_t > cutoff:
                    continue
            if n.stun > 0:
                continue
            held = self.graph.between(self.player_node, n, STRONG)
            if held:
                n.data["held"] = True
                continue
            n.data["held"] = False
            if n.data.get("cast_disable", 0) > 0:
                continue
            if n.kind == "FINAL_MARK":
                continue
            if n.kind == "FINAL_CURSOR":
                self.final_update_cursor(n, dt)
                continue
            if n.kind == "RUNTIME_FINAL":
                self.final_update_boss(n, dt)
                continue
            if n.data.get("boss"):
                self.update_boss(n, dt)
                continue
            if n.kind == "MINION":
                self.enemy_move(n, dt, 78.0, 170.0)
                self.enemy_attack(n, dt, 2.1, 210, 6.0, RED)
            elif n.kind == "SENTINEL":
                self.enemy_attack(n, dt, 2.2, 230, 7.0, AMBER)
            elif n.kind == "PYLON":
                self.enemy_attack(n, dt, 2.3, 225, 7.0, MAGENTA)
            elif n.kind == "CYCLER":
                self.cycler_tick(n, dt)
                self.enemy_attack(n, dt, 2.3, 235, 7.0, PURPLE)
            elif n.kind == "ALLOCATOR":
                self.enemy_attack(n, dt, 2.8, 190, 5.0, TEAL)
                n.timers["special"] = n.timers.get("special", 4.6) - dt
                if n.timers["special"] <= 0:
                    n.timers["special"] = 4.6
                    self.spawn_minion(n)
            elif n.kind == "WARD":
                # 支援位：周期性给最近友军套盾，保留 1.8s 破盾输出窗口。
                n.timers["special"] = n.timers.get("special", 0.0) - dt
                if n.timers["special"] <= 0:
                    n.timers["special"] = 5.0
                    allies = [x for x in self.graph.hostiles()
                              if x.alive and x is not n and x.kind != "ROOT"]
                    if allies:
                        allies.sort(key=lambda x: vdist(n.x, n.y, x.x, x.y))
                        t = allies[0]
                        t.data["shield_t"] = 3.2
                        self.bus.emit(events.BATTLE_WARD, target=t)
            elif n.kind == "RUNNER":
                self.update_runner(n, dt)
            elif n.kind == "BRUTE":
                self.update_brute(n, dt)
            elif n.kind == "MARKSMAN":
                self.update_marksman(n, dt)
            elif n.kind == "SHORT":
                self.update_short(n, dt)
            elif n.kind == "SPLITTER":
                gen = int(n.data.get("split_gen", 0))
                period, speed, dmg = ((2.2, 185, 8), (2.0, 200, 7),
                                      (1.9, 215, 6))[min(gen, 2)]
                self.enemy_attack(n, dt, period, speed, dmg, GOLD)
            elif n.kind == "GATE":
                self.enemy_attack(n, dt, 2.3, 205, 8.0, CYAN)
            elif n.kind == "LOH":
                self.update_loh(n, dt)
            elif n.kind == "AD_LOADER":
                self.update_ad_loader(n, dt)
            elif n.kind == "AD_SERVER":
                # 条款源本身不攻击；压力来自组内单位与通用怪。
                pass
            elif n.kind == "POPUP":
                pass
            elif n.kind == "LOGIN":
                pass
            elif n.kind == "CAPTCHA":
                pass
            elif n.kind == "AUTH_GATE":
                pass
            elif n.kind == "REQUEST":
                self.update_runner(n, dt)
            elif n.kind == "ENDPOINT":
                self.enemy_attack(n, dt, 3.2, 190, 4.0, MAGENTA)
            elif n.kind == "WORKER":
                self.enemy_move(n, dt, 72.0, 175.0)
                self.enemy_attack(n, dt, 2.2, 180, 4.0, RED)
            elif n.kind == "KERNEL":
                self.enemy_attack(n, dt, 2.0, 230, 6.0, CYAN)
            elif n.kind == "BOMB":
                self.enemy_move(n, dt, 60.0, 90.0)
            elif n.kind == "QUANTIZER":
                self.enemy_attack(n, dt, 2.5, 200, 6.0, GREEN)
            elif n.kind == "GLITCH":
                self.enemy_move(n, dt, 90.0, 140.0)
                self.enemy_attack(n, dt, 2.4, 180, 4.0, PURPLE)
            elif n.kind == "CRAWLER":
                self.enemy_move(n, dt, 110.0, 120.0)
                self.enemy_attack(n, dt, 2.8, 180, 5.0, (255, 58, 128), necro=True)
            elif n.kind == "LEAK":
                self.enemy_move(n, dt, 64.0, 210.0)
                self.enemy_attack(n, dt, 3.0, 165, 4.0, (255, 58, 128), necro=True)
            elif n.kind == "ERASER":
                self.enemy_attack(n, dt, 2.2, 240, 6.0, WHITE)

    def update_allies(self, dt):
        """BIND 役使单位的简单友方 AI；到期或连接被 CUT 时强制 GC。"""
        for n in list(self.graph.nodes):
            if not n.alive or not n.data.get("bind_active"):
                continue
            n.data["bind_t"] = n.data.get("bind_t", 0.0) - dt
            link = self.graph.between(self.player_node, n, STRONG)
            if not link or n.data["bind_t"] <= 0:
                self.end_bind(n)
                continue
            hostiles = [x for x in self.graph.hostiles() if x.alive]
            if not hostiles:
                continue
            target = min(hostiles, key=lambda x: vdist(n.x, n.y, x.x, x.y))
            d = vdist(n.x, n.y, target.x, target.y)
            if d > ws(150):
                dx = target.x - n.x
                dy = target.y - n.y
                length = math.hypot(dx, dy) or 1.0
                n.x = clamp(n.x + dx / length * wf(190) * dt,
                            PLAY.x + n.r, PLAY.right - n.r)
                n.y = clamp(n.y + dy / length * wf(190) * dt,
                            PLAY.y + n.r, PLAY.bottom - n.r)
            n.timers["bind_atk"] = n.timers.get("bind_atk", 0.0) - dt
            if d <= ws(170) and n.timers["bind_atk"] <= 0:
                n.timers["bind_atk"] = 0.95
                ally_dmg = max(16.0, round(n.max_hp * 0.25))
                self.apply_damage(target, ally_dmg, PURPLE, source="bind_ally")
                self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def end_bind(self, n):
        """结束役使并强制 GC；用于到期、连接被 CUT 或异常回收。"""
        if not n.alive:
            return
        n.data["bind_active"] = False
        n.data["bind_t"] = 0.0
        n.immortal = False
        n.collectible = True
        n.hostile = False
        n.targetable = False
        for e in list(self.graph.edges):
            if e.alive and (e.src is n or e.dst is n):
                self.graph.remove_edge(e)
        self.kill_node(n, source="bind")

    # ================================================================ v0.6 敌人

    def _init_enemy_data(self, n):
        """给新增普通/精英初始化行为状态。"""
        kind = n.kind
        if kind in ("RUNNER", "REQUEST"):
            n.data.setdefault("dash_cd", self.run.rng.uniform(0.12, 0.72))
            n.data.setdefault("dash_windup_time",
                              self.run.rng.uniform(0.30, 0.42))
            n.data.setdefault("dash_cd_time",
                              self.run.rng.uniform(0.95, 1.55))
            n.data.setdefault("dash_aim_x", n.x)
            n.data.setdefault("dash_aim_y", n.y)
            n.data.setdefault("dash_windup", 0.0)
            n.data.setdefault("dash_t", 0.0)
            n.data.setdefault("dash_hit", False)
        elif kind == "BRUTE":
            n.data.setdefault("charge_cd", self.run.rng.uniform(0.25, 1.0))
            n.data.setdefault("charge_windup_time",
                              self.run.rng.uniform(0.62, 0.82))
            n.data.setdefault("charge_cd_time",
                              self.run.rng.uniform(2.0, 2.85))
            n.data.setdefault("charge_aim_x", n.x)
            n.data.setdefault("charge_aim_y", n.y)
            n.data.setdefault("charge_windup", 0.0)
            n.data.setdefault("charge_t", 0.0)
            n.data.setdefault("charge_stun", 0.0)
            n.data.setdefault("charge_hit", False)
            n.data.setdefault("charge_vx", 0.0)
            n.data.setdefault("charge_vy", 0.0)
        elif kind == "MARKSMAN":
            n.data.setdefault("aim_cd", 0.0)
            n.data.setdefault("aim_t", 0.0)
            n.data.setdefault("aim_x", n.x)
            n.data.setdefault("aim_y", n.y)
        elif kind == "SHORT":
            n.data.setdefault("fuse", None)
        elif kind == "SPLITTER":
            n.data.setdefault("split_gen", 0)
            n.data.setdefault("split_tree_id", n.uid)
            n.data.setdefault("split_parent_id", None)
            n.data.setdefault("split_parent_x", None)
            n.data.setdefault("split_parent_y", None)
        elif kind == "LOH":
            n.data.setdefault("heavy_cd", 2.0)
            n.data.setdefault("burst_cd", 5.0)
            n.data.setdefault("heavy_windup", 0.0)
            n.data.setdefault("loh_mode", None)
        elif kind == "AD_LOADER":
            n.data.setdefault("popup_spawn", 0.0)
        elif kind == "POPUP":
            n.data.setdefault("block_slot", None)
            n.data.setdefault("_popup_closed", False)
        elif kind == "CAPTCHA":
            n.data.setdefault("verified", False)
        elif kind in ("AD_SERVER", "AUTH_GATE"):
            n.data.setdefault("shield_hp", 0.0)
            n.data.setdefault("exposed_t", 0.0)

    def _mark_gate_locks(self):
        """GATE 锁边来自关卡/编辑器手工连接；无配置时前两条强入边兜底。"""
        for gate in self.graph.nodes:
            if gate.kind != "GATE":
                continue
            incoming = [e for e in self.graph.incoming(gate, STRONG)
                        if e.alive and e.src is not self.player_node]
            wanted = gate.data.get("gate_locks")
            if isinstance(wanted, list):
                # 编辑器手工连接的锁边；未列为锁的强边仍保留但不提供减伤。
                for e in incoming:
                    if e.src.data.get("_level_id") in wanted:
                        e.gate_lock = True
            else:
                for e in incoming[:2]:
                    e.gate_lock = True

    def gate_lock_count(self, n):
        return sum(1 for e in self.graph.incoming(n, STRONG)
                   if e.alive and getattr(e, "gate_lock", False))

    def _walk_toward(self, n, dt, speed, stop=0.0, keep=None):
        dx = self.player_node.x - n.x
        dy = self.player_node.y - n.y
        d = math.hypot(dx, dy) or 1
        if d > max(stop, 1):
            sp = wf(speed)
            if n.data.get("enrage_t", 0.0) > 0:
                sp *= 1.4
            if n.data.get("corrode_slow_t", 0.0) > 0:
                sp *= float(n.data.get("corrode_slow_mult", 0.65))
            n.x += dx / d * sp * dt
            n.y += dy / d * sp * dt
        n.x = clamp(n.x, PLAY.x + n.r, PLAY.right - n.r)
        n.y = clamp(n.y, PLAY.y + n.r, PLAY.bottom - n.r)
        self._separate_same_kind(n)
        return d

    def _separate_same_kind(self, n):
        """避免同种 RUNNER/BRUTE 最终叠在同一坐标；非同种不处理。"""
        if n.kind not in ("RUNNER", "BRUTE", "REQUEST"):
            return
        for other in list(self.graph.hostiles()):
            if other is n or not other.alive or other.kind != n.kind:
                continue
            dx = n.x - other.x
            dy = n.y - other.y
            d = math.hypot(dx, dy)
            min_d = n.r + other.r + ws(10)
            if d >= min_d:
                continue
            if d < 0.01:
                ang = (n.uid - other.uid) * 1.7
                dx, dy, d = math.cos(ang), math.sin(ang), 1.0
            push = (min_d - d) * 0.5
            n.x = clamp(n.x + dx / d * push,
                        PLAY.x + n.r, PLAY.right - n.r)
            n.y = clamp(n.y + dy / d * push,
                        PLAY.y + n.r, PLAY.bottom - n.r)

    def update_runner(self, n, dt):
        if n.data.get("dash_t", 0.0) > 0:
            n.x += n.data["dash_vx"] * dt
            n.y += n.data["dash_vy"] * dt
            n.x = clamp(n.x, PLAY.x + n.r, PLAY.right - n.r)
            n.y = clamp(n.y, PLAY.y + n.r, PLAY.bottom - n.r)
            if not n.data.get("dash_hit") and vdist(
                    n.x, n.y, self.player_node.x, self.player_node.y) < n.r + PLAYER_R + ws(5):
                n.data["dash_hit"] = True
                self.damage_player(self.enemy_out_damage(n, 8.0))
            n.data["dash_t"] = max(0.0, n.data["dash_t"] - dt)
            if n.data["dash_t"] <= 0:
                n.data["dash_cd"] = n.data.get("dash_cd_time", 1.2)
            self._separate_same_kind(n)
            return
        if n.data.get("dash_windup", 0.0) > 0:
            n.data["dash_windup"] = max(0.0, n.data["dash_windup"] - dt)
            if n.data["dash_windup"] <= 0:
                tx = n.data.get("dash_aim_x", self.player_node.x)
                ty = n.data.get("dash_aim_y", self.player_node.y)
                dx = tx - n.x
                dy = ty - n.y
                d = math.hypot(dx, dy) or 1
                factor = 1.4 if n.data.get("enrage_t", 0.0) > 0 else 1.0
                n.data["dash_vx"] = dx / d * wf(650) * factor
                n.data["dash_vy"] = dy / d * wf(650) * factor
                n.data["dash_t"] = 0.18
                n.data["dash_hit"] = False
            return
        n.data["dash_cd"] = max(0.0, n.data.get("dash_cd", 0.0) - dt)
        d = self._walk_toward(n, dt, 100.0)
        if d < ws(600) and n.data["dash_cd"] <= 0:
            n.data["dash_aim_x"] = self.player_node.x
            n.data["dash_aim_y"] = self.player_node.y
            n.data["dash_windup"] = n.data.get("dash_windup_time", 0.35)

    def update_brute(self, n, dt):
        if n.data.get("charge_stun", 0.0) > 0:
            n.data["charge_stun"] = max(0.0, n.data["charge_stun"] - dt)
            return
        if n.data.get("charge_t", 0.0) > 0:
            raw_x = n.x + n.data["charge_vx"] * dt
            raw_y = n.y + n.data["charge_vy"] * dt
            n.x = clamp(raw_x, PLAY.x + n.r, PLAY.right - n.r)
            n.y = clamp(raw_y, PLAY.y + n.r, PLAY.bottom - n.r)
            if abs(n.x - raw_x) > 0.01 or abs(n.y - raw_y) > 0.01:
                # 撞墙/边界：硬直并暴露 2.4s 易伤窗口，奖励诱撞操作。
                n.data["charge_stun"] = 1.45
                n.data["vuln_t"] = max(float(n.data.get("vuln_t", 0.0)), 2.4)
                n.data["charge_t"] = 0.0
                self.toast("重装体撞墙硬直：易伤！", 1.2)
            if not n.data.get("charge_hit") and vdist(
                    n.x, n.y, self.player_node.x, self.player_node.y) < n.r + PLAYER_R + ws(7):
                n.data["charge_hit"] = True
                self.damage_player(self.enemy_out_damage(n, 14.0))
            n.data["charge_t"] = max(0.0, n.data["charge_t"] - dt)
            if n.data["charge_t"] <= 0:
                n.data["charge_cd"] = n.data.get("charge_cd_time", 2.4)
            self._separate_same_kind(n)
            return
        if n.data.get("charge_windup", 0.0) > 0:
            n.data["charge_windup"] = max(0.0, n.data["charge_windup"] - dt)
            if n.data["charge_windup"] <= 0:
                tx = n.data.get("charge_aim_x", self.player_node.x)
                ty = n.data.get("charge_aim_y", self.player_node.y)
                dx = tx - n.x
                dy = ty - n.y
                d = math.hypot(dx, dy) or 1
                factor = 1.4 if n.data.get("enrage_t", 0.0) > 0 else 1.0
                n.data["charge_vx"] = dx / d * wf(BRUTE_CHARGE_SPEED) * factor
                n.data["charge_vy"] = dy / d * wf(BRUTE_CHARGE_SPEED) * factor
                n.data["charge_t"] = BRUTE_CHARGE_DURATION
                n.data["charge_hit"] = False
            return
        n.data["charge_cd"] = max(0.0, n.data.get("charge_cd", 0.0) - dt)
        d = self._walk_toward(n, dt, 40.0)
        if d < ws(700) and n.data["charge_cd"] <= 0:
            n.data["charge_aim_x"] = self.player_node.x
            n.data["charge_aim_y"] = self.player_node.y
            n.data["charge_windup"] = n.data.get("charge_windup_time", 0.7)

    def update_marksman(self, n, dt):
        if n.data.get("aim_t", 0.0) > 0:
            n.data["aim_t"] = max(0.0, n.data["aim_t"] - dt)
            if n.data["aim_t"] <= 0:
                self._fire_marksman_laser(n)
            return
        n.data["aim_cd"] = max(0.0, n.data.get("aim_cd", 0.0) - dt)
        if n.data["aim_cd"] <= 0:
            n.data["aim_x"] = self.player_node.x
            n.data["aim_y"] = self.player_node.y
            n.data["aim_t"] = 0.85

    def _fire_marksman_laser(self, n):
        px, py = n.data.get("aim_x", n.x), n.data.get("aim_y", n.y)
        dist = vdist(n.x, n.y, px, py)
        if dist <= ws(900) and seg_point_dist(
                self.player_node.x, self.player_node.y, n.x, n.y, px, py) <= ws(14):
            self.damage_player(self.enemy_out_damage(n, 12.0))
        n.data["aim_cd"] = 2.6
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def update_short(self, n, dt):
        fuse = n.data.get("fuse")
        if fuse is None:
            d = self._walk_toward(n, dt, SHORT_MOVE_SPEED)
            if d < n.r + PLAYER_R + ws(20):
                n.data["fuse"] = 0.45
            return
        n.data["fuse"] = max(0.0, fuse - dt)
        if n.data["fuse"] <= 0 and n.alive:
            blast_r = ws(125)
            d = vdist(n.x, n.y, self.player_node.x, self.player_node.y)
            self.bus.emit(events.BATTLE_EXPLODE, x=n.x, y=n.y, radius=blast_r,
                          color=GOLD, dud=False)
            if d <= blast_r and self.dash_t <= 0:
                self.damage_player(self.enemy_out_damage(n, 13.0))
                self.run.add_dead_cells(1)
            self.kill_node(n, source="suicide")

    def update_loh(self, n, dt):
        if n.data.get("heavy_windup", 0.0) > 0:
            n.data["heavy_windup"] = max(0.0, n.data["heavy_windup"] - dt)
            if n.data["heavy_windup"] <= 0:
                if n.data.get("loh_mode") == "heavy":
                    self._fire_loh_heavy(n)
                elif n.data.get("loh_mode") == "burst":
                    self._fire_loh_burst(n)
                    # 释放环形弹幕后核心过热，给予 2.6s 易伤爆发窗口。
                    n.data["vuln_t"] = max(float(n.data.get("vuln_t", 0.0)), 2.6)
                n.data["loh_mode"] = None
            return
        n.data["heavy_cd"] = max(0.0, n.data.get("heavy_cd", 0.0) - dt)
        n.data["burst_cd"] = max(0.0, n.data.get("burst_cd", 0.0) - dt)
        if n.data["heavy_cd"] <= 0:
            n.data["heavy_cd"] = 3.2
            n.data["heavy_windup"] = 0.7
            n.data["loh_mode"] = "heavy"
            return
        if n.data["burst_cd"] <= 0:
            n.data["burst_cd"] = 6.5
            n.data["heavy_windup"] = 0.9
            n.data["loh_mode"] = "burst"
            return
        self._walk_toward(n, dt, 28.0, stop=ws(340))

    def _fire_loh_heavy(self, n):
        ang = math.atan2(self.player_node.y - n.y, self.player_node.x - n.x)
        speed = wf(145)
        dmg = self.enemy_out_damage(n, 14.0)
        if n.data.get("weak_mark"):
            dmg *= 0.65
        self.projectiles.append(Projectile(
            n.x, n.y, math.cos(ang) * speed, math.sin(ang) * speed,
            ws(12), dmg, TEAL))
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def _fire_loh_burst(self, n):
        speed = wf(135)
        dmg = self.enemy_out_damage(n, 6.0)
        if n.data.get("weak_mark"):
            dmg *= 0.65
        gaps = {0, 6, 12}
        for i in range(18):
            if i in gaps:
                continue
            ang = i * math.tau / 18 + self.time * 0.15
            self.projectiles.append(Projectile(
                n.x, n.y, math.cos(ang) * speed, math.sin(ang) * speed,
                ws(6), dmg, TEAL))
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def handle_enemy_death(self, n, source=None):
        """SPLITTER 的死亡分裂；其他敌人直接返回。"""
        # 应用层：弹窗关闭、验证对象死亡、条款源死亡都要更新联动/条款。
        if n.kind == "POPUP":
            self._on_popup_closed(n)
        elif n.kind == "CAPTCHA":
            self._complete_verification(n, source="death")
        if getattr(self, "contract", None) is not None \
                and self.contract.get("active") \
                and self.contract.get("source") is n:
            self._end_contract("source_dead")
        if n.kind != "SPLITTER":
            return
        # 幂等保护：每个分裂体最多只能分裂一次，绝不因重入伤害叠加子体。
        if n.data.get("_split_done"):
            return
        n.data["_split_done"] = True
        gen = int(n.data.get("split_gen", 0))
        tree_id = n.data.get("split_tree_id") or n.uid
        sources = [e.src for e in self.graph.incoming(n, STRONG)
                   if e.alive and e.src is not self.player_node and e.src is not n]
        if gen == 0:
            parent = sources[0] if sources else self.root
            parent_id = parent.uid if parent is not None else None
            parent_x = parent.x if parent is not None else None
            parent_y = parent.y if parent is not None else None
        else:
            parent_id = n.data.get("split_parent_id")
            parent_x = n.data.get("split_parent_x")
            parent_y = n.data.get("split_parent_y")
        # 灰色展示残骸：不进入 graph
        self.split_debris.append({
            "tree_id": tree_id, "id": n.uid, "x": n.x, "y": n.y,
            "gen": gen, "t": 2.0,
            "parent_id": parent_id, "parent_x": parent_x,
            "parent_y": parent_y,
        })
        if gen >= 2:
            return
        # 安全上限：一棵深度 2 的二叉树同一时间最多 4 个存活子体
        live_in_tree = sum(
            1 for x in self.graph.nodes
            if x.alive and x is not n and x.kind == "SPLITTER"
            and x.data.get("split_tree_id") == tree_id
        )
        if live_in_tree >= 4:
            return
        # 分裂爆裂：只对玩家结算，避免递归触发其他死亡（冲刺无敌帧可躲）
        rad = ws(150)
        d = vdist(self.player_node.x, self.player_node.y, n.x, n.y)
        if d < rad and self.state == "playing":
            self.damage_player(
                self.enemy_out_damage(n, 9.0 * (1.0 - d / rad)))
        self.bus.emit(events.BATTLE_EXPLODE, x=n.x, y=n.y, radius=rad,
                      color=GOLD, dud=False)
        next_gen = gen + 1
        hp = float(round({1: 52.0, 2: 28.0}[next_gen] * min(1.35, self.enemy_hp_scale())))
        radius = ws(24) if next_gen == 1 else ws(17)
        # 两代子体都再向外展开：gen1 更宽，gen2 收窄避免中间重叠。
        spread = ws(140) if next_gen == 1 else ws(100)
        # 保留母体核心标识，确保按 id/name/core 指定 SPLITTER 为核心时，
        # 一代与二代子体全部清除后才算击破整族。
        origin_id = n.data.get("split_origin_id") or n.data.get("_level_id")
        origin_name = n.data.get("split_origin_name") or n.name
        origin_core = n.data.get("core")
        # 真实父代锚点：留在引用图之外，只作为子代 STRONG 边的一端。
        # 它不是可选中/可攻击节点；父代死亡后，子代逻辑上只认这一层父代。
        parent_anchor = Node("SPLITTER_ANCHOR", n.x, n.y,
                             f"SPLIT.ANCHOR.{gen}", hp=1.0, r=n.r)
        parent_anchor.hostile = False
        parent_anchor.targetable = False
        parent_anchor.immortal = True
        parent_anchor.collectible = False
        parent_anchor.data.update({
            "split_anchor": True,
            "split_tree_id": tree_id,
            "split_gen": gen,
        })
        for i in range(2):
            ox = spread if i == 0 else -spread
            child = Node("SPLITTER", n.x + ox, n.y + ws(40),
                         f"SPLIT.{next_gen}.{i + 1}", hp=hp)
            child.r = radius
            child.data["split_gen"] = next_gen
            child.data["split_tree_id"] = tree_id
            child.data["split_parent_id"] = n.uid
            child.data["split_parent_x"] = n.x
            child.data["split_parent_y"] = n.y
            if origin_id:
                child.data["split_origin_id"] = origin_id
            if origin_name:
                child.data["split_origin_name"] = origin_name
            if origin_core is not None:
                child.data["core"] = origin_core
            child.data["barrier_used"] = False
            child.born_anim = 0.45
            child.timers["atk"] = self.run.rng.uniform(1.8, 3.0)
            child.timers["special"] = self.run.rng.uniform(2.0, 5.0)
            child.timers["phase"] = 0.0
            child.x = clamp(child.x, PLAY.x + child.r, PLAY.right - child.r)
            child.y = clamp(child.y, PLAY.y + child.r, PLAY.bottom - child.r)
            self.graph.add_node(child)
            edge = self.graph.add_edge(parent_anchor, child, STRONG,
                                       bend=0.0, unique=False)
            if edge is not None:
                # 实际边就是父代灰块到子代的可见链；判定/特效沿这条边走。
                edge.split_chain = True

    def cleanup_split_debris(self):
        """整棵分裂树的所有真实节点都没了，就清掉对应的灰色展示树。"""
        alive_trees = {
            n.data.get("split_tree_id")
            for n in self.graph.nodes
            if n.alive and n.kind == "SPLITTER"
        }
        self.split_debris = [
            d for d in self.split_debris
            if d.get("tree_id") in alive_trees
        ]

    def enemy_move(self, n, dt, speed, keep):
        if n.data.get("enrage_t", 0.0) > 0:
            speed *= 1.4
        if n.data.get("corrode_slow_t", 0.0) > 0:
            speed *= float(n.data.get("corrode_slow_mult", 0.65))
        speed = wf(speed)
        keep = wf(keep)
        dx = self.player_node.x - n.x
        dy = self.player_node.y - n.y
        d = math.hypot(dx, dy) or 1
        if d > keep:
            n.x += dx / d * speed * dt
            n.y += dy / d * speed * dt
        elif d < keep * 0.65:
            n.x -= dx / d * speed * 0.5 * dt
            n.y -= dy / d * speed * 0.5 * dt
        n.x = clamp(n.x, PLAY.x + n.r, PLAY.right - n.r)
        n.y = clamp(n.y, PLAY.y + n.r, PLAY.bottom - n.r)

    def enemy_out_damage(self, n, amount):
        out = float(amount)
        if n is not None and not n.data.get("boss"):
            out *= self.enemy_damage_scale()
        if n is not None and n.data.get("enrage_t", 0.0) > 0:
            out *= 1.2
        return out

    def enemy_attack(self, n, dt, period, speed, dmg, color, necro=False):
        n.timers["atk"] = n.timers.get("atk", 0.0) - dt
        if n.timers["atk"] > 0:
            return
        rank = int(self.room.get("danger", 1))
        shots = 1 + (1 if rank >= 3 else 0) + (1 if rank >= 7 else 0)
        if self.room.get("boss"):
            shots = max(shots, 2)
        n.timers["atk"] = max(
            0.42,
            period * self.run.rng.uniform(0.85, 1.15) * max(0.64, 1.0 - 0.045 * rank),
        )
        if n.data.get("weak_mark"):
            dmg *= 0.65
        if n.data.get("enrage_t", 0.0) > 0:
            dmg *= 1.2
        if not n.data.get("boss"):
            dmg *= self.enemy_damage_scale()
        ang0 = math.atan2(self.player_node.y - n.y, self.player_node.x - n.x)
        sp = wf(speed) * (0.65 if self.slow_t > 0 else 1.0) * (
            1.06 + min(0.22, max(0, rank - 1) * 0.028)
        )
        for i in range(shots):
            ang = ang0 + (i - (shots - 1) / 2) * 0.14
            rad = ws(8) if necro else (ws(5) if dmg < 5 else ws(7))
            p = Projectile(n.x, n.y, math.cos(ang) * sp,
                           math.sin(ang) * sp,
                           rad, dmg, (255, 58, 128) if necro else color,
                           necro=necro)
            self.projectiles.append(p)
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def cycler_tick(self, n, dt):
        partner_id = n.data.get("partner")
        if not partner_id:
            return
        by_id = getattr(self, "by_id", None) or {}
        other = by_id.get(partner_id)
        if other is None or not other.alive:
            return
        if self.graph.between(n, other, WEAK):
            return
        if self.graph.between(n, other, STRONG):
            return
        n.timers["special"] = n.timers.get("special", 1.6) - dt
        if n.timers["special"] <= 0:
            n.timers["special"] = 1.6
            self.graph.add_edge(n, other, STRONG, unique=False)
            self.bus.emit(events.BATTLE_CYCLER_LINK, node=n, other=other)
            self.toast("CYCLER 重建了强引用环")

    def spawn_minion(self, parent):
        if not parent.alive:
            return
        alive = [n for n in self.graph.nodes if n.alive and n.kind == "MINION"]
        if len(alive) > 8:
            return
        ang = self.run.rng.uniform(0, math.tau)
        spawn_r = ws(80)
        margin = ws(24)
        x = clamp(parent.x + math.cos(ang) * spawn_r,
                  PLAY.x + margin, PLAY.right - margin)
        y = clamp(parent.y + math.sin(ang) * spawn_r,
                  PLAY.y + margin, PLAY.bottom - margin)
        m = Node("MINION", x, y, "SPAWN.{}".format(len(alive) + 1))
        m.hp = m.max_hp = float(round((26.0 + self.run.bosses_cleared * 10) * self.enemy_hp_scale()))
        m.r = ws(20)
        m.timers["atk"] = 1.8
        self.graph.add_node(m)
        self.graph.add_edge(parent, m, STRONG, unique=False)
        self.bus.emit(events.BATTLE_MINION_SPAWN, x=x, y=y)

    def gc_ring(self, n):
        """GC_CORE 的全屏/核心暴露环形弹幕。"""
        speed = wf(150)
        for i in range(10):
            ang = i * math.tau / 10 + self.time * 0.2
            self.projectiles.append(Projectile(
                n.x, n.y, math.cos(ang) * speed, math.sin(ang) * speed,
                ws(7), 5.0, MAGENTA))
        self.bus.emit(events.BATTLE_BOSS_RING, node=n)

    def spawn_gc_pylons(self, n):
        """二阶段固定三角生成 3 根 80 HP 塔架。"""
        positions = ((0.20, 0.62), (0.50, 0.72), (0.80, 0.62))
        for i, (px, py) in enumerate(positions):
            p = Node("PYLON", PLAY.x + px * PLAY.w, PLAY.y + py * PLAY.h,
                     f"PHASE.PYLON.{i + 1}", hp=80)
            p.r = ws(24)
            p.hostile = True
            p.targetable = True
            p.timers["atk"] = self.run.rng.uniform(1.8, 3.0)
            p.spawn_t = 0.0
            p.born_anim = 0.45
            self.graph.add_node(p)
            if self.root:
                self.graph.add_edge(self.root, p, STRONG, unique=False)
            self.graph.add_edge(n, p, STRONG, unique=False)
        n.data["pylons_up"] = True
        n.data["phase2"] = True
        n.data["exposed_announced"] = False
        n.data["invuln"] = True
        n.timers["special"] = 6.0
        n.timers["phase"] = 4.0
        self.clock.slow(0.4, 0.4)
        self.bus.emit(events.BATTLE_BOSS_PHASE, node=n)
        self.toast("核心进入第二阶段：三根塔架生成", 2.0)

    def update_boss(self, n, dt):
        boss = n.data.get("boss")
        if boss == "refstorm":
            self.update_refstorm(n, dt)
            return
        if boss == "gc":
            alive_pylons = [p for p in self.graph.nodes if p.alive and p.kind == "PYLON"]
            if "pylons_up" not in n.data:
                n.data["pylons_up"] = bool(alive_pylons)

            # 半血：旧塔架理论上已被拆完；生成第二阶段 3 根塔架。
            if (not n.data.get("phase2") and n.hp <= n.max_hp * 0.5
                    and not alive_pylons):
                self.spawn_gc_pylons(n)
                return

            if alive_pylons:
                n.data["invuln"] = True
                n.data["pylons_up"] = True
                # 有塔架时持续召唤；GC_CORE 每 4 秒召唤 1 只。
                n.timers["phase"] = n.timers.get("phase", 0.0) - dt
                if n.timers["phase"] <= 0:
                    n.timers["phase"] = 4.0
                    self.spawn_minion(n)
                # 第二阶段 + 有塔架：周期性全屏弹幕。
                if n.data.get("phase2"):
                    n.timers["special"] = n.timers.get("special", 6.0) - dt
                    if n.timers["special"] <= 0:
                        n.timers["special"] = 6.0
                        self.gc_ring(n)
                return

            n.data["invuln"] = False
            if n.data.get("pylons_up", True):
                # 最后一根塔架断裂：一次短促的核心暴露爆发。
                n.data["pylons_up"] = False
                n.data["exposed_announced"] = True
                self.bus.emit(events.BATTLE_PYLON_DOWN, node=n)
                self.gc_ring(n)
                self.clock.slow(0.25, 0.35)
                self.toast("核心暴露爆发", 1.6)
                self.bus.emit(events.BATTLE_BOSS_EXPOSED, node=n)

            # 无塔架：低攻击欲，不召唤、不放周期性全屏。
            self.enemy_attack(n, dt, 3.2, 220, 6.0, MAGENTA)
        elif boss == "auditor":
            self.enemy_attack(n, dt, 2.4, 210, 6.0, AMBER)
            n.timers["special"] = n.timers.get("special", 6.5) - dt
            if n.timers["special"] <= 0:
                n.timers["special"] = 6.5
                corrupted = False
                if len(self.deck.grid.dead) - self.start_dead < 3:
                    if self.run.add_dead_cells(1):
                        corrupted = True
                        self.toast("审计员烧坏了 1 个空闲格｜用 ECC 修回来")
                self.bus.emit(events.BATTLE_AUDIT, node=n, corrupted=corrupted)
        elif boss == "kernel":
            self.enemy_attack(n, dt, 2.6, 230, 6.0, CYAN)
            n.timers["special"] = n.timers.get("special", 3.5) - dt
            if n.timers["special"] <= 0:
                n.timers["special"] = 3.5
                ang = math.atan2(self.player_node.y - n.y, self.player_node.x - n.x)
                speed = wf(210)
                for off in (-0.25, 0, 0.25):
                    self.projectiles.append(Projectile(
                        n.x, n.y, math.cos(ang + off) * speed,
                        math.sin(ang + off) * speed, ws(6), 5.0, CYAN))

    def update_projectiles(self, dt):
        if self.timestop_t > 0:
            return
        slow = 0.7 if self.slow_t > 0 else 1.0
        for p in list(self.projectiles):
            # REF 复活会立即清屏，旧快照中的剩余弹体不再结算。
            if not self.projectiles:
                break
            p.x += p.vx * dt * slow
            p.y += p.vy * dt * slow
            p.life -= dt
            if p.life <= 0 or not PLAY.collidepoint(p.x, p.y):
                self.projectiles.remove(p)
                continue
            if vdist(p.x, p.y, self.player_node.x, self.player_node.y) < p.r + PLAYER_R:
                if self.dash_t > 0:
                    continue
                self.projectiles.remove(p)
                if getattr(p, "praise", False):
                    self.twin_apply_praise()
                else:
                    self.damage_player(p.dmg)
                if p.necro and not getattr(p, "praise", False):
                    if len(self.deck.grid.dead) - self.start_dead < 3:
                        if self.run.add_dead_cells(1):
                            self.bus.emit(events.BATTLE_BAD_ACCESS,
                                          player=self.player_node)

    # ================================================================ 结算
