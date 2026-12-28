# -*- coding: utf-8 -*-
"""广告弹窗组机制（AD_SERVER / AD_LOADER / POPUP）。

服务条款计时与违约机制已移除（self.contract 恒为 None），界面不再显示
顶部条款栏与多余的 clause_anchor 锚点边。

广告弹窗组精简为直观三步循环：
1. AD_LOADER 只要与 AD_SERVER 保持金色供能边（ad_feed），就周期性刷出 POPUP（场上最多 2 个）；
   剪断金色 ad_feed 边或击杀加载器即可停刷。
2. 每个存活 POPUP 遮挡 1 个手牌槽，并为 AD_SERVER 提供 +15 护盾。
3. 剪断弹窗上的青色关闭边（ad_close）或直接击破 POPUP，立刻解锁手牌槽、
   削去 AD_SERVER 15 护盾，并令 AD_SERVER 暴露易伤 3.5 秒（+25% 受伤）。
"""
from .deps import *

POPUP_EXPOSE_TIME = 3.5


class ContractsMixin:
    # ------------------------------------------------------------ lifecycle
    def init_contract(self):
        """初始化广告弹窗组联动；不再创建服务条款。"""
        self.contract = None
        self._ad_guide_seen = set()
        self._init_popup_ad_group()

    def _init_popup_ad_group(self):
        servers = [n for n in self.graph.nodes
                   if n.alive and n.kind == "AD_SERVER"]
        loaders = [n for n in self.graph.nodes
                   if n.alive and n.kind == "AD_LOADER"]
        popups = [n for n in self.graph.nodes
                  if n.alive and n.kind == "POPUP"]
        if not (servers or loaders or popups):
            return
        source = servers[0] if servers else None
        for srv in servers:
            srv.data.setdefault("exposed_t", 0.0)
            srv.data.setdefault("shield_hp", 0.0)
        if source is not None:
            for loader in loaders:
                self._ensure_action_edge(source, loader, "ad_feed")
        for popup in popups:
            self._ensure_popup_close_edge(popup)
            if source is not None and popup.data.get("popup_source_uid") is None:
                popup.data["popup_source_uid"] = source.uid
                source.data["shield_hp"] = (
                    float(source.data.get("shield_hp", 0.0) or 0.0)
                    + APP_POPUP_SHIELD
                )
        self._assign_popup_slots()
        if not self.room.get("hint"):
            self.toast(
                "广告组：弹窗封手牌并给广告源加盾｜剪青色关闭线破盾，剪金色供能线停刷！",
                5.0,
            )

    def update_contract(self, dt):
        """只推进广告源的暴露倒计时，无条款违约惩罚。"""
        for n in self.graph.nodes:
            if not n.alive:
                continue
            if n.data.get("exposed_t", 0.0) > 0:
                n.data["exposed_t"] = max(0.0, float(n.data["exposed_t"]) - dt)

    def _end_contract(self, state):
        self.contract = None

    def _refresh_contract_targets(self):
        """无服务条款锁定，所有敌对单位保持正常可选中。"""
        return

    # ------------------------------------------------------------ links
    def _ensure_action_edge(self, src, dst, flag):
        """建立带功能标记的 WEAK 边（不计入 refcount / GC）。"""
        if src is None or dst is None or not src.alive or not dst.alive:
            return None
        for e in self.graph.edges:
            if e.alive and e.src is src and e.dst is dst and e.kind == WEAK:
                setattr(e, flag, True)
                e.functional = True
                return e
        e = self.graph.add_edge(src, dst, WEAK, unique=False)
        if e is not None:
            setattr(e, flag, True)
            e.functional = True
        return e

    def _ensure_popup_close_edge(self, popup):
        """给弹窗连一条简洁的青色关闭线（优先连向广告源，避免满屏拉线到顶部 ROOT）。"""
        anchor = self._popup_source(popup)
        if anchor is None or not anchor.alive or anchor is popup:
            anchor = self.root or next(
                (n for n in self.graph.nodes if n.kind == "ROOT"), None)
        if anchor is None or anchor is popup:
            return None
        return self._ensure_action_edge(popup, anchor, "ad_close")

    # ------------------------------------------------------------ popup group
    def slot_blocked(self, idx):
        if hasattr(self, "captcha_slot_blocked") and self.captcha_slot_blocked(idx):
            return True
        return any(
            n.alive and n.kind == "POPUP" and n.data.get("block_slot") == idx
            for n in self.graph.nodes
        )

    def _assign_popup_slots(self):
        for n in list(self.graph.nodes):
            if not n.alive or n.kind != "POPUP":
                continue
            if n.data.get("block_slot") is not None:
                continue
            n.data["block_slot"] = self._pick_popup_slot()

    def _pick_popup_slot(self):
        """Deterministic blocked hand slot; never blocks the only playable card."""
        blocked = {n.data.get("block_slot") for n in self.graph.nodes
                   if n.alive and n.kind == "POPUP"}
        occupied = [i for i, card in enumerate(self.hand.slots)
                    if card is not None and i not in blocked]
        if len(occupied) >= 2:
            for i in occupied:
                if i != self.selected:
                    return i
            return occupied[0]
        empty = [i for i in range(len(self.hand.slots))
                 if self.hand.slots[i] is None and i not in blocked]
        if empty:
            return empty[0]
        return None

    def _popup_source(self, popup):
        uid = popup.data.get("popup_source_uid")
        n = self.graph.node_by_uid(uid) if uid is not None else None
        if n is not None and n.alive and n.kind == "AD_SERVER":
            return n
        return next(
            (x for x in self.graph.nodes if x.alive and x.kind == "AD_SERVER"),
            None,
        )

    def _spawn_popup(self, loader):
        if sum(1 for n in self.graph.nodes
               if n.alive and n.kind == "POPUP") >= APP_POPUP_MAX:
            return None
        source = None
        for e in self.graph.incoming(loader, WEAK):
            if e.alive and getattr(e, "ad_feed", False) \
                    and e.src.alive and e.src.kind == "AD_SERVER":
                source = e.src
                break
        if source is None:
            source = next((n for n in self.graph.nodes
                           if n.alive and n.kind == "AD_SERVER"), None)
        if source is None:
            return None
        offset = ws(55) if sum(1 for n in self.graph.nodes
                               if n.alive and n.kind == "POPUP") % 2 == 0 \
            else -ws(55)
        popup = Node("POPUP",
                     clamp(loader.x + offset, PLAY.x + ws(25),
                           PLAY.right - ws(25)),
                     clamp(loader.y + ws(55), PLAY.y + ws(25),
                           PLAY.bottom - ws(25)),
                     "POPUP",
                     hp=APP_POPUP_HP, r=ws(APP_ENEMY_RADIUS["POPUP"]))
        popup.name = "POPUP.%d" % popup.uid
        popup.immortal = True
        popup.collectible = False
        popup.hostile = True
        popup.targetable = True
        popup.born_anim = 0.45
        popup.data["popup_source_uid"] = source.uid
        popup.data["block_slot"] = None
        popup.data["_popup_closed"] = False
        popup.data["barrier_used"] = False
        popup.timers["atk"] = 999.0
        self.graph.add_node(popup)
        self._ensure_popup_close_edge(popup)
        source.data["shield_hp"] = (
            float(source.data.get("shield_hp", 0.0) or 0.0)
            + APP_POPUP_SHIELD
        )
        self._assign_popup_slots()
        if self.slot_blocked(self.selected):
            self.normalize_selection()
            self.aim_selected()
        guide_seen = getattr(self, "_ad_guide_seen", None)
        if guide_seen is not None and "spawn" not in guide_seen:
            guide_seen.add("spawn")
            slot = popup.data.get("block_slot")
            if slot is not None:
                self.toast(
                    "弹窗遮挡了 %d 号手牌！剪断青色关闭线或直接打死弹窗可解锁并削盾"
                    % (int(slot) + 1),
                    3.2,
                )
            else:
                self.toast("广告加载器刷出了弹窗：剪断青色关闭线可关窗削盾！", 2.8)
        return popup

    def _on_popup_closed(self, popup):
        if popup.data.get("_popup_closed"):
            return
        popup.data["_popup_closed"] = True
        source = self._popup_source(popup)
        if source is not None:
            source.data["shield_hp"] = max(
                0.0,
                float(source.data.get("shield_hp", 0.0) or 0.0)
                - APP_POPUP_SHIELD,
            )
            source.data["exposed_t"] = max(
                float(source.data.get("exposed_t", 0.0) or 0.0),
                POPUP_EXPOSE_TIME,
            )
            source.data["vuln_t"] = max(
                float(source.data.get("vuln_t", 0.0) or 0.0),
                POPUP_EXPOSE_TIME,
            )
            self.toast("弹窗已关闭：手牌解锁，广告源护盾 -15 并易伤 3.5 秒！", 2.2)

    def update_ad_loader(self, n, dt):
        n.timers["popup_spawn"] = max(
            0.0, n.timers.get("popup_spawn", 0.0) - dt)
        if n.timers["popup_spawn"] > 0:
            return
        n.timers["popup_spawn"] = APP_POPUP_INTERVAL
        if not any(e.alive and getattr(e, "ad_feed", False)
                   and e.dst is n and e.src.alive
                   and e.src.kind == "AD_SERVER"
                   for e in self.graph.edges):
            return
        if sum(1 for x in self.graph.nodes
               if x.alive and x.kind == "POPUP") >= APP_POPUP_MAX:
            return
        self._spawn_popup(n)

    def _complete_verification(self, captcha, source="verify"):
        """保留兼容入口（登录验证条款已停用）。"""
        if captcha is None or captcha.kind != "CAPTCHA" or not captcha.alive:
            return
        captcha.data["verified"] = True
        captcha.targetable = True
