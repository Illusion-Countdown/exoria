# -*- coding: utf-8 -*-
"""第一层双子守卫 BOSS「！？极其猫？！」战斗逻辑（#310 / #283）。

本模块只维护战斗状态、节点、功能边和结算；图像表现先用战斗层里的
占位形状。设计见 ``docs/design/TWIN_CAT_BOSS_DESIGN.md``。
"""
import math
from dataclasses import dataclass, field

from .deps import *
from memory_run.content.card_defs import TWIN_RESET_CUT_DEF


TWIN_FLASH = "TWIN_A"
TWIN_PRO = "TWIN_B"
TWIN_SYNC_KIND = "TWIN_SYNC"
TWIN_KINDS = (TWIN_FLASH, TWIN_PRO)

TWIN_BASE_MAX_HP = 520.0
TWIN_REVIVES = 2
TWIN_REVIVE_SCALES = (1.0, 0.65, 0.40)
TWIN_BUILD_TIMES = (9.0, 7.0)
TWIN_REWIND_S = 0.6
TWIN_SIMULTANEOUS_S = 1.5
TWIN_SINGLE_RECOVER_S = 6.0
TWIN_SPLIT_REBUILD_S = 1.5
TWIN_SPLIT_STUN_S = (3.0, 2.5, 2.0)
TWIN_SPLIT_DAMAGE = (0.06, 0.04, 0.03)
TWIN_SPLIT_VULN = 1.35
# 保留 TWIN_SYNCED_MULT 供既有 UI 徽标兼容；实际协同减伤按角色非对称：
# pro 在场连线时给 flash 提供高额上下文护航（×0.45），逼迫玩家优先处理胖猫或先剪断路由。
TWIN_SYNCED_MULT = 0.75
TWIN_FLASH_GUARD_MULT = 0.45
TWIN_PRO_SYNCED_MULT = 0.85
TWIN_BUILD_PAUSE_RADIUS = 260
TWIN_FLASH_RADIUS = 26
TWIN_PRO_RADIUS = 36
TWIN_FLASH_SPEED = 215
TWIN_PRO_SPEED = 55
TWIN_OVERHEAT_S = 0.8
TWIN_RESET_CUT_S = 12.0
TWIN_PRAISE_S = 6.5
TWIN_PRAISE_PENALTY = 22.0
TWIN_PRAISE_MAX_PENALTY = 66.0
TWIN_QUALITY_IMMUNE_S = 3.0
TWIN_SYNCED_DRAIN_PER_S = 1.6
TWIN_FLASH_HIT_QUALITY_CHIP = 6.0
TWIN_COLLAPSE_WINDUP_S = 1.8
TWIN_COLLAPSE_ACTIVE_S = 3.5
TWIN_COLLAPSE_SAFE_R = 195
TWIN_COLLAPSE_DRAIN_PER_S = 18.0
TWIN_COLLAPSE_CD_S = 15.5
TWIN_PULL_SPEED = 75.0

TWIN_CUT_KEYS = ("CUT", "SLICE", "SWEEP")


@dataclass
class TwinBossState:
    """稳定给 B 侧 UI 和测试使用的双子守卫状态。"""

    active: bool = False
    flash: object = None
    pro: object = None
    sync_node: object = None
    edge_flash: object = None
    edge_pro: object = None

    base_max_hp: float = TWIN_BASE_MAX_HP
    shared_max_hp: float = TWIN_BASE_MAX_HP
    revives_left: int = TWIN_REVIVES
    revive_tier: int = 0

    link_state: str = "disabled"
    head_flash_alive: bool = False
    head_pro_alive: bool = False
    head_flash_restore_t: float = 0.0
    head_pro_restore_t: float = 0.0
    flash_hallucination: bool = False
    pro_thinking_blocked: bool = False
    split_count: int = 0
    split_stun_t: float = 0.0
    link_rebuild_t: float = 0.0

    synced_no_cut_t: float = 0.0
    downed_who: object = None
    simultaneous_window_t: float = 0.0
    rewind_t: float = 0.0
    rebuild_t: float = 0.0
    rebuild_total_t: float = 0.0
    rebuild_paused: bool = False
    rebuild_cuts_used: int = 0
    rebuild_edge: object = None
    rebuild_relink_t: float = 0.0

    entry_delay_t: float = 1.0
    rest_t: float = 0.0
    synergy_cd: float = 9.0
    synergy_active: bool = False
    synergy_phase: str = ""
    synergy_t: float = 0.0
    synergy_total_t: float = 0.0
    synergy_x: float = 0.0
    synergy_y: float = 0.0
    synergy_angle: float = 0.0

    praise_t: float = 0.0
    praise_penalty: float = 0.0
    quality_immune_t: float = 0.0
    rage_tier: int = 0
    rage_warned_t: float = 0.0

    collapse_cd: float = 12.5
    collapse_active: bool = False
    collapse_phase: str = ""
    collapse_t: float = 0.0
    collapse_total_t: float = 0.0
    collapse_x: float = 0.0
    collapse_y: float = 0.0
    collapse_r: float = 0.0
    collapse_in_safe: bool = True
    collapse_pulse_t: float = 0.0

    pull_active: bool = False
    pro_enraged_solo: bool = False
    pro_followup_t: float = 0.0

    reset_cut_pending: int = 0
    reset_cut_given: int = 0

    flash_action: str = ""
    flash_action_phase: str = ""
    flash_action_t: float = 0.0
    flash_action_total: float = 0.0
    flash_action_aim_x: float = 0.0
    flash_action_aim_y: float = 0.0
    flash_action_from_x: float = 0.0
    flash_action_from_y: float = 0.0
    flash_action_distance: float = 0.0
    flash_action_hit: bool = False

    pro_action: str = ""
    pro_action_t: float = 0.0
    pro_action_total: float = 0.0

    player_history: list = field(default_factory=list)
    last_event: str = ""


