# 最终 Boss · P2 Sweep 内容配置

> 归属：C（#152）；Parent：[#146](https://github.com/Illusion-Countdown/RE-AI/issues/146)；四标记布局与 #172 / #149 同一口径。
> 状态：**本 PR 提供内容层配置，生产战斗由 A 接入、正式表现由 B 接入**。
> **所有技能、Buff、血量、时间、伤害数值均为占位，不是最终平衡结论。**

## 1. 数据位置与加载

| 文件 | 用途 |
|---|---|
| `memory_run/content/final_boss/p2_sweep.json` | P2 正式遭遇：Boss 实体、四标记、自然 AI 优先级、五个主动技能参数、标记挂载、四 Buff 占位、阶段过渡 |
| `memory_run/core/final_contract.py` | 已合入接口：#172 的四标记身份/坐标/kind 单一来源 |
| `memory_run/content/final_sweep.py` | P2 独立只读加载 `load_p2_sweep_config()` 与 `validate_p2_sweep()`，不依赖 P1 加载器 |

- 每次加载返回独立副本，运行态修改不会污染配置源。
- 正式节点 kind 统一为 `RUNTIME_FINAL`（Boss）与 `FINAL_MARK`（四标记）；`test_boss1` 用 `GC_CORE/ALLOCATOR/WARD/PYLON/CYCLER` 冒充的做法不进入正式配置。
- `test_boss1` 的 `player_invincible/test_ai/static` 等测试字段不进入正式遭遇；正式数据不注册为公开自定义关卡，不加入 `KEEP_ENEMIES` 或选关列表。
- **坐标单一来源**：#172 的 `FINAL_MARK_LAYOUT`。`test_boss1` 预览的旧坐标（下 `.66`、左右 `.50`、Boss `.50`）只属于预览，P2 不沿用。
- **结束条件单一来源**：#146 v0.2 修订。以 **Boss HP 归零 → P3** 为准；旧稿/预览流程里的“打到 50% 进 Compact”作废。P3 开场回到 30% 写入本配置的 `transitions.exit.next_boss_hp_ratio`。

## 2. Boss 实体与移动（占位）

| 字段 | 占位值 | 说明 |
|---|---:|---|
| id / kind | `runtime_final` / `RUNTIME_FINAL` | 最终 Boss 本体 |
| appearance | `entity` | P1 清场后实体登场 |
| p | `(0.50, 0.53)` | 与接口默认 Boss 位置一致 |
| hp | 600 | Boss 最大生命占位 |
| radius_design | 40 | 1920 设计单位，按 `ws()` 换算 |
| hostile / selectable / targetable / damageable | 全部 `true` | 可被选中、攻击、受伤 |
| move.speed_design | 95 | 缓慢追击（明显慢于玩家） |
| move.stop_distance_design | 105 | 追到该距离停止贴脸 |
| move.margin_design | 30 | 停留在 PLAY 内的边距占位 |

前摇、攻击中、被 CUT 反制时 Boss 停住；只有 idle 与部分后摇恢复缓慢移动。四标记固定静止，不随 Boss 移动。

## 3. 四标记与挂载规则

四标记与 P1 完全同位、同角色、同 id：上 `REFILL` `(0.50, 0.34)`、下 `WRITE_PROTECT` `(0.50, 0.72)`、左 `SHORT_SPAWN` `(0.18, 0.53)`、右 `OVERCLOCK` `(0.82, 0.53)`。

P2 中它们不再休眠，但仍 `linked=false` 起始、初始 `edges=[]`；`hostile/selectable/targetable/damageable/collectible=false`，`immortal/gc_exempt=true`。P2 **不能打掉标记**，只能由 Boss 挂载/玩家 CUT。

| 挂载参数 | 占位值 | 规则 |
|---|---:|---|
| max_active_links | 3 | P2 最多同时 3 条 Boss→标记连接；第 4 个不连，P3 才四连 |
| cooldown_s | 9.0 | 自然挂载冷却 |
| cast_s | 0.45 | 挂载读条，期间 Boss 停住 |
| break_lockout_s | 10.0 | 被 CUT 后该标记 10 秒内不能再连 |
| lockout_scope | `per_mark` | 禁连按被剪的标记单独计算（寻址突袭被 CUT 导致的全断同样按各标记记 10s） |
| low_hp_priority_ratio | 0.60 | Boss HP ≤60% 且回血标记可用时优先回血 |
| low_hp_priority_role | `REFILL` | 低血优先角色 |
| otherwise_roles | 防御 / 召唤 / 攻击 | 非低血时在这三角色中随机；仅回血可用时允许回退 |
| fallback_any_available | `true` | 候选池仅剩回血时仍可挂载 |

