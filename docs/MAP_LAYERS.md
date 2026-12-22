# 两层正式地图与有限地图行动

> 对应 #290 / #289。实现入口：`memory_run/content/map_pool.py`、`memory_run/run/mapstate.py`、`memory_run/ui/app.py`、`memory_run/ui/map_scene.py`。

## 1. 两层 × 四张轮换地图

正式流程是「第一层·运行时层 → 第二层·应用/运行时混合层」，地图池独立，不共用同一张图。

| 层 | 内部 layer | 骨架（各 25 节点 / 21 槽） |
|---|---|---|
| 第一层 运行时层 | `runtime` | A 编织回廊、B 潮汐枢纽、C 错位菱形、D 折线阶梯 |
| 第二层 应用/运行时混合层 | `application` | S1 调用链瀑布、S2 星型接力、S3 侧翼换轨、S4 桥接干道 |

- 骨架数据：`memory_run/content/maps/_src/pool/*.json`，全部只有单向实线 `path`，**没有 `rung` 虚线**。
- `memory_run.content.map_pool.generate_layer(layer, seed)` 按 seed 等概率选骨架，同 `(layer, seed)` 可复现。
- 第一层守卫通关后 `App._start_next_formal_layer()` 用同一 seed 生成第二层新地图，保留同一个 `RunState`，地图次数重新初始化。
- 旧的 `mapgen.generate(seed)` / `content/maps/layer_runtime.json` 仅保留为旧回归兼容，不再被正式入口使用。

## 2. 固定战斗排与三线均衡随机

每层 rank 2 / 6 / 9 各一整排三路固定为战斗位（9 个）；其余 12 个槽位随机分配：

| 层 | 战斗 | 事件 | 商店 | 奖励 | 合计 |
|---|---:|---:|---:|---:|---:|
| 第一层 runtime | 9 | 7 | 3 | 2 | 21 |
| 第二层 application | 9 | 7 | 2 | 3 | 21 |

- 每条 path 路线在每一排经过一个战斗位 → 每条路线固定 3 战。
- 随机分配枚举满足硬约束的候选：rank 1 不出商店、有向相邻不同时出现商店、奖励不超出分段奖励条目数；再要求每种类型在 L1/L2/L3 数量差 ≤1，并按所有前向路线上的类型数量方差取最优窗口，最后用 seed 在窗口内选一个。
- 事件每次从 `runtime_event_pool` 抽 7 条不重复；奖励按可用条目不重复分配。混合层专属事件池/惩罚房内容见 #302。

## 3. 回溯与跳跃（每层独立限量）

### 回溯 `REWIND_LIMIT = 3`

- 仅在当前房间完成结算后可用；每次退回上一个位置并撤销刚完成房间的整次结算。
- 通过 `MapState.snapshots[prev]["payload"]` 原子恢复 `capture_run`：位置、visited/cleared、生命、碎片、牌组、插件、奖励与惩罚全部回到进房前。
- 房间重新变为未通关，可重新进入；消耗的回溯次数不随快照返还。
- 守卫 Boss 不可回溯。`rewind_left`、`history` 随地图存档保存。

### 跳跃 `JUMP_LIMIT = 2`

- 只有**刚完成结算的事件房**可以起跳；未结算 HEAD、战斗/商店/奖励/关闸/守卫都不能起跳。
- 目标为同一 rank、另一条 lane 的未探索普通节点；不能跳固定战斗位、Boss、守卫、起点、已通关节点，不能跳到下一 rank。
- 保留当前事件房奖励，落地后正常进入并结算目标节点；每次消耗 1 次跳跃，用完置灰；进入新的一层才重置。
- `jump_left`、`visited`、`history` 随地图存档保存，回溯可撤回跳跃后完成的节点并恢复当时快照。

### 地图界面

- 现代池地图（`pool_version >= 2`）路径画实线；旧兼容图的 Merge/Revert 按钮只为旧回归保留。
- 顶部右侧显示 `回溯 n/3`、`跳跃 n/2`；右侧预览在可用时给出「回溯·退回上一间」「跳跃到此」按钮；事件房结算后同 rank 其他 lane 的合法目标有金色「可跳」外环。
- 商店房接现有手牌商店：进入/购买，离开（按钮或 Esc）提交一次节点。

## 4. 验证

```powershell
python tools/two_layer_map_test.py
python tools/mapgen_test.py
python tools/map_runtime_test.py
python tools/map_scene_test.py
python tools/run_all.py
```

`two_layer_map_test.py` 覆盖：两层 4 骨架契约、seed 复现、每条路线 3 战、三线配额差 ≤1、事件/奖励唯一、回溯三连与奖励兑换恢复、跳跃事件房条件/同 rank 另一支线/保留奖励/两次上限、存读档次数与历史、App 事件后跳跃、回溯撤销结算、进入第二层重置次数。

## 5. 战斗形式与发布任务

两层各九场的形式、敌人建议和任务范围见 C 的设计记录，以及已发布子任务：

- #299 `[A] 实现限时清场与核心破坏战斗目标`（Parent #289）
- #300 `[A] 填充第一层九场战斗关卡`（Parent #290）
- #301 `[A] 填充第二层九场战斗关卡`（Parent #290）
- #302 `[C] 补齐两层地图事件商店与惩罚房内容`（Parent #290）

当前地图池的战斗关卡编码仍是可玩的现有占位关；正式 9+9 编成由 #300/#301 回填。第二层事件当前暂用现有 18 条池，新混合层事件池/惩罚房由 #302 落地。
