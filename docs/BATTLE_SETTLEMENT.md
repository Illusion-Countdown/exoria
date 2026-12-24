# 战斗目标与结算奖励（2026-12-24）

实现：`memory_run/battle/objective.py`、`memory_run/run/battle_rewards.py`、`memory_run/ui/settlement_scene.py`、`ui/app.py`。

## 目标模式

| 模式 | 胜利 | 失败 |
|---|---|---|
| `ANNIHILATE` | 清空全部敌对目标（含分裂后代/召唤物） | 玩家死亡 |
| `TIMED_CLEAR` | 限时内清空全部敌对目标 | 超时或玩家死亡 |
| `BREAK_CORE` | 击破/清除所有指定核心（`core_targets`，kind/id/name） | 玩家死亡 |
| `TIMED_BREAK_CORE` | 限时内击破所有指定核心 | 超时或玩家死亡 |

旧关卡没有 `objective` 时默认 `ANNIHILATE`。倒计时使用战斗 active time；同帧玩家死亡优先、超时优先于核心胜利。`SPLITTER` 以所有存活分裂体均清除为准；`GATE`/`AD_SERVER`/`AUTH_GATE` 保留现有锁/暴露机制。战斗内 HUD 显示限时倒计时与核心目标。

## 奖励

| 类型 | 条件 | 奖励 |
|---|---|---|
| 普通战斗 | 通关且本场掉过 HP | 基础碎片：ANN 2 / TIMED_CLEAR 3 / BREAK_CORE 3 / TIMED_BREAK_CORE 4；回 5 HP（不超上限） |
| 普通战斗 | **完美通关**：本场实际 HP 损失 = 0（受伤后回满不算） | 基础碎片 + `floor(基础×50%)`；免费修 1 坏死格；**不回 HP** |
| 中途 Boss | 胜利 | +20 HP（不超上限）、+6 碎片、从 5 张候选牌任选 2 张 |
| 第一层守卫 | 胜利 | 最大 HP +10，并回满到新上限；不给碎片/卡牌；进入第二层新地图；牌组/插件/已有碎片保留 |
| 第二层最终守卫 | 胜利 | 只走最终通关，无额外奖励 |

奖励先入账再创建地图回溯快照；Boss 选牌完成后刷新快照；普通/Boss 保存延迟到结算界面确认，避免读档/重进重复领取。无 `objective` 的旧关卡仍按 ANNIHILATE 结算；自定义非地图关卡保持旧结束流程。

## 实机截图

- [完美通关（限时清场）](previews/battle_settlement_20261224/01_settlement_perfect.png)
- [普通通关（标准歼灭，非完美）](previews/battle_settlement_20261224/02_settlement_standard.png)
- [Boss 补给 / 5 选 2](previews/battle_settlement_20261224/03_settlement_boss_pick.png)
- [第一层守卫突破（最大 HP +10 回满）](previews/battle_settlement_20261224/04_settlement_guardian.png)
