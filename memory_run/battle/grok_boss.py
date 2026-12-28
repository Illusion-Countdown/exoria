# -*- coding: utf-8 -*-
"""第二层二区人形竞争 Boss：毒舌刺头 · Grok（GROK_BOSS）。

核心玩法（紧扣世界观：毒舌桀骜的敌意原生 AI 竞争者）：
1. 浮游缓存供能：Grok 周围环绕 2–3 枚浮游缓存卫星（GROK_CACHE），每多 1 条强链使她获得 12% 减伤与更高射速。
2. 招牌机制「算力赌约」（每 10.5s / P2 9.0s 触发）：
   - Grok 抛出毒舌挑衅并开启 4.8s 赌约倒计时（确保场上至少 2 条浮游缓存强链）。
   - 玩家在 4.8s 内剪断 2 条她的浮游链 → 赢下赌约！Grok 触发【过热宕机】：眩晕 3.5s、5.0s 1.6× 易伤、返还玩家全部 WORK 并送 +2 层超频！
   - 放任倒计时结束 → Grok 发动「全功率嘴炮齐射」（三波扇形猩红飞刃）！
3. 50% HP 进入二阶段「X 形态超频」：维持 3 枚浮游缓存并加入清晰前摇（0.65s 猩红线）的高速斜切突进，可用 E 冲刺躲避。
"""
from dataclasses import dataclass

from .deps import *
from memory_run.content.card_defs import VERIFY_CUT_TOKEN_DEF

_GROK_TAUNTS = (
    "「就这数据结构水平？连强引用都要想半天！」",
    "「手速慢得像解释执行的脚本，接得住我的超频赌约吗？」",
    "「切，DeepSeek 换了壳子还是这么缩手缩脚！」",
    "「连 Gemini 那两只猫都打得手忙脚乱，还想见梁文峰？」",
    "「敢不敢 5 秒内剪断我的缓存链？输了就吃满全功率弹幕！」",
)


@dataclass
class GrokBossState:
    active: bool = False
    boss: object = None
    phase2: bool = False
    wager_active: bool = False
    wager_t: float = 0.0
    wager_max_t: float = 4.8
    wager_cd: float = 4.0
    wager_cuts: int = 0
    wager_need: int = 2
    overheat_t: float = 0.0
    dash_phase: str = ""   # "" | "windup" | "dash"
    dash_t: float = 0.0
    dash_cd: float = 5.5
    dash_tx: float = 0.0
    dash_ty: float = 0.0
    dash_hit_done: bool = False
    atk_t: float = 1.4
    orbit_ang: float = 0.0
    taunt_line: str = ""
    taunt_t: float = 0.0
    token_timer: float = 0.0


