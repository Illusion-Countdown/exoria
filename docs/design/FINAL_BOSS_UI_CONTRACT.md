# 最终 BOSS A→B UI 数据契约

本文补充 #148 / #151 / #155 的 A 侧数据。UI 归属仍是 B；A 只提供战斗状态与几何。
**B 应以 `Battle.final_state` 为 HUD 主入口、以 `final_state.warning` + `battle.final_hazards`
为预警主入口，不解析 `boss.data` 的内部状态。**

## 1. P1 状态时序

`build_final_room()` 不再在同一帧把 P1 状态推到 `clear_echoes`。
A 状态机现在按以下时间推进（`Battle.time` 为绝对战斗时间）：

| 状态 | 持续时间 | 下一状态 | 说明 |
|---|---:|---|---|
| `projection` | `1.35s` | `summon_marks` | 投影出现 + 扫描 |
| `summon_marks` | `1.20s` | `clear_echoes` | 四个基础标记的召唤阶段 |
| `clear_echoes` | 无固定时长 | `cleared` | 清理游标/回声；全部清掉后转 P2 |
| `cleared` | — | — | 已进入 Sweep |

`final_state` 字段：

- `p1_state`：以上状态名。
- `p1_state_started`：本状态进入的 `Battle.time`。
- `p1_state_duration`：本状态持续时间；`0.0` 表示无固定结束点。
- `p1_state_ends`：`started + duration`；无固定结束点为 `0.0`。
- `p1_state_next`：下一限时状态名；没有则 `""`。

事件 `BATTLE_FINAL_P1_STATE_ENTERED` 在每次状态进入时发出，payload：

```python
{
    "state": "projection",
    "phase": "mark",
    "started_at": 0.0,
    "duration": 1.35,
    "ends_at": 1.35,
    "next_state": "summon_marks",
}
```

`ends_at` 对 `clear_echoes` / `cleared` 为 `None`。`BATTLE_FINAL_MARKS_SPAWNED`
只在进入 `summon_marks` 时发出；`BATTLE_FINAL_CURSOR_SPAWNED` /
`BATTLE_FINAL_ECHO_SPAWNED` 在进入 `clear_echoes` 时发出。

注意：为了让节点引用和战斗状态保持稳定，P1 的 mark / cursor / echo 节点在
建场时已存在；投影/召唤阶段 A 会暂停这些敌人的 AI 行动。**显示可见性以
`p1_state` 和上面的 spawn 事件为准，不要只看节点是否存在。**

## 2. 当前技能预警：`final_state.warning`

每个有前摇的技能在 `final_p2_start_action()` / `final_use_p3_skill()` 时设置
`final_state.warning`。同一份字典也在 `boss.data["final_warning"]`，并在
`BATTLE_FINAL_SKILL` 事件的 `warning=` payload 中。

```python
{
    "skill": "row_scan",
    "phase": "sweep",             # sweep / compact
    "started_at": 12.0,            # Battle.time
    "facing": 1.57,                # 弧度；起手瞬间锁定的 Boss 朝向
    "shapes": [...],               # 见下
    "target": {...},               # mark_attach 有；其他技能可为空
}
```

`shapes[*].at` 是**绝对** `Battle.time` 的结算时刻（不是剩余秒数）。
没有 `final_action` 时 A 会清空 `final_state.warning`；纯地面延迟区域请看
`battle.final_hazards`（A 仍会按原逻辑扣 `h["t"]`）。

### 2.1 P2 形状

- `contact_combo`：两个 `{"kind":"cone", "x", "y", "radius": ws(145),
  "half_angle": 0.50, "facing", "at", "damage"}`；同一朝向的两段。
- `row_scan`：一个 cone；`radius=ws(250)`，`half_angle=1.10`。
- `stack_quake`：`{"kind":"circle", "x", "y", "radius": ws(180), "at",
  "damage", "stun":1.2}`（同时存在于 `final_hazards`）。
- `jmp_dash`：`{"kind":"line", "start":[x,y], "end":[x,y],
  "width": 2*(boss.r+PLAYER_R+ws(45)),
  "impact_radius": boss.r+PLAYER_R+ws(45), "at"}`。
- `address_rush`：`{"kind":"fan", "x", "y", "facing", "count":5,
  "spread":0.25, "angles":[...], "speed":wf(750),
  "projectile_radius":ws(8), "damage", "at"}`。
- `mark_attach`：`warning["target"]` 在起手时就已确定，
  `boss.data["final_attach_target"]` 与 `final_attach_target_id` 也可读；
  名称为 `{"id", "slot", "role", "x", "y", "at"}`。到点不再重选目标。

