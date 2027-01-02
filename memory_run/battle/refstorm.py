# -*- coding: utf-8 -*-
"""运行时层区 BOSS：引用风暴 · 溢出者（REFSTORM）。

引用层数来自非玩家来源的存活 STRONG 入边；CUT/SWEEP 降低层数，
层数归零进入 4 秒溢出中断。所有数值均为占位，可后续调优。
"""
from .deps import *


class RefstormMixin:
    REFSTORM_HP = 560.0
    REFSTORM_MAX_LAYERS = 4
    REFSTORM_LAYER_REDUCE = 0.12
    REFSTORM_LAYER_DAMAGE = 0.14
    REFSTORM_LAYER_RATE = 0.06
    REFSTORM_OVERFLOW_S = 4.2
    REFSTORM_OVERFLOW_P2_S = 2.7
    REFSTORM_EXPOSED_S = 4.0
    REFSTORM_EXPOSED_MULT = 1.5

    def init_refstorm_bosses(self):
        for n in list(self.graph.nodes):
            if n.kind == "REFSTORM" or n.data.get("boss") == "refstorm":
                self.init_refstorm(n)

    def init_refstorm(self, boss):
        if boss.data.get("refstorm_initialized"):
            return
        boss.data.update({
            "boss": "refstorm",
            "refstorm_initialized": True,
            "ref_overflow_t": self.REFSTORM_OVERFLOW_S,
            "ref_exposed_t": 0.0,
            "ref_phase2": False,
        })
        boss.immortal = True
        boss.collectible = False
        boss.hostile = True
        boss.targetable = True
        if self.root is not None and not self.graph.between(
                self.root, boss, STRONG):
            self.graph.add_edge(self.root, boss, STRONG, unique=False)
        for _ in range(2):
            self.refstorm_spawn_anchor(boss)

    def refstorm_layers(self, boss):
        """当前引用层数：只数非玩家来源的存活 STRONG 入边。"""
        return sum(1 for e in self.graph.incoming(boss, STRONG)
                   if e.alive and e.src is not self.player_node)

    def refstorm_anchors(self, boss):
        return [n for n in self.graph.nodes
                if n.alive and n.data.get("ref_anchor")
                and n.data.get("ref_parent") == boss.uid]

    def refstorm_spawn_anchor(self, boss):
        if self.refstorm_layers(boss) >= self.REFSTORM_MAX_LAYERS:
            return None
        idx = len(self.refstorm_anchors(boss))
        ang = -math.pi / 2 + idx * math.tau / 3.0
        x = clamp(boss.x + math.cos(ang) * ws(165), PLAY.x + ws(30),
                  PLAY.right - ws(30))
        y = clamp(boss.y + math.sin(ang) * ws(145), PLAY.y + ws(30),
                  PLAY.bottom - ws(30))
        a = Node("REF_ANCHOR", x, y, "REF.ANCHOR.%02d" % (idx + 1),
                 hp=1.0, r=ws(18))
        a.hostile = False
        a.targetable = False
        a.immortal = True
        a.collectible = False
        a.data.update({"ref_anchor": True, "ref_parent": boss.uid})
        self.graph.add_node(a)
        self.graph.add_edge(a, boss, STRONG, unique=False)
        return a

    def refstorm_trigger_exposure(self, boss):
        boss.data["ref_exposed_t"] = self.REFSTORM_EXPOSED_S
        boss.data["ref_overflow_t"] = self.REFSTORM_OVERFLOW_S
        boss.timers["atk"] = 1.0
        self.toast("引用层数归零：溢出中断，4 秒暴露窗口", 1.8)
        self.bus.emit(events.BATTLE_BOSS_EXPOSED, node=boss)

    def refstorm_rebuild(self, boss):
        if self.root is not None and not self.graph.between(
                self.root, boss, STRONG):
            self.graph.add_edge(self.root, boss, STRONG, unique=False)
        self.refstorm_spawn_anchor(boss)
        boss.data["ref_exposed_t"] = 0.0
        boss.data["ref_overflow_t"] = self.REFSTORM_OVERFLOW_S

    def refstorm_damage_mult(self, boss):
        if boss.data.get("ref_exposed_t", 0.0) > 0:
            return self.REFSTORM_EXPOSED_MULT
        layers = self.refstorm_layers(boss)
        return max(0.20, 1.0 - self.REFSTORM_LAYER_REDUCE * layers)

    def refstorm_storm(self, boss):
        """满层外溢：12 发高速环形弹幕，固定留第 0 发位置为安全缺口。"""
        dscale = self.boss_damage_scale() if hasattr(self, "boss_damage_scale") else 1.0
        for i in range(12):
            if i == 0:
                continue
            ang = i * math.tau / 12.0
            self.projectiles.append(Projectile(
                boss.x, boss.y, math.cos(ang) * wf(235),
                math.sin(ang) * wf(235), ws(7), 6.0 * dscale, AMBER))
        self.bus.emit(events.BATTLE_BOSS_RING, node=boss)
        self.toast("引用风暴：高速环形弹幕，快穿安全缺口！", 1.2)

    def update_refstorm(self, boss, dt):
        exposed = boss.data.get("ref_exposed_t", 0.0)
        if exposed > 0:
            exposed = max(0.0, exposed - dt)
            boss.data["ref_exposed_t"] = exposed
            if exposed <= 0:
                self.refstorm_rebuild(boss)
            return
        layers = self.refstorm_layers(boss)
        if layers <= 0:
            self.refstorm_trigger_exposure(boss)
            return
        if not boss.data.get("ref_phase2") and \
                boss.hp <= boss.max_hp * 0.50:
            boss.data["ref_phase2"] = True
            self.bus.emit(events.BATTLE_BOSS_PHASE, node=boss)
            self.toast("溢出加剧：引用风暴进入第二阶段", 1.6)
        # 主动拉近并高频倾泻扇形弹幕，显著提升攻击欲望。
        self._walk_toward(boss, dt, 98.0, stop=ws(250))
        boss.data["ref_overflow_t"] = boss.data.get(
            "ref_overflow_t", self.REFSTORM_OVERFLOW_S) - dt
        if boss.data["ref_overflow_t"] <= 0:
            interval = (self.REFSTORM_OVERFLOW_P2_S
                        if boss.data.get("ref_phase2")
                        else self.REFSTORM_OVERFLOW_S)
            boss.data["ref_overflow_t"] = interval
            if layers < self.REFSTORM_MAX_LAYERS:
                self.refstorm_spawn_anchor(boss)
            else:
                self.refstorm_storm(boss)
        period = max(0.55, 1.32 * (1.0 - self.REFSTORM_LAYER_RATE * layers))
        if boss.data.get("ref_phase2"):
            period *= 0.74
        boss.timers["atk"] = boss.timers.get("atk", 0.75) - dt
        if boss.timers["atk"] <= 0:
            boss.timers["atk"] = period
            dscale = self.boss_damage_scale() if hasattr(self, "boss_damage_scale") else 1.0
            ang = math.atan2(self.player_node.y - boss.y,
                             self.player_node.x - boss.x)
            dmg = 7.5 * (1.0 + self.REFSTORM_LAYER_DAMAGE * layers) * dscale
            offsets = (-0.22, 0.0, 0.22) if boss.data.get("ref_phase2") else (-0.13, 0.13)
            spd = wf(285 if boss.data.get("ref_phase2") else 255)
            for offset in offsets:
                self.projectiles.append(Projectile(
                    boss.x, boss.y, math.cos(ang + offset) * spd,
                    math.sin(ang + offset) * spd, ws(6), dmg, CYAN))
            self.bus.emit(events.BATTLE_ENEMY_SHOT, node=boss)

    def refstorm_on_edge_cut(self, e):
        boss = e.dst if e.dst is not None else None
        if boss is None or boss.data.get("boss") != "refstorm":
            return
        if e.src is not None and e.src.data.get("ref_anchor") and e.src.alive:
            self.graph.remove_node(e.src)
        if self.refstorm_layers(boss) == 0 and \
                boss.data.get("ref_exposed_t", 0.0) <= 0:
            self.refstorm_trigger_exposure(boss)

    def refstorm_cleanup(self, boss):
        for a in list(self.graph.nodes):
            if a.alive and a.data.get("ref_anchor") and \
                    a.data.get("ref_parent") == boss.uid:
                self.graph.remove_node(a)

    def refstorm_on_node_killed(self, n):
        if n.data.get("boss") == "refstorm":
            self.refstorm_cleanup(n)