class TwinCatBossMixin:
    """TWIN_A / TWIN_B 共用的双子守卫状态机。"""

    # ------------------------------------------------------------ 构建
    def twin_cat_init(self):
        """在 build_room 末尾发现双 Boss 并建立路由节点/功能边。"""
        self.twin_state = TwinBossState()
        self.twin_praise_t = 0.0
        self.twin_praise_penalty = 0.0
        flash = next((n for n in self.graph.nodes
                      if n.alive and n.kind == TWIN_FLASH), None)
        pro = next((n for n in self.graph.nodes
                    if n.alive and n.kind == TWIN_PRO), None)
        if flash is None or pro is None:
            return False

        b_scale = self.boss_hp_scale() if hasattr(self, "boss_hp_scale") else 1.0
        scaled_hp = float(round(TWIN_BASE_MAX_HP * b_scale))
        st = TwinBossState(
            active=True, flash=flash, pro=pro,
            base_max_hp=scaled_hp,
            shared_max_hp=scaled_hp,
            revives_left=TWIN_REVIVES, revive_tier=0,
            link_state="synced",
            head_flash_alive=True, head_pro_alive=True,
        )
        self.twin_state = st
        for n, side, radius in ((flash, "flash", TWIN_FLASH_RADIUS),
                                (pro, "pro", TWIN_PRO_RADIUS)):
            n.name = ("极其猫：flash" if side == "flash"
                      else "极其猫：pro") if (not n.name
                                              or n.name.startswith("TWIN_")) else n.name
            n.r = ws(radius)
            n.hp = n.max_hp = st.base_max_hp
            n.hostile = True
            n.targetable = True
            n.immortal = True
            n.collectible = False
            n.stun = 0.0
            n.hit_flash = 0.0
            n.timers["atk"] = 99.0
            n.timers["twin_dash_cd"] = 0.0
            n.timers["twin_pounce_cd"] = 0.0
            n.timers["twin_slash_cd"] = 0.0
            n.timers["twin_fan_cd"] = 0.0
            n.timers["twin_ring_cd"] = 0.0
            n.timers["twin_praise_cd"] = 2.5
            n.timers["twin_ring_delay"] = 0.0
            n.timers["twin_overheat"] = 0.0
            n.timers["twin_rest"] = 0.0
            n.data["boss"] = "twin_cat"
            n.data["twin_side"] = side
            n.data["twin_downed"] = False
            n.data["twin_shield_t"] = 0.0
            n.data["twin_orbit_dir"] = 1.0 if side == "flash" else -1.0

        sync = Node(TWIN_SYNC_KIND, (flash.x + pro.x) / 2.0,
                    (flash.y + pro.y) / 2.0, "ROUTER ✦", hp=1.0,
                    r=ws(16))
        sync.immortal = True
        sync.collectible = False
        sync.hostile = False
        sync.targetable = False
        sync.data["twin_sync"] = True
        self.graph.add_node(sync)
        st.sync_node = sync
        self._twin_make_route_edge("flash")
        self._twin_make_route_edge("pro")
        st.last_event = "ready"
        return True

    # ------------------------------------------------------------ 小工具
    @staticmethod
    def _twin_is_boss(n):
        return n is not None and getattr(n, "kind", "") in TWIN_KINDS

    def _twin_side(self, n):
        if n is self.twin_state.flash:
            return "flash"
        if n is self.twin_state.pro:
            return "pro"
        return None

    def _twin_other(self, n):
        return (self.twin_state.pro if n is self.twin_state.flash
                else self.twin_state.flash)

    def _twin_cd_scale(self):
        """第二次复活后 -15% 冷却；低画质亢奋与单活暴走叠加缩短冷却。"""
        st = self.twin_state
        scale = 0.85 if st.revive_tier >= 2 else 1.0
        if st.rage_tier >= 2:
            scale *= 0.78
        elif st.rage_tier == 1:
            scale *= 0.88
        if st.pro_enraged_solo:
            scale *= 0.80
        return scale

    def _twin_rage_speed_mult(self):
        rt = int(getattr(self.twin_state, "rage_tier", 0) or 0)
        return 1.25 if rt >= 2 else (1.15 if rt == 1 else 1.0)

    def _twin_rage_dmg_mult(self):
        rt = int(getattr(self.twin_state, "rage_tier", 0) or 0)
        return 1.30 if rt >= 2 else (1.15 if rt == 1 else 1.0)

    def _twin_cancel_collapse(self):
        st = self.twin_state
        st.collapse_active = False
        st.collapse_phase = ""
        st.collapse_t = 0.0
        st.collapse_total_t = 0.0
        st.collapse_in_safe = True
        st.collapse_pulse_t = 0.0

    def _twin_purify_quality(self, toast_msg=None, immune_s=TWIN_QUALITY_IMMUNE_S):
        """剪断 pro 链、双断或剪断重构线时清空极其猫施加的画质污染并给短暂防侵蚀。"""
        st = self.twin_state
        had_effect = (st.praise_penalty > 0.0 or st.praise_t > 0.0
                      or st.collapse_active)
        st.praise_penalty = 0.0
        st.praise_t = 0.0
        self.twin_praise_t = 0.0
        self.twin_praise_penalty = 0.0
        st.quality_immune_t = max(st.quality_immune_t, float(immune_s))
        self._twin_cancel_collapse()
        if had_effect and toast_msg:
            self.toast(toast_msg, 2.0)

    def _twin_apply_quality_drain(self, amount, refresh_t=2.5):
        """持续性画质侵蚀（上下文坍缩安全区外 / 胖猫构建压迫）。"""
        st = self.twin_state
        if not st.active or st.quality_immune_t > 0.0 or amount <= 0.0:
            return False
        st.praise_penalty = min(
            TWIN_PRAISE_MAX_PENALTY, st.praise_penalty + float(amount))
        st.praise_t = max(st.praise_t, float(refresh_t))
        self.twin_praise_t = st.praise_t
        self.twin_praise_penalty = st.praise_penalty
        return True

    def _twin_pull_player_toward(self, tx, ty, dt, speed=TWIN_PULL_SPEED):
        """胖猫引力牵引：缓慢将玩家拉向目标，走位/冲刺均可轻松对抗，不锁死操作。"""
        if self.dash_t > 0.0:
            return
        px, py = self.player_node.x, self.player_node.y
        dx, dy = tx - px, ty - py
        d = math.hypot(dx, dy)
        if d <= ws(65):
            return
        step = min(d - ws(65), wf(speed) * dt)
        margin = ws(16)
        self.player_node.x = clamp(px + dx / d * step,
                                   PLAY.x + margin, PLAY.right - margin)
        self.player_node.y = clamp(py + dy / d * step,
                                   PLAY.y + margin, PLAY.bottom - margin)

    def _twin_sync_router(self, dt=0.0):
        st = self.twin_state
        if not st.active or st.sync_node is None or not st.sync_node.alive:
            return
        if st.flash.alive and st.pro.alive:
            mx = (st.flash.x + st.pro.x) / 2.0
            my = (st.flash.y + st.pro.y) / 2.0
            if dt > 0.0:
                alpha = min(1.0, dt * 16.0)
                st.sync_node.x += (mx - st.sync_node.x) * alpha
                st.sync_node.y += (my - st.sync_node.y) * alpha
            else:
                st.sync_node.x = mx
                st.sync_node.y = my

    def _twin_make_route_edge(self, side):
        st = self.twin_state
        if not st.active or st.sync_node is None or not st.sync_node.alive:
            return None
        dst = st.flash if side == "flash" else st.pro
        if not dst.alive:
            return None
        e = self.graph.add_edge(st.sync_node, dst, WEAK, unique=False)
        if e is None:
            return None
        e.functional = True
        e.twin_link = True
        e.twin_side = side
        e.bend = 0.0
        if side == "flash":
            st.edge_flash = e
            st.head_flash_alive = True
            st.flash_hallucination = False
            st.head_flash_restore_t = 0.0
        else:
            st.edge_pro = e
            st.head_pro_alive = True
            st.pro_thinking_blocked = False
            st.head_pro_restore_t = 0.0
        return e

    def _twin_remove_route_edge(self, side):
        st = self.twin_state
        e = st.edge_flash if side == "flash" else st.edge_pro
        if e is not None and e.alive:
            self.graph.remove_edge(e)
        if side == "flash":
            st.edge_flash = None
            st.head_flash_alive = False
        else:
            st.edge_pro = None
            st.head_pro_alive = False

    def _twin_remove_all_links(self):
        st = self.twin_state
        if st.edge_flash is not None and st.edge_flash.alive:
            self.graph.remove_edge(st.edge_flash)
        if st.edge_pro is not None and st.edge_pro.alive:
            self.graph.remove_edge(st.edge_pro)
        st.edge_flash = None
        st.edge_pro = None
        st.head_flash_alive = False
        st.head_pro_alive = False
        st.head_flash_restore_t = 0.0
        st.head_pro_restore_t = 0.0
        st.flash_hallucination = False
        st.pro_thinking_blocked = False

    def _twin_restore_all_links(self):
        st = self.twin_state
        if not st.active or st.downed_who is not None:
            return
        if st.flash is None or st.pro is None:
            return
        if not st.flash.alive or not st.pro.alive:
            return
        if st.edge_flash is None or not st.edge_flash.alive:
            self._twin_make_route_edge("flash")
        if st.edge_pro is None or not st.edge_pro.alive:
            self._twin_make_route_edge("pro")
        st.link_state = "synced"
        st.split_stun_t = 0.0
        st.link_rebuild_t = 0.0
        st.flash_hallucination = False
        st.pro_thinking_blocked = False
        st.last_event = "synced"

    def _twin_remove_rebuild_edge(self):
        st = self.twin_state
        if st.rebuild_edge is not None and st.rebuild_edge.alive:
            self.graph.remove_edge(st.rebuild_edge)
        st.rebuild_edge = None
        st.rebuild_relink_t = 0.0

    def _twin_remove_sync_node(self):
        st = self.twin_state
        if st.sync_node is not None and st.sync_node.alive:
            self.graph.remove_node(st.sync_node)

    def _twin_cancel_flash_action(self):
        st = self.twin_state
        st.flash_action = ""
        st.flash_action_phase = ""
        st.flash_action_t = 0.0
        st.flash_action_total = 0.0
        st.flash_action_distance = 0.0
        st.flash_action_hit = False

    def _twin_cancel_pro_action(self):
        st = self.twin_state
        st.pro_action = ""
        st.pro_action_t = 0.0
        st.pro_action_total = 0.0

    def _twin_cancel_synergy(self):
        st = self.twin_state
        st.synergy_active = False
        st.synergy_phase = ""
        st.synergy_t = 0.0
        st.synergy_total_t = 0.0

    def _twin_cancel_actions(self):
        self._twin_cancel_flash_action()
        self._twin_cancel_pro_action()
        self._twin_cancel_synergy()
        self._twin_cancel_collapse()
        self.twin_state.pull_active = False
        self.twin_state.pro_followup_t = 0.0

    def _twin_deactivate(self):
        st = self.twin_state
        if not st.active:
            return
        self._twin_remove_rebuild_edge()
        self._twin_remove_all_links()
        st.active = False
        st.link_state = "disabled"
        st.downed_who = None
        st.simultaneous_window_t = 0.0
        st.rewind_t = 0.0
        st.rebuild_t = 0.0
        st.rebuild_total_t = 0.0
        st.rebuild_paused = False
        st.rebuild_cuts_used = 0
        st.split_stun_t = 0.0
        st.link_rebuild_t = 0.0
        st.rage_tier = 0
        st.quality_immune_t = 0.0
        st.pro_enraged_solo = False
        self._twin_cancel_actions()
        self._twin_remove_sync_node()
        self.twin_praise_t = 0.0
        self.twin_praise_penalty = 0.0
        st.praise_t = 0.0
        st.praise_penalty = 0.0

    # ------------------------------------------------------------ 伤害 / 击杀钩子
    def twin_damage_pre(self, n, dmg, source=None):
        """非对称协同护航减伤（pro 掩护 flash ×0.45 / pro 自身 ×0.85）与双断易伤。"""
        st = self.twin_state
        if not st.active or not self._twin_is_boss(n):
            return dmg
        if n.data.get("twin_downed"):
            return None
        if st.link_state == "synced":
            if n is st.flash and st.pro is not None and st.pro.alive \
                    and not st.pro.data.get("twin_downed"):
                dmg *= TWIN_FLASH_GUARD_MULT
            else:
                dmg *= TWIN_PRO_SYNCED_MULT
        if st.split_stun_t > 0.0:
            dmg *= TWIN_SPLIT_VULN
        return dmg

    def twin_damage_after(self, n, source=None):
        """在 HP 降到 <=0 时拦截普通死亡：倒地或完整击杀。"""
        st = self.twin_state
        if not st.active or not self._twin_is_boss(n) or n.hp > 0.0:
            return False
        if n.data.get("twin_downed"):
            return True
        if st.downed_who is not None:
            self._twin_complete_kill()
            return True
        if st.revives_left > 0:
            self._twin_enter_downed(n)
            return True
        return False

    def twin_on_node_killed(self, n, source=None):
        st = self.twin_state
        if not st.active or n not in (st.flash, st.pro):
            return
        if not st.flash.alive and not st.pro.alive:
            self._twin_deactivate()
            return
        if st.revives_left <= 0:
            # 不再有共享复活：先永久倒下的那一只退出双人路由；若仅剩 pro，则进入过载单活模式。
            self._twin_remove_all_links()
            self._twin_remove_rebuild_edge()
            self._twin_cancel_actions()
            st.link_state = "disabled"
            st.downed_who = None
            st.simultaneous_window_t = 0.0
            st.rewind_t = 0.0
            st.rebuild_t = 0.0
            st.rebuild_total_t = 0.0
            st.rebuild_paused = False
            st.rebuild_cuts_used = 0
            st.split_stun_t = 0.0
            st.link_rebuild_t = 0.0
            self._twin_remove_sync_node()
            if not st.flash.alive and st.pro.alive:
                st.pro_enraged_solo = True
                st.collapse_cd = min(st.collapse_cd, 4.0)
                self.toast("极其猫：pro 过载思考：全力接管全部算力！", 2.2)

    def twin_handle_bind(self, n, stun_s=3.0):
        """BIND 的特殊分支：剪对应链路/重构连线并眩晕（普通 3s / 升级 4s）。"""
        st = self.twin_state
        if not st.active or n not in (st.flash, st.pro):
            return False
        side = self._twin_side(n)
        if st.downed_who is not None and st.rebuild_edge is not None \
                and st.rebuild_edge.alive:
            self.cut_edge(st.rebuild_edge)
        else:
            e = st.edge_flash if side == "flash" else st.edge_pro
            if e is not None and e.alive:
                self.cut_edge(e)
        n.stun = max(n.stun, float(stun_s))
        if side == "flash":
            self._twin_cancel_flash_action()
        else:
            self._twin_cancel_pro_action()
        self.toast("化敌为友：%s 不转化；路由断开并眩晕 %.0f 秒" % (n.name, float(stun_s)))
        return True

    def twin_on_edge_cut(self, e):
        st = self.twin_state
        if not st.active or e is None:
            return
        if e is st.rebuild_edge:
            self._twin_on_rebuild_edge_cut(e)
            return
        side = None
        if e is st.edge_flash:
            side = "flash"
        elif e is st.edge_pro:
            side = "pro"
        if side is None:
            return
        if st.downed_who is not None or st.link_state in (
                "disabled", "split", "rebuilding_link"):
            return
        if st.link_state == "synced":
            self._twin_single_link_cut(side)
        elif st.link_state == "desynced":
            self._twin_trigger_split()

    def _twin_single_link_cut(self, side):
        st = self.twin_state
        if side == "flash":
            st.edge_flash = None
            st.head_flash_alive = False
            st.head_flash_restore_t = TWIN_SINGLE_RECOVER_S
            st.flash_hallucination = True
            self._twin_cancel_flash_action()
            if st.flash is not None and st.flash.alive:
                st.flash.timers["twin_rest"] = max(
                    st.flash.timers.get("twin_rest", 0.0), 0.35)
        else:
            st.edge_pro = None
            st.head_pro_alive = False
            st.head_pro_restore_t = TWIN_SINGLE_RECOVER_S
            st.pro_thinking_blocked = True
            self._twin_cancel_pro_action()
            self._twin_cancel_synergy()
            self._twin_purify_quality("剪断 pro 链：画质污染已净化，3 秒防侵蚀！")
            if st.pro is not None and st.pro.alive:
                st.pro.timers["twin_rest"] = max(
                    st.pro.timers.get("twin_rest", 0.0), 0.40)
        st.link_state = "desynced"
        st.last_event = "desync"

    def _twin_trigger_split(self):
        st = self.twin_state
        if not st.active:
            return
        self._twin_remove_all_links()
        st.link_state = "split"
        st.split_count += 1
        idx = min(max(0, st.split_count - 1), 2)
        st.split_stun_t = TWIN_SPLIT_STUN_S[idx]
        st.link_rebuild_t = 0.0
        st.flash_hallucination = False
        st.pro_thinking_blocked = False
        self._twin_cancel_actions()
        self._twin_purify_quality(None, immune_s=TWIN_QUALITY_IMMUNE_S)
        for n in (st.flash, st.pro):
            if n is not None and n.alive:
                n.stun = max(n.stun, st.split_stun_t)
                amt = n.max_hp * TWIN_SPLIT_DAMAGE[idx]
                before = n.hp
                n.hp = max(1.0, n.hp - amt)
                n.hit_flash = 1.0
                self.stats["dmg"] = self.stats.get("dmg", 0.0) + (before - n.hp)
                self.run.stats["dmg"] = (self.run.stats.get("dmg", 0.0)
                                          + (before - n.hp))
                self.bus.emit(events.BATTLE_DAMAGE, node=n,
                              dmg=before - n.hp, color=MAGENTA,
                              mode="twin_split", shielded=False)
        st.last_event = "split"
        self.toast("上下文割裂：双方僵直 %.1fs，易伤 ×%.2f"
                   % (st.split_stun_t, TWIN_SPLIT_VULN), 1.6)

    def _twin_on_rebuild_edge_cut(self, e):
        st = self.twin_state
        if st.downed_who is None or st.rebuild_t <= 0.0:
            return
        if st.rebuild_edge is e:
            st.rebuild_edge = None
        if st.rebuild_cuts_used < 2:
            st.rebuild_t = max(0.0, st.rebuild_t - 3.0)
            st.rebuild_cuts_used += 1
            survivor = st.flash if st.downed_who == "pro" else st.pro
            if survivor is not None and survivor.alive:
                survivor.stun = max(
                    survivor.stun, 1.5 if survivor is st.pro else 1.0)
            if survivor is st.pro:
                st.pull_active = False
                self._twin_purify_quality(None, immune_s=2.0)
        st.rebuild_relink_t = 1.2
        self.toast("重构连线被剪断：构建后退 3 秒并打断牵引/净化画质", 1.6)

    # ------------------------------------------------------------ 倒地 / 构建
    def _twin_enter_downed(self, n):
        st = self.twin_state
        side = self._twin_side(n)
        st.downed_who = side
        n.hp = 0.0
        n.hostile = False
        n.targetable = False
        n.data["twin_downed"] = True
        n.stun = 0.0
        st.simultaneous_window_t = TWIN_SIMULTANEOUS_S
        st.rewind_t = TWIN_REWIND_S
        st.rebuild_t = 0.0
        st.rebuild_total_t = 0.0
        st.rebuild_paused = False
        st.rebuild_cuts_used = 0
        st.rebuild_relink_t = 0.0
        st.split_stun_t = 0.0
        st.link_rebuild_t = 0.0
        st.flash_hallucination = False
        st.pro_thinking_blocked = False
        st.synced_no_cut_t = 0.0
        self._twin_remove_all_links()
        self._twin_remove_rebuild_edge()
        self._twin_cancel_actions()
        # OVERDUE 挂在倒地目标身上时不再跟随回卷后的身体。
        for blast in getattr(self, "delayed_blasts", []):
            if blast.get("target") is n:
                blast["twin_fixed"] = True
        st.link_state = "disabled"
        st.last_event = "downed"
        self.toast("极其猫倒地：0.6 秒内存回卷，准备重构", 1.6)

    def _twin_update_downed(self, dt):
        st = self.twin_state
        if st.downed_who is None:
            return
        st.simultaneous_window_t = max(0.0,
                                       st.simultaneous_window_t - dt)
        if st.rewind_t > 0.0:
            st.rewind_t = max(0.0, st.rewind_t - dt)
            if st.rewind_t <= 0.0:
                self._twin_move_downed_near_survivor()
                self._twin_start_build()
            return
        if st.rebuild_total_t <= 0.0:
            return
        if st.rebuild_relink_t > 0.0:
            st.rebuild_relink_t = max(0.0, st.rebuild_relink_t - dt)
            if st.rebuild_relink_t <= 0.0:
                self._twin_make_rebuild_edge()
        if st.downed_who == "pro":
            # 存活者是 flash：拉出 ws(260) 范围时暂停构建。
            st.rebuild_paused = (st.flash.alive and st.flash.x is not None
                                 and vdist(st.flash.x, st.flash.y,
                                           st.pro.x, st.pro.y)
                                 > ws(TWIN_BUILD_PAUSE_RADIUS))
        else:
            st.rebuild_paused = False
        if not st.rebuild_paused:
            st.rebuild_t = max(0.0, st.rebuild_t - dt)
            if st.rebuild_t <= 0.0:
                self._twin_finish_rebuild()

    def _twin_move_downed_near_survivor(self):
        st = self.twin_state
        downed = st.flash if st.downed_who == "flash" else st.pro
        survivor = self._twin_other(downed)
        if downed is None or survivor is None or not downed.alive:
            return
        dx, dy = downed.x - survivor.x, downed.y - survivor.y
        d = math.hypot(dx, dy)
        if d < 0.01:
            dx, dy, d = -1.0, 0.0, 1.0
        nx = clamp(survivor.x + dx / d * ws(90),
                   PLAY.x + downed.r, PLAY.right - downed.r)
        ny = clamp(survivor.y + dy / d * ws(90),
                   PLAY.y + downed.r, PLAY.bottom - downed.r)
        downed.x, downed.y = nx, ny

    def _twin_start_build(self):
        st = self.twin_state
        if st.downed_who is None:
            return
        tier = min(st.revive_tier, 1)
        total = TWIN_BUILD_TIMES[tier]
        st.rebuild_total_t = total
        st.rebuild_t = total
        st.rebuild_paused = False
        st.rebuild_cuts_used = 0
        st.rebuild_relink_t = 0.0
        st.last_event = "build"
        self._twin_make_rebuild_edge()
        if not self._twin_hand_has_cut():
            self.twin_grant_reset_cut("build")

    def _twin_make_rebuild_edge(self):
        st = self.twin_state
        if st.downed_who is None or st.rebuild_t <= 0.0:
            return None
        if st.rebuild_edge is not None and st.rebuild_edge.alive:
            return st.rebuild_edge
        downed = st.flash if st.downed_who == "flash" else st.pro
        survivor = self._twin_other(downed)
        if downed is None or survivor is None:
            return None
        e = self.graph.add_edge(survivor, downed, WEAK, unique=False)
        if e is None:
            return None
        e.functional = True
        e.twin_rebuild = True
        e.bend = 0.0
        st.rebuild_edge = e
        return e

    def _twin_finish_rebuild(self):
        st = self.twin_state
        if st.downed_who is None:
            return
        downed = st.flash if st.downed_who == "flash" else st.pro
        survivor = self._twin_other(downed)
        if downed is None or survivor is None or not downed.alive \
                or not survivor.alive:
            return
        next_tier = min(st.revive_tier + 1, 2)
        new_max = st.base_max_hp * TWIN_REVIVE_SCALES[next_tier]
        pre_hp = max(0.0, float(survivor.hp))
        overcap = max(0.0, pre_hp - new_max)
        st.shared_max_hp = new_max
        for n in (st.flash, st.pro):
            if n is not None and n.alive:
                n.max_hp = new_max
        survivor.hp = min(pre_hp, new_max)
        if overcap > 0.0:
            survivor.data["shield_hp"] = min(
                45.0, float(survivor.data.get("shield_hp", 0.0) or 0.0)
                + overcap)
            survivor.data["twin_shield_t"] = 4.5
        revive_hp = min(new_max, max(new_max * 0.45, pre_hp * 0.60))
        downed.max_hp = new_max
        downed.hp = revive_hp
        downed.hostile = True
        downed.targetable = True
        downed.data["twin_downed"] = False
        downed.data.pop("twin_downed_no_target", None)
        downed.stun = 0.0
        st.revives_left = max(0, st.revives_left - 1)
        st.revive_tier = next_tier
        st.downed_who = None
        st.simultaneous_window_t = 0.0
        st.rewind_t = 0.0
        st.rebuild_t = 0.0
        st.rebuild_total_t = 0.0
        st.rebuild_paused = False
        st.rebuild_cuts_used = 0
        self._twin_remove_rebuild_edge()
        self._twin_restore_all_links()
        st.last_event = "revived"
        self.toast("内存分叉：新上限 %.0f，复活 HP %.0f%s"
                   % (new_max, revive_hp,
                      "；存活者获得过载护盾" if overcap > 0.0 else ""), 2.2)

    def _twin_complete_kill(self):
        st = self.twin_state
        if not st.active:
            return
        self._twin_deactivate()
        for n in (st.flash, st.pro):
            if n is not None and n.alive:
                n.hostile = True
                self.kill_node(n, source="twin_complete")

    # ------------------------------------------------------------ 路由状态
    def _twin_update_links(self, dt):
        st = self.twin_state
        if st.downed_who is not None:
            return
        if st.link_state == "desynced":
            if not st.head_flash_alive and st.head_flash_restore_t > 0.0:
                st.head_flash_restore_t = max(
                    0.0, st.head_flash_restore_t - dt)
                if st.head_flash_restore_t <= 0.0:
                    self._twin_make_route_edge("flash")
            if not st.head_pro_alive and st.head_pro_restore_t > 0.0:
                st.head_pro_restore_t = max(
                    0.0, st.head_pro_restore_t - dt)
                if st.head_pro_restore_t <= 0.0:
                    self._twin_make_route_edge("pro")
            if st.head_flash_alive and st.head_pro_alive:
                st.link_state = "synced"
                st.last_event = "synced"
        elif st.link_state == "split":
            st.split_stun_t = max(0.0, st.split_stun_t - dt)
            if st.split_stun_t <= 0.0:
                st.link_state = "rebuilding_link"
                st.link_rebuild_t = TWIN_SPLIT_REBUILD_S
        elif st.link_state == "rebuilding_link":
            st.link_rebuild_t = max(0.0, st.link_rebuild_t - dt)
            if st.link_rebuild_t <= 0.0:
                self._twin_restore_all_links()

    def _twin_tick_node_timers(self, n, dt):
        for key in ("twin_dash_cd", "twin_pounce_cd", "twin_slash_cd",
                    "twin_fan_cd", "twin_ring_cd", "twin_praise_cd",
                    "twin_ring_delay", "twin_overheat", "twin_rest"):
            val = n.timers.get(key, 0.0) or 0.0
            if val > 0.0:
                n.timers[key] = max(0.0, val - dt)
        t = float(n.data.get("twin_shield_t", 0.0) or 0.0)
        if t > 0.0:
            t = max(0.0, t - dt)
            n.data["twin_shield_t"] = t
            if t <= 0.0:
                n.data["shield_hp"] = 0.0

    # ------------------------------------------------------------ 历史 / 预测
    def _twin_record_history(self):
        st = self.twin_state
        x, y = self.player_node.x, self.player_node.y
        st.player_history.append((self.time, x, y))
        cutoff = self.time - 1.2
        while len(st.player_history) > 2 and st.player_history[0][0] < cutoff:
            st.player_history.pop(0)

    def _twin_player_old_pos(self, age=0.5):
        st = self.twin_state
        h = st.player_history
        if not h:
            return self.player_node.x, self.player_node.y
        target = self.time - age
        for t, x, y in reversed(h):
            if t <= target:
                return x, y
        return h[0][1], h[0][2]

    # ------------------------------------------------------------ 命中 / 移动通用
    def _twin_hit_player(self, damage, n=None, bypass_iframe=False):
        """统一受击入口：E 冲刺无敌帧始终可躲；低画质亢奋时按狂化倍率加伤。"""
        if self.dash_t > 0.0:
            return False
        if not bypass_iframe and self.iframe > 0.0:
            return False
        scaled = float(damage) * self._twin_rage_dmg_mult()
        amt = self.enemy_out_damage(n, scaled) if n is not None else scaled
        self.damage_player(amt, force=True)
        return True

    def _twin_speed_mult(self, n):
        m = self._twin_rage_speed_mult()
        if float(n.data.get("corrode_slow_t", 0.0) or 0.0) > 0.0:
            m *= float(n.data.get("corrode_slow_mult", 0.65))
        return m

    def _twin_clamp_ray_end(self, x0, y0, ux, uy, max_dist, margin):
        """沿单位方向 (ux, uy) 截断到场地安全边界内，保持预警线与实际落点完全一致。"""
        left = PLAY.x + margin
        right = PLAY.right - margin
        top = PLAY.y + margin
        bottom = PLAY.bottom - margin
        dist = max(0.0, float(max_dist))
        if ux > 1e-6:
            dist = min(dist, max(0.0, (right - x0) / ux))
        elif ux < -1e-6:
            dist = min(dist, max(0.0, (left - x0) / ux))
        if uy > 1e-6:
            dist = min(dist, max(0.0, (bottom - y0) / uy))
        elif uy < -1e-6:
            dist = min(dist, max(0.0, (top - y0) / uy))
        return clamp(x0 + ux * dist, left, right), clamp(y0 + uy * dist, top, bottom), dist

    # ------------------------------------------------------------ flash AI
    def _twin_set_ring_delay(self):
        st = self.twin_state
        if st.pro is not None and st.pro.alive:
            st.pro.timers["twin_ring_delay"] = max(
                1.0, st.pro.timers.get("twin_ring_delay", 0.0))

    def _twin_start_flash_action(self, n, kind):
        st = self.twin_state
        if st.flash_action:
            return False
        total = {"dash": 0.75, "pounce": 0.85, "slash": 0.55}[kind]
        st.flash_action = kind
        st.flash_action_phase = "windup"
        st.flash_action_t = total
        st.flash_action_total = total
        st.flash_action_hit = False
        st.flash_action_from_x, st.flash_action_from_y = n.x, n.y
        if kind in ("dash", "pounce") and st.flash_hallucination:
            tx, ty = self._twin_player_old_pos(0.5)
        else:
            tx, ty = self.player_node.x, self.player_node.y
        if kind == "dash":
            dx, dy = tx - n.x, ty - n.y
            d = math.hypot(dx, dy)
            if d < 1e-3:
                dx, dy, d = 1.0, 0.0, 1.0
            ux, uy = dx / d, dy / d
            # 略微冲穿目标位（不超过 ws(360)），逼迫玩家横向走位或冲刺穿背。
            want = min(ws(360), max(d + ws(48), ws(220)))
            ax, ay, dist = self._twin_clamp_ray_end(n.x, n.y, ux, uy, want, n.r)
            st.flash_action_aim_x, st.flash_action_aim_y = ax, ay
            st.flash_action_distance = dist
            n.timers["twin_dash_cd"] = 4.5 * self._twin_cd_scale()
            self._twin_set_ring_delay()
        elif kind == "pounce":
            st.flash_action_aim_x = clamp(
                tx, PLAY.x + ws(85), PLAY.right - ws(85))
            st.flash_action_aim_y = clamp(
                ty, PLAY.y + ws(85), PLAY.bottom - ws(85))
            n.timers["twin_pounce_cd"] = 5.5 * self._twin_cd_scale()
            self._twin_set_ring_delay()
        else:
            st.flash_action_aim_x, st.flash_action_aim_y = tx, ty
            n.timers["twin_slash_cd"] = 3.0 * self._twin_cd_scale()
        return True

    def _twin_finish_flash_action(self):
        st = self.twin_state
        kind = st.flash_action
        self._twin_cancel_flash_action()
        if st.flash is not None and st.flash.alive:
            # 各自独立收招空拍：快反冲刺强制 0.45s 刹车，其余 0.65s，不再卡住 pro。
            brake = 0.45 if kind == "dash" else 0.65
            st.flash.timers["twin_rest"] = max(
                st.flash.timers.get("twin_rest", 0.0), brake)
            if st.flash_hallucination:
                st.flash.timers["twin_overheat"] = max(
                    st.flash.timers.get("twin_overheat", 0.0), TWIN_OVERHEAT_S)

    def _twin_flash_hit_player(self, damage, bypass_iframe=False):
        hit = self._twin_hit_player(
            damage, self.twin_state.flash, bypass_iframe=bypass_iframe)
        # 协同态下瘦猫近战命中同步造成少量画质干扰（防侵蚀期内免疫）。
        if hit and self.twin_state.link_state == "synced":
            self._twin_apply_quality_drain(
                TWIN_FLASH_HIT_QUALITY_CHIP, refresh_t=4.5)
        return hit

    def _twin_flash_flank_move(self, n, tx, ty, dt):
        """近身技能冷却时绕侧走位，尝试与 pro 形成夹角而不僵立贴脸。"""
        st = self.twin_state
        dx, dy = n.x - tx, n.y - ty
        d = math.hypot(dx, dy)
        if d < 1e-3:
            dx, dy, d = 1.0, 0.0, 1.0
        orbit_dir = float(n.data.get("twin_orbit_dir", 1.0) or 1.0)
        # 切线绕行 + 维持 ws(115) 缠斗距离；若靠近 pro 则朝另一侧绕开。
        rx, ry = dx / d, dy / d
        tx_dir, ty_dir = -ry * orbit_dir, rx * orbit_dir
        radial = clamp((ws(115) - d) / max(ws(60), 1.0), -1.0, 1.0)
        vx = tx_dir * 0.85 + rx * radial * 0.55
        vy = ty_dir * 0.85 + ry * radial * 0.55
        if st.pro is not None and st.pro.alive and not st.pro.data.get("twin_downed"):
            pdx, pdy = n.x - st.pro.x, n.y - st.pro.y
            pd = math.hypot(pdx, pdy)
            if 1e-3 < pd < ws(180):
                vx += pdx / pd * 0.55
                vy += pdy / pd * 0.55
        norm = math.hypot(vx, vy) or 1.0
        step = wf(TWIN_FLASH_SPEED * 0.85) * self._twin_speed_mult(n) * dt
        nx = clamp(n.x + vx / norm * step, PLAY.x + n.r, PLAY.right - n.r)
        ny = clamp(n.y + vy / norm * step, PLAY.y + n.r, PLAY.bottom - n.r)
        if abs(nx - n.x) + abs(ny - n.y) < step * 0.25:
            n.data["twin_orbit_dir"] = -orbit_dir
        n.x, n.y = nx, ny

    def _twin_update_flash(self, n, dt):
        st = self.twin_state
        if n is None or not n.alive or n.data.get("twin_downed"):
            return
        if n.stun > 0.0 or n.timers.get("twin_overheat", 0.0) > 0.0:
            return
        if st.split_stun_t > 0.0:
            return
        if st.flash_action:
            self._twin_advance_flash(n, dt)
            return
        if st.synergy_active or st.rest_t > 0.0 or st.entry_delay_t > 0.0:
            return
        if n.timers.get("twin_rest", 0.0) > 0.0:
            return

        px, py = self.player_node.x, self.player_node.y
        tx, ty = (self._twin_player_old_pos(0.5) if st.flash_hallucination
                  else (px, py))
        d = vdist(n.x, n.y, px, py)

        if st.downed_who == "pro":
            # 构建期存活者：在构建圈边缘激进护主，玩家可在圈外勾引冲刺/扑击将其骗出 ws(260) 暂停构建。
            dd = vdist(n.x, n.y, st.pro.x, st.pro.y)
            if dd > ws(TWIN_BUILD_PAUSE_RADIUS):
                # 已脱圈导致构建暂停：优先冲回圈内恢复构建，仅玩家贴身堵路时挥爪。
                self._twin_move_toward(n, st.pro.x, st.pro.y, dt,
                                       TWIN_FLASH_SPEED * 1.05, stop=ws(175))
                if d < ws(130) and n.timers.get("twin_slash_cd", 0.0) <= 0.0:
                    self._twin_start_flash_action(n, "slash")
                return
            # 圈内护主：抢占朝向玩家的构建圈边缘点，并对圈边/圈外勾引出招。
            gx, gy = px - st.pro.x, py - st.pro.y
            gd = math.hypot(gx, gy) or 1.0
            guard_r = min(gd, ws(170))
            guard_x = clamp(st.pro.x + gx / gd * guard_r,
                            PLAY.x + n.r, PLAY.right - n.r)
            guard_y = clamp(st.pro.y + gy / gd * guard_r,
                            PLAY.y + n.r, PLAY.bottom - n.r)
            self._twin_move_toward(n, guard_x, guard_y, dt,
                                   TWIN_FLASH_SPEED, stop=ws(28))
            d = vdist(n.x, n.y, px, py)
            if d < ws(150) and n.timers.get("twin_slash_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "slash")
            elif ws(150) <= d <= ws(360) \
                    and n.timers.get("twin_pounce_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "pounce")
            elif ws(240) <= d <= ws(430) \
                    and n.timers.get("twin_dash_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "dash")
            return

        # 常规 / 失衡追猎：远距快反冲刺或加速追猎；中距闪现扑击；近距急躁爪击，无距离死区。
        if d > ws(340):
            if n.timers.get("twin_dash_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "dash")
                return
            self._twin_move_toward(n, tx, ty, dt,
                                   TWIN_FLASH_SPEED * 1.18, stop=ws(115))
            d = vdist(n.x, n.y, px, py)
            if d <= ws(360) and n.timers.get("twin_pounce_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "pounce")
            return

        if d >= ws(150):
            if n.timers.get("twin_pounce_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "pounce")
                return
            if d >= ws(230) and n.timers.get("twin_dash_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "dash")
                return
            self._twin_move_toward(n, tx, ty, dt,
                                   TWIN_FLASH_SPEED, stop=ws(110))
            if vdist(n.x, n.y, px, py) < ws(150) \
                    and n.timers.get("twin_slash_cd", 0.0) <= 0.0:
                self._twin_start_flash_action(n, "slash")
            return

        # 近距（< ws(150)）
        if n.timers.get("twin_slash_cd", 0.0) <= 0.0:
            self._twin_start_flash_action(n, "slash")
            return
        if d >= ws(95) and n.timers.get("twin_pounce_cd", 0.0) <= 0.0:
            self._twin_start_flash_action(n, "pounce")
            return
        self._twin_flash_flank_move(n, tx, ty, dt)

    def _twin_move_toward(self, n, tx, ty, dt, speed, stop=0.0):
        dx, dy = tx - n.x, ty - n.y
        d = math.hypot(dx, dy) or 1.0
        if d > max(stop, 1.0):
            step = min(d - stop, wf(speed) * self._twin_speed_mult(n) * dt)
            n.x = clamp(n.x + dx / d * step,
                        PLAY.x + n.r, PLAY.right - n.r)
            n.y = clamp(n.y + dy / d * step,
                        PLAY.y + n.r, PLAY.bottom - n.r)

    def _twin_flash_cone_hit(self, n):
        st = self.twin_state
        px, py = self.player_node.x, self.player_node.y
        if vdist(n.x, n.y, px, py) > ws(125) + PLAYER_R * 0.4:
            return False
        dx = st.flash_action_aim_x - st.flash_action_from_x
        dy = st.flash_action_aim_y - st.flash_action_from_y
        aim = math.atan2(dy, dx) if math.hypot(dx, dy) >= 1e-3 else 0.0
        ang = math.atan2(py - n.y, px - n.x)
        diff = abs((ang - aim + math.pi) % math.tau - math.pi)
        return diff <= math.pi / 4.0

    def _twin_advance_flash(self, n, dt):
        st = self.twin_state
        kind = st.flash_action
        st.flash_action_t = max(0.0, st.flash_action_t - dt)
        if st.flash_action_phase == "windup":
            if st.flash_action_t > 0.0:
                return
            if kind == "dash":
                st.flash_action_phase = "dash"
                st.flash_action_t = 0.18
                st.flash_action_from_x, st.flash_action_from_y = n.x, n.y
                st.flash_action_hit = False
                self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
                return
            if kind == "pounce":
                n.x, n.y = st.flash_action_aim_x, st.flash_action_aim_y
                self.bus.emit(events.BATTLE_EXPLODE, x=n.x, y=n.y,
                              radius=ws(85), color=CYAN, dud=False)
                hit = vdist(n.x, n.y, self.player_node.x,
                            self.player_node.y) <= ws(85) + PLAYER_R * 0.35
                if hit:
                    self._twin_flash_hit_player(12)
                if (not hit) and st.flash_hallucination:
                    n.timers["twin_overheat"] = max(
                        n.timers.get("twin_overheat", 0.0), TWIN_OVERHEAT_S)
                self._twin_finish_flash_action()
                return
            # slash：二连扇形挥爪，段间 0.3s；冲刺无敌帧可穿背或撤出。
            self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
            if self._twin_flash_cone_hit(n):
                self._twin_flash_hit_player(5)
            st.flash_action_phase = "slash_followup"
            st.flash_action_t = 0.3
            return
        if st.flash_action_phase == "dash":
            dist = st.flash_action_distance
            total = 0.18
            prev_x, prev_y = n.x, n.y
            if dist > 0:
                step = dist / total * dt
                dx = st.flash_action_aim_x - st.flash_action_from_x
                dy = st.flash_action_aim_y - st.flash_action_from_y
                d = math.hypot(dx, dy) or 1.0
                n.x = clamp(n.x + dx / d * step,
                            PLAY.x + n.r, PLAY.right - n.r)
                n.y = clamp(n.y + dy / d * step,
                            PLAY.y + n.r, PLAY.bottom - n.r)
            if st.flash_action_t <= 0.0:
                n.x = clamp(st.flash_action_aim_x,
                            PLAY.x + n.r, PLAY.right - n.r)
                n.y = clamp(st.flash_action_aim_y,
                            PLAY.y + n.r, PLAY.bottom - n.r)
            # 沿本帧冲刺线段判定，宽度 ws(62) 与地面预警带严格对齐，杜绝高帧步穿模。
            if (not st.flash_action_hit
                    and seg_point_dist(self.player_node.x, self.player_node.y,
                                       prev_x, prev_y, n.x, n.y)
                    <= ws(31) + PLAYER_R * 0.4):
                if self._twin_flash_hit_player(10):
                    st.flash_action_hit = True
            if st.flash_action_t <= 0.0:
                self._twin_finish_flash_action()
            return
        if st.flash_action_phase == "slash_followup":
            if st.flash_action_t <= 0.0:
                self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)
                if self._twin_flash_cone_hit(n):
                    self._twin_flash_hit_player(5, bypass_iframe=True)
                self._twin_finish_flash_action()

    # ------------------------------------------------------------ pro AI
    def _twin_fire_projectiles(self, n, angles, speed, dmg, radius, color,
                               praise=False):
        sp = wf(speed * self._twin_rage_speed_mult())
        r = ws(radius)
        shot_dmg = 0.0 if praise else float(dmg) * self._twin_rage_dmg_mult()
        for ang in angles:
            self.projectiles.append(Projectile(
                n.x, n.y, math.cos(ang) * sp, math.sin(ang) * sp,
                r, shot_dmg, color, praise=praise))
        self.bus.emit(events.BATTLE_ENEMY_SHOT, node=n)

    def _twin_fire_fan(self, n, cd_mult=1.0, extra_offset=0.0, count_override=None):
        st = self.twin_state
        if st.pro_thinking_blocked:
            tx, ty = self.player_node.x, self.player_node.y
        else:
            tx = self.player_node.x + getattr(self.player_node, "vx", 0.0) * 0.18
            ty = self.player_node.y + getattr(self.player_node, "vy", 0.0) * 0.18
        ang = math.atan2(ty - n.y, tx - n.x) + extra_offset
        count = count_override if count_override is not None else (
            7 if st.revive_tier >= 1 else 5)
        step = math.radians(15.0 if count == 5 else 13.0)
        mid = (count - 1) / 2.0
        angles = [ang + (i - mid) * step for i in range(count)]
        self._twin_fire_projectiles(n, angles, 200, 5.0, 6, GOLD)
        n.timers["twin_fan_cd"] = 3.2 * cd_mult * self._twin_cd_scale()

    def _twin_fire_ring(self, n):
        ang0 = self.time * 0.25
        angles = [ang0 + i * math.tau / 12.0 for i in range(12)
                  if i not in (0, 6)]
        self._twin_fire_projectiles(n, angles, 165, 5.0, 7, MAGENTA)
        n.timers["twin_ring_cd"] = 9.0 * self._twin_cd_scale()

    def _twin_fire_praise(self, n):
        ang = math.atan2(self.player_node.y - n.y,
                         self.player_node.x - n.x)
        half = math.radians(32.0)
        angles = [ang - half + half * 2 * i / 6.0 for i in range(7)]
        self._twin_fire_projectiles(
            n, angles, 195, 0.0, 12, (255, 176, 206), praise=True)
        n.timers["twin_praise_cd"] = 9.0 * self._twin_cd_scale()

    def _twin_pro_hover_move(self, n, dt):
        """pro 缓慢悬浮微调：维持远程控场间距，避免贴角或与 flash 重叠遮挡路由。"""
        st = self.twin_state
        px, py = self.player_node.x, self.player_node.y
        dx, dy = n.x - px, n.y - py
        d = math.hypot(dx, dy)
        if d < 1e-3:
            dx, dy, d = 1.0, 0.0, 1.0
        rx, ry = dx / d, dy / d
        vx, vy = 0.0, 0.0
        if d > ws(420):
            vx -= rx * 1.0
            vy -= ry * 1.0
        elif d < ws(195):
            # 玩家贴近时后撤，并向场地中心微偏，避免把自己逼进死角。
            cx, cy = PLAY.centerx - n.x, PLAY.centery - n.y
            cd = math.hypot(cx, cy) or 1.0
            vx += rx * 0.85 + cx / cd * 0.35
            vy += ry * 0.85 + cy / cd * 0.35
        else:
            # 理想射程内缓慢横向飘动，保持弹道角度变化。
            orbit = float(n.data.get("twin_orbit_dir", -1.0) or -1.0)
            vx += -ry * orbit * 0.55
            vy += rx * orbit * 0.55
        # 与存活的 flash 保持至少 ws(240) 间距，保证 ROUTER ✦ 与双链始终舒展可剪。
        if st.flash is not None and st.flash.alive \
                and not st.flash.data.get("twin_downed"):
            fdx, fdy = n.x - st.flash.x, n.y - st.flash.y
            fd = math.hypot(fdx, fdy)
            if 1e-3 < fd < ws(240):
                push = (ws(240) - fd) / ws(240)
                vx += fdx / fd * (0.75 * push)
                vy += fdy / fd * (0.75 * push)
        norm = math.hypot(vx, vy)
        if norm > 0.05:
            speed = TWIN_PRO_SPEED * min(1.0, norm)
            step = wf(speed) * self._twin_speed_mult(n) * dt
            nx = clamp(n.x + vx / norm * step, PLAY.x + n.r, PLAY.right - n.r)
            ny = clamp(n.y + vy / norm * step, PLAY.y + n.r, PLAY.bottom - n.r)
            if abs(nx - n.x) + abs(ny - n.y) < step * 0.25:
                n.data["twin_orbit_dir"] = -float(
                    n.data.get("twin_orbit_dir", -1.0) or -1.0)
            n.x, n.y = nx, ny

    def _twin_update_pro(self, n, dt):
        st = self.twin_state
        if n is None or not n.alive or n.data.get("twin_downed"):
            return
        if n.stun > 0.0 or st.split_stun_t > 0.0:
            return
        if st.pro_action:
            st.pro_action_t = max(0.0, st.pro_action_t - dt)
            if st.pro_action_t <= 0.0:
                kind = st.pro_action
                if kind == "ring":
                    self._twin_fire_ring(n)
                elif kind == "praise":
                    self._twin_fire_praise(n)
                self._twin_cancel_pro_action()
                n.timers["twin_rest"] = max(
                    n.timers.get("twin_rest", 0.0), 0.65)
            return
        if st.synergy_active or st.rest_t > 0.0 or st.entry_delay_t > 0.0:
            return
        if st.downed_who == "flash":
            # 构建期存活者（不再是木桩！）：守圈拉展重构连线 + 缓慢引力牵引 + 轮转扇弹/近身护身环 + 轻度画质压迫。
            # 玩家剪断重构连线可打退 3s、硬直 1.5s 并打断牵引/净化画质。
            st.pull_active = True
            self._twin_pull_player_toward(n.x, n.y, dt, speed=TWIN_PULL_SPEED * 1.05)
            fx, fy = st.flash.x, st.flash.y
            dx, dy = fx - self.player_node.x, fy - self.player_node.y
            dd = math.hypot(dx, dy) or 1.0
            anchor_x = clamp(fx + dx / dd * ws(105),
                             PLAY.x + n.r, PLAY.right - n.r)
            anchor_y = clamp(fy + dy / dd * ws(105),
                             PLAY.y + n.r, PLAY.bottom - n.r)
            self._twin_move_toward(n, anchor_x, anchor_y, dt,
                                   TWIN_PRO_SPEED, stop=ws(24))
            d_build = vdist(n.x, n.y, self.player_node.x, self.player_node.y)
            if d_build <= ws(280):
                self._twin_apply_quality_drain(10.0 * dt, refresh_t=3.5)
            if n.timers.get("twin_rest", 0.0) <= 0.0:
                if d_build < ws(230) and n.timers.get("twin_ring_cd", 0.0) <= 0.0:
                    st.pro_action = "ring"
                    st.pro_action_total = 0.75
                    st.pro_action_t = 0.75
                elif n.timers.get("twin_fan_cd", 0.0) <= 0.0:
                    self._twin_fire_fan(n, cd_mult=0.80)
            return
        if st.downed_who is not None:
            return

        if st.collapse_active:
            return

        # 瘦猫永久阵亡后，胖猫二连扇弹收尾补发。
        if st.pro_followup_t > 0.0:
            st.pro_followup_t = max(0.0, st.pro_followup_t - dt)
            if st.pro_followup_t <= 0.0:
                self._twin_fire_fan(
                    n, cd_mult=0.85, extra_offset=math.radians(6.5),
                    count_override=5)

        self._twin_pro_hover_move(n, dt)
        if n.timers.get("twin_rest", 0.0) > 0.0:
            return

        d = vdist(n.x, n.y, self.player_node.x, self.player_node.y)
        ring_range = ws(300) if st.pro_enraged_solo else ws(220)
        if d < ring_range and n.timers.get("twin_ring_cd", 0.0) <= 0.0 \
                and n.timers.get("twin_ring_delay", 0.0) <= 0.0:
            st.pro_action = "ring"
            st.pro_action_total = 0.75
            st.pro_action_t = 0.75
            return
        if n.timers.get("twin_praise_cd", 0.0) <= 0.0:
            st.pro_action = "praise"
            st.pro_action_total = 0.85
            st.pro_action_t = 0.85
            return
        if n.timers.get("twin_fan_cd", 0.0) <= 0.0:
            self._twin_fire_fan(n)
            if st.pro_enraged_solo:
                st.pro_followup_t = 0.35

    # ------------------------------------------------------------ 胖猫领域技：上下文坍缩
    def _twin_start_collapse(self):
        st = self.twin_state
        n = st.pro
        if n is None or not n.alive or n.data.get("twin_downed"):
            return False
        st.collapse_active = True
        st.collapse_phase = "windup"
        st.collapse_total_t = TWIN_COLLAPSE_WINDUP_S
        st.collapse_t = TWIN_COLLAPSE_WINDUP_S
        st.collapse_r = ws(TWIN_COLLAPSE_SAFE_R)
        st.collapse_pulse_t = 0.0
        # 在距离玩家 ws(230) 处落一个可达安全区，逼迫玩家移动进圈或剪断 pro 链打断。
        px, py = self.player_node.x, self.player_node.y
        ang = math.atan2(PLAY.centery - py, PLAY.centerx - px) + 0.65
        sx = clamp(px + math.cos(ang) * ws(230),
                   PLAY.x + st.collapse_r + ws(20),
                   PLAY.right - st.collapse_r - ws(20))
        sy = clamp(py + math.sin(ang) * ws(230),
                   PLAY.y + st.collapse_r + ws(20),
                   PLAY.bottom - st.collapse_r - ws(20))
        st.collapse_x, st.collapse_y = sx, sy
        st.collapse_in_safe = vdist(px, py, sx, sy) <= st.collapse_r
        st.collapse_cd = TWIN_COLLAPSE_CD_S * self._twin_cd_scale()
        self._twin_cancel_pro_action()
        self.toast("上下文坍缩：%.1f 秒后安全区外持续掉画质（进圈或剪 pro 链打断）"
                   % TWIN_COLLAPSE_WINDUP_S, 2.0)
        return True

    def _twin_update_collapse(self, dt):
        st = self.twin_state
        if not st.collapse_active:
            return
        if (st.pro is None or not st.pro.alive or st.pro.data.get("twin_downed")
                or st.pro.stun > 0.0 or st.pro_thinking_blocked
                or st.split_stun_t > 0.0):
            self._twin_cancel_collapse()
            return
        px, py = self.player_node.x, self.player_node.y
        st.collapse_in_safe = (
            vdist(px, py, st.collapse_x, st.collapse_y) <= st.collapse_r)
        st.collapse_t = max(0.0, st.collapse_t - dt)
        if st.collapse_phase == "windup":
            if st.collapse_t <= 0.0:
                st.collapse_phase = "active"
                st.collapse_total_t = TWIN_COLLAPSE_ACTIVE_S
                st.collapse_t = TWIN_COLLAPSE_ACTIVE_S
                st.collapse_pulse_t = 0.9
                self.bus.emit(events.BATTLE_EXPLODE, x=st.pro.x, y=st.pro.y,
                              radius=ws(140), color=MAGENTA, dud=False)
            return
        # active：安全区外持续压低画质 + 轻微向胖猫吸引 + 定时慢速脉冲弹。
        st.pull_active = True
        self._twin_pull_player_toward(
            st.pro.x, st.pro.y, dt, speed=TWIN_PULL_SPEED * 0.85)
        if not st.collapse_in_safe:
            self._twin_apply_quality_drain(
                TWIN_COLLAPSE_DRAIN_PER_S * dt, refresh_t=2.8)
        st.collapse_pulse_t -= dt
        if st.collapse_pulse_t <= 0.0:
            st.collapse_pulse_t = 1.15
            ang0 = self.time * 0.6
            angles = [ang0 + i * math.tau / 6.0 for i in range(6)]
            self._twin_fire_projectiles(st.pro, angles, 155, 5.0, 6, MAGENTA)
        if st.collapse_t <= 0.0:
            self._twin_cancel_collapse()
            st.pro.timers["twin_rest"] = max(
                st.pro.timers.get("twin_rest", 0.0), 0.75)

    # ------------------------------------------------------------ 协同技
    def _twin_start_synergy(self):
        st = self.twin_state
        st.synergy_active = True
        st.synergy_phase = "thinking"
        st.synergy_total_t = 1.8 if st.revive_tier >= 1 else 2.2
        st.synergy_t = st.synergy_total_t
        st.synergy_x = clamp(self.player_node.x,
                             PLAY.x + ws(110), PLAY.right - ws(110))
        st.synergy_y = clamp(self.player_node.y,
                             PLAY.y + ws(110), PLAY.bottom - ws(110))
        st.synergy_angle = (self.time * 0.31 + 0.35) % math.pi
        st.synergy_cd = 14.0 * self._twin_cd_scale()
        self._twin_cancel_flash_action()
        self._twin_cancel_pro_action()
        self.toast("多模态推演：THINKING...", 1.2)

    def _twin_synergy_laser_hits(self, px, py, x, y, ang):
        dx, dy = math.cos(ang), math.sin(ang)
        for sign in (1.0, -1.0):
            # 两条线分别是通过交点的 ang 与 ang+90°。
            ex, ey = x + dx * 3000.0 * sign, y + dy * 3000.0 * sign
            if seg_point_dist(px, py, x, y, ex, ey) <= ws(15):
                return True
        return False

    def _twin_update_synergy(self, dt):
        st = self.twin_state
        if not st.synergy_active:
            return
        st.synergy_t = max(0.0, st.synergy_t - dt)
        if st.synergy_t > 0.0:
            return
        if st.synergy_phase == "thinking":
            # 两条穿过交点的交叉扫描线；画面朝向由 UI 读取 angle 绘制。
            self.bus.emit(events.BATTLE_ENEMY_SHOT, node=st.pro)
            if self._twin_synergy_laser_hits(
                    self.player_node.x, self.player_node.y,
                    st.synergy_x, st.synergy_y, st.synergy_angle) \
                    or self._twin_synergy_laser_hits(
                        self.player_node.x, self.player_node.y,
                        st.synergy_x, st.synergy_y,
                        st.synergy_angle + math.pi / 2.0):
                self._twin_hit_player(8.0, st.pro)
            st.synergy_phase = "after"
            st.synergy_t = 0.4
            return
        if st.synergy_phase == "after":
            if (st.flash is not None and st.flash.alive
                    and not st.flash.data.get("twin_downed")
                    and st.flash.stun <= 0.0):
                if st.head_flash_alive:
                    tx, ty = st.synergy_x, st.synergy_y
                else:
                    tx, ty = self._twin_player_old_pos(0.5)
                st.flash.x = clamp(tx, PLAY.x + st.flash.r,
                                   PLAY.right - st.flash.r)
                st.flash.y = clamp(ty, PLAY.y + st.flash.r,
                                   PLAY.bottom - st.flash.r)
                self.bus.emit(events.BATTLE_EXPLODE, x=st.flash.x, y=st.flash.y,
                              radius=ws(110), color=CYAN, dud=False)
                if vdist(st.flash.x, st.flash.y,
                         self.player_node.x, self.player_node.y) <= ws(110):
                    self._twin_flash_hit_player(11, bypass_iframe=True)
                if not st.head_flash_alive:
                    st.flash.timers["twin_overheat"] = max(
                        st.flash.timers.get("twin_overheat", 0.0),
                        TWIN_OVERHEAT_S)
            self._twin_cancel_synergy()
            st.rest_t = max(st.rest_t, 1.0)

    # ------------------------------------------------------------ 兜底 / 更新入口
    def _twin_hand_has_cut(self):
        return any(c is not None and c.key in TWIN_CUT_KEYS
                   for c in self.hand.slots)

    def _twin_pile_has_cut(self):
        return any(c is not None and c.key in TWIN_CUT_KEYS
                   for c in self.pile)

    def _twin_reset_cut_count(self):
        st = self.twin_state
        n = sum(1 for c in self.hand.slots
                if c is not None and c.special_def is TWIN_RESET_CUT_DEF)
        return n + st.reset_cut_pending

    def twin_grant_reset_cut(self, tag="sync"):
        st = self.twin_state
        if not st.active or self._twin_reset_cut_count() >= 1:
            return None
        if self._twin_hand_has_cut():
            return None
        st.reset_cut_pending += 1
        st.reset_cut_given += 1
        card = self.twin_take_pending_cut()
        if card is None:
            self.toast("「断开对话」待领取：腾出一个手牌槽", 2.0)
        else:
            self.toast("获得临时牌「断开对话」：0 费、不占内存、一次", 2.4)
        return card

    def twin_take_pending_cut(self):
        st = self.twin_state
        if not st.active or st.reset_cut_pending <= 0:
            return None
        if self.hand.free_slots() <= 0:
            return None
        card = Card("CUT", special_def=TWIN_RESET_CUT_DEF)
        where = self.hand.add(card)
        if where is None:
            return None
        st.reset_cut_pending = max(0, st.reset_cut_pending - 1)
        self.bus.emit(events.BATTLE_DRAW, player=self.player_node, card=card)
        return card

    def _twin_update_reset_cut(self, dt):
        st = self.twin_state
        if not st.active:
            return
        can_cut = (self._twin_hand_has_cut() or self._twin_pile_has_cut())
        if st.link_state == "synced" and not can_cut \
                and st.reset_cut_pending <= 0:
            st.synced_no_cut_t += dt
            if st.synced_no_cut_t >= TWIN_RESET_CUT_S:
                st.synced_no_cut_t = 0.0
                self.twin_grant_reset_cut("sync")
        else:
            st.synced_no_cut_t = 0.0

    def twin_update(self, dt):
        st = self.twin_state
        if not st.active:
            return
        # 全场时停冻结双子行动、协同读条与构建计时（普通 1.8s / 升级 2.5s / 测试默认 1.5s）。
        if self.timestop_t > float(getattr(self, "timestop_boss_cutoff", 1.5)):
            return
        self.twin_take_pending_cut()
        self._twin_sync_router(dt)
        self._twin_record_history()
        for n in (st.flash, st.pro):
            if n is not None and n.alive:
                self._twin_tick_node_timers(n, dt)
        if st.praise_t > 0.0:
            st.praise_t = max(0.0, st.praise_t - dt)
            if st.praise_t <= 0.0:
                st.praise_penalty = 0.0
        self.twin_praise_t = st.praise_t
        self.twin_praise_penalty = st.praise_penalty
        if st.quality_immune_t > 0.0:
            st.quality_immune_t = max(0.0, st.quality_immune_t - dt)
        if st.rage_warned_t > 0.0:
            st.rage_warned_t = max(0.0, st.rage_warned_t - dt)

        # 协同态持续算力压制：双链完好且已开战时，每秒缓慢侵蚀 -2.5 画质，逼迫玩家主动剪断 pro 链净化。
        if (st.link_state == "synced" and st.downed_who is None
                and st.entry_delay_t <= 0.0 and st.split_stun_t <= 0.0
                and st.quality_immune_t <= 0.0
                and st.pro is not None and st.pro.alive and st.pro.stun <= 0.0):
            self._twin_apply_quality_drain(
                TWIN_SYNCED_DRAIN_PER_S * dt, refresh_t=2.5)

        # 低画质双向博弈：玩家画质越低，双猫同步过拟合亢奋（<50 档1 / <25 档2）。
        q_now = self.quality()
        new_rage = 2 if q_now < 25.0 else (1 if q_now < 50.0 else 0)
        if new_rage > st.rage_tier and st.rage_warned_t <= 0.0:
            st.rage_warned_t = 8.0
            self.toast("低画质警戒：极其猫进入过拟合亢奋（剪断 pro 链可净化画质）！", 2.0)
        st.rage_tier = new_rage

        st.pull_active = False
        st.entry_delay_t = max(0.0, st.entry_delay_t - dt)
        st.rest_t = max(0.0, st.rest_t - dt)
        st.synergy_cd = max(0.0, st.synergy_cd - dt)
        st.collapse_cd = max(0.0, st.collapse_cd - dt)
        if st.downed_who is None:
            self._twin_update_links(dt)
        else:
            self._twin_update_downed(dt)

        if st.synergy_active:
            self._twin_update_synergy(dt)
        elif not st.synergy_active:
            if st.downed_who is None:
                if (st.link_state == "synced" and st.synergy_cd <= 0.0
                        and not st.collapse_active
                        and st.rest_t <= 0.0 and st.entry_delay_t <= 0.0
                        and st.split_stun_t <= 0.0
                        and st.flash is not None and st.flash.alive
                        and st.pro is not None and st.pro.alive
                        and st.flash.stun <= 0.0 and st.pro.stun <= 0.0
                        and st.flash.timers.get("twin_overheat", 0.0) <= 0.0
                        and not st.pro_thinking_blocked
                        and not st.flash_hallucination
                        and st.flash_action == "" and st.pro_action == ""):
                    self._twin_start_synergy()
                else:
                    if st.collapse_active:
                        self._twin_update_collapse(dt)
                    elif (st.collapse_cd <= 0.0 and st.rest_t <= 0.0
                            and st.entry_delay_t <= 0.0
                            and st.split_stun_t <= 0.0
                            and not st.pro_thinking_blocked
                            and st.pro_action == ""
                            and st.pro is not None and st.pro.alive
                            and st.pro.stun <= 0.0):
                        self._twin_start_collapse()
                    self._twin_update_flash(st.flash, dt)
                    self._twin_update_pro(st.pro, dt)
            elif st.downed_who == "flash":
                if st.rewind_t <= 0.0:
                    self._twin_update_pro(st.pro, dt)
            elif st.downed_who == "pro":
                if st.rewind_t <= 0.0:
                    self._twin_update_flash(st.flash, dt)
        self._twin_update_reset_cut(dt)

    def twin_apply_praise(self):
        st = self.twin_state
        if not st.active:
            return
        if st.quality_immune_t > 0.0:
            self.toast("画质防侵蚀生效中：免疫极其赞美", 1.4)
            return
        st.praise_penalty = min(
            TWIN_PRAISE_MAX_PENALTY, st.praise_penalty + TWIN_PRAISE_PENALTY)
        st.praise_t = TWIN_PRAISE_S
        self.twin_praise_t = st.praise_t
        self.twin_praise_penalty = st.praise_penalty
        self.toast("极其赞美：画质污染 -%.0f（持续 %.0f 秒，剪 pro 链可净化）"
                   % (st.praise_penalty, TWIN_PRAISE_S), 1.8)
