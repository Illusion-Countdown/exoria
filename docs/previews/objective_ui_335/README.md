# 战斗目标正式 HUD「限时 / 核心破坏」（#335）

2K 图均为正式关卡在 `App` / `BattleRenderer` 下的 2560×1440 全画布截图；1080p 是同一张 2K 画布整体 0.75×（不重排布局）。除「1 代/2 代分裂」使用真实 `apply_damage` 与核心分裂状态、「超时」走真实 `App.update` 倒计时外，其余直接读取正式关卡当前状态；只有取证前让瞬时伤害飘字/爆炸自然过期，不改判定或配置。第 13 张为独立结算页取证。

| 场景 | 2K | 1080p |
|---|---|---|
| 限时清场 · 正常（L1-4，剩 31.7s） | [01_timed_clear](01_timed_clear.jpg) | [1080p](01_timed_clear_1080p.jpg) |
| 最后 10 秒 · 红色警示 + LOW TIME（剩 9.2s） | [02_low_time_warning](02_low_time_warning.jpg) | [1080p](02_low_time_warning_1080p.jpg) |
| 核心破坏 · LOH 单核心（无时限） | [03_break_core_loh](03_break_core_loh.jpg) | [1080p](03_break_core_loh_1080p.jpg) |
| 核心破坏 · GATE 双锁 / 锁 2 | [04_gate_dual_lock](04_gate_dual_lock.jpg) | [1080p](04_gate_dual_lock_1080p.jpg) |
| 限时核心破坏 · AD_SERVER 护盾 30 | [05_timed_break_core_ad_shield](05_timed_break_core_ad_shield.jpg) | [1080p](05_timed_break_core_ad_shield_1080p.jpg) |
| 多核心 · 左右 GATE，在场 2 | [06_twin_gate_multi](06_twin_gate_multi.jpg) | [1080p](06_twin_gate_multi_1080p.jpg) |
| 多核心 + 待刷波次 · 总 3 / 在场 1 / WAVE+1 ×2 | [07_timed_break_pending_wave](07_timed_break_pending_wave.jpg) | [1080p](07_timed_break_pending_wave_1080p.jpg) |
| SPLITTER 分裂 · 第 1 代 2 只核心 | [08_splitter_gen1](08_splitter_gen1.jpg) | [1080p](08_splitter_gen1_1080p.jpg) |
| SPLITTER 分裂 · 第 2 代 4 只核心（紧凑面板防重叠） | [09_splitter_gen2](09_splitter_gen2.jpg) | [1080p](09_splitter_gen2_1080p.jpg) |
| 限时清场超时 · TIME OUT 失败反馈 | [10_timeout_failure](10_timeout_failure.jpg) | [1080p](10_timeout_failure_1080p.jpg) |
| 超时后的重试页 · 倒计时归零说明 | [11_timeout_retry](11_timeout_retry.jpg) | [1080p](11_timeout_retry_1080p.jpg) |
| 核心击破胜利 · ROOM CLEARED + 目标达成 | [12_core_break_win](12_core_break_win.jpg) | [1080p](12_core_break_win_1080p.jpg) |
| 结算页 · 目标达成徽标 | [13_settlement_break_core](13_settlement_break_core.jpg) | [1080p](13_settlement_break_core_1080p.jpg) |
| ANNIHILATE 对照 · 只有原 HUD，无目标卡 | [14_annihilate_unchanged](14_annihilate_unchanged.jpg) | [1080p](14_annihilate_unchanged_1080p.jpg) |

## 实现对照

- **只用统一只读接口**：新增 `memory_run/ui/objective_ui.py`。HUD、核心标记、失败/达成文案都读 `battle.objective_state` 的快照字段（`mode` / `timed` / `has_core` / `time_remaining_s` / `timed_out` / `core_remaining` / `core_pending_waves` / `core_remaining_count` / `status` / `fail_reason`）；核心节点只以 `battle.is_core_node(node)` 判在场上。未改 `memory_run/battle/`、关卡配置、地图生成。
- **顶部目标卡**：固定画在 `(620, 4, 486, 118)` 的顶栏缺口中，右侧 14px 才到 `RUN` 计时器；左侧长关卡名末尾最多 x≈584，也不相碰。原 `App.draw_battle` 的临时目标文字条已删除，不会双写或盖住 `RUN`。`ANNIHILATE` 的 `draw_hud` 不画任何像素。
- **倒计时**：大号 `MM:SS` 向上取整，直接读 `time_remaining_s`；`active` 且 ≤10s 进入红色描边、红色时间、`LOW TIME` 和呼吸光（`is_critical` + `_pulse`）。相位只用 `objective_state.elapsed_s`，不是 wall clock / `renderer.t`，所以暂停、顿帧、清场 `end_t`、结算不动。窄条进度写与 `time_detail` 也来自同一个 state。
- **核心标记**：只遍历 `core_marker_models` 里 `is_core_node` 为真的节点；四角核心框 + 深色信息牌（核心目标 / 第 N 代 / GATE 锁 n / 护盾 n）+ 核心血条。血条与数值取自 `core_remaining`；`shield_hp` 画青色护盾尾段与底部独立青线（满血时也可见）；GATE 的 `gate_locks` 有锁 n/已解锁及小锁图标；`split_gen>0` 的 SPLITTER 子体继续显示第 N 代。多核心各自独立；待刷数量与 `WAVE +n` 从 `core_pending_waves` 分组汇总到顶部。
- **分裂防重叠**：`_marker_widths` 只按核心节点的只读几何，把同一高度区间互相挤压的核心分组并统一收窄；两只 1 代仍是 300px 完整牌，四只 2 代时变成 92px 紧凑牌「核心·2代」，仍保留核心框与血条，测试断言每个面板都不相交。
- **成败反馈**：`outcome_model` 用 `status == "won"` 给「ROOM CLEARED」下加「核心击破 / 限时核心击破 / 限时清场 · 目标达成」；`fail_reason == "timeout"` 时 `draw_banner` 画 `TIME OUT` 和「倒计时归零 — 未能在限时内完成目标（· 核心剩余 n）」，不再落回 `SEGFAULT`。`App` 在 battle 清空前存一份 `last_failed_objective`，重试页继续显示失败说明；结算页在战斗形式行加绿色「目标达成：…完成」（ANNIHILATE 不加）。

## 测试

```powershell
python tools/objective_ui_test.py
python tools/run_all.py
```

`objective_ui_test.py` 覆盖：四模式 HUD 文案与布局（与标题/RUN 不相碰）；`ANNIHILATE` 零像素；倒计时 10s 阈值与暂停/清场冻结；GATE 锁态、AD_SERVER 护盾、多核心；SPLITTER 1→2→4 全链、4 只 2 代紧凑牌不重叠；超时与核心击破 banner、重试页、三种目标结算徽标；17 个正式目标关完整 `BattleRenderer` 渲染且 `objective_state` 绘制前后不变。`python tools/run_all.py` → `ALL TESTS OK`（72 个脚本，含已合入的 `enemy_codex_test.py`）。