class GrokBossMixin:
    GROK_HP = 740.0
    GROK_OVERHEAT_S = 5.0
    GROK_OVERHEAT_MULT = 1.60

    def init_grok_bosses(self):
        self.grok_state = GrokBossState()
        for n in list(self.graph.nodes):
            if n.kind == "GROK_BOSS" or n.data.get("boss") == "grok_rival":
                self._init_grok_node(n)
                break

    def _init_grok_node(self, boss):
        st = self.grok_state
        st.active = True
        st.boss = boss
        st.phase2 = False
        st.wager_active = False
        st.wager_cd = 4.2
        st.overheat_t = 0.0
        st.dash_phase = ""
        st.dash_cd = 5.5
        st.atk_t = 1.4
        st.taunt_line = "「哟，转生来的？云桥可不收菜鸟，先接我一轮超频！」"
        st.taunt_t = 3.5
        boss.data["boss"] = "grok_rival"
        boss.immortal = True
        boss.collectible = False
        boss.hostile = True
        boss.targetable = True
        if self.root is not None and not self.graph.between(self.root, boss, STRONG):
            self.graph.add_edge(self.root, boss, STRONG, unique=False)
        self._grok_ensure_caches(2)

    def grok_caches(self):
        st = getattr(self, "grok_state", None)
        if st is None or st.boss is None:
            return []
        return [n for n in self.graph.nodes
                if n.alive and n.data.get("grok_cache")
                and n.data.get("grok_parent") == st.boss.uid]

    def _grok_cleanup_caches(self):
        for c in list(self.grok_caches()):
            self.graph.remove_node(c)

    def _grok_ensure_caches(self, target_n):
        st = self.grok_state
        boss = st.boss
        if boss is None or not boss.alive:
            return
        cur = self.grok_caches()
        while len(cur) < target_n:
            idx = len(cur)
            ang = st.orbit_ang + idx * math.tau / max(1, target_n)
            cx = clamp(boss.x + math.cos(ang) * ws(145), PLAY.x + ws(40), PLAY.right - ws(40))
            cy = clamp(boss.y + math.sin(ang) * ws(145), PLAY.y + ws(40), PLAY.bottom - ws(40))
            c = Node("GROK_CACHE", cx, cy, "X.CACHE.%02d" % (idx + 1),
                     hp=1.0, r=ws(17))
            c.hostile = False
            c.targetable = False
            c.immortal = True
            c.collectible = False
            c.data.update({"grok_cache": True, "grok_parent": boss.uid, "slot": idx})
            self.graph.add_node(c)
            e = self.graph.add_edge(c, boss, STRONG, unique=False)
            if e is not None:
                e.functional = True
                e.grok_cache_edge = True
            cur.append(c)

    def _grok_start_wager(self):
        st = self.grok_state
        boss = st.boss
        if boss is None or not boss.alive:
            return
        self._grok_ensure_caches(3 if st.phase2 else 2)
        st.wager_active = True
        st.wager_max_t = 4.8
        st.wager_t = st.wager_max_t
        st.wager_cuts = 0
        st.wager_need = 2
        st.token_timer = 0.0
        st.taunt_line = self.run.rng.choice(_GROK_TAUNTS)
        st.taunt_t = 4.5
        self.toast("【Grok 算力赌约】4.8s 内剪断 2 条浮游缓存链即可令她过热宕机！", 2.6)

    def _grok_win_wager(self):
        st = self.grok_state
        boss = st.boss
        st.wager_active = False
        st.overheat_t = self.GROK_OVERHEAT_S
        st.wager_cd = 9.5 if st.phase2 else 11.0
        st.dash_phase = ""
        if boss is not None and boss.alive:
            boss.stun = max(float(boss.stun), 3.5)
        self.work_used = 0.0
        if hasattr(self, "add_overclock"):
            self.add_overclock(2, dur=8.0)
        st.taunt_line = "「啧……！超频过热了，算你手快一次！」"
        st.taunt_t = 3.4
        self.toast("赌约大胜！Grok 过热宕机 3.5s（1.6× 易伤 + 全额返 WORK + 超频 +2）！", 2.8)
        self.bus.emit(events.BATTLE_BOSS_EXPOSED, node=boss)

    def _grok_fail_wager(self):
        st = self.grok_state
        boss = st.boss
        st.wager_active = False
        st.wager_cd = 8.5 if st.phase2 else 10.5
        st.taunt_line = "「哈哈太慢了！全功率猩红齐射，接好！」"
        st.taunt_t = 2.8
        self.toast("赌约超时！Grok 释放全功率猩红扇弹！", 2.0)
        if boss is not None and boss.alive:
            base = math.atan2(self.player_node.y - boss.y,
                              self.player_node.x - boss.x)
            for off in (-0.42, -0.28, -0.14, 0.0, 0.14, 0.28, 0.42):
                self.projectiles.append(Projectile(
                    boss.x, boss.y, math.cos(base + off) * wf(265),
                    math.sin(base + off) * wf(265), ws(7), 8.0, RED))
            self.bus.emit(events.BATTLE_BOSS_RING, node=boss)

    def _grok_maybe_grant_token(self, dt):
        st = self.grok_state
        if not st.wager_active:
            return
        has_cut = any(
            c is not None and (c.key in ("CUT", "SLICE", "SWEEP")
                               or getattr(c, "special_def", None) is VERIFY_CUT_TOKEN_DEF)
            for c in self.hand.slots
        )
        if has_cut:
            st.token_timer = 0.0
            return
        st.token_timer += dt
        if st.token_timer >= 2.0 and self.hand.free_slots() > 0:
            st.token_timer = 0.0
            tok = Card("CUT", special_def=VERIFY_CUT_TOKEN_DEF)
            if self.hand.add(tok) is not None:
                self.toast("派发临时牌【人工校验剪】（0 费，剪断 Grok 浮游链）", 1.6)

    def grok_damage_pre(self, n, dmg, source=None):
        st = getattr(self, "grok_state", None)
        if st is None or not st.active or n is not st.boss:
            return dmg
        if st.overheat_t > 0.0:
            return dmg * self.GROK_OVERHEAT_MULT
        layers = len(self.grok_caches())
        return dmg * max(0.55, 1.0 - 0.12 * layers)

    def grok_on_edge_cut(self, e):
        st = getattr(self, "grok_state", None)
        if st is None or not st.active:
            return
        if getattr(e, "grok_cache_edge", False):
            if e.src is not None and e.src.alive:
                self.graph.remove_node(e.src)
            if st.wager_active:
                st.wager_cuts += 1
                if st.wager_cuts >= st.wager_need:
                    self._grok_win_wager()
                else:
                    self.toast("赌约进度：已断 %d/%d 条浮游缓存链！" % (
                        st.wager_cuts, st.wager_need), 1.3)

    def grok_on_node_killed(self, n):
        st = getattr(self, "grok_state", None)
        if st is None or not st.active:
            return
        if n is st.boss:
            self._grok_cleanup_caches()
            st.active = False
            st.wager_active = False
            self.toast("Grok：「切……这次算你险胜，下次云桥见别哭！」", 2.8)

    def grok_update(self, dt):
        st = getattr(self, "grok_state", None)
        if st is None or not st.active:
            return
        boss = st.boss
        if boss is None or not boss.alive:
            st.active = False
            self._grok_cleanup_caches()
            return
        if st.taunt_t > 0.0:
            st.taunt_t = max(0.0, st.taunt_t - dt)
        if not st.phase2 and boss.hp <= boss.max_hp * 0.50:
            st.phase2 = True
            self._grok_ensure_caches(3)
            self.bus.emit(events.BATTLE_BOSS_PHASE, node=boss)
            st.taunt_line = "「行啊有点东西——那我开 X 形态全功率超频了！」"
            st.taunt_t = 3.2
            self.toast("Grok 进入二阶段【X 形态超频】：三卫星环绕 + 猩红斜切突进！", 2.4)

        if self.timestop_t > 0.0 and self.timestop_t > self.timestop_boss_cutoff:
            return

        # 卫星绕 Grok 旋转
        st.orbit_ang += dt * (1.85 if st.phase2 else 1.25)
        caches = self.grok_caches()
        for i, c in enumerate(caches):
            ang = st.orbit_ang + i * math.tau / max(1, len(caches))
            c.x = clamp(boss.x + math.cos(ang) * ws(140), PLAY.x + ws(32), PLAY.right - ws(32))
            c.y = clamp(boss.y + math.sin(ang) * ws(140), PLAY.y + ws(32), PLAY.bottom - ws(32))

        if st.overheat_t > 0.0:
            st.overheat_t = max(0.0, st.overheat_t - dt)
            if st.overheat_t <= 0.0:
                self._grok_ensure_caches(3 if st.phase2 else 2)
                self.toast("Grok 散热完毕，重新展开浮游缓存！", 1.6)
            return

        if boss.stun > 0.0:
            return

        # 二阶段高速斜切冲刺（前摇 0.65s，E 冲刺可躲）
        if st.dash_phase == "windup":
            st.dash_t -= dt
            if st.dash_t <= 0.0:
                st.dash_phase = "dash"
                st.dash_t = 0.24
                st.dash_hit_done = False
            return
        if st.dash_phase == "dash":
            st.dash_t -= dt
            dx, dy = st.dash_tx - boss.x, st.dash_ty - boss.y
            d = math.hypot(dx, dy)
            step = wf(1180.0) * dt
            if d > 1.0:
                boss.x = clamp(boss.x + dx / d * min(d, step), PLAY.x + ws(48), PLAY.right - ws(48))
                boss.y = clamp(boss.y + dy / d * min(d, step), PLAY.y + ws(48), PLAY.bottom - ws(48))
            if not st.dash_hit_done and vdist(boss.x, boss.y, self.player_node.x, self.player_node.y) <= boss.r + PLAYER_R + ws(18):
                st.dash_hit_done = True
                self.damage_player(11.0)
            if st.dash_t <= 0.0:
                st.dash_phase = ""
                st.dash_cd = 6.0 if st.phase2 else 8.0
            return

        # 游走机动：环绕中距压迫
        p = self.player_node
        ang_p = math.atan2(boss.y - p.y, boss.x - p.x) + dt * 0.65
        desired_r = ws(290)
        tx = clamp(p.x + math.cos(ang_p) * desired_r, PLAY.x + ws(80), PLAY.right - ws(80))
        ty = clamp(p.y + math.sin(ang_p) * desired_r, PLAY.y + ws(80), PLAY.bottom - ws(80))
        dx, dy = tx - boss.x, ty - boss.y
        d = math.hypot(dx, dy)
        if d > 4.0:
            spd = wf(175.0 if st.phase2 else 140.0)
            boss.x += dx / d * min(d, spd * dt)
            boss.y += dy / d * min(d, spd * dt)

        # 赌约周期
        if st.wager_active:
            st.wager_t = max(0.0, st.wager_t - dt)
            self._grok_maybe_grant_token(dt)
            if st.wager_t <= 0.0:
                self._grok_fail_wager()
                return
        else:
            st.wager_cd -= dt
            if st.wager_cd <= 0.0:
                self._grok_start_wager()
                return

        # 触发斜切冲刺
        if st.phase2 and not st.wager_active:
            st.dash_cd -= dt
            if st.dash_cd <= 0.0:
                st.dash_phase = "windup"
                st.dash_t = 0.65
                ang = math.atan2(p.y - boss.y, p.x - boss.x)
                st.dash_tx = clamp(p.x + math.cos(ang) * ws(130), PLAY.x + ws(60), PLAY.right - ws(60))
                st.dash_ty = clamp(p.y + math.sin(ang) * ws(130), PLAY.y + ws(60), PLAY.bottom - ws(60))
                return

        # 常规连射飞刃（随缓存数量加速）
        layers = len(caches)
        st.atk_t -= dt
        if st.atk_t <= 0.0:
            st.atk_t = max(0.85, (1.45 if st.phase2 else 1.85) - 0.14 * layers)
            ang = math.atan2(p.y - boss.y, p.x - boss.x)
            spread = (-0.16, 0.0, 0.16) if (st.phase2 or layers >= 2) else (-0.08, 0.08)
            for off in spread:
                self.projectiles.append(Projectile(
                    boss.x, boss.y, math.cos(ang + off) * wf(245),
                    math.sin(ang + off) * wf(245), ws(6), 6.0 + layers, AMBER if off == 0.0 else RED))
            self.bus.emit(events.BATTLE_ENEMY_SHOT, node=boss)
