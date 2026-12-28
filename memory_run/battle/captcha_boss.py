# -*- coding: utf-8 -*-
"""第二层一区特殊玩法 Boss：九宫门禁 · 验证码主宰（CAPTCHA_BOSS）。

核心玩法（紧扣“明明连人机验证都让我这个AI通过了”）：
1. 主宰默认覆盖 80% 协议减伤屏障；周期性展开「人机核验关卡」（8.5s）：
   - 场上生成 1 个绿色真签收校验圈（站入 1.6s 完成签收）与 2 条红色伪造验证链（剪断 2 条同样立即通过）。
   - 50% HP 进入二阶段「二次滑块核验」：校验圈在场内平滑移动，逼迫走位跟随或精准剪链。
2. 通过校验 → 护盾碎裂，进入 5.5 秒 1.65× 易伤暴露窗口 + 1.8 秒眩晕，并解锁手牌槽。
3. 校验超时 → 释放带 2 个安全缺口的 10 向协议环弹，并短暂锁定 1 个手牌槽 3.5 秒。
4. 若校验期间玩家手中没有剪线牌，自动派发 1 张 0 费临时牌「人工校验剪」兜底。
"""
from dataclasses import dataclass

from .deps import *
from memory_run.content.card_defs import VERIFY_CUT_TOKEN_DEF


@dataclass
class CaptchaBossState:
    active: bool = False
    boss: object = None
    phase2: bool = False
    challenge_active: bool = False
    challenge_t: float = 0.0
    challenge_max_t: float = 8.5
    challenge_cd: float = 2.6
    zone_x: float = 0.0
    zone_y: float = 0.0
    zone_vx: float = 0.0
    zone_vy: float = 0.0
    zone_r: float = 95.0
    zone_prog: float = 0.0
    zone_need: float = 1.6
    fake_cuts_done: int = 0
    fake_cuts_need: int = 2
    exposed_t: float = 0.0
    passed_count: int = 0
    locked_slot: int = -1
    locked_slot_t: float = 0.0
    token_timer: float = 0.0
    atk_t: float = 1.6
    banner_line: str = ""
    banner_t: float = 0.0


