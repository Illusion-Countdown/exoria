# -*- coding: utf-8 -*-
"""独立 DeepSeek 新手教学层状态机混入模块（不触碰正式远征存档与正式关卡）。"""
import pygame

from memory_run.const import W, H, WHITE, CYAN, AMBER, GREEN, GOLD, RED, DIM, blit_text, panel, dim
from memory_run.content.tutorial_stage import (
    TUTORIAL_WELCOME, TUTORIAL_LESSONS, make_lesson_level,
    make_tutorial_map, tutorial_level_by_code, TUTORIAL_REWARD, TUTORIAL_EVENT,
)
from memory_run.platform import audio
from memory_run.run.runstate import RunState
from memory_run.ui import dialogue_ui, runtime_rooms, rich_text
from memory_run.ui.tutorial_coach import TutorialCoach
from memory_run.ui import redesign as R


class AppTutorialMixin:
    """为 App 提供独立 3 课 DeepSeek 新手教学层与首次启动欢迎对话浮窗。"""

    def _init_tutorial_state(self):
        self.tutorial_mode = False
        self.tutorial_phase = ""      # "welcome" | "map" | "pre" | "battle" | "post" | "done"
        self.tutorial_idx = 0
        self.tutorial_line = 0
        self.tutorial_ui = {}
        self.tutorial_coach = TutorialCoach()
        self._tut_shop_step = 0       # 0买卡 -> 1买插件 -> 2刷新 -> 3买增益 -> 4完成可离开
        self._tut_anomaly_visits = 0  # 0未进 -> 1必失败 -> 2必逆转成功
        self._tut_reverted_once = False
        self._tut_merged_t4b = False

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

    def start_tutorial_map(self):
        """开启 6 节点线性教学短层：真实串起地图、战斗(时停指引)、奖励、整备、商店、事件与坏死弹实战，绝不碰正式存档。"""
        self.tutorial_mode = True
        self.tutorial_phase = "map"
        self.tutorial_idx = 0
        self.tutorial_line = 0
        self.tutorial_coach.reset()
        self._tut_shop_step = 0
        self._tut_anomaly_visits = 0
        self._tut_reverted_once = False
        self._tut_merged_t4b = False
        self._tutorial_last_battle_id = None
        self.girl_id = "deepseek"
        lvl = tutorial_level_by_code("tut_01")
        self.run = RunState(
            tutorial=False, seed=20270102,
            girl_id="deepseek", level=lvl,
            deck_keys=["CUT", "CUT", "STRIKE", "SHIELD"],
        )
        self.run.shards = 12
        self.run.refs = 2
        if not self.headless:
            self.run.plugins_to_vault_first = True
        self.start_map(make_tutorial_map())
        if self.map_state is not None:
            self.map_state.merge_left = 1
            self.map_state.revert_left = 1
        self.unlock_manual("REFCOUNT_CUT", toast=False)
        self.tutorial_coach.push_steps("map_start", [
            {
                "tag": "教学体验层 · 第 1 站",
                "text": "欢迎来到教学层！走完这条带分支的短路线，就能亲手玩遍游戏全部玩法。",
                "accent": "cyan",
                "freeze": False,
                "target": "map_node:t1",
            },
            {
                "tag": "点击出发",
                "text": "直接点亮起来的「战斗① · 剪断蓝线」节点，开启第一场实战！",
                "accent": "cyan",
                "freeze": False,
                "target": "map_node:t1",
                "btn": "去点节点",
            },
        ])
        return True

    def start_tutorial_stage(self, lesson_idx=0):
        """进入新手教学：桌面端从第 0 课起直接进入 6 节点线性短层；指定课程/无头测试保留原沙盒流程。"""
        if not self.headless and int(lesson_idx) == 0:
            return self.start_tutorial_map()
        self.tutorial_mode = True
        self.tutorial_idx = max(0, min(len(TUTORIAL_LESSONS) - 1, int(lesson_idx)))
        self.tutorial_phase = "pre"
        self.tutorial_line = 0
        self.tutorial_coach.reset()
        self.map_state = None
        self.runtime_session = None
        self.shop_session = None
        self.guardian_prompt = None
        self.girl_id = "deepseek"
        self.state = "tutorial_stage"
        self.unlock_manual("REFCOUNT_CUT", toast=False)
        return True

    def _tutorial_observe(self):
        """线性教学短层实时观察器：在地图/战斗/整备/商店/事件自动弹出极简分步提示与真·时停聚焦。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return
        coach = self.tutorial_coach
        if coach.graduated:
            return
        st = self.state
        prev_st = getattr(self, "_tutorial_last_state", None)
        if prev_st != st:
            self._tutorial_last_state = st
            # 切场景时自动清掉上一场景残留的非阻塞提示，避免挡住新场景的实时/时停引导
            coach.queue = [q for q in coach.queue if q.get("freeze")]
        if st == "battle" and self.battle is not None:
            b = self.battle
            if getattr(self, "_tutorial_last_battle_id", None) != id(b):
                self._tutorial_last_battle_id = id(b)
                coach.queue = [q for q in coach.queue if q.get("freeze")]
            code = str((b.room or {}).get("code") or "")
            if b.state == "playing":
                if code == "tut_01" and b.time >= 0.15:
                    if int(getattr(b, "wave_index", 1) or 1) == 1:
                        coach.push_steps("battle_cut_intro", [
                            {
                                "tag": "战斗时停 1/3 · 走位与右键普攻",
                                "text": "先学最核心操作：【WASD】走位，按住【鼠标右键】发射基础普攻——完全不耗内存、随时能打！",
                                "hint": "右键普攻是你最稳的日常输出手段",
                                "accent": "cyan",
                                "freeze": True,
                                "target": "battle_player",
                                "btn": "下一步  (Space / 点击)",
                            },
                            {
                                "tag": "战斗时停 2/3 · 认识工作内存",
                                "text": "看左边【内存矩阵】：空格越多，【工作内存】上限越高！打出手牌会占掉工作内存（松手后慢慢恢复），内存不够时就靠【右键普攻】输出！",
                                "hint": "底部手牌按 1-5 或滚轮切换，左键释放",
                                "accent": "gold",
                                "freeze": True,
                                "target": "battle_work_memory",
                                "btn": "下一步  (Space / 点击)",
                            },
                            {
                                "tag": "战斗时停 3/3 · 左键划断蓝线",
                                "text": "除了右键硬打，敌人头上的【蓝色连线】才是命门！按住【鼠标左键】直接划过蓝线松手，整串敌人瞬间清空！",
                                "hint": "关闭提示后立刻划线清掉第 1 波！",
                                "accent": "gold",
                                "freeze": True,
                                "target": "battle_root_link",
                                "slash": True,
                                "btn": "开打第 1 波！  (Space / 点击)",
                            },
                        ])
                    elif int(getattr(b, "wave_index", 1) or 1) >= 2:
                        coach.push_steps("battle_tut01_wave2", [
                            {
                                "tag": "第 2 波 · 自主实战演练",
                                "text": "第 2 波来啦！现在全由你自由发挥：左键划断蓝线清小怪，再用【右键普攻】或切手牌收掉剩下的敌人！",
                                "accent": "green",
                                "freeze": False,
                                "btn": "知道了",
                            },
                        ])
                elif code == "tut_special" and b.time >= 0.15:
                    coach.push_steps("battle_special_intro", [
                        {
                            "tag": "特殊玩法时停 1/2 · 非战斗躲弹试炼",
                            "text": "这是一场【特殊玩法关】！不用打怪，撑过倒计时就赢——用【WASD】走位，按【E】无敌冲刺穿弹幕！",
                            "hint": "正式远征中也会随机遇到这类特殊试炼",
                            "accent": "cyan",
                            "freeze": True,
                            "target": "battle_player",
                            "btn": "下一步  (Space / 点击)",
                        },
                        {
                            "tag": "特殊玩法时停 2/2 · 绿球与激光缺口",
                            "text": "盯紧顶部倒计时：吃绿色加速球能缩短时间并回血，按【E】冲过激光绿色缺口再减 2 秒！开始秀走位吧！",
                            "accent": "green",
                            "freeze": True,
                            "target": "battle_special_hud",
                            "btn": "开始躲弹！  (Space / 点击)",
                        },
                    ])
                elif code == "tut_03" and b.time >= 0.15:
                    if int(getattr(b, "wave_index", 1) or 1) == 1:
                        coach.push_steps("battle_final_intro", [
                            {
                                "tag": "终战时停 1/2 · 认识红叉坏死格",
                                "text": "看左边格子里的红色叉叉——这就是【坏死格】，会吃掉你的空格、拉低【工作内存】上限！",
                                "accent": "danger",
                                "freeze": True,
                                "target": "battle_dead_grid",
                                "btn": "下一步  (Space / 点击)",
                            },
                            {
                                "tag": "终战时停 2/2 · 切纠错修红格",
                                "text": "按数字键【1-5】或滚轮切到【纠错】，左键点一下就能立刻把红叉修好！",
                                "hint": "修完红格再用右键普攻与剪线迎战",
                                "accent": "green",
                                "freeze": True,
                                "target": "battle_hand",
                                "btn": "开打第 1 波！  (Space / 点击)",
                            },
                        ])
                        # 场上一出现紫红坏死弹（或 3.2 秒后），立刻真·时停特写！
                        has_necro = any(getattr(p, "necro", False) for p in getattr(b, "projectiles", ()))
                        if (has_necro or b.time >= 3.2) and not coach.frozen:
                            coach.push_steps("battle_necro_alert", [
                                {
                                    "tag": "高能时停 · 紫红坏死弹",
                                    "text": "暂停！盯紧这种紫红带叉的【坏死弹】——被打中会多出红叉【坏死格】！快按【E】冲刺躲开！",
                                    "accent": "danger",
                                    "freeze": True,
                                    "target": "battle_necro_bullet",
                                    "btn": "下一步  (Space / 点击)",
                                },
                                {
                                    "tag": "高能时停 · 画质与工作内存",
                                    "text": "坏死格越多、工作内存占得越满，右上角【画质】越低；掉到 0 会持续掉血！内存紧张时多用【右键普攻】稳住画质！",
                                    "accent": "gold",
                                    "freeze": True,
                                    "target": "battle_quality_bar",
                                    "btn": "懂了，冲刺躲开！",
                                },
                            ])
                    elif int(getattr(b, "wave_index", 1) or 1) >= 2:
                        coach.push_steps("battle_tut03_wave2", [
                            {
                                "tag": "最终第 2 波 · 自主毕业考核",
                                "text": "全部核心玩法你都学会啦！这一波完全交给你：【左键剪线 + 右键普攻 + E 冲刺躲坏死弹 + 纠错修格】，拿下毕业胜利！",
                                "accent": "gold",
                                "freeze": False,
                                "btn": "冲鸭！",
                            },
                        ])
        elif st == "deck":
            coach.push_steps("prep_intro", [
                {
                    "tag": "整备台 1/5 · 背包与 NEW",
                    "text": "刚拿到的新牌都会先放进中间背包，标着【NEW】的就是新收获！",
                    "accent": "gold",
                    "freeze": False,
                    "target": "prep_vault",
                },
                {
                    "tag": "整备台 2/5 · 拖进格子 & 留空格",
                    "text": "把牌拖进左边格子（按【R】旋转）战斗才能抽到；别塞太满，留出的空格就是战中【工作内存】上限！",
                    "accent": "cyan",
                    "freeze": False,
                    "target": "prep_grid",
                },
                {
                    "tag": "整备台 3/5 · 免费合成 ++",
                    "text": "你有 2 张同名牌时，点【免费合成 ++】（或两张互拖）即可免费合体成强力【++】牌！",
                    "accent": "gold",
                    "freeze": False,
                    "target": "prep_merge",
                },
                {
                    "tag": "整备台 4/5 · 15 级属性面板",
                    "text": "右边显示全部 8 项基础属性的【当前等级（上限 Lv.15）与实际数值】，每升 1 级固定变强！",
                    "accent": "cyan",
                    "freeze": False,
                    "target": "prep_stats",
                },
                {
                    "tag": "整备台 5/5 · 返回地图",
                    "text": "整理完点左下角「返回地图」（或按 ESC）继续前进！",
                    "accent": "green",
                    "freeze": False,
                    "target": "prep_back",
                    "btn": "明白了！",
                },
            ])
            if getattr(self.run, "plugin_vault", None):
                coach.push_steps("prep_plugin_drag", [
                    {
                        "tag": "插件装配",
                        "text": "新买的插件在下方插件仓！按住它拖进左侧【插件槽】就会自动生效（无需战中点击）。",
                        "accent": "gold",
                        "freeze": False,
                        "target": "prep_plugins",
                        "btn": "去装插件！",
                    },
                ])
        elif st == "shop":
            coach.push_steps("shop_shards_intro", [{
                "tag": "黑市商店 · 认识碎片",
                "text": "先看右上角金色数字——这就是【碎片】！打怪、补给和事件都会给，专门在商店里消费！",
                "accent": "gold",
                "freeze": True,
                "target": "shop_shards",
                "btn": "懂了，开始购物！",
            }])
            step = int(getattr(self, "_tut_shop_step", 0) or 0)
            if step == 0:
                coach.sync_live_step("shop_step_0", {
                    "tag": "商店教学 1/4 · 买 1 张卡牌",
                    "text": "先点亮着的这张【卡牌】，花碎片买下来！（买完会弹出获得展示窗）",
                    "accent": "gold", "freeze": False, "target": "shop_card",
                    "step_idx": 1, "step_total": 4, "btn": "好",
                })
            elif step == 1:
                coach.sync_live_step("shop_step_1", {
                    "tag": "商店教学 2/4 · 买 1 枚插件",
                    "text": "再点亮着的这枚【插件】买下来！插件会先进背包，离开商店后自动跳去整备台装槽。",
                    "accent": "cyan", "freeze": False, "target": "shop_plugin",
                    "step_idx": 2, "step_total": 4, "btn": "好",
                })
            elif step == 2:
                coach.sync_live_step("shop_step_2", {
                    "tag": "商店教学 3/4 · 刷新货架",
                    "text": "想换一批新货？点左下角亮着的【刷新商品】按钮，花 1 碎片立刻刷新全部货架！",
                    "accent": "gold", "freeze": False, "target": "shop_refresh",
                    "step_idx": 3, "step_total": 4, "btn": "好",
                })
            elif step == 3:
                coach.sync_live_step("shop_step_3", {
                    "tag": "商店教学 4/4 · 买 1 次增益效果",
                    "text": "刷出【增益强化】啦！点亮着的它，花碎片永久提升角色基础属性！",
                    "accent": "green", "freeze": False, "target": "shop_tuning",
                    "step_idx": 4, "step_total": 4, "btn": "好",
                })
            else:
                coach.sync_live_step("shop_step_4", {
                    "tag": "商店教学完成 · 离开去整备",
                    "text": "商店全流程都掌握啦！点右上角【返回】离开商店，会自动跳到整备台把新牌和插件装上！",
                    "accent": "green", "freeze": False, "target": "shop_back",
                    "step_idx": 4, "step_total": 4, "btn": "好",
                })
        elif st == "runtime_room" and self.runtime_session is not None:
            sess = self.runtime_session
            if sess.kind == "reward":
                coach.push_steps("reward_intro", [
                    {
                        "tag": "绿色补给房",
                        "text": "绿色补给房完全免费！挑 1 张喜欢的牌，点确认领取（领完会自动带你去整备放牌）。",
                        "accent": "green",
                        "freeze": False,
                        "btn": "知道了",
                    },
                ])
            elif sess.kind == "punishment" and sess.phase == "choose":
                visits = int(getattr(self, "_tut_anomaly_visits", 1) or 1)
                if visits <= 1:
                    coach.sync_live_step("tut_anom_v1", {
                        "tag": "紫色异变 · 第一次博弈",
                        "text": "这是高危紫色异变！看选项上显示的 30% 逆转概率——点第一个【搏一把逆转暴击】试试手气！",
                        "accent": "danger", "freeze": False, "target": "room_opt:0", "btn": "去点选项",
                    })
                else:
                    coach.sync_live_step("tut_anom_v2", {
                        "tag": "紫色异变 · REVERT 后再搏一次",
                        "text": "显示的概率依然是 30%！再点一次【搏一把逆转暴击】，见证翻盘奇迹吧！",
                        "accent": "gold", "freeze": False, "target": "room_opt:0", "btn": "搏一把！",
                    })
            elif sess.kind == "event":
                coach.push_steps("event_intro", [
                    {
                        "tag": "节点事件",
                        "text": "看清两个选项的效果，挑一个最适合你的点击确认吧（离开后会自动跳整备台）！",
                        "accent": "cyan",
                        "freeze": False,
                        "btn": "知道了",
                    },
                ])
        elif st == "map" and self.map_state is not None:
            head = self.map_state.head
            ms = getattr(self, "map_scene", None)
            sel = getattr(ms, "selected", None) if ms is not None else None
            act_rects = (getattr(ms, "_action_rects", None) or {}) if ms is not None else {}
            if head == "t1":
                if sel == "t2" and "enter" in act_rects:
                    coach.sync_live_step("map_t1_enter_t2", {
                        "tag": "进入补给房",
                        "text": "点右侧【确认进入】，去领第二张「直击」体验免费合成 ++！",
                        "accent": "green", "freeze": False, "target": "map_action:enter", "btn": "好",
                    })
                else:
                    coach.sync_live_step("map_t1_sel_t2", {
                        "tag": "下一站 · 补给房",
                        "text": "两波战斗打得太漂亮了！点发亮的绿色「补给」节点，领第二张「直击」去体验合 ++！",
                        "accent": "green", "freeze": False, "target": "map_node:t2", "btn": "好",
                    })
            elif head == "t2":
                if sel == "t3a" and "enter" in act_rects:
                    coach.sync_live_step("map_t2_enter_t3a", {
                        "tag": "进入教学小店",
                        "text": "点右侧【确认进入】，手把手体验商店的买牌、买插件、刷新和买属性增益！",
                        "accent": "gold", "freeze": False, "target": "map_action:enter", "btn": "好",
                    })
                else:
                    coach.sync_live_step("map_t2_sel_t3a", {
                        "tag": "分支选择 · 先去上方商店",
                        "text": "前面出现双分支啦！教学流程请先点上方亮起的「教学小店」，去体验花碎片购物！",
                        "accent": "gold", "freeze": False, "target": "map_node:t3a", "btn": "去点商店",
                    })
            elif head == "t3a":
                merged_ready = "t4b" in self.map_state.reachable()
                if not merged_ready:
                    if sel == "t4b" and "merge" in act_rects:
                        coach.sync_live_step("map_t3a_merge_btn", {
                            "tag": "发动 MERGE 跨线合桥",
                            "text": "点右侧亮起的金色【MERGE】按钮！就能拉出一条金色合并线直接跨到下路紫色异变！",
                            "accent": "gold", "freeze": False, "target": "map_action:merge", "btn": "去点 MERGE",
                        })
                    else:
                        coach.sync_live_step("map_t3a_sel_t4b", {
                            "tag": "进阶玩法 · MERGE 跨线合桥",
                            "text": "现在我们在上路，想跨去下路怎么走？点下方发亮的「紫色异变」节点，试试【MERGE 跨线合桥】！",
                            "accent": "gold", "freeze": False, "target": "map_node:t4b", "btn": "去点下方节点",
                        })
                else:
                    reverted = bool(getattr(self, "_tut_reverted_once", False))
                    if sel == "t4b" and "enter" in act_rects:
                        coach.sync_live_step("map_t3a_enter_t4b_" + ("2" if reverted else "1"), {
                            "tag": "再进紫色异变！" if reverted else "金桥架好 · 进入紫色异变",
                            "text": ("血量已经还原满啦！点右侧【确认进入】，再搏一次紫色异变试试看！"
                                     if reverted else
                                     "跨线金桥拉好了！点右侧【确认进入】，踏进下方的紫色高危异变！"),
                            "accent": "gold" if reverted else "cyan", "freeze": False,
                            "target": "map_action:enter", "btn": "进入！",
                        })
                    else:
                        coach.sync_live_step("map_t3a_reclick_t4b_" + ("2" if reverted else "1"), {
                            "tag": "REVERT 成功 · 再次挑战！" if reverted else "金桥架好 · 点进下路节点",
                            "text": ("回退成功，刚才扣掉的血全恢复了！再点一次下方的「紫色异变」重新搏一把！"
                                     if reverted else
                                     "跨线金桥已连通！点下方发亮的「紫色异变」节点进入吧！"),
                            "accent": "gold", "freeze": False, "target": "map_node:t4b", "btn": "好",
                        })
            elif head == "t4b":
                visits = int(getattr(self, "_tut_anomaly_visits", 0) or 0)
                if visits <= 1 and int(getattr(self.map_state, "revert_left", 0) or 0) > 0:
                    if "revert" in act_rects:
                        coach.sync_live_step("map_t4b_revert_btn", {
                            "tag": "发动 REVERT 单步回退",
                            "text": "点右侧亮起的紫色【REVERT】按钮！立刻撤销刚才失败的异变，连扣掉的血量都会还原！",
                            "accent": "danger", "freeze": False, "target": "map_action:revert", "btn": "去点 REVERT",
                        })
                    else:
                        coach.sync_live_step("map_t4b_sel_revert", {
                            "tag": "进阶玩法 · REVERT 单步回退",
                            "text": "惨，刚才搏逆转失败扣血了！别慌——点亮着的当前「紫色异变」节点，用【REVERT】撤销重来！",
                            "accent": "danger", "freeze": False, "target": "map_node:t4b", "btn": "去点当前节点",
                        })
                else:
                    if sel == "t5" and "enter" in act_rects:
                        coach.sync_live_step("map_t4b_enter_t5", {
                            "tag": "进入特殊玩法试炼",
                            "text": "点右侧【确认进入】，体验超爽的 13 秒非战斗弹幕躲避试炼！",
                            "accent": "cyan", "freeze": False, "target": "map_action:enter", "btn": "好",
                        })
                    else:
                        coach.sync_live_step("map_t4b_sel_t5", {
                            "tag": "逆转大成功 · 下一站特殊玩法",
                            "text": "爆大奖啦！REVERT 简直是逆天改命神器！点前方「特殊玩法」体验 13 秒躲弹试炼！",
                            "accent": "cyan", "freeze": False, "target": "map_node:t5", "btn": "进特殊关！",
                        })
            elif head == "t5":
                if sel == "t6" and "enter" in act_rects:
                    coach.sync_live_step("map_t5_enter_t6", {
                        "tag": "进入战前休整",
                        "text": "点右侧【确认进入】，回满血、领免费补给并进整备台做终战前最后整理！",
                        "accent": "green", "freeze": False, "target": "map_action:enter",
                    })
                else:
                    coach.sync_live_step("map_after_t5", {
                        "tag": "战前休整 · 满状态备战",
                        "text": "身法真帅！打终战前先点「战前休整」回满血、领免费补给，再去整备台做最后调整！",
                        "accent": "green", "freeze": False, "target": "map_node:t6",
                    })
            elif head == "t6":
                if sel == "t7" and "enter" in act_rects:
                    coach.sync_live_step("map_t6_enter_t7", {
                        "tag": "出发终战！",
                        "text": "点右侧【确认进入】开启终战：第 1 波时停教你修坏死格、躲坏死弹和控画质，第 2 波自主毕业实战！",
                        "accent": "danger", "freeze": False, "target": "map_action:enter",
                    })
                else:
                    coach.sync_live_step("map_after_t6", {
                        "tag": "终点站 · 坏死弹与画质",
                        "text": "状态拉满！点终点「终战」，第 1 波我用【时停】教你修坏死格、躲紫红坏死弹和控画质，第 2 波交给你毕业实战！",
                        "accent": "danger", "freeze": False, "target": "map_node:t7",
                    })

    def tutorial_allow_map_enter(self, cid):
        """教学短层固定路线守护：强制依次走 商店(t3a) -> MERGE(t4b) -> 失败后REVERT -> 再进t4b -> t5..t7。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return True, ""
        m = self.map_state
        if m is None:
            return True, ""
        head = m.head
        if head == "t2" and cid != "t3a":
            return False, "教学引导：请先进入上方亮起的「教学小店」体验商店流程！"
        if head == "t3a" and cid != "t4b":
            return False, "教学引导：请点下方紫色「异变」节点，体验 MERGE 跨线合桥！"
        if (head == "t4b" and int(getattr(self, "_tut_anomaly_visits", 0) or 0) <= 1
                and int(getattr(m, "revert_left", 0) or 0) > 0):
            return False, "教学引导：先点当前「紫色异变」节点并点击【REVERT】回退重来！"
        return True, ""

    def tutorial_allow_map_merge(self, target):
        """教学短层限制 MERGE 目标固定为下方紫色异变 t4b。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return True, ""
        if self.map_state is not None and self.map_state.head == "t3a" and target != "t4b":
            return False, "教学引导：请将 MERGE 合并到下方的「紫色异变」节点！"
        return True, ""

    def tutorial_allow_shop_action(self, action_key, item=None):
        """教学商店固定 4 步：买 1 张卡牌 -> 买 1 枚插件 -> 刷新 1 次 -> 买 1 次增益 -> 返回。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return True, ""
        step = int(getattr(self, "_tut_shop_step", 0) or 0)
        if step == 0:
            if action_key == "buy" and isinstance(item, dict) and item.get("kind") == "card":
                return True, ""
            return False, "商店教学 1/4：请先点击亮着的【卡牌】购买！"
        if step == 1:
            if action_key == "buy" and isinstance(item, dict) and item.get("kind") == "plugin":
                return True, ""
            return False, "商店教学 2/4：请再点击亮着的【插件】购买！"
        if step == 2:
            if action_key == "refresh":
                return True, ""
            return False, "商店教学 3/4：请点击左下角【刷新商品】换一批新货！"
        if step == 3:
            if action_key == "buy" and isinstance(item, dict) and item.get("kind") == "tuning":
                return True, ""
            return False, "商店教学 4/4：请点击刷出的【属性增益】购买一次永久强化！"
        return True, ""

    def tutorial_on_shop_action(self, action_key, item=None):
        """推进教学商店步骤；刷新后立刻固定刷出 1 项属性增益供第 4 步购买。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return
        step = int(getattr(self, "_tut_shop_step", 0) or 0)
        if step == 0 and action_key == "buy" and isinstance(item, dict) and item.get("kind") == "card":
            self._tut_shop_step = 1
        elif step == 1 and action_key == "buy" and isinstance(item, dict) and item.get("kind") == "plugin":
            self._tut_shop_step = 2
        elif step == 2 and action_key == "refresh":
            if self.shop_session is not None and hasattr(self.shop_session, "prepare_tutorial_stock"):
                self.shop_session.prepare_tutorial_stock("refreshed")
                self.shop_items = self.shop_session.items
            self._tut_shop_step = 3
        elif step == 3 and action_key == "buy" and isinstance(item, dict) and item.get("kind") == "tuning":
            self._tut_shop_step = 4

    def tutorial_allow_punishment_choice(self, idx):
        """教学紫色异变固定引导玩家选第 1 项「搏一把逆转暴击」，完整体验 100% 失败 -> REVERT -> 100% 成功。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return True, ""
        if self.runtime_session is not None and self.runtime_session.commit_id == "t4b" and int(idx) != 0:
            return False, "教学体验：请选第一个【搏一把逆转暴击】，体验异变博弈与 REVERT 翻盘！"
        return True, ""

    def ev_tutorial_coach(self, ev):
        """处理教学引导器输入；返回 True 表示已消费事件（时停时拦截底层战斗输入）。"""
        if not getattr(self, "tutorial_mode", False) or self.tutorial_phase != "map":
            return False
        coach = self.tutorial_coach
        ui = coach.ui or {}
        if coach.graduated:
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    audio.play("gcstart")
                    self.leave_tutorial_stage(to_entry=True)
                elif ev.key == pygame.K_ESCAPE:
                    audio.play("ui")
                    self.leave_tutorial_stage(to_entry=False)
                return True
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if ui.get("go_entry") and ui["go_entry"].collidepoint(ev.pos):
                    audio.play("gcstart")
                    self.leave_tutorial_stage(to_entry=True)
                elif ui.get("exit_tutorial") and ui["exit_tutorial"].collidepoint(ev.pos):
                    audio.play("ui")
                    self.leave_tutorial_stage(to_entry=False)
            return True

        # 右上角随时可点「跳过 / 退出教学」
        if (ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1
                and ui.get("exit_tutorial") and ui["exit_tutorial"].collidepoint(ev.pos)):
            audio.play("ui")
            self.leave_tutorial_stage(to_entry=False)
            return True

        if coach.current is None:
            return False

        # 真·时停步骤：按 Space/Enter 或点任意处推进，阻止底层战斗误操作
        if coach.frozen:
            if ev.type == pygame.KEYDOWN and ev.key in (
                    pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
                audio.play("ui")
                coach.advance()
                return True
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                audio.play("ui")
                coach.advance()
                return True
            return True

        # 非阻塞步骤（地图/整备/商店/事件）：点「下一条/关闭」才消费，其余点击照常操作界面！
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if ui.get("next") and ui["next"].collidepoint(ev.pos):
                audio.play("ui")
                coach.advance()
                return True
        return False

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
        # 线性教学短层模式：打完战斗回到教学直线地图（打完终点 t5 弹出毕业祝贺）
        if self.tutorial_phase == "map" and self.map_state is not None:
            if b.state == "clear":
                audio.play("clear")
                code = str((b.room or {}).get("code") or "")
                self.map_complete()
                self.battle = None
                if code == "tut_03" or self.map_state.head == self.map_state.guardian:
                    for mid in ("REFCOUNT_CUT", "GC_CASCADE", "MEMORY_WORK", "NECRO_CELLS",
                                "QUALITY_CRASH", "DASH_FOCUS", "MAP_GIT_NAV", "DECK_LOADOUT",
                                "SHOP_RECYCLE", "EVENT_REWARD_PUNISH", "STAT_LEVELS"):
                        self.unlock_manual(mid, toast=False)
                    if self.manual is not None:
                        self.manual.mark_tutorial_done()
                    self.state = "map"
                    self.tutorial_coach.clear_group()
                    self.tutorial_coach.graduated = True
                    return
                self.unlock_manual("REFCOUNT_CUT", toast=False)
                self.unlock_manual("GC_CASCADE", toast=False)
                self.state = "map"
                self.notice = "战斗胜利！点下一个发亮节点继续教学短层"
                self.notice_t = 2.6
                return
            # 教学战意外倒下：满血温柔重试本战，零挫败感
            audio.play("ui")
            self.run.hp = float(self.run.max_hp)
            self.notice = "DeepSeek：没关系！我帮你回满状态了，再来一次吧～"
            self.notice_t = 3.0
            self.start_battle()
            return
        if b.state == "clear":
            audio.play("clear")
            self.tutorial_phase = "post"
            self.tutorial_line = 0
            self.state = "tutorial_stage"
            if self.tutorial_idx == 0:
                self.unlock_manual("REFCOUNT_CUT")
                self.unlock_manual("GC_CASCADE")
            elif self.tutorial_idx == 1:
                self.unlock_manual("DASH_FOCUS")
            elif self.tutorial_idx == 2:
                self.unlock_manual("MEMORY_WORK")
                self.unlock_manual("NECRO_CELLS")
                self.unlock_manual("QUALITY_CRASH")
            if self.tutorial_idx >= 2:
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
        self.tutorial_coach.reset()
        self.battle = None
        self.map_state = None
        self.runtime_session = None
        self.shop_session = None
        if to_entry:
            self.open_entry()
        else:
            self.state = "title"

    def tutorial_hud_tip(self):
        if not self.tutorial_mode or self.tutorial_phase != "battle":
            return ""
        lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, self.tutorial_idx))]
        return str(lesson.get("hud_tip") or "")

    # ------------------------------------------------------------ 标题首次欢迎弹窗
    def draw_tutorial_welcome(self):
        if self.tutorial_phase != "welcome":
            return
        from memory_run.ui.tutorial_coach import load_deepseek_mini
        from memory_run.const import glow, mix
        screen = self.screen
        mouse = self._mouse_pos()
        # 极速原地压暗背景
        screen.fill((58, 62, 74), None, pygame.BLEND_RGB_MULT)

        pw, ph = 1040, 470
        rect = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
        glow(screen, rect.centerx, rect.centery, 560, CYAN, 0.14)
        panel(screen, rect, fill=(9, 18, 30), line=CYAN, radius=24, width=3, alpha=248)
        pygame.draw.rect(screen, CYAN, (rect.x + 30, rect.y + 3, rect.w - 60, 4), border_radius=2)

        portrait = load_deepseek_mini(320)
        tx = rect.x + 48
        if portrait is not None:
            px = rect.x + 22
            py = rect.bottom - portrait.get_height() - 10
            glow(screen, px + portrait.get_width() // 2, rect.centery, 180, CYAN, 0.18)
            screen.blit(portrait, (px, py))
            tx = px + portrait.get_width() + 26
        tw = rect.right - 46 - tx

        blit_text(screen, "FIRST LAUNCH  //  新手引导询问", (tx, rect.y + 42), 18,
                  CYAN, bold=True, mono=True)
        blit_text(screen, "初次见面，要不要先看新手教程？", (tx, rect.y + 82), 36,
                  WHITE, bold=True)
        rich_text.draw_rich_wrap(
            screen,
            "你好！我是 DeepSeek（大肥鱼）。\n"
            "花 2 分钟跟我走完【教学短层】，就能亲手上手右键普攻、工作内存、左键剪蓝线、整备合 ++、商店与地图玩法！",
            (tx, rect.y + 152), 25, (232, 244, 254), tw, lh=40, accent=CYAN,
        )

        # 精确双选项按钮：我是萌新，观看教程 / 我是老手，跳过教程
        bw = (tw - 24) // 2
        bh = 68
        by = rect.bottom - bh - 34
        r_new = pygame.Rect(tx, by, bw, bh)
        r_vet = pygame.Rect(tx + bw + 24, by, bw, bh)
        choices = [
            ("start_tut", r_new, "我是萌新，观看教程", CYAN),
            ("skip_tut", r_vet, "我是老手，跳过教程", AMBER),
        ]
        for _k, br, lbl, col in choices:
            hov = mouse is not None and br.collidepoint(mouse)
            panel(screen, br, fill=(20, 46, 62) if hov else (13, 26, 40),
                  line=WHITE if hov else col, radius=16, width=2, alpha=246)
            blit_text(screen, lbl, br.center, 24,
                      WHITE if hov else mix(col, WHITE, 0.30), bold=True, anchor="center")
        self.tutorial_ui = {"choices": [(k, br) for k, br, _l, _c in choices]}

    def ev_tutorial_welcome(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                audio.play("ui")
                self.tutorial_phase = ""
                return True
            if ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                audio.play("select")
                self.start_tutorial_stage(0)
                return True
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            ui = self.tutorial_ui or {}
            for key, rect in (ui.get("choices") or []):
                if rect.collidepoint(ev.pos):
                    audio.play("select")
                    if key == "start_tut":
                        self.start_tutorial_stage(0)
                    else:
                        self.tutorial_phase = ""
                    return True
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
        # 课程节点 1-2-3-4 指示
        n_lessons = len(TUTORIAL_LESSONS)
        for i in range(n_lessons):
            cx = bar.right - 74 * (n_lessons - 1) - 66 + i * 74
            cy = bar.centery
            done = i < self.tutorial_idx or (i == self.tutorial_idx and self.tutorial_phase == "post")
            cur = (i == self.tutorial_idx)
            col = GREEN if done else (CYAN if cur else (70, 92, 112))
            pygame.draw.circle(screen, (14, 28, 42), (cx, cy), 19)
            pygame.draw.circle(screen, col, (cx, cy), 19, 3 if cur else 2)
            blit_text(screen, str(i + 1), (cx, cy), 17, WHITE if (cur or done) else DIM,
                      bold=True, mono=True, anchor="center")

        # 第 4 课：局外全流程图文速览（菜单 / 地图 / 整备 / 商店 / 坏死格 / 画质）
        if lesson.get("mode") == "briefing" and self.tutorial_phase == "pre":
            cards = lesson.get("briefing_cards") or ()
            cidx = max(0, min(len(cards) - 1, int(self.tutorial_line)))
            card = cards[cidx]
            ac_map = {"cyan": CYAN, "gold": GOLD, "danger": (255, 110, 134), "green": GREEN}
            ac = ac_map.get(card.get("accent"), CYAN)
            dialogue_ui.draw_pilot_stage(
                screen, girl_id="deepseek", cx=450, foot_y=1680, portrait_top=220,
                max_h=1460, active=True, with_whale=True, t=self.t,
            )
            box = pygame.Rect(830, 168, W - 970, H - 252)
            panel(screen, box, fill=(8, 16, 28), line=ac, radius=24, width=2, alpha=236)
            pygame.draw.rect(screen, ac, (box.x + 28, box.y + 2, box.w - 56, 4), border_radius=2)
            blit_text(screen, "%s    (%d / %d)" % (card.get("badge", ""), cidx + 1, len(cards)),
                      (box.x + 48, box.y + 42), 16, ac, bold=True, mono=True)
            blit_text(screen, card.get("title", ""), (box.x + 48, box.y + 78), 40, WHITE, bold=True)
            pygame.draw.line(screen, (36, 56, 78), (box.x + 48, box.y + 144), (box.right - 48, box.y + 144), 1)
            by = box.y + 174
            for btxt in (card.get("bullets") or ()):
                pygame.draw.circle(screen, ac, (box.x + 62, by + 18), 6)
                bh = rich_text.draw_rich_wrap(
                    screen, btxt, (box.x + 86, by), 26, (234, 244, 252),
                    box.w - 134, lh=42, accent=ac,
                )
                by += max(56, bh + 22)
            if card.get("footer"):
                ft_r = pygame.Rect(box.x + 48, box.bottom - 178, box.w - 96, 52)
                panel(screen, ft_r, fill=(14, 26, 40), line=dim(ac, 0.55), radius=12, width=1, alpha=220)
                blit_text(screen, card["footer"], (ft_r.x + 22, ft_r.centery), 19,
                          (206, 226, 242), anchor="midleft")
            # 底部导航按钮
            ui_out = {"choices": [], "skip": None}
            mpos = self._mouse_pos()
            btns = []
            if cidx > 0:
                btns.append(("brief_prev", "← 上一张", (160, 184, 206)))
            if cidx < len(cards) - 1:
                btns.append(("brief_next", "下一张（%d/%d） →" % (cidx + 2, len(cards)), ac))
            else:
                btns.append(("brief_done", "全部看懂了 · 开启林海远征！", GREEN))
            btns.append(("exit_tut", "返回标题", DIM))
            bw = 340
            gap = 24
            tot_w = len(btns) * bw + max(0, len(btns) - 1) * gap
            bx0 = box.centerx - tot_w // 2
            btn_y = box.bottom - 96
            for i_b, (bkey, blbl, bcol) in enumerate(btns):
                br = pygame.Rect(bx0 + i_b * (bw + gap), btn_y, bw, 62)
                hov = mpos is not None and br.collidepoint(mpos)
                panel(screen, br, fill=(22, 42, 60) if hov else (13, 24, 38),
                      line=bcol if hov else dim(bcol, 0.65), radius=14, width=2 if hov else 1, alpha=238)
                blit_text(screen, blbl, br.center, 21, WHITE if hov else bcol, bold=True, anchor="center")
                ui_out["choices"].append((bkey, br))
            self.tutorial_ui = ui_out
            return

        seq = (lesson["pre_dialogue"] if self.tutorial_phase == "pre"
               else lesson["post_dialogue"])
        idx = max(0, min(len(seq) - 1, int(self.tutorial_line)))
        line = seq[idx]

        # 舞台立绘：左侧 DeepSeek + 小蓝鲸，右侧本课核心示范敌人（复用真实敌人图集）
        dialogue_ui.draw_pilot_stage(
            screen, girl_id="deepseek", cx=560, foot_y=1768, portrait_top=198,
            max_h=1570, active=True, with_whale=True, t=self.t,
        )
        screen.blit(runtime_rooms._v_gradient(W, 340, 0, 255), (0, H - 340))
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
                    ("go_entry", "开启林海远征（第一层 · 运行时层）", GREEN),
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
        if lesson.get("mode") == "briefing" and self.tutorial_phase == "pre":
            cards = lesson.get("briefing_cards") or ()
            is_last_card = (self.tutorial_line >= len(cards) - 1)

            def _finish_briefing():
                for mid in ("MAP_GIT_NAV", "DECK_LOADOUT", "SHOP_RECYCLE",
                            "STAT_LEVELS", "NECRO_CELLS", "QUALITY_CRASH", "LOSS_AND_SYNTH"):
                    self.unlock_manual(mid, toast=False)
                if self.manual is not None:
                    self.manual.mark_tutorial_done()
                audio.play("gcstart")
                self.leave_tutorial_stage(to_entry=True)

            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    audio.play("ui")
                    self.leave_tutorial_stage(to_entry=False)
                elif ev.key in (pygame.K_LEFT, pygame.K_a) and self.tutorial_line > 0:
                    audio.play("ui")
                    self.tutorial_line -= 1
                elif ev.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    if not is_last_card:
                        audio.play("ui")
                        self.tutorial_line += 1
                    else:
                        _finish_briefing()
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                ui = self.tutorial_ui or {}
                for bkey, rect in (ui.get("choices") or []):
                    if rect.collidepoint(ev.pos):
                        if bkey == "brief_prev" and self.tutorial_line > 0:
                            audio.play("ui")
                            self.tutorial_line -= 1
                        elif bkey == "brief_next" and not is_last_card:
                            audio.play("ui")
                            self.tutorial_line += 1
                        elif bkey == "brief_done":
                            _finish_briefing()
                        else:
                            audio.play("ui")
                            self.leave_tutorial_stage(to_entry=False)
                        return
            return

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