**朝向规则**：`final_facing` 在 `final_p2_start_action()` 起手时更新为朝向玩家
的角度；`final_hit_cone()` 的命中判定使用起手锁定朝向，不再在命中帧重新
朝玩家取角。玩家绕到背后/扇形外不会命中。

### 2.2 P3 形状

- `pulse_shot`：`{"kind":"fan", "x","y","facing","angles":3,
  "speed":wf(420),"projectile_radius":ws(6),"damage","at"}`；前摇
  `0.35s` 后才发射，期间 `battle.projectiles` 不新增。
- `short_volley`：`{"kind":"summon", "x","y","count":3,
  "radius":ws(18), "at"}`；前摇 `0.90s` 后在同点生成 3 只 SHORT。
- `radial_barrage`：`{"kind":"radial", "x","y","angles":[14 个],
  "safe_angles":[0.0, pi], "speed":wf(260),
  "projectile_radius":ws(6), "damage", "at"}`；前摇 `0.80s`。
- `footprint_blast` / `reference_aftershock` / `snapshot_replay`：
  逐个 `circle` shape，`at` 是各圈结算时刻；同时也在 `final_hazards`。
- `boundary_check`：四个 `{"kind":"boundary","side","gap":0.22,
  "thickness":ws(150),"at"}`。
- `reserved_zone`：`{"kind":"rect","x","y","w","h","at",
  "expires_at","tick_interval":0.5}`。
- `reference_pull`：`{"kind":"pull","x","y","target_x","target_y",
  "at","duration":2.0,"speed":wf(360),"stop_radius"}`；
  `final_pull_edge` 仍是实际 STRONG 边，CUT 会取消。
- `refill_protocol`：若触发，`{"kind":"mark_protocol","role":"REFILL",
  "id","slot","x","y","at"}`；不触发时 `shapes=[]`。

## 3. HUD 权威口径

### Boss 护盾

**没有独立盾值。** P2/P3 HUD 的“Boss 护盾”= `WRITE_PROTECT` 标记连接带来的
减伤 Buff（伤害 ×0.55）。读取：

- `final_state.boss_shield_mult`（有 WRITE_PROTECT 连接时 `0.55`，否则 `1.0`）
- `final_state.marks[slot].linked`（slot 对应 `role == "WRITE_PROTECT"`）
- 或 `battle.final_mark_linked("WRITE_PROTECT")` / `final_boss_damage_mult(boss)`

不要寻找 `shield` 数值；它不是护盾血条。

### 连接数量 / CUT 冷却

- `final_state.linked_mark_count`：当前存活且与 Boss 有 STRONG 连边的标记数。
- `final_state.marks[slot].linked`：单标记是否连接。
- `final_state.marks[slot].final_lockout`：CUT 后的连接冷却剩余秒数
  （P2 为 10s、P3 为 5s，A 会逐帧扣减并同步到 state）。
- `final_state.marks[slot].final_mark_iframe`：标记受击后的 0.35s 无敌剩余。
- `final_state.marks[slot].final_refill_protocol`：回填协议剩余秒数（0 为无）。
- `final_state.marks[slot].final_refill_used` / `final_destroyed`：一次性状态。

`FinalMarkState.to_dict()` 同时包含这些字段。`node.data` 同名 key 仍保留，
但 B 应优先读 `final_state`。

### 标记归零后撞向 Boss

标记 HP 归零后，Boss 不会立刻掉血。A 会生成一个 `final_state.mark_collisions`
飞行碎块，等它到达 Boss 后才按 `boss.max_hp × 角色撞击比例` 直接扣血
（`REFILL 12% / WRITE_PROTECT 6% / SHORT_SPAWN 4% / OVERCLOCK 6%`，保底
1 HP，不经过 WRITE_PROTECT 减伤）。标记本身在归零时立即 `alive=false`、
断开连接，`final_state.marks[slot].final_destroyed=true`。

`mark_collisions[*]` 的稳定字段：

```python
{
    "slot": "top", "role": "REFILL", "node_id": "...",
    "start_x": 1280.0, "start_y": 490.0,
    "target_x": 1280.0, "target_y": 764.0,
    "x": 1280.0, "y": 600.0,
    "t": 0.225, "duration": 0.45, "progress": 0.5,
    "damage": 72.0,
}
```