class CaptchaBossMixin:
    CAPTCHA_HP = 620.0
    CAPTCHA_SHIELD_MULT = 0.25
    CAPTCHA_EXPOSED_MULT = 1.65
    CAPTCHA_EXPOSED_S = 5.5

    def init_captcha_bosses(self):
        self.captcha_state = CaptchaBossState()
        for n in list(self.graph.nodes):
            if n.kind == "CAPTCHA_BOSS" or n.data.get("boss") == "captcha_vault":
                self._init_captcha_node(n)
                break

    def _init_captcha_node(self, boss):
        st = self.captcha_state
        st.active = True
        st.boss = boss
        st.phase2 = False
        st.challenge_active = False
        st.challenge_cd = 2.2
        st.exposed_t = 0.0
        st.zone_r = wf(92.0)
        st.zone_need = 1.6
        st.locked_slot = -1
        st.locked_slot_t = 0.0
        st.atk_t = 1.5
        st.banner_line = "【人机门禁启动】请证明你不是失控进程！"
        st.banner_t = 3.2
        boss.data["boss"] = "captcha_vault"
        boss.immortal = True
        boss.collectible = False
        boss.hostile = True
        boss.targetable = True
        if self.root is not None and not self.graph.between(self.root, boss, STRONG):
            self.graph.add_edge(self.root, boss, STRONG, unique=False)

    def _captcha_cleanup_fakes(self):
        for n in list(self.graph.nodes):
            if n.alive and n.data.get("captcha_fake_node"):
                self.graph.remove_node(n)

    def _captcha_start_challenge(self):
        st = self.captcha_state
        boss = st.boss
        if boss is None or not boss.alive:
            return
        self._captcha_cleanup_fakes()
        st.challenge_active = True
        st.challenge_max_t = 8.5 if not st.phase2 else 9.0
        st.challenge_t = st.challenge_max_t
        st.zone_prog = 0.0
        st.zone_need = 1.8 if st.phase2 else 1.5
        st.fake_cuts_done = 0
        st.fake_cuts_need = 2
        st.token_timer = 0.0

        # 在玩家附近安全可到达区生成绿色真签收校验圈
        rng = self.run.rng
        zx = clamp(PLAY.centerx + rng.uniform(-PLAY.w * 0.28, PLAY.w * 0.28),
                   PLAY.x + ws(180), PLAY.right - ws(180))
        zy = clamp(PLAY.centery + rng.uniform(-PLAY.h * 0.14, PLAY.h * 0.24),
                   PLAY.y + ws(170), PLAY.bottom - ws(170))
        st.zone_x, st.zone_y = zx, zy
        if st.phase2:
            ang = rng.uniform(0, math.tau)
            spd = wf(115.0)
            st.zone_vx, st.zone_vy = math.cos(ang) * spd, math.sin(ang) * spd
        else:
            st.zone_vx, st.zone_vy = 0.0, 0.0

        # 生成 2 个伪造验证节点 + 猩红强链，允许玩家用剪线快速破盾
        for idx, side in enumerate((-1, 1)):
            fx = clamp(boss.x + side * ws(195), PLAY.x + ws(70), PLAY.right - ws(70))
            fy = clamp(boss.y + ws(75), PLAY.y + ws(80), PLAY.bottom - ws(80))
            fake = Node("CAPTCHA_FAKE", fx, fy, "FAKE.TILE.%02d" % (idx + 1),
                        hp=1.0, r=ws(20))
            fake.hostile = False
            fake.targetable = False
            fake.immortal = True
            fake.collectible = False
            fake.data.update({"captcha_fake_node": True, "captcha_parent": boss.uid})
            self.graph.add_node(fake)
            e = self.graph.add_edge(fake, boss, STRONG, unique=False)
            if e is not None:
                e.functional = True
                e.captcha_fake = True

        st.banner_line = (
            "【二次滑块核验】跟随移动绿圈签收，或剪断 2 条伪造红链！"
            if st.phase2 else
            "【人机核验】站入绿色校验圈 1.5s，或剪断 2 条伪造红链破盾！"
        )
        st.banner_t = 3.2
        self.toast(st.banner_line, 2.4)

    def _captcha_pass_challenge(self, via="zone"):
        st = self.captcha_state
        boss = st.boss
        self._captcha_cleanup_fakes()
        st.challenge_active = False
        st.exposed_t = self.CAPTCHA_EXPOSED_S
        st.passed_count += 1
        st.locked_slot = -1
        st.locked_slot_t = 0.0
        if boss is not None and boss.alive:
            boss.stun = max(float(boss.stun), 1.8)
        self.work_used = max(0.0, self.work_used - 2.0)
        if st.passed_count == 1:
            msg = "人机验证通过！护盾碎裂（5.5s 1.65× 易伤）——可权限条怎么还是红的？！"
        else:
            msg = "再次通过校验！门禁屏障崩解（+2 WORK，5.5s 易伤）！"
        st.banner_line = msg
        st.banner_t = 3.0
        self.toast(msg, 2.6)
        self.bus.emit(events.BATTLE_BOSS_EXPOSED, node=boss)

    def _captcha_fail_challenge(self):
        st = self.captcha_state
        boss = st.boss
        self._captcha_cleanup_fakes()
        st.challenge_active = False
        st.challenge_cd = 6.5 if st.phase2 else 8.0
        # 惩罚：10 向环形协议弹（留 2 缺口）+ 短暂锁 1 个非空手牌槽 3.5s
        if boss is not None and boss.alive:
            for i in range(10):
                if i in (0, 5):
                    continue
                ang = i * math.tau / 10.0 + 0.18
                self.projectiles.append(Projectile(
                    boss.x, boss.y, math.cos(ang) * wf(205),
                    math.sin(ang) * wf(205), ws(7), 7.0, AMBER))
            self.bus.emit(events.BATTLE_BOSS_RING, node=boss)
        slots = [i for i, c in enumerate(self.hand.slots) if c is not None]
        if slots:
            st.locked_slot = self.run.rng.choice(slots)
            st.locked_slot_t = 3.5
            self.normalize_selection()
            self.aim_selected()
        st.banner_line = "【验证失败 · 请重试】门禁发出一轮拦截弹幕并锁住 1 格手牌！"
        st.banner_t = 2.8
        self.toast(st.banner_line, 2.2)

    def _captcha_maybe_grant_token(self, dt):
        st = self.captcha_state
        if not st.challenge_active:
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
        if st.token_timer >= 3.2 and self.hand.free_slots() > 0:
            st.token_timer = 0.0
            tok = Card("CUT", special_def=VERIFY_CUT_TOKEN_DEF)
            if self.hand.add(tok) is not None:
                self.toast("派发临时牌【人工校验剪】（0 费，用于剪断伪造链）", 1.8)

    def captcha_slot_blocked(self, idx):
        st = getattr(self, "captcha_state", None)
        if st is None or not st.active:
            return False
        return st.locked_slot_t > 0.0 and st.locked_slot == idx

    def captcha_damage_pre(self, n, dmg, source=None):
        st = getattr(self, "captcha_state", None)
        if st is None or not st.active or n is not st.boss:
            return dmg
        if st.exposed_t > 0.0:
            return dmg * self.CAPTCHA_EXPOSED_MULT
        return dmg * self.CAPTCHA_SHIELD_MULT

    def captcha_on_edge_cut(self, e):
        st = getattr(self, "captcha_state", None)
        if st is None or not st.active or not st.challenge_active:
            return
        if getattr(e, "captcha_fake", False):
            if e.src is not None and e.src.alive:
                self.graph.remove_node(e.src)
            st.fake_cuts_done += 1
            if st.fake_cuts_done >= st.fake_cuts_need:
                self._captcha_pass_challenge(via="cut")
            else:
                self.toast("已剪断伪造验证链（%d/%d）！" % (
                    st.fake_cuts_done, st.fake_cuts_need), 1.4)

    def captcha_on_node_killed(self, n):
        st = getattr(self, "captcha_state", None)
        if st is None or not st.active:
            return
        if n is st.boss:
            self._captcha_cleanup_fakes()
            st.active = False
            st.challenge_active = False
            st.locked_slot = -1
            st.locked_slot_t = 0.0
            self.toast("九宫门禁被攻破！——结果系统还是提示「访问权限不足」……", 2.8)

    def captcha_update(self, dt):
        st = getattr(self, "captcha_state", None)
        if st is None or not st.active:
            return
        boss = st.boss
        if boss is None or not boss.alive:
            st.active = False
            self._captcha_cleanup_fakes()
            return
        if st.banner_t > 0.0:
            st.banner_t = max(0.0, st.banner_t - dt)
        if st.locked_slot_t > 0.0:
            st.locked_slot_t = max(0.0, st.locked_slot_t - dt)
            if st.locked_slot_t <= 0.0:
                st.locked_slot = -1

        if not st.phase2 and boss.hp <= boss.max_hp * 0.50:
            st.phase2 = True
            self.bus.emit(events.BATTLE_BOSS_PHASE, node=boss)
            st.banner_line = "【二阶段 · 二次滑块核验】门禁提升为动态滑块挑战！"
            st.banner_t = 3.0
            self.toast(st.banner_line, 2.4)

        if self.timestop_t > 0.0 and self.timestop_t > self.timestop_boss_cutoff:
            return

        # 暴露期倒计时
        if st.exposed_t > 0.0:
            st.exposed_t = max(0.0, st.exposed_t - dt)
            if st.exposed_t <= 0.0:
                st.challenge_cd = 2.8 if st.phase2 else 3.6
                self.toast("门禁护盾重新上线，准备下一轮人机核验！", 1.8)
            return

        # 轻微悬浮保持在上方中场
        target_x = PLAY.centerx + math.sin(self.time * 0.7) * ws(220)
        target_y = PLAY.y + ws(185) + math.cos(self.time * 0.9) * ws(36)
        dx, dy = target_x - boss.x, target_y - boss.y
        d = math.hypot(dx, dy)
        if d > 4.0 and boss.stun <= 0.0:
            spd = wf(110.0)
            boss.x += dx / d * min(d, spd * dt)
            boss.y += dy / d * min(d, spd * dt)

        # 挑战周期
        if st.challenge_active:
            st.challenge_t = max(0.0, st.challenge_t - dt)
            if st.phase2:
                st.zone_x += st.zone_vx * dt
                st.zone_y += st.zone_vy * dt
                if st.zone_x < PLAY.x + ws(160) or st.zone_x > PLAY.right - ws(160):
                    st.zone_vx = -st.zone_vx
                    st.zone_x = clamp(st.zone_x, PLAY.x + ws(160), PLAY.right - ws(160))
                if st.zone_y < PLAY.y + ws(180) or st.zone_y > PLAY.bottom - ws(150):
                    st.zone_vy = -st.zone_vy
                    st.zone_y = clamp(st.zone_y, PLAY.y + ws(180), PLAY.bottom - ws(150))
            p = self.player_node
            if p is not None and vdist(p.x, p.y, st.zone_x, st.zone_y) <= st.zone_r:
                st.zone_prog = min(st.zone_need, st.zone_prog + dt)
                if st.zone_prog >= st.zone_need:
                    self._captcha_pass_challenge(via="zone")
                    return
            else:
                st.zone_prog = max(0.0, st.zone_prog - dt * 0.35)
            self._captcha_maybe_grant_token(dt)
            if st.challenge_t <= 0.0:
                self._captcha_fail_challenge()
                return
        else:
            st.challenge_cd -= dt
            if st.challenge_cd <= 0.0:
                self._captcha_start_challenge()

        # 常规协议点射（清晰可躲）
        if boss.stun <= 0.0:
            st.atk_t -= dt
            if st.atk_t <= 0.0:
                st.atk_t = 1.65 if st.phase2 else 2.15
                ang = math.atan2(self.player_node.y - boss.y,
                                 self.player_node.x - boss.x)
                offsets = (-0.20, 0.0, 0.20) if st.phase2 else (-0.12, 0.12)
                for off in offsets:
                    self.projectiles.append(Projectile(
                        boss.x, boss.y, math.cos(ang + off) * wf(225),
                        math.sin(ang + off) * wf(225), ws(6), 6.0, CYAN))
                self.bus.emit(events.BATTLE_ENEMY_SHOT, node=boss)