规则边界：每条连接是真实的 Boss→标记引用边，可被 CUT 剪断；同一标记最多一条连接。Boss 被 CUT 的是玩家连接（寻址突袭）时：Boss 眩晕、**全部标记连接断开**、不继续追击；普通剪掉一条标记线只断对应 Buff 并让该标记禁连，不触发 Boss 眩晕。

## 4. 四 Buff 占位参数

| 角色 | 占位效果 | 参数 |
|---|---|---|
| `REFILL` 回填 | Boss 缓慢回血，不超过最大生命 | `heal_per_second=5.0 HP/s`，`heal_cap="boss_max_hp"` |
| `WRITE_PROTECT` 写保护 | Boss 受到伤害减免 | `damage_taken_multiplier=0.55`（即承伤 55%） |
| `SHORT_SPAWN` 短路派生 | 挂载后生成一只 SHORT 占位小怪 | `summon_kind=SHORT`，`summon_count=1`，`summon_interval_s=6.0`，`max_alive_per_link=1`，`summon_hp=12`，连接期间持续 |
| `OVERCLOCK` 超频 | Boss 攻击力与攻击频率提高 | `damage_multiplier=1.20`，`attack_rate_multiplier=1.20` |

说明：`REFILL=5 HP/s`、`WRITE_PROTECT=0.55x` 取自 `test_boss1` 的测试占位；`SHORT_SPAWN` 的补刷间隔 6s 与 `OVERCLOCK` 的 1.20/1.20 倍率是 **C 侧为补齐正式配置写的暂定占位**，原型只显示状态或静态占位。A 接入正式结算时可按试玩直接调这里，不需要改文档结构。所有 Buff 仅在对应连接存活时生效，CUT 后立即失效。

## 5. 五个主动技能 + 标记挂载（全部占位）

单位约定：字段名以 `_design` 结尾的长度/速度使用 1920 设计值；战斗层按 `ws()`（像素/半径/距离）或 `wf()`（速度）乘 `2560/1920`。时间用秒，角度用弧度，伤害/HP 为游戏数值。纯数据不在内容层调用 `ws/wf`。

### 5.1 近身连击 / CONTACT COMBO

| 参数 | 占位值 |
|---|---:|
| trigger_distance_design | 175 |
| radius_design | 145 |
| half_angle_rad | 0.50（约 ±29°） |
| windup_s | 0.50–0.58（随机） |
| combo_hits / combo_gap_s | 2 / 0.30 |
| round_interval_s | 1.2–1.5（随机） |
| damage_per_hit | 6.0 |
| applies_stun | `false` |

定位：高频低伤近战普攻，两段挥击；每段独立判定，留出背侧。

### 5.2 栈震 / STACK QUAKE

| 参数 | 占位值 |
|---|---:|
| trigger_range_design | 210 |
| trigger_chance / roll_interval_s | 0.37 / 0.55 |
| cooldown_s | 5.0 |
| max_radius_design | 180（约 240px） |
| expand_s / hold_s / fade_s | 1.55 / 0.25 / 0.40 |
| damage / stun_s | 18.0 / 2.0 |
| recover_s | 1.50 |

定位：贴身范围反击，概率触发 + 冷却，不改成纯计时；红圈连续扩散到最大、停留后结算，命中眩晕。

### 5.3 跳转突进 / JMP DASH

| 参数 | 占位值 |
|---|---:|
| min_range_design / max_range_design | 250 / 560（约 333–747px） |
| cooldown_s / windup_s | 6.0 / 0.28 |
| speed_design | 1050（约 1400px/s） |
| min_dash_time_s | 0.10 |
| hit_radius_bonus_design | 45 |
| damage / knockback_design | 10.0 / 60 |
| recover_s / applies_stun | 0.55 / `false` |

定位：中距拉近，短前摇后直线突进；命中造成伤害与轻击退，不眩晕。

### 5.4 行扫描 / ROW SCAN

| 参数 | 占位值 |
|---|---:|
| trigger_range_design | 250（约 333px） |
| cooldown_s / windup_s | 8.0 / 0.85 |
| half_angle_rad | 1.10（约 ±63°） |
| radius_design | 250 |
| damage / knockback_design | 12.0 / 90 |
| recover_s / applies_stun | 0.60 / `false` |

定位：近距宽扇长前摇，命中击退不眩晕；是正面扇区，不是全屏直线。

### 5.5 寻址突袭 / ADDRESS RUSH