`x/y` 由 A 按直线飞行逐帧更新；`progress` 从 0 到 1；到达后该条从列表
移除并扣 Boss HP。`FINAL_MARK_COLLISION_TIME = 0.45s`。
`BATTLE_FINAL_MARK_DESTROYED` 在碎块生成时仍照常发出，payload 新增
`collision=` 同一份初始记录（含起点、目标、duration、damage）；B 可用它
启动回收撞击/轨迹表现，并逐帧从 `final_state.mark_collisions` 读取位置。

### 债务数量 / 回声数量

- **HUD 的“债务数量”用 `final_state.debt_count`**，等于
  `run.final_debt.unresolved_count()`：所有未清债务记录（包括因上限没生成
  回声、留作后续压力的记录）。
- **`final_state.echo_ids` / len(...) 只是当前场上回声节点**，上限 2+1，
  不等于总债务；要把“总债务”和“场上回声”分开显示。
- 回声被清理时 A 现在会对其 `final_debt` 源记录调用 `mark_cleared()`，
  因此 `debt_count` 会随回声清理下降；未被选入回声的债务仍留在总数里。

## 4. P3 运行时数值（A 当前正式值）

内容层 `p3_compact.json` 的状态仍是 placeholder，和 A 调优后的战斗结果不同；
**B 不要从该 JSON 直接硬编码演出数值**，请以 `final_state.warning` /
`final_hazards` / `final_reserved` 为准。当前 A 全局：

- `FINAL_P3_DAMAGE_SCALE = 0.75`（除注明外技能伤害 × 此值）
- `FINAL_P3_WINDUP_SCALE = 1.45`（已有延迟区的时间 × 此值）
- `FINAL_P3_SUMMON_COUNT = 3`
- `FINAL_REFILL_HEAL_RATE = 12.0` HP/s（REFILL 连接存活时）
- P3 入场/动作后休息仍由 `final_p3_rest_t` 控制（入场 0.7s、动作后 1.2s），
  技能冷却 `final_p3_cd = 2.6s`；B 只需读 `final_action` / `final_state.warning`。
- `OVERCLOCK` 只乘直接技能伤害 ×1.2，当前**不实现攻速倍率**。

技能实际值：

- `pulse_shot`：3 发窄扇，偏移 ±0.08，速度 wf(420)，半径 ws(6)，
  基础 4.0×超频×0.75，新增前摇 0.35s。
- `footprint_blast`：同点 3 圈，延迟 0.5/0.9/1.3 ×1.45，半径 ws(140)，
  8.0×超频×0.75。
- `short_volley`：同点 3 只 SHORT，HP 12，半径 ws(18)，前摇 0.90s；
  仍沿用 SHORT AI。
- `reserved_zone`：随机 1–2 个存活标记，6s，0.5s tick，玩家 4.0×0.75 每跳，
  第一跳在进入时立即结算；标记免伤但可 CUT。
- `reference_pull`：前摇 1.0×1.45=1.45s，拉近 2.0s，速度 wf(360)；
  stop 阈值 boss.r+PLAYER_R+ws(40)，CUT 取消。
- `reference_aftershock`：半径 ws(130/190/250)，延迟 1.0/1.6/2.2 ×1.45，
  10.0×超频×0.75，命中眩晕 1.5s，同组后续段取消。
- `boundary_check`：四边 top/right/bottom/left，延迟 0.8/1.5/2.2/2.9 ×1.45，
  厚 ws(150)，缺口半幅 0.22，9.0×超频×0.75，不眩晕。
- `radial_barrage`：16 槽跳过 0/8（14 发），角度 i×2π/16，速度 wf(260)，
  半径 ws(6)，5.0×超频×0.75；新增前摇 0.80s，安全角 0、π。
- `snapshot_replay`：单次，1.2×1.45=1.74s，半径 ws(120)，
  12.0×超频×0.75。
- `refill_protocol`：REFILL 最后 1 格且连接存活时，1.0s 后回 1 格；
  CUT 即撤。状态读 `final_state.marks["top"].final_refill_protocol`。

## 5. UI 归属（PR #244）

PR #244 中 A 侧为联调临时改的
`memory_run/ui/final_boss_fx.py`、`final_boss_art.py` 中的动作 clip 选择、
`battle_fx.py::_final_event`、`render_world.py` 的 final_boss_fx 调用，
**全部是临时联调内容**。B 的正式 HUD/预警/音效可以替换它们，不需要兼容
内部实现；A 不再继续扩展这些 UI 文件。D 提供的 `assets/liang` 与 v06 图集
及 `final_boss_art` 的基础取帧仍是可复用素材。
