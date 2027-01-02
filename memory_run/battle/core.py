# -*- coding: utf-8 -*-
import copy
import random

from .deps import *
from .input import InputMixin
from .actions import ActionsMixin
from .gc import GcMixin
from .player import PlayerMixin
from .enemies import EnemiesMixin
from .final_boss import FinalBossMixin
from .refstorm import RefstormMixin
from .twin_cat_boss import TwinCatBossMixin, TwinBossState
from .captcha_boss import CaptchaBossMixin, CaptchaBossState
from .grok_boss import GrokBossMixin, GrokBossState
from .room_mutators import RoomMutatorMixin
from .contracts import ContractsMixin
from .plugins import PluginBattleMixin
from .objective import (
    normalize_objective, node_is_core, spec_is_core,
    validate_battle_objective, build_objective_state,
    TIMED_MODES, CORE_MODES,
)
from memory_run.content.encounters import encounter_edges, encounter_nodes
from memory_run.core.final_contract import FinalBossState, marked_enemy_debt_id


class Battle(InputMixin, ActionsMixin, GcMixin, PlayerMixin, EnemiesMixin,
             FinalBossMixin, RefstormMixin, TwinCatBossMixin,
             CaptchaBossMixin, GrokBossMixin, RoomMutatorMixin,
             ContractsMixin, PluginBattleMixin):
    def __init__(self, run, fx, bus):
        if bus is None:
            raise ValueError("Battle requires an EventBus; use ui.battle_factory")
        self.run = run
        self.fx = fx              # 渲染层保留的 FX 句柄
        self.clock = fx           # Battle 只使用时间控制接口
        self.bus = bus
        self.room = run.room
        self.objective = normalize_objective((self.room or {}).get("objective"))
        self.hp_spent = 0.0
        # 关卡波次：当前房间是第一波；extra_waves 是后续波次。
        self.extra_waves = copy.deepcopy((run.room or {}).get("extra_waves", []))
        self.wave_wait = 0.0
        self.wave_index = 1
        self.graph = Graph()
        self.time = 0.0
        self.state = "intro"
        self.intro_t = 2.0
        self.end_t = 0.0
        self.ending = None
        self.result = None
        self.finished = False
        self.aim = None
        self.drag_active = False
        self.mouse = (W // 2, H // 2)
        self.hover_node = None
        self.hover_edge = None
        self.edge_drag = None
        self.two_drag = None
        self.slash = []
        self.projectiles = []
        self.final_state = FinalBossState()
        self.twin_state = TwinBossState()
        self.captcha_state = CaptchaBossState()
        self.grok_state = GrokBossState()
        self.twin_praise_t = 0.0
        self.twin_praise_penalty = 0.0
        self.final_cut_grants = set()   # 已发放过的阶段标签
        self.final_cut_pending = 0      # 手牌满时等待空槽的应急单剪
        self.player_stun = 0.0
        self.final_hazards = []
        self.final_mark_collisions = []
        self.final_reserved = None
        self.final_pull_edge = None
        self.final_player_edge = None
        self.final_boss = None
        self.final_cursor = None
        self.final_marks = {}
        self.contract = None       # 应用层当前房间的服务条款（A 写入，B 只读）
        self.split_debris = []       # SPLITTER 灰色展示树（不进入 graph）
        self.pending_cuts = []
        self.pending_explosions = []
        self.aliases = []
        self.hand = Hand()
        self.pile = []
        self.used = []              # 本房第二次使用后不再回收的卡
        self.discarded = []
        self.destroyed = []
        self.returned = 0           # 本房已随机放回牌堆的次数
        self.card_uses = {}         # uid -> 本房使用次数
        self.selected = 1           # 默认选中中间手牌
        self.work_used = 0.0
        self.work_regen = self.run.work_regen
        self.quality_penalty = 0.0
        self.quality_drain = 0.0
        self.crash_t = 0.0
        self.crash_tick_t = 0.0
        self.crash_warned = False
        self.redundancy_t = 0.0
        self.compress_t = 0.0
        self.compress_up = False
        # 四大卡牌构筑流派运行时状态（断链回收 / 超频写入 / 画质压榨 / 契约控场）
        self.overclock_stacks = 0
        self.overclock_t = 0.0
        self._crit_rng = type(self.run.rng)(int(self.run.seed) * 10007 + 31337)
        self.battle_crit_count = 0
        self.battle_max_hit = 0.0
        self.multicast_t = 0.0
        self.multicast_ratio = 0.55
        self.cascade_echo_t = 0.0
        self.cascade_echo_dmg = 26.0
        self.cascade_echo_work = 0.8
        self.gc_next_discount = 0
        self.bitcrush_t = 0.0
        self.bitcrush_bonus = 0.25
        self.bitcrush_q_pen = 0.0
        self.shield_thorns = 0.0
        self.timestop_crit_bonus = 0.0
        self.regen_speed_mult = 1.0
        self.deepseek_t = 5.0
        self.deepseek_ready = False
        self.deepseek_killed = set()
        self.deepseek_action = None
        self.deepseek_action_ready = False
        self.deepseek_charge_seq = 0
        self.deepseek_last_strike = None
        self.deepseek_last_strike_info = None
        self.deepseek_whale_x = None
        self.deepseek_whale_y = None
        self.deepseek_whale_vx = 0.0
        self.deepseek_whale_vy = 0.0
        self.deepseek_whale_side = 1
        self.deepseek_whale_phase = 0.0
        self.deepseek_whale_charging = False
        self.deepseek_whale_target = None
        self.recharge_t = 0.0
        self.recharge_mult = 4.0
        self.player_shield = 0.0
        self.player_shield_t = 0.0
        self.regen_t = 0.0
        self.regen_rate = 0.0
        self.regen_tick = 0.0
        self.timestop_t = 0.0
        self.timestop_boss_cutoff = 1.5
        self.area_zones = []
        self.delayed_blasts = []
        self.slow_t = 0.0
        self.erase_streak = 0
        self.streak_t = 0.0
        self.cascade_marks = set()
        self.extra_gc = False
        self.gc_dirty = False
        self.gc_cascade_count = 0
        self._resolving = False
        self._defer_clear = 0
        self._objective_core_total = 0
        self._marked_debt_pending = {}
        self._marked_surviving_pending = {}
        self.necro_bomb_used = False
        self.dead_code_used = False
        self.exception_used = False
        self.write_cd = 0.0
        self.hp = run.hp
        self.max_hp = run.max_hp
        self.speed = wf(run.speed)
        self.iframe = 0.0
        self.dash_cd = 0.0
        self.dash_t = 0.0
        self.focus = 3.2
        self.focus_max = 3.2
        self.plan = False
        self.hurt_flash = 0.0
        self.ref_revive_flash = 0.0
        self.allow_ref_revive = False
        self.merge_work_cap_bonus = 0
        self.merge_write_bonus = 0.0
        self.active_merge_tags = []
        self.spawn_flash = 1.0
        self.alias_pool = None
        self.banner = self.room.get("intro", "")
        self.banner_t = 2.6
        self.toast_msg = self.room.get("hint", "")
        self.toast_t = 999.0 if self.room.get("tutorial") else 5.0
        self.phase_text = ""
        self.stats = {"dmg": 0.0, "cuts": 0, "gc": 0, "cards": 0, "links": 0}
        self.start_damage = (run.last_room or {}).get("damage", 0.0)
        self.start_dead = len(run.deck.grid.dead)
        self.hp_spent = 0.0
        self.wave_t = 6.0
        self.wave_left = 0
        self.plugin_begin_battle()
        self.build_room()
        self._validate_and_count_objective()
        self.shuffle_room()
        self._apply_pending_merge_buffs()

    def _apply_pending_merge_buffs(self):
        """消费 RunState.pending_merge_buffs（来自地图 MERGE 效应池与合并冲突）。"""
        pending = getattr(self.run, "pending_merge_buffs", None)
        if not isinstance(pending, list) or not pending:
            return
        items = list(pending)
        pending.clear()
        tags = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            role = entry.get("role", "buff")
            name = entry.get("name") or ("合并冲突" if role == "conflict" else "合并效应")
            if entry.get("shield"):
                sh = float(entry["shield"])
                self.player_shield = float(self.player_shield) + sh
                self.player_shield_t = max(float(self.player_shield_t), 45.0)
                tags.append("%s +%d 护盾" % (name, int(round(sh))))
            if entry.get("work_cap_bonus"):
                wb = int(entry["work_cap_bonus"])
                self.merge_work_cap_bonus += wb
                tags.append("%s WORK+%d" % (name, wb))
            if entry.get("extra_draw"):
                ed = int(entry["extra_draw"])
                self.hand_limit = min(Hand.LIMIT, int(getattr(self, "hand_limit", 3)) + ed)
                while len(self.hand.slots) < self.hand_limit:
                    self.hand.slots.append(None)
                for _ in range(ed):
                    self.draw_one(initial=True)
                tags.append("多抽 +%d 牌" % ed)
            if entry.get("write_bonus"):
                wr = float(entry["write_bonus"])
                self.merge_write_bonus += wr
                tags.append("%s WRITE+%d" % (name, int(round(wr))))
            if entry.get("speed_bonus"):
                sp = float(entry["speed_bonus"])
                self.speed += wf(sp)
                tags.append("移速+%d" % int(round(sp)))
            if entry.get("start_work_used"):
                sw = float(entry["start_work_used"])
                cap = float(self.work_cap())
                self.work_used = min(cap, float(self.work_used) + sw)
                tags.append("冲突: %s（开局占 %d WORK）" % (name, int(round(sw))))
        self.active_merge_tags = tags
        if tags and not self.room.get("tutorial"):
            self.toast("MERGE 生效：" + " · ".join(tags), 3.4)

    # ================================================================ 构建

    # ---------------------------------------------------------- 裂纹（Claude）
    def fracture_hit(self, n):
        """WRITE 命中叠裂纹；三层崩解：拆屏障/护盾 + 3 秒易伤。"""
        if self.run.girl_id != "claude" or n is None:
            return
        if not n.alive or n.kind == "ROOT" or n.data.get("boss") == "gc":
            return
        if n.data.get("barrier") is False and n.data.get("barrier_used") is None:
            pass
        lv = int(n.data.get("fracture", 0)) + 1
        n.data["fracture"] = min(lv, 3)
        if lv < 3:
            return
        if getattr(self, "fracture_used", 0) >= 2:
            return
        self.fracture_used = getattr(self, "fracture_used", 0) + 1
        n.data["barrier"] = False
        n.data["barrier_used"] = True
        n.data["shield_t"] = 0.0
        n.data["vuln_t"] = 3.0
        self.toast("裂纹崩解：" + n.name + " 的结构断了", 1.4)

    def tick_fracture(self, dt):
        for n in self.graph.nodes:
            if n.data.get("vuln_t", 0) > 0:
                n.data["vuln_t"] = max(0.0, n.data["vuln_t"] - dt)

    def _init_boss_phase1_mark(self, n, spec):
        """把关卡里的 marked 敌人补成 P1 被标记敌人状态接口。"""
        if not n.data.get("marked"):
            return
        n.data.setdefault("mark_source", "custom_level")
        n.data.setdefault("clean", False)
        n.data.setdefault("visited", True)
        n.data.setdefault("origin_node_id", str(spec.get("id") or n.name))
        n.data.setdefault("debt_type", None)
        n.data.setdefault("echo_candidate", True)

    def _vary_formal_specs(self, specs, wave_index=0):
        """正式普通关卡（l1_/l2_）：在不破坏引用骨架与机制怪的前提下，增大每场随机度：
        - 50% 概率水平镜像阵型 + 安全坐标微扰；
        - 按危险度分池高概率随机替换普通/中阶敌种（绝不污染入门前两关）。
        """
        room = self.room or {}
        code = str(room.get("code") or "")
        if (not code.startswith(("l1_", "l2_"))
                or room.get("boss") or room.get("tutorial")
                or room.get("special_mode")):
            return specs
        danger = max(1, int(room.get("danger", 1)))
        obj = getattr(self, "objective", None) or {}
        core_targets = obj.get("core_targets") or []
        rng = random.Random("%s:%s:w%d" % (
            getattr(self.run, "seed", 0), code, int(wave_index)))
        mirror_x = (rng.random() < 0.50)
        if danger <= 2:
            # 前段入门关：绝不偷偷刷出没见过的功能/高难怪（ALLOCATOR/QUANTIZER/MARKSMAN/SHORT）
            light_pool = ("MINION", "RUNNER")
            mid_pool = ("PYLON", "WARD")
        elif danger <= 4:
            light_pool = ("MINION", "RUNNER", "SHORT")
            mid_pool = ("PYLON", "MARKSMAN", "WARD", "ALLOCATOR")
        else:
            light_pool = ("MINION", "RUNNER", "SHORT", "BRUTE")
            mid_pool = ("PYLON", "MARKSMAN", "WARD", "ALLOCATOR", "QUANTIZER")
        out = []
        for idx, raw in enumerate(specs):
            spec = dict(raw)
            kind = spec.get("kind")
            # 阵型随机化：非 ROOT 节点按种子镜像 + 安全坐标微扰（保持可读距离与边界安全）
            pos = spec.get("p")
            if kind != "ROOT" and isinstance(pos, (list, tuple)) and len(pos) >= 2:
                px = float(pos[0])
                py = float(pos[1])
                if mirror_x:
                    px = 1.0 - px
                px = clamp(px + rng.uniform(-0.055, 0.055), 0.14, 0.86)
                py = clamp(py + rng.uniform(-0.045, 0.045), 0.18, 0.72)
                spec["p"] = [round(px, 4), round(py, 4)]
            # 保留 ROOT、核心、梁文峰标记怪及所有结构/机制怪（GATE/CYCLER/AD/LOH/SPLITTER/BRUTE/SHORT）
            if (kind in ("ROOT", "GATE", "CYCLER", "AD_SERVER", "AD_LOADER",
                         "POPUP", "LOH", "SPLITTER", "BRUTE", "SHORT")
                    or spec.get("marked") or spec.get("core")
                    or spec.get("boss")
                    or spec_is_core(spec, core_targets)):
                out.append(spec)
                continue
            pool = (light_pool if kind in light_pool
                    else (mid_pool if kind in mid_pool else None))
            if pool is not None and rng.random() < 0.72:
                choices = [k for k in pool if k != kind]
                if choices:
                    new_kind = rng.choice(choices)
                    old_default = float(DEFAULT_HP.get(kind, 40) or 40)
                    new_default = float(DEFAULT_HP.get(new_kind, 40) or 40)
                    if spec.get("hp") is not None and old_default > 0:
                        spec["hp"] = int(round(float(spec["hp"]) * (new_default / old_default)))
                    else:
                        spec["hp"] = int(round(new_default))
                    spec["kind"] = new_kind
                    spec["name"] = "%s.%02d" % (new_kind, idx + 1)
            out.append(spec)
        # 为正式普通关（第 1 波）动态补充 1~2 名「梁文峰标记」敌人：
        # 这样每局的标记对象不固定且数量充足，若玩家用伤害打死（非断链回收）就会在梁文峰 P1 回归为债务回声！
        if wave_index == 0:
            marked_n = sum(1 for sp in out if sp.get("marked"))
            if marked_n < 2:
                mark_cands = [
                    sp for sp in out
                    if not sp.get("marked") and not sp.get("core") and not sp.get("boss")
                    and sp.get("kind") not in ("ROOT", "SHORT", "POPUP", "LOH", "BOMB")
                ]
                if mark_cands:
                    pick_n = min(2 - marked_n, len(mark_cands))
                    for chosen in rng.sample(mark_cands, pick_n):
                        chosen["marked"] = True
                        chosen["mark_source"] = "boss_scan"
                        chosen["echo_candidate"] = True
        return out

    def _augment_formal_room_variety(self, g, by_id):
        """中后段普通关追加确定性拓扑随机：随机游走援军 + 偶发交叉引用边，让每局站位与断链路线不同。"""
        room = self.room or {}
        code = str(room.get("code") or "")
        if (not code.startswith(("l1_", "l2_"))
                or room.get("boss") or room.get("tutorial")
                or room.get("special_mode")):
            return
        danger = max(1, int(room.get("danger", 1)))
        if danger < 3:
            return
        rng = random.Random("aug:%s:%s" % (getattr(self.run, "seed", 0), code))
        mode = str((self.objective or {}).get("mode") or "ANNIHILATE").upper()
        root = by_id.get("scope") or next((n for n in g.nodes if n.kind == "ROOT"), None)
        # 1. 非核心歼灭/限时关：45% 概率追加 1 名随机侧翼游击兵（连到 ROOT 形成新断链目标）
        if mode in ("ANNIHILATE", "TIMED_CLEAR") and root is not None and rng.random() < 0.45:
            extra_kind = rng.choice(("MINION", "RUNNER") if danger <= 3 else ("MINION", "RUNNER", "SHORT"))
            ex_hp = float(round(float(DEFAULT_HP.get(extra_kind, 38)) * self.enemy_hp_scale()))
            en = Node(extra_kind, 0, 0, "%s.VAR" % extra_kind, hp=ex_hp)
            en.r = ws(18 if extra_kind == "SHORT" else (20 if extra_kind == "RUNNER" else 24))
            if extra_kind == "SHORT":
                en.immortal = True
                en.collectible = False
            en.x = PLAY.x + rng.uniform(0.16, 0.84) * PLAY.w
            en.y = PLAY.y + rng.uniform(0.24, 0.62) * PLAY.h
            en.timers["atk"] = self.run.rng.uniform(2.0, 3.4)
            en.timers["special"] = self.run.rng.uniform(2.4, 5.2)
            en.timers["phase"] = 0.0
            en.data["barrier_used"] = False
            en.born_anim = 0.45
            self._init_enemy_data(en)
            g.add_node(en)
            if extra_kind != "SHORT":
                g.add_edge(root, en, STRONG, unique=False)
        # 2. 45% 概率在两名普通非机制敌怪间追加 1 条随机支持边（增强剪链级联变化，不碰 GATE/LOH/AD）
        candidates = [
            n for n in g.hostiles()
            if n.alive and n.kind in ("MINION", "RUNNER", "PYLON", "WARD", "MARKSMAN", "ALLOCATOR")
            and not n.data.get("marked")
        ]
        if len(candidates) >= 2 and rng.random() < 0.45:
            a, b_node = rng.sample(candidates, 2)
            if not g.between(a, b_node):
                edge_kind = STRONG if rng.random() < 0.55 else WEAK
                g.add_edge(a, b_node, edge_kind, unique=True)

    def build_room(self):
        if (self.room or {}).get("id") == "final_boss_p1_mark":
            self.build_final_room()
            return
        self.fracture_used = 0
        g = self.graph
        specs = self._vary_formal_specs(encounter_nodes(self.room), wave_index=0)
        by_id = {}
        for spec in specs:
            kind = spec["kind"]
            n = Node(kind, 0, 0, spec.get("name") or kind)
            hp = spec.get("hp")
            base_hp = float(hp if hp is not None else
                            DEFAULT_HP.get(kind, 40))
            if (kind not in ("ROOT", "POPUP", "GC_CORE", "REFSTORM",
                             "AUDITOR", "KERNEL", "TWIN_A", "TWIN_B", "TWIN_SYNC",
                             "CAPTCHA_BOSS", "GROK_BOSS")
                    and not spec.get("boss")):
                base_hp = float(round(base_hp * self.enemy_hp_scale()))
            elif (kind in ("GC_CORE", "REFSTORM", "AUDITOR", "KERNEL",
                           "TWIN_A", "TWIN_B", "CAPTCHA_BOSS", "GROK_BOSS")
                  or spec.get("boss")):
                base_hp = float(round(base_hp * self.boss_hp_scale()))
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
            elif kind == "GC_CORE":
                n.r = ws(40)
                n.data["boss"] = n.data.get("boss", "gc")
                # Boss 是强敌：可以被伤害击杀，但不能被一次 CUT 触发 GC 直接抹掉。
                n.collectible = False
                n.immortal = True
            elif kind == "REFSTORM":
                n.r = ws(40)
                n.data["boss"] = "refstorm"
                n.collectible = False
                n.immortal = True
                n.hostile = True
                n.targetable = True
            elif kind == "CAPTCHA_BOSS":
                n.r = ws(44)
                n.data["boss"] = "captcha_vault"
                n.collectible = False
                n.immortal = True
                n.hostile = True
                n.targetable = True
            elif kind == "GROK_BOSS":
                n.r = ws(36)
                n.data["boss"] = "grok_rival"
                n.collectible = False
                n.immortal = True
                n.hostile = True
                n.targetable = True
            elif kind == "PYLON":
                n.r = ws(24)
            elif kind == "RUNNER":
                n.r = ws(20)
            elif kind == "BRUTE":
                n.r = ws(34)
            elif kind == "MARKSMAN":
                n.r = ws(24)
            elif kind == "SHORT":
                n.r = ws(18)
                # 短路者没有引用边，只能伤害击杀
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
                # 弹窗由 ad_close 或伤害关闭，不参与 refcount/GC。
                n.immortal = True
                n.collectible = False
            elif kind in APP_ENEMY_RADIUS:
                n.r = ws(APP_ENEMY_RADIUS[kind])
            else:
                n.r = ws(24) if n.max_hp < 100 else ws(28)
            n.x = PLAY.x + spec["p"][0] * PLAY.w
            n.y = PLAY.y + spec["p"][1] * PLAY.h
            n.spawn_t = 0.0
            n.timers["atk"] = self.run.rng.uniform(1.8, 3.0)
            n.timers["special"] = self.run.rng.uniform(2.0, 5.0)
            n.timers["phase"] = 0.0
            n.data["barrier_used"] = False
            n.born_anim = 0.45
            self._init_enemy_data(n)
            if spec.get("special_emitter"):
                n.hostile = False
                n.targetable = False
                n.immortal = True
                n.collectible = False
                n.r = ws(22)
                n.data["special_emitter"] = True
            by_id[spec["id"]] = n
            g.add_node(n)
        # 玩家是一个真实节点（LINK 的起点、WRITE 的源）
        self.player_node = Node("PLAYER", PLAY.centerx, PLAY.bottom - ws(120),
                                self.run.girl["name"], hp=self.hp, r=PLAYER_R)
        self.player_node.immortal = True
        self.player_node.collectible = False
        self.player_node.hostile = False
        self.player_node.targetable = True
        g.add_node(self.player_node)
        g.player = self.player_node
        # 边：允许重复，R04 的“两把锁”需要两条根引用
        for a, b, kind in encounter_edges(self.room):
            if a in by_id and b in by_id:
                g.add_edge(by_id[a], by_id[b], kind, unique=False)
        # SHORT 是无引用敌人；即使旧关卡/编辑器残留了边，也不允许带入战斗。
        for e in list(g.edges):
            if e.src.kind == "SHORT" or e.dst.kind == "SHORT":
                g.remove_edge(e)
        g.time = 0.0
        self.by_id = by_id
        self.root = by_id.get("scope") or next(
            (n for n in g.nodes if n.kind == "ROOT"), None)
        self._mark_gate_locks()
        self._augment_formal_room_variety(g, by_id)
        self.init_deepseek_whale()
        self.init_contract()
        self.init_refstorm_bosses()
        self.twin_cat_init()
        self.init_captcha_bosses()
        self.init_grok_bosses()
        self.init_room_mutator()

    def shuffle_room(self):
        self.pile = self.run.deck.room_pile(self.run.rng)
        self.hand = Hand(self.hand_limit)
        self.used = []
        self.discarded = []
        self.returned = 0
        self.card_uses = {}
        self.selected = 1
        tut = self.room.get("tut")
        if tut:
            # 教程不靠抽牌运气：把这一课需要的卡直接塞进起手
            need = {
                "cut": ["CUT"],
                "weak": ["WEAK", "CUT", "CUT"],
                "link": ["LINK", "CUT", "CUT"],
                "cast": ["TRUNC", "CUT"],
            }.get(tut, ["CUT"])
            for key in need:
                # 直接造一张临时卡；它不属于牌组，用完即消失
                self.hand.add(Card(key))
            while self.hand.total() < self.hand_limit:
                if self.draw_one(initial=True) is None:
                    break
        else:
            for _ in range(self.hand_limit):
                self.draw_one(initial=True)
        self.normalize_selection()
        self.aim_selected()
        self.bus.emit(events.BATTLE_DECK_ONLINE, player=self.player_node)
        self.plugin_hook("BATTLE_DECK_ONLINE", {})

    # ================================================================ 手牌顺序

    def hand_order(self):
        """返回 [选中, 下一张, 上一张]；底部 UI 以选中牌为中心。"""
        n = len(self.hand.slots)
        if n <= 0:
            return []
        if n == 1:
            return [(0, self.hand.slots[0])]
        idxs = [self.selected % n]
        if n == 2:
            idxs.append((self.selected + 1) % n)
        else:
            idxs.extend(((self.selected + 1) % n, (self.selected - 1) % n))
        return [(idx, self.hand.slots[idx]) for idx in idxs]

    def normalize_selection(self):
        if not self.hand.slots:
            return
        if not 0 <= self.selected < len(self.hand.slots):
            self.selected = min(1, len(self.hand.slots) - 1)
        if self.hand.slots[self.selected] is not None:
            if not self.slot_blocked(self.selected):
                return
        n = len(self.hand.slots)
        for step in range(n):
            idx = (self.selected + step) % n
            if (self.hand.slots[idx] is not None
                    and not self.slot_blocked(idx)):
                self.selected = idx
                return
        self.selected = min(1, max(0, n - 1))

    def aim_selected(self):
        """中间牌始终保持选中并处于可瞄准状态。"""
        if not self.hand.slots:
            self.aim = None
            return None
        if not 0 <= self.selected < len(self.hand.slots):
            self.selected = min(1, len(self.hand.slots) - 1)
        card = self.hand.slots[self.selected]
        if card is None or self.slot_blocked(self.selected):
            self.normalize_selection()
            card = self.hand.slots[self.selected]
        if card is None or self.slot_blocked(self.selected):
            self.aim = None
            return None
        self.aim = {"card": card, "where": ("slot", self.selected),
                    "stage": 0, "src": None}
        return card

    # ================================================================ 查询

    @property
    def deck(self):
        return self.run.deck

    def node_at(self, x, y, pad=None):
        return self.graph.pick_at(x, y, ws(8) if pad is None else pad)

    def edge_at(self, x, y, tol=None):
        return self.graph.edge_at(x, y, ws(13) if tol is None else tol)

    def quality(self):
        cap = self.work_cap() if hasattr(self, "work_cap") else None
        q = (self.run.quality(max(0.0, float(self.work_used)), work_cap=cap)
             - self.quality_drain
             - self.quality_penalty
             - float(getattr(self, "bitcrush_q_pen", 0.0) or 0.0)
             - float(getattr(self, "_mutator_q_pen", 0.0) or 0.0))
        if getattr(self, "twin_praise_t", 0.0) > 0.0:
            pen = float(getattr(self, "twin_praise_penalty", 0.0) or 0.0)
            q -= pen if pen > 0.0 else 20.0
        if getattr(self, "redundancy_t", 0) > 0:
            q = max(q, 50.0)
        return clamp(q, 0.0, 100.0)

    def quality_band(self):
        q = self.quality()
        return 0 if q >= 75 else (1 if q >= 50 else (2 if q >= 25 else 3))

    def atk_scale(self):
        """角色当前面板攻击相对初始攻击的倍率（0 成长严格 1.00×）。"""
        if hasattr(self.run, "atk_scale"):
            return float(self.run.atk_scale(session=getattr(self, "plugin_session", None)))
        return 1.0

    def protocol_amp(self):
        """协议增幅（替代旧“肉鸽火力”）：由局内进度与 ++ 强化牌驱动，0 进度严格 1.00×。"""
        if hasattr(self.run, "protocol_amp"):
            return float(self.run.protocol_amp())
        return 1.0

    def battle_crit_rate(self, bonus=0.0):
        """战斗内实时暴击率（角色面板 + 战后/商店/事件 + 插件 + 每层超频 +4% + 技能固有）。"""
        base = (self.run.effective_crit_rate_raw(session=getattr(self, "plugin_session", None))
                if hasattr(self.run, "effective_crit_rate_raw") else 0.14)
        oc = int(getattr(self, "overclock_stacks", 0) or 0)
        return max(0.0, float(base) + oc * 0.04 + float(bonus or 0.0))

    def battle_crit_dmg(self, bonus=0.0, raw_crit_rate=None):
        """战斗内实时暴击伤害倍率（含暴击率 >100% 溢出 1:1 转暴伤 + 降质冲击 +25%/40%）。"""
        base = (self.run.effective_crit_dmg(session=getattr(self, "plugin_session", None))
                if hasattr(self.run, "effective_crit_dmg") else 1.65)
        extra = float(bonus or 0.0)
        if float(getattr(self, "bitcrush_t", 0.0) or 0.0) > 0.0:
            extra += 0.40 if float(getattr(self, "bitcrush_bonus", 0.25) or 0.25) >= 0.30 else 0.25
        if raw_crit_rate is not None and raw_crit_rate > 1.0:
            # 战中超频/技能把暴击率推过 100% 的额外部分也 1:1 转为暴伤
            run_overflow = max(0.0, (self.run.effective_crit_rate_raw(
                session=getattr(self, "plugin_session", None)) - 1.0)
                if hasattr(self.run, "effective_crit_rate_raw") else 0.0)
            extra += max(0.0, (raw_crit_rate - 1.0) - run_overflow)
        return max(1.10, float(base) + extra)

    def rogue_write_mult(self):
        """兼容接口：返回统一面板攻击倍率 × 协议增幅（0 进度严格 1.00×）。"""
        return min(5.5, self.atk_scale() * self.protocol_amp())

    def rogue_card_mult(self):
        """兼容接口：返回统一卡牌伤害乘区（面板 ATK 倍率 × 协议增幅，0 进度严格 1.00×）。"""
        return min(6.5, self.atk_scale() * self.protocol_amp())

    def boss_hp_scale(self):
        """真实远征推进时大幅抬升 Boss 血量，匹配 15 级成长火力与后期高上限构筑；0 进度单测房严格 1.0×。"""
        rooms = max(0, int(getattr(self.run, "rooms_cleared", 0) or 0))
        bosses = max(0, int(getattr(self.run, "bosses_cleared", 0) or 0))
        if rooms == 0 and bosses == 0:
            return 1.0
        return min(36.0, 2.05 * (1.0 + 0.28 * rooms) * (1.0 + 0.85 * bosses))

    def boss_damage_scale(self):
        """真实远征推进时抬升 Boss 伤害压迫感（上限 1.65×）；0 进度单测房严格 1.0×。"""
        rooms = max(0, int(getattr(self.run, "rooms_cleared", 0) or 0))
        bosses = max(0, int(getattr(self.run, "bosses_cleared", 0) or 0))
        if rooms == 0 and bosses == 0:
            return 1.0
        return min(1.65, 1.0 + 0.018 * rooms + 0.08 * bosses)

    def damage_mult(self):
        q = self.quality()
        m = 1.0 + self.deck.quality_bonus(q)
        if self.compress_t > 0:
            m += 0.45 if self.compress_up else 0.35
        per = 0.05 if self.run.has("cascade_bonus") else 0.04
        m += min(0.40, self.erase_streak * per)
        return min(4.0, m)

    def toast(self, msg, t=2.4):
        self.toast_msg = msg
        self.toast_t = t

    def nope(self, msg):
        self.toast(msg)
        self.bus.emit(events.BATTLE_NOTICE, player=self.player_node, msg=msg)

    # ================================================================ 抽牌

    def draw_one(self, initial=False):
        """从牌堆顶抽 1 张；牌堆空或手牌满时什么也不做。"""
        if self.hand.free_slots() <= 0 or \
                self.hand.total() >= getattr(self, "hand_limit", Hand.LIMIT):
            return None
        # 最终 Boss 发放的应急单剪优先补进空槽，不能被普通抽牌挤掉。
        twin_take = getattr(self, "twin_take_pending_cut", None)
        if callable(twin_take):
            token = twin_take()
            if token is not None:
                return token
        take_token = getattr(self, "final_take_pending_cut", None)
        if callable(take_token):
            token = take_token()
            if token is not None:
                return token
        # 坏死格上的卡不能抽出来，本房暂时放在一边
        while self.pile and self.pile[-1].anchor and \
                self.deck.grid.card_corroded(self.pile[-1]):
            self.used.append(self.pile.pop())
        if not self.pile:
            return None
        card = self.pile.pop()
        where = self.hand.add(card)
        if where is None:
            self.pile.append(card)
            return None
        self.bus.emit(events.BATTLE_DRAW, player=self.player_node, card=card)
        return card

    def recycle_after_use(self, card):
        """每张牌按 CARD_USES 的单场次数回收；DeepSeek 无额外复用。"""
        uses = self.card_uses.get(card.uid, 0) + 1
        self.card_uses[card.uid] = uses
        max_uses = self.plugin_card_max_uses(card)
        if card in self.deck.cards and uses < max_uses:
            if self.run.has_rule("reg"):
                self.pile.append(card)      # 回收置顶
            else:
                self.pile.insert(self.run.rng.randint(0, len(self.pile)), card)
            self.returned += 1
            left = max_uses - uses
            self.toast(f"{getattr(card, 'name', '卡牌')} 还可使用 {left} 次", 1.2)
            return "returned"
        self.used.append(card)
        return "retired"

    # ================================================================ 输入

    def update(self, dt, inp):
        self.plugin_reset_frame()
        self.mouse = inp.get("mouse", self.mouse)
        if self.state == "intro":
            self.intro_t -= dt
            if self.intro_t <= 0:
                self.state = "playing"
            return
        if self.state == "clear":
            self.end_t -= dt
            if self.end_t <= 0 and not self.finished:
                self.finalize(True)
            return
        if self.state == "dead":
            self.end_t -= dt
            if self.end_t <= 0 and not self.finished:
                self.finalize(False)
            return
        if self.state != "playing":
            return
        # 应急单剪等待队列：只要手牌槽空出就补进手牌，不依赖下一次抽牌。
        take_pending = getattr(self, "final_take_pending_cut", None)
        if callable(take_pending):
            take_pending()
        if self.clock.hitstop > 0:
            self.clock.hitstop = max(0.0, self.clock.hitstop - dt)
            return

        self.plan = bool(inp.get("plan")) and self.focus > 0
        if self.plan:
            self.focus = max(0.0, self.focus - dt * 1.4)
        else:
            self.focus = min(self.focus_max, self.focus + dt * 0.45)
        wdt = dt * (0.35 if self.plan else 1.0) * self.clock.time_scale()
        self._defer_clear += 1
        try:
            self.time += wdt
            self.plugin_tick(wdt)
            self.tick_fracture(wdt)
            self.update_player(wdt, inp)
            self.update_deepseek_whale(wdt)
            self.update_work(wdt)
            self.update_status(wdt)
            if self.state == "playing":
                self.update_enemies(wdt)
            if self.state == "playing":
                self.final_update(wdt)
            if self.state == "playing":
                self.twin_update(wdt)
            if self.state == "playing":
                self.captcha_update(wdt)
            if self.state == "playing":
                self.grok_update(wdt)
            if self.state == "playing":
                self.update_contract(wdt)
            self.cleanup_split_debris()
            if self.state == "playing" and self.timestop_t <= 0:
                self.update_waves(wdt)
                self.update_extra_wave(wdt)
                self.update_projectiles(wdt)
            if self.state == "playing":
                self.update_aliases(dt)
            if self.state == "playing":
                self.update_pending(wdt)
            if self.state == "playing":
                self.update_zones(wdt)
            if self.state == "playing":
                self.update_delayed(wdt)
            if self.state == "playing":
                self.update_allies(wdt)
            if self.state == "playing":
                self.update_room_mutator(wdt)
            self.update_cascade(dt)
            if self.state == "playing":
                self.update_quality(wdt)
            if self.state == "playing":
                self.resolve_gc()
        finally:
            self._defer_clear = max(0, self._defer_clear - 1)
        self.check_clear()

    def finalize(self, cleared):
        if cleared:
            self._commit_marked_debts()
        self.plugin_end_battle()
        q = self.quality()
        damage = (self.run.last_room or {}).get("damage", 0.0)
        new_dead = max(0, len(self.deck.grid.dead) - self.start_dead)
        res = self.run.complete_room(cleared, q, damage, new_dead, self.time,
                                     hp_spent=self.hp_spent)
        res = dict(res or {})
        res["objective_mode"] = self.objective["mode"]
        res["hp_spent"] = float(self.hp_spent)
        res["time_limit_s"] = self.objective.get("time_limit_s")
        res["core_targets"] = list(self.objective.get("core_targets") or [])
        res["ending"] = self.ending
        res["timed_out"] = bool(self.ending == "timeout")
        res["objective_state"] = self.objective_state
        self.result = res
        self.finished = True
        if cleared:
            self.state = "clear"
        else:
            self.state = "dead"

    def _validate_and_count_objective(self):
        """加载期校验核心目标可解析，并统计初始核心数量。"""
        validate_battle_objective(
            self.objective, self.graph.nodes, self.extra_waves)
        if self.objective.get("mode") in CORE_MODES:
            targets = self.objective.get("core_targets") or []
            live = sum(
                1 for n in self.graph.nodes
                if n.alive and n.hostile
                and node_is_core(n.kind, n.data, n.name, targets)
            )
            pending = sum(
                1 for wave in self.extra_waves
                for spec in (wave.get("nodes") or ())
                if spec_is_core(spec, targets)
            )
            self._objective_core_total = live + pending
        else:
            self._objective_core_total = 0

    def is_core_node(self, n):
        """判断当前战场上的节点是否属于本场核心目标（供判定与 UI 复用）。"""
        if n is None or not n.alive or not n.hostile:
            return False
        if self.objective.get("mode") not in CORE_MODES:
            return False
        targets = self.objective.get("core_targets") or []
        return node_is_core(n.kind, n.data, n.name, targets)

    @property
    def objective_state(self):
        """供 UI 只读消费的战斗目标状态快照。"""
        return build_objective_state(self)

    def objective_live_core_count(self):
        """当前战场上仍存活的核心节点数（不含未刷出的 extra_waves）。"""
        targets = self.objective.get("core_targets") or []
        if not targets:
            return 0
        return sum(
            1 for n in self.graph.nodes
            if n.alive and n.hostile and node_is_core(
                n.kind, n.data, n.name, targets)
        )

    def objective_core_alive(self):
        """核心模式：当前战场或尚未刷出的 extra_wave 中是否仍有目标。"""
        if self.objective_live_core_count() > 0:
            return True
        targets = self.objective.get("core_targets") or []
        for wave in self.extra_waves:
            for spec in wave.get("nodes") or []:
                if spec_is_core(spec, targets):
                    return True
        return False

    def _halt_residual_combat(self, contract_state=None):
        """胜负已定时立即停止后续刷新、弹幕、延迟伤害与活跃服务条款。"""
        self.extra_waves.clear()
        self.wave_wait = 0.0
        self.wave_left = 0
        self.projectiles.clear()
        self.pending_cuts.clear()
        self.pending_explosions.clear()
        self.area_zones.clear()
        self.delayed_blasts.clear()
        self.final_hazards.clear()
        if (contract_state is not None
                and getattr(self, "contract", None) is not None
                and self.contract.get("active")):
            self._end_contract(contract_state)

    def objective_win(self):
        """满足 objective 的统一胜利入口（兼容旧 check_clear 的副作用）。"""
        if self.state in ("clear", "dead"):
            return
        self.state = "clear"
        self.ending = "clear"
        self.end_t = 1.8
        self.aim = None
        # 核心破坏等模式胜利时，记录仍存活或未刷出的被标记敌人为跨战斗债务（#145）。
        self._capture_surviving_marked_debts()
        self._halt_residual_combat(contract_state="victory")
        self.bus.emit(events.BATTLE_ROOM_CLEAR, player=self.player_node)
        self.plugin_hook("BATTLE_ROOM_CLEAR", {"hit": True})

    def objective_fail(self, reason="timeout"):
        """超时失败：进入 dead 流程，由 App 统一扣 REF。/结局文案用 ending。"""
        if self.state in ("dead", "clear"):
            return
        self.state = "dead"
        self.ending = reason
        self.end_t = 1.6
        self.aim = None
        self._halt_residual_combat(contract_state=reason)

    def _battle_debt_id(self):
        map_state = getattr(self.run, "map", None)
        return str(getattr(map_state, "head", None)
                   or (self.room or {}).get("code") or "battle")

    def note_marked_damage_kill(self, n, source=None):
        """被标记敌人被伤害击杀时先记下，清场成功再写入跨战斗债务。"""
        if not n.data.get("marked"):
            return
        if source in ("gc", "full_gc", "cut"):
            n.data["clean"] = True
            n.data["debt_type"] = None
            return
        n.data["clean"] = False
        n.data["visited"] = True
        n.data["debt_type"] = "damage_killed"
        battle_id = self._battle_debt_id()
        level_node_id = str(n.data.get("_level_id") or n.uid)
        node_id = marked_enemy_debt_id(battle_id, level_node_id)
        from memory_run.content.level_schema import enemy_group
        self._marked_debt_pending[node_id] = (
            str(n.kind), enemy_group(n.kind) == "elite", battle_id)

    def _capture_surviving_marked_debts(self):
        """胜利时（如核心破坏提前结束），把仍存活或未刷出的标记敌人记为未清理债务。"""
        from memory_run.content.level_schema import enemy_group
        battle_id = self._battle_debt_id()
        for n in self.graph.nodes:
            if not n.alive or not n.hostile or not n.data.get("marked"):
                continue
            level_node_id = str(n.data.get("_level_id") or n.uid)
            node_id = marked_enemy_debt_id(battle_id, level_node_id)
            if node_id not in self._marked_debt_pending:
                self._marked_surviving_pending[node_id] = (
                    str(n.kind), enemy_group(n.kind) == "elite", battle_id)
        for wave in getattr(self, "extra_waves", ()) or ():
            for spec in wave.get("nodes") or ():
                if not isinstance(spec, dict) or not spec.get("marked"):
                    continue
                kind = str(spec.get("kind") or "")
                level_node_id = str(spec.get("id") or kind)
                node_id = marked_enemy_debt_id(battle_id, level_node_id)
                if node_id not in self._marked_debt_pending:
                    self._marked_surviving_pending[node_id] = (
                        kind, enemy_group(kind) == "elite", battle_id)

    def _commit_marked_debts(self):
        self._capture_surviving_marked_debts()
        for node_id, (kind, elite, battle_id) in self._marked_debt_pending.items():
            self.run.final_debt.record_damage_killed(
                node_id, kind, elite=elite, battle_id=battle_id)
        for node_id, (kind, elite, battle_id) in self._marked_surviving_pending.items():
            self.run.final_debt.record_unvisited(
                node_id, kind, elite=elite, battle_id=battle_id)
        self._marked_debt_pending.clear()
        self._marked_surviving_pending.clear()