| 参数 | 占位值 |
|---|---:|
| trigger_min_distance_design | 400（远距，约 533px） |
| cooldown_s | 10.0 |
| fan_windup_s | 0.20–0.30（随机） |
| fan_count / fan_half_angle_rad | 5 / 0.50（约 ±29°） |
| fan_speed_design / fan_radius_design | 750 / 8 |
| fan_damage / fan_life_s | 4.0 / 2.0 |
| fan_delay_s | 0.35 |
| chase_speed_design | **330（约 440px/s，当前测试占位）** |
| catch_radius_bonus_design | 25（另加 Boss 半径 + 玩家半径） |
| catch_damage / catch_player_stun_s | 8.0 / 0.35 |
| recover_s | 0.45 |
| cut_stun_boss_s | 1.5 |
| on_cut | `break_all_mark_links` |
| on_catch | `quake_pulse` |

时序：建立 Boss→玩家 STRONG 连接 → 前摇 → 发射 5 发扇形弹幕 → 延迟 0.35s → 连接仍在则持续追击。

- **CUT 分支**：任意阶段剪断玩家连接 → Boss 立即停下并眩晕 1.5s、清除弹幕、断开全部标记连接（各记 10s 禁连）、不追击、不造成突进伤害。
- **未 CUT 被追上**：8 伤害 + 玩家眩晕 0.35s → 解除玩家连接 → 收招 0.45s → 震地脉冲（复用栈震持续红圈占位）。
- 速度冲突取舍：正文/测试当前值是设计值 `wf(330)`（约 440px/s），旧注释里的“设计目标 268≈357px/s”不写入配置；后续平衡只改 `chase_speed_design`。弹幕是真实判定，不是单帧特效；具体弹幕/命中实现由 A 接入。

### 5.6 标记挂载 / MARK ATTACH

见第 3 节参数表：最多 3 连接、读条 0.45s、冷却 9s、CUT 后逐标记禁连 10s、低血 ≤60% 优先回填。顶部五个测试按钮只属于 `test_boss1` 预览，不进入正式遭遇或 UI 配置。

### 5.7 自然 AI 优先级

```text
寻址突袭（很远）→ 跳转突进（中距）→ 行扫描（近距）
→ 标记挂载（有空位）→ 栈震（概率）→ 近身连击 → 缓慢追击
```

配置见 `ai.natural_priority`，`fallback="chase"`。强制释放按钮/打断只存在于测试预览；正式 AI 的实际判定顺序由 A 按上表实现，数值可调。

## 6. 阶段过渡

| 过渡 | 触发 | 结果 |
|---|---|---|
| 进入 P2 | `p1_cleared`，`from_phase="mark"` | Boss 实体激活（`boss_active=true`），四标记仍在原位待挂载 |
| 离开 P2 | `boss_hp_zero` | 转 `compact`（P3）；`next_boss_hp_ratio=0.30`，P3 开场 Boss HP 回到 30% |

本配置只定义 P2 的过渡数据；P3 Compact 的标记 HP/GC/十技能规则归 #156，不在本 PR 实现。P2 中的旧“50% 转阶段”全部作废。

## 7. 测试与边界

```powershell
python tools/final_boss_p2_content_test.py
python tools/final_boss_interface_test.py
python tools/content_test.py
python tools/architecture_test.py
python tools/run_all.py
```

回归覆盖：Boss 实体、四标记与 #172 接口同源、六技能字段完整与关键占位数值、3 连接与 10s 禁连、四 Buff 占位、自然 AI 顺序、HP 归零→30% 过渡、加载隔离、坏配置拒绝。P2 自包含，可先于或后于 P1 独立合并；两条都合入后四标记仍由同一接口约束。

**C 不做**：Boss AI/伤害/命中/概率与弹幕状态机（A）；正式 UI/音效/美术演出（B/D）；公开自定义关卡 BOSS 选项；P3 正式实现。`test_boss1` 可作为行为参考，但其测试专用覆盖、无敌玩家、静态占位与旧坐标都不是正式实现。

## 8. 试玩调优：应急单剪

为降低最终 Boss 的试玩难度，进入 **P2 Sweep** 与 **P3 Compact** 时各发放一张临时牌
**「应急单剪」**（EMERGENCY CUT）：

- 牌面复制 `CUT` 的单边剪切目标与 `CUT` 相同的结算入口，但只用于本次最终 Boss 战。
- **0 工作内存**：不扣 `work_used`，不进入牌组/内存网格，也不占网格格子。
- **仅可使用一次**：使用后直接进入 `used`，不会回到牌堆，也不会被重新抽到。
- 手牌满时不丢失：进入待领取队列，下一次手牌槽空出时由 `draw_one` 优先补进手牌。
- 同一阶段只发一次；P2 与 P3 各一张。合适的用法是紧急剪断寻址突袭的玩家连接，或剪断一条标记连接。
- 临时牌定义在 `card_defs.FINAL_CUT_TOKEN_DEF`，不加入 `CARD_DEFS` 的常规牌池和奖励池。
