# 最终 Boss · P3 Compact 内容配置

> 归属：C（#156）；Parent：[#147](https://github.com/Illusion-Countdown/RE-AI/issues/147)；四标记布局与 #172 接口同一口径。
> 依赖：A 的 P3 正式实现 [#198](https://github.com/Illusion-Countdown/RE-AI/issues/198)（PR #228 已合入 main）。
> 状态：**本 PR 提供内容层配置、只读加载校验与文档；战斗状态机/AI/伤害仍由 A 的 `memory_run/battle/final_boss.py` 实现，正式表现由 B 接入。**
> **本文与配置中的所有血量、时间、伤害、速度、半径、概率、百分比均为占位/待调，不是最终平衡结论。**

## 1. 数据位置与加载

| 文件 | 用途 |
|---|---|
| `memory_run/content/final_boss/p3_compact.json` | P3 正式遭遇：Boss 30% 开场与站桩、四标记 HP/身份/坐标/撞击比例、四连边、Boss 血量规则、标记受击/CUT/重连规则、四 Buff、AI 门控、十技能参数、阶段过渡 |
| `memory_run/content/final_compact.py` | P3 独立只读加载 `load_p3_compact_config()` 与 `validate_p3_compact()`，不依赖 P1/P2 加载器 |
| `tools/final_boss_p3_content_test.py` | 配置回归 + 与 A 当前正式 Battle 占位实现的运行态对齐测试 |

- 每次加载返回独立副本，运行态修改不会污染配置源。
- 正式节点 kind 统一为 `RUNTIME_FINAL`（Boss）与 `FINAL_MARK`（四标记）；不注册为公开自定义关卡，不加入 `KEEP_ENEMIES` 或选关列表。
- `test_boss2` 的测试按钮、无敌玩家、静态假标记与旧坐标不进入正式配置。
- **坐标/角色单一来源**：#172 的 `FINAL_MARK_LAYOUT` / `FINAL_BOSS_DEFAULT_POS`。四标记与 P1/P2 完全同位、同 id、同角色：
  上 `REFILL` `(0.50, 0.34)`、下 `WRITE_PROTECT` `(0.50, 0.72)`、左 `SHORT_SPAWN` `(0.18, 0.53)`、右 `OVERCLOCK` `(0.82, 0.53)`；Boss `(0.50, 0.53)`。
- **实现现状**：A 的 #198 已把 P3 规则落在 `memory_run/battle/final_boss.py`，但当前是内联占位常量，尚未调用 `load_p3_compact_config()`。本 PR 不改 `battle/*`/`ui/*`；配置记录 **#198 当前实际占位行为**，运行态测试逐项交叉核对，后续 A/B 接线或调优时以此为单一清单同步。配置校验只要求数值类型、结构与语义关系合法，数值调优只改 JSON（并同步对应占位断言）。

## 2. 阶段流程

```text
P2 Boss HP 归零
→ final_enter_p3()：Boss 回到 (0.50, 0.53) 站桩
→ Boss HP 立即回到最大生命的 30%（当前 600 × 0.30 = 180）
→ Boss→四标记 4 条 STRONG 连接同时建立，四标记 HP 重置为满值并可受击
→ 玩家普攻 / CUT / 技能削减标记 HP；Boss 轮转十技能施压
→ 标记 HP 归零：强制 GC → 撞向 Boss → 按 Boss 最大生命扣百分比 → 永久失去该 Buff/连接
→ 四标记全清：Boss 虚弱（final_weak=true），施放被 3s 门控压低
→ Boss HP 归零：击败（final_damage_after 接管，phase 保持 compact 至结算）
```

- P3 开场回 30% 的 `next_boss_hp_ratio=0.30` 由 P2 配置与 `final_enter_p3()` 实现；本配置 `boss.hp_ratio_on_enter`/`hp_on_enter` 为同一占位值。
- 四标记全清只进入虚弱，不直接击杀 Boss；Boss 仍可被伤害到 0。回血标记已回收后即使其余标记还在，Boss 也可以被打到 30% 以下并击败。
- `transitions.enter`：`from_phase=sweep`、`trigger=boss_hp_zero`、`to_phase=compact`、`boss_active=true`、`link_all_marks=true`、`link_kind=STRONG`。
- `transitions.weakened`：`trigger=all_marks_destroyed`、`flag=final_weak`。
- `transitions.defeat`：`trigger=boss_hp_zero`、`phase=compact`。

## 3. Boss 实体（占位）

| 字段 | 占位值 | 说明 |
|---|---:|---|
| id / kind | `runtime_final` / `RUNTIME_FINAL` | 最终 Boss 本体 |
| appearance | `entity` | 实体形态，非 P1 投影 |
| p | `(0.50, 0.53)` | 归一化 PLAY 坐标；P3 固定不动 |
| max_hp | 600 | 继承 P2 `boss.hp`，P3 不重置最大生命；占位 |
| radius_design | 40 | 继承 P2；1920 设计单位，战斗层按 `ws()` 换算 |
| hp_ratio_on_enter / hp_on_enter | 0.30 / 180 | 进入 P3 立即回到 30%；占位 |
| stationary | `true` | P3 AI 没有任何移动/追击代码 |
| hostile / selectable / targetable / damageable | 全部 `true` | 可选中、可受伤；内部由最终 Boss 钩子接管死亡与锁血 |

## 4. 四标记（HP / 身份 / 固定坐标 / 撞击）

| 方向 | slot | role（Buff 身份） | 固定坐标 | 格数 | 单格 HP | 最大 HP（占位） | 撞击伤害（占位） |
|---|---|---|---:|---:|---:|---:|---:|
| 上 | `top` | `REFILL` 回血 + 寄存 30% | `(0.50, 0.34)` | 4 | 100 | **400** | 12% 最大生命（当前 72） |
| 下 | `bottom` | `WRITE_PROTECT` 防御 | `(0.50, 0.72)` | 2 | 100 | **200** | 6% 最大生命（当前 36） |
| 左 | `left` | `SHORT_SPAWN` 召唤 | `(0.18, 0.53)` | 2 | 100 | **200** | 4% 最大生命（当前 24） |
| 右 | `right` | `OVERCLOCK` 攻击 | `(0.82, 0.53)` | 2 | 100 | **200** | 6% 最大生命（当前 36） |

- P3 入场状态：`dormant=false`、`linked=true`、`hostile=true`、`selectable=true`、`targetable=true`、`damageable=true`、`collectible=false`、`immortal=true`、`gc_exempt=true`。
- 四标记 HP 沿用 #172 的 `FINAL_MARK_MAX_HP`：`REFILL=400`，其余 200；100 HP = 1 格，格数只作表现分格依据，实际按 HP 数值扣减。
- 四标记固定静止；每个标记与 Boss 只有 **1 条** `Boss→标记` 的 `STRONG` 连接，P3 同时最多 4 条。`edges` 描述进入 P3 后的四连状态：`runtime_final → final_mark_{top,bottom,left,right}`。
- 标记被伤害/技能削减时按实际伤害扣 HP，不锁固定值；CUT 固定 -100 HP。所有数值占位。

## 5. Boss 30% 锁定与回血

| 规则 | 配置字段 | 占位值 | 实机口径 |
|---|---|---:|---|
| 开场回血 | `boss.hp_ratio_on_enter` / `hp_on_enter` | 0.30 / 180 | P2 Boss HP 归零转 P3 时立即设为 `max_hp × 0.30` |
| 30% 锁 | `boss_hp_rules.lock.floor_ratio` | 0.30（当前 180 HP） | 回血标记 **存活** 时，对 Boss 的伤害被夹到 `min(伤害, 当前HP - 180)`，不能降到 180 以下 |
| 锁的判定条件 | `lock.role` / `requires_alive` / `requires_link` | `REFILL` / `true` / `false` | 只看 `REFILL` 是否存活（`alive`）；即使连接被 CUT 暂断，只要标记还在，30% 锁仍在 |
| 解除条件 | `lock.release_on` | `REFILL_destroyed` | 只有 `REFILL` 被打到 0 HP 强制 GC 后才解除，随后可被打到 30% 以下 |
| 回血 | `buffs.REFILL.heal_per_second` | 5.0 HP/s | `REFILL` 存活且连接完整时，Boss 每秒回 5.0；CUT 断线即停，重连恢复 |
| 回血上限 | `buffs.REFILL.heal_cap` | `boss_max_hp` | 最多回到 600，不超过最大生命 |
| 击败 | `boss_hp_rules.defeat.trigger` | `boss_hp_zero` | 仅在可受伤时 HP 归零触发击败；`REFILL` 回收后可低于 30% |

说明：30% 锁是“寄存”语义，不是无敌。若 `REFILL` 回收时 Boss 正好 180 HP，撞击 12%（72）会直接把它打到 108 HP（18%），这是设计允许的锁解除路径。

## 6. 标记受击、CUT、重连与归零撞击

| 规则 | 配置字段 | 占位值 | 实机口径 |
|---|---|---:|---|
| 受击无敌帧 | `mark_rules.hit_iframe_s` | 0.35s | 任何走伤害入口的普攻/技能命中后设置；期间再次伤害被忽略；`final_update` 每帧递减 |
| 无敌帧范围 | `cut_ignores_hit_iframe` | `true` | 无敌帧只挡伤害入口；CUT 走切边钩子，不检查无敌帧，仍会 -100 并刷新 0.35s 无敌帧 |
| CUT 伤害 | `cut_hp_damage` | 100.0 HP（1 格） | 剪断 `Boss→标记` 生效，直接扣 100 HP；不锁普通攻击/技能伤害数值 |
| CUT 断 Buff | `cut_breaks_link` / `cut_disables_buff` | `true` | 连接立即移除，对应 Buff 立即失效；回血立即停、防御/攻击倍率立即失效 |
| CUT 禁连 | `reconnect_delay_s` | 5.0s | CUT 后该标记进入 `final_lockout=5.0s`；期间不重连 |
| 自动重连 | `reconnect_requires_alive` / `reconnect_one_link_per_mark` / `link_kind` | `true` / `true` / `STRONG` | 存活标记禁连结束后自动恢复 1 条 `Boss→标记` STRONG 连接；重连不回标记 HP；同一标记不会重复连 |
| 归零处理 | `destroy_requires_hp_zero` / `destroy_forced_gc` | `true` / `true` | HP ≤ 0 走 `kill_node` → 标记死亡/强制 GC，原处不再保留该 Buff |
| 撞击来源 | `collision_hp_source` / 每标记 `collision_damage_ratio` | `boss_max_hp` / 见第 4 节 | 撞击伤害 = Boss 最大生命 × 角色百分比：`REFILL 12% / WRITE_PROTECT 6% / SHORT_SPAWN 4% / OVERCLOCK 6%` |
| 撞击保底 | `collision_boss_hp_floor` | 1.0 HP | 撞击是直接扣血并 `max(1.0, ...)`，不会把 Boss 直接撞到 0 或 1% 以下，最后击杀留给玩家 |
| 永久失去 | `destroy_removes_link` / `destroy_permanently_loses_buff` | `true` / `true` | 标记死亡后连接移除且不再重连，Buff 永久失效；同时从四标记存活列表移除，可能触发虚弱 |

补充：

- 撞击扣血是 `final_mark_destroyed()` 直接对 `boss.hp` 做减法，不经过 `final_boss_damage_mult`，当前不受 `WRITE_PROTECT` 减伤影响。
- `REFILL` 回填协议见 9.10；`REFILL` 最后 1 格（≤100 HP）被 CUT 时会先扣 100 归零，从而直接进入撞击/失去 Buff，不执行回填。

## 7. 四 Buff 占位参数

| 角色 | 状态 | 连接时效果（占位） | 参数 |
|---|---|---|---|
| `REFILL` 回血 | `placeholder` | Boss 缓慢回血；另负责 30% 存活锁（见第 5 节） | `requires_alive=true`、`requires_link=true`、`heal_per_second=5.0`、`heal_cap="boss_max_hp"` |
| `WRITE_PROTECT` 防御 | `placeholder` | Boss 受到的伤害降低 | `requires_link=true`、`damage_taken_multiplier=0.55`（承伤 55%） |
| `SHORT_SPAWN` 召唤 | `placeholder` | 连接期间每 6s 补 1 只 SHORT，同一连接同时最多 1 只 | `requires_link=true`、`summon_kind="SHORT"`、`summon_count=1`、`first_summon_delay_s=1.0`、`summon_interval_s=6.0`、`max_alive_per_link=1`、`summon_hp=12`、`summon_radius_design=18`、`spawn_distance_design=170`、`spawn_margin_design=40`、`source_mark_scoped=true`、`persistent_while_linked=true` |
| `OVERCLOCK` 攻击 | `placeholder` | 提高直接技能伤害；**当前实机不改攻击/施放频率** | `requires_link=true`、`damage_multiplier=1.20`、`attack_rate_multiplier=1.0`、`applies_to="direct_skill_damage"` |

- 所有 Buff 仅在对应 `Boss→标记` 连接存活时生效，CUT 后立即失效；重连后自动恢复（标记仍需存活）。
- `SHORT_SPAWN`：首次默认 1.0s（若 P2 已开始计时则延续），之后每 6.0s 检查一次；只为该标记来源且场上没有同源存活 SHORT 时补刷。刷出位置为 Boss 周围 170 设计距离（按标记 uid 角度），并夹在 PLAY 内 40 设计边距；SHORT 使用普通 `SHORT` 行为：HP 12、半径 18、接触后 0.25s 引信自爆，命中玩家 8 伤害并损 1 个内存格。
- `OVERCLOCK`：`final_overclock_mult()` 仅返回 1.20 并乘到带 `damage_scaled_by_overclock=true` 的技能伤害上；P3 AI 施放间隔固定（见第 8 节），`attack_rate_multiplier` 当前实机为 1.0（未实现频率增益），标为占位/待调。`SHORT_SPAWN` 的 SHORT、保留区持续伤害、引用牵引均不乘该倍率。

## 8. AI 轮转与虚弱门控（占位）

| 字段 | 占位值 | 说明 |
|---|---:|---|
| mode | `stationary_round_robin` | Boss 站桩，按固定顺序轮转十技能；不移动、不追击 |
| skill_order | 见下方顺序 | 与 `Battle.P3_SKILLS`、`final_use_p3_skill` 完全一致 |
| first_cast_delay_s | 1.5s | P3 入场后首次施放前的默认冷却 |
| cooldown_after_cast_s | 2.6s | 每次施放后重置；在动作锁结束后才开始递减 |
| action_lock_s | 0.35s | 大多数技能施放后的动作锁；`reference_pull` 使用技能自身的 1.0s 前摇 + 最多 2.0s 拉近 |
| weakened.trigger / flag | `all_marks_destroyed` / `final_weak` | 四标记全部归零销毁时设置 |
| weakened.gate_delay_s | 3.0s | 虚弱期每次尝试施放前先等待的门控 |
| weakened.pauses_cooldown_during_gate | `true` | **门控等待期间不扣技能冷却**；只有门控到点那一帧才扣一次 `dt` |
| weakened.casts_again | `true` | 代码仍保留虚弱后再次施放的分支 |

十技能轮转顺序：

```text
脉冲点射 → 足迹爆破 → 短路齐射 → 保留区 → 引用牵引
→ 引用余震 → 边界检查 → 放射弹幕 → 快照回放 → 回填协议 → 回到脉冲点射
```

- 非虚弱、非牵引时，相邻两次施放约 `0.35s 动作锁 + 2.6s 冷却 ≈ 2.95s / 轮`（占位；实际受帧步长影响）。
- **虚弱现状**：因为门控等待不扣冷却，而每个 3.0s 门控周期到点只扣一帧 `dt`，常规帧步长（如 1/60s）下冷却被极慢地消耗，实机上接近停止施放；用很大 `dt` 直接推进时仍会施放。方向符合“攻击欲望大幅降低”，但实际压低强度/是否故意接近停手**待 A 调优确认**；配置如实记录 `gate_delay_s=3.0` 与 `pauses_cooldown_during_gate=true`。运行态测试用 0.5s 步长验证：前 8.5s 不施放，第 9.0s（第 18 次调用）才再次施放 `pulse_shot`。

## 9. 十个主动技能参数（全部占位/待调）

单位约定：字段名以 `_design` 结尾的距离/半径使用 1920 设计值，战斗层按 `ws()`（像素/半径）或 `wf()`（速度）乘 `2560/1920`；时间用秒，角度用弧度，伤害/HP 为游戏数值。内容层不在数据里调用 `ws/wf`。

- 每个技能 `status="placeholder"`，整表均为 **占位/待调**。
- 标 `damage_scaled_by_overclock=true` 的技能伤害 = 表中 `damage` × `final_overclock_mult()`（`OVERCLOCK` 连接时 ×1.20，断开 ×1.0）。表中列出的是基础占位值。

### 9.1 脉冲点射 / PULSE SHOT（`pulse_shot`）

| 参数 | 占位值 |
|---|---:|
| type | `aimed_burst` |
| aim_at_player_on_cast | `true`（朝玩家方向） |
| projectile_count | 3 |
| fan_angle_offsets_rad | `[-0.08, 0.0, 0.08]`（窄扇 ±0.08 rad） |
| speed_design | 420（`wf()` 后约 560 逻辑 px/s） |
| radius_design | 6（`ws()` 后 8 px） |
| life_s | 6.0（`Projectile` 默认寿命） |
| damage | 4.0（`damage_scaled_by_overclock=true`，全连当前 4.8/发） |
| 状态 | **占位/待调** |

当前正式实现是“每次施放朝玩家发射 3 发窄扇点射”，不是设计稿/test_boss2 预览里的 24 发高频连射（24 发/0.05s 仅为预览占位）。发数、频率、弹速均需 A 调优确认。

### 9.2 足迹爆破 / FOOTPRINT BLAST（`footprint_blast`）

| 参数 | 占位值 |
|---|---:|
| type | `delayed_ground_explosion` |
| anchor | `player_position_at_cast`（施放瞬间记录玩家坐标） |
| same_anchor | `true`（所有圈共用同一捕获点） |
| circle_count | 3 |
| trigger_delays_s | `[0.5, 0.9, 1.3]` |
| radius_design | 140（`ws()` 后 187 px） |
| damage | 8.0（`damage_scaled_by_overclock=true`，全连当前 9.6/圈） |
| 状态 | **占位/待调** |

三圈都在施放时捕获的位置依次结算，不追随玩家移动。设计稿/test_boss2 预览为 6 圈/0.5s 间隔/约 140px；当前正式占位是 3 圈且节奏为 0.5/0.9/1.3s，圈数与节奏待调。

### 9.3 短路齐射 / SHORT VOLLEY（`short_volley`）

| 参数 | 占位值 |
|---|---:|
| type | `summon` |
| summon_kind | `SHORT` |
| summon_count | 5 |
| summon_hp | 12 |
| summon_radius_design | 18（`ws()` 后 24 px） |
| spawn_distance_design | 170（Boss 周围） |
| spawn_angle_rad | 1.7（当前无参调用固定角度） |
| spawn_margin_design | 40（夹在 PLAY 内） |
| spawn_pattern | `same_point`（当前 5 只同点生成） |
| uses_normal_short_ai | `true`（沿用 SHORT 自己的接近/引信自爆预警） |
| damage_scaled_by_overclock | `false`（SHORT 自爆伤害不乘超频） |
| 状态 | **占位/待调** |

一次生成 5 只 `FINAL.SHORT`，HP 12、半径 24px、敌对可击杀、不朽不可回收；当前 5 只坐标完全重叠在同一点，分散到“五处方口”的出生点/表现待 A/B 调优。

### 9.4 保留区 / RESERVED ZONE（`reserved_zone`）

| 参数 | 占位值 |
|---|---:|
| type | `mark_protection_zone` |
| candidate_marks | `alive`（只从存活标记中选） |
| min_marks_protected / max_marks_protected | 1 / 2（随机数量） |
| mark_selection | `random_distinct`（不重复随机） |
| padding_design | 90（包围所选标记外扩，`ws()` 换算；即 `ws(180)` 总边距） |
| duration_s | 6.0 |
| tick_interval_s | 0.5 |
| player_damage_per_tick | 4.0（`damage_scaled_by_overclock=false`） |
| first_tick_immediate | `true`（进入后首次更新立即结算第一跳） |
| protected_marks_immune_to_damage | `true`（区内标记不可受伤） |
| protected_marks_cuttable | `true`（区内仍可 CUT，CUT 正常 -100 并断 Buff） |
| 状态 | **占位/待调** |

矩形为所选存活标记的轴对齐包围盒，四周各外扩 90 设计单位；区内（按标记中心）受保护标记被伤害入口忽略，但 CUT 不受保护。玩家进入矩形后按 0.5s 间距受 4.0 伤害。候选不足 2 个时按实际存活数取 `min(alive, randint(1,2))`；无可选存活标记时不生成区域。

### 9.5 引用牵引 / REFERENCE PULL（`reference_pull`）

| 参数 | 占位值 |
|---|---:|
| type | `tether_pull` |
| link_kind / link_target | `STRONG` / `player`（建立 `Boss→玩家` 强引用边） |
| distance_gate | `false`（当前实机不检查距离，轮转到即建立连接） |
| windup_s | 1.0（约 1 秒反应/前摇，期间不拉人） |
| pull_duration_s | 2.0（开始拉近后最多持续 2.0s） |
| pull_speed_design | 360（`wf()` 后约 480 逻辑 px/s） |
| stop_distance_bonus_design | 40（另外加 Boss 半径 + 玩家半径） |
| damage / applies_stun | 0.0 / `false` |
| cut_cancels | `true`（CUT 玩家连接立即取消动作并清引用） |
| releases_link_on_end | `true`（拉近到接触距离、超时或 CUT 都移除连接） |
| 状态 | **占位/待调** |

当前正式实现时序：建立 `Boss→玩家` STRONG 连接 → 前摇 1.0s → 最多 2.0s 以 360 设计速度把玩家朝 Boss 拉近 → 到达 `Boss半径+玩家半径+ws(40)` 或超时后移除连接结束；**无直接伤害、无眩晕**。设计稿要求“远距离建立连接、约 1s 反应、CUT 可解”；当前占位没有距离门槛，`distance_gate=false` 待 A 确认是否需要条件施放。

### 9.6 引用余震 / REFERENCE AFTERSHOCK（`reference_aftershock`）

| 参数 | 占位值 |
|---|---:|
| type | `staged_area_burst` |
| anchor | `boss_position_at_cast`（以 Boss 当前位置为圆心） |
| stage_count | 3 |
| radius_designs | `[130, 190, 250]`（`ws()` 后 173 / 253 / 333 px） |
| trigger_delays_s | `[1.0, 1.6, 2.2]` |
| damage | 10.0 /段（`damage_scaled_by_overclock=true`，全连当前 12.0/段） |
| stun_s | 1.5（命中玩家眩晕） |
| stops_remaining_on_hit | `true`（任一段命中后取消同组后续段） |
| 状态 | **占位/待调** |

三段按 1.0/1.6/2.2s 在 Boss 处依次结算，半径逐段扩大；命中玩家造成伤害并设置 1.5s 眩晕，同时清空同组后续危险区；未命中则继续下一段。三段同组，判定是每段到点时玩家是否位于该圆内。

### 9.7 边界检查 / BOUNDARY CHECK（`boundary_check`）

| 参数 | 占位值 |
|---|---:|
| type | `edge_gap_barrage` |
| stage_count | 4 |
| sides | `["top", "right", "bottom", "left"]`（横/纵/横/纵四连） |
| trigger_delays_s | `[0.8, 1.5, 2.2, 2.9]`（首段 0.8s，之后每 0.7s） |
| thickness_design | 150（从对应边缘向内的危险带厚度，`ws()` 后 200 px） |
| gap_half_extent_ratio | 0.22（中央安全缺口半宽占 PLAY 横向/纵向尺寸比例） |
| gap_center | `play_center` |
| damage | 9.0 /段（`damage_scaled_by_overclock=true`，全连当前 10.8/段） |
| applies_stun | `false` |
| 状态 | **占位/待调** |

**实机判定**：上下段的危险带是 `|玩家y - PLAY.y/bottom| ≤ ws(150)`，安全缺口为 `|玩家x - PLAY.centerx| ≤ PLAY.w × 0.22`；左右段的危险带是 `|玩家x - PLAY.left/right| ≤ ws(150)`，安全缺口为 `|玩家y - PLAY.centery| ≤ PLAY.h × 0.22`。缺口完全留空，命中不眩晕；每段结算后移除该段危险区。

### 9.8 放射弹幕 / RADIAL BARRAGE（`radial_barrage`）

| 参数 | 占位值 |
|---|---:|
| type | `radial_ring` |
| pattern | `two_gap_ring`（当前实机仅两缺口环） |
| ring_slots | 16 |
| skip_slot_indices | `[0, 8]`（跳过 0° 与 180° 两槽） |
| angle_step_rad | `0.39269908169872414`（`2π / 16`） |
| projectile_count | 14 |
| speed_design | 260（`wf()` 后约 346.67 逻辑 px/s） |
| radius_design | 6（`ws()` 后 8 px） |
| life_s | 6.0（`Projectile` 默认寿命） |
| damage | 5.0 /发（`damage_scaled_by_overclock=true`，全连当前 6.0/发） |
| 状态 | **占位/待调** |

每发弹丸角度为 `i × 2π/16`（`i = 1..7, 9..15`），共 14 发，在 0° 与 180° 方向留两个对称缺口。设计稿/test_boss2 预览的环/缺口/半环/十字/扇形环五模式轮换尚未在正式实现中出现；当前只有一种两缺口环，模式扩充与数量/速度待 A 调优。

### 9.9 快照回放 / SNAPSHOT REPLAY（`snapshot_replay`）

| 参数 | 占位值 |
|---|---:|
| type | `delayed_position_explosion` |
| anchor | `player_position_at_cast`（施放瞬间记录玩家坐标） |
| snapshot_count | 1 |
| delay_s | 1.2（延迟爆炸） |
| radius_design | 120（`ws()` 后 160 px） |
| damage | 12.0（`damage_scaled_by_overclock=true`，全连当前 14.4） |
| 状态 | **占位/待调** |

快照固定在记录位置，不跟随玩家移动；1.2s 后在该点半径 120 设计单位内结算。设计稿/test_boss2 预览的 0.8/1.4/2.2s 为旧视觉预览占位；正式实现当前为单次 1.2s，次数/延迟待调。

### 9.10 回填协议 / REFILL PROTOCOL（`refill_protocol`）

| 参数 | 占位值 |
|---|---:|
| type | `one_shot_mark_refill` |
| target_role | `REFILL` |
| trigger_hp_at_or_below | 100.0（最后 1 格，即 ≤1 格） |
| restore_hp | 100.0（回填 1 格） |
| restore_cap | `target_max_hp`（不超过目标最大 HP） |
| cast_s | 1.0（读条/预填时长） |
| once_per_battle | `true`（成功回填一次） |
| requires_alive / requires_link | `true` / `true` |
| cancel_on_cut | `true`（连接断开/被 CUT 立即撤虚格、读条清零） |
| auto_trigger | `true`（P3 每帧更新时满足条件自动开始读条；轮转到该技能也会尝试启动） |
| 状态 | **占位/待调** |

流程：`REFILL` 存活、连接完整、HP ≤100、本场未回填且当前无读条 → 启动 1.0s 计时（`final_refill_protocol`）→ 计时归零且连接仍完整 → 回复 100.0 HP（不超过其最大 HP 400）并标记已使用一次。读条中连接被剪断（`final_on_edge_cut` 清零）或重连前断线都会取消本次；成功的回填每场只发生一次，之后不再触发。最后由 `final_p3_update` 的自动触发落地，不依赖玩家额外操作。

## 10. 技能数值调优表（占位状态）

> 设计稿 v0.1 的数值来自 `test_boss2` 视觉预览，原稿明确“数值、冷却、伤害、范围均未定稿，仅作方向参考”。A 的 #198 正式实现采用了另一组占位值；本表同时列出，便于后续调优时决定保留哪套。**所有项状态均为占位/待调，不是平衡结论。**

| 技能 | 设计稿 v0.1 预览参考 | #198 当前正式占位（本配置） | 状态 / 待调点 |
|---|---|---|---|
| 脉冲点射 | 24 发连射 / 0.05s / 慢弹速，高频单发 | 每次施放朝玩家 3 发窄扇 ±0.08 rad，速度 420 设计值，半径 6，伤害 4.0，寿命 6s | **占位/待调**；发数/频率/是否高频连射与预览差异大，待 A 确认 |
| 足迹爆破 | 6 圈 / 0.5s 间隔 / 约 140px | 同捕获点 3 圈，0.5/0.9/1.3s，半径 140 设计值，伤害 8.0 | **占位/待调**；圈数、节奏待确认 |
| 短路齐射 | 一次 5 个 SHORT | 5 只 SHORT，HP 12、半径 18、同点生成、走普通 SHORT AI | **占位/待调**；数量一致，出生点分散/表现待接 |
| 保留区 | 随机矩形保护 1–2 个标记，区内玩家持续掉血，被保护标记免伤可 CUT | 随机 1–2 个存活标记，包围盒外扩 90，6.0s，每 0.5s 4.0 伤害，首跳立即，免伤但可 CUT | **占位/待调**；机制一致 |
| 引用牵引 | 远距离连接后约 1s 反应再拉近，CUT 可解 | 无距离门槛，前摇 1.0s，拉近最多 2.0s，速度 360，结束/CUT 移除连接，无伤无眩晕 | **占位/待调**；距离条件、速度、时长待调 |
| 引用余震 | 三段扩大震地，命中眩晕并停止后续，未命中继续 | 3 段半径 130/190/250，1.0/1.6/2.2s，伤害 10.0，眩晕 1.5s，命中取消后续段 | **占位/待调**；机制一致 |
| 边界检查 | 横/纵/横/纵四连边缘缺口激光 | 上/右/下/左，0.8/1.5/2.2/2.9s，厚 150，缺口半宽比例 0.22，伤害 9.0，不眩晕 | **占位/待调**；机制一致，时长/宽度/伤害待调 |
| 放射弹幕 | 环/缺口/半环/十字/扇形环五模式轮换 | 仅两缺口环：16 槽跳 0/8，共 14 发，速度 260，半径 6，伤害 5.0，寿命 6s | **占位/待调**；只有 1 种模式，五模式轮换待 A 实现/确认 |
| 快照回放 | 记录玩家位置，延迟爆炸（预览 0.8/1.4/2.2s） | 单次快照，延迟 1.2s，半径 120，伤害 12.0 | **占位/待调**；单次 vs 预览多段节奏 |
| 回填协议 | 回血标记最后 1 格回 1 格，一次性，可 CUT 打断 | HP≤100 自动读条 1.0s 回 100，一次/场，CUT 取消 | **占位/待调**；机制一致 |

四标记/Boss 占位速查（全部待调）：Boss HP 600、P3 开场 30%（180）、回血 5.0/s、防御承伤 0.55x、超频伤害 1.20x、超频频率 1.0x（未实现）、标记 HP 400/200/200/200、受击无敌 0.35s、CUT -100、重连 5.0s、撞击 12/6/4/6%、技能轮转初延迟 1.5s / 冷却 2.6s / 动作锁 0.35s / 虚弱门控 3.0s。

## 11. 测试与边界

```powershell
python tools/final_boss_p3_content_test.py
python tools/final_boss_p2_content_test.py
python tools/final_boss_p1_content_test.py
python tools/final_boss_interface_test.py
python tools/final_boss_battle_test.py
python tools/architecture_test.py
python tools/run_all.py
```

`final_boss_p3_content_test.py` 覆盖：

- 配置：与 #172 的四标记角色/坐标/HP 同源，与 P2 的 Boss max_hp/radius 同源；30% 开场、锁、回血、无敌帧、CUT、重连、撞击百分比、四 Buff、AI、十技能完整字段与占位值；加载隔离；63 条坏配置拒绝（缺/错/乱序/负值/长度/递增/公式/语义错误）。
- 运行态对齐：经正式 P2→P3 转场进入；Boss 180/600 且站桩；四标记满 HP、同位、四连；伤害无敌帧与 CUT 无视无敌帧；CUT 断 Buff、5s 自动重连且不回 HP；回血 5/s 与上限、CUT 暂停、回收解锁、防御 0.55x、超频 1.20x、攻击频率 1.0x；SHORT 补刷；逐角色撞击 72/36/24/36 与 1HP 保底；全清虚弱门控；十技能逐项效果（弹丸数量/角度/速度/半径/伤害、危险区半径/时间/伤害/眩晕/取消、保留区保护与持续伤害、牵引速度与 CUT、回填读条/一次性/CUT 取消）。

**C 不做 / 本 PR 未改**：Boss AI/伤害/命中/GC/状态机（A 的 `battle/*`）；正式 UI/音效/美术演出（B/D）；公开自定义关卡 BOSS 选项；正式平衡数值；循环引用与放射扫描（已删除/不实现）。**未验证**：真实窗口手动游玩、1080p/2K 表现与十技能预警/特效、最终平衡；这些依赖 B 的表现接入与 A 的调优。

## 12. 已知实现差异与后续接入提醒（只记录，不在本 PR 改 battle）

1. **配置尚未被战斗消费**：`memory_run/battle/final_boss.py` 仍内联 P3 占位；A/B 接入 `load_p3_compact_config()` 前，调优必须同步两侧，否则运行态对齐测试会失败提醒漂移。
2. **脉冲点射/放射弹幕/足迹爆破/快照回放** 的正式占位形态与 v0.1 视觉预览不同（见第 10 节）：分别是 3 发窄扇 vs 24 发连射、单一两缺口环 vs 五模式、3 圈同点 vs 6 圈、单次 1.2s vs 预览多段。均为占位，机制方向保留，强度与形态待 A 调优确认。
3. **OVERCLOCK 频率增益未生效**：`attack_rate_multiplier` 当前实机 1.0；仅直接技能伤害 ×1.20 生效。`SHORT_SPAWN`/保留区/牵引不吃该倍率。
4. **虚弱门控**：`gate_delay_s=3.0` 且等待期间不扣冷却，常规帧步长下几乎停手（见第 8 节）；若目标只是“明显变慢但仍规律施放”，需 A 调整 `final_p3_boss_ai` 的扣冷却时机/参数。
5. **引用牵引无距离门槛**、**短路齐射 5 只同点重叠**：当前占位逻辑如此，相关字段已显式标 `false`/`same_point`，待 A/B 确认是否调优。
6. **B 的视觉/预警** 不在本 PR：`docs/worldbuilding/梁文峰三阶段.md` 与 P3 设计稿的画面要求仅作参考，本配置只提供逻辑参数与表现可读状态名。
