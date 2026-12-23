# 事件 / 奖励效果标准（#256 重写 + #258 插件内容定稿）

> 适用范围：`memory_run/content/events/events.json`、`memory_run/content/rewards/rewards.json`、`memory_run/content/plugins/plugins.json`。
> 事实来源：`memory_run/run/event_effects.py`、`memory_run/content/plugin_pool.py`、`memory_run/run/runstate.py` 与事件/插件内容测试。
> 插件接口依据 `docs/PLUGIN_SYSTEM.md` v0.2（#175）与 #258 C 侧内容定稿；事件/奖励是纯数据效果，插件触发属于插件运行时。

## 1. 结算规则

- 事件选项用 `cost` / `gain` 数组；**代价必须非空**，收益可为空（当前 18 个事件 54 选项中有 14 项为「无」）。奖励是纯收益，`cost` 必须为空。
- **原子事务**：数据非法、碎片不足、缺少指定牌、插件位满/重复插件、收益异常都整体回滚，零残留。快照包含牌组、数值、**插件列表/容量/插件背包/plugin_state（含套装完成标记）**与本局 RNG 状态。
- 先执行全部代价，再执行全部收益。`hp`/`max_hp` 最低 1、回血不超上限；`speed` 最低 40；`shards` 不可为负；`plugin_capacity` 初始 4、上限 6；同一插件 ID 一局一枚；插件背包（最多 2 格）内已有 ID 会从随机候选排除，固定授予重复即失败。
- 事件/奖励直接可写的允许改动共 **14 种**：`hp / max_hp / speed / shards / card / card_random / upgrade_card / remove_card / lose_card / repair_dead / necro / grant_plugin / lose_plugin / plugin_capacity`。当前 18 事件 + 4 奖励均有覆盖（`event_content_test.py`）。
- 插件效果不新增 EventBus 规则事件；随机全部走 `run.rng`，同种子同结果。

## 2. 效果表

| 类型 | JSON | 方向 | 说明 |
|---|---|---|---|
| `hp` | `{"type":"hp","delta":-4}` | 正负 | 当前生命；回血封顶，扣血最低 1。 |
| `max_hp` | `{"type":"max_hp","delta":-10}` | 正负 | 永久修改基础生命上限；正数按旧上限补血再抬，负数夹紧当前生命，最低 1；随存档保存。 |
| `speed` | `{"type":"speed","delta":-24}` | 正负 | 永久移速，最低 40；随存档保存。 |
| `shards` | `{"type":"shards","delta":3}` | 正负 | 碎片；负数余额不足失败回滚。内容规定每次绝对值 ≤3。 |
| `card` | `{"type":"card","key":"ECC"}` | 收益 | 指定给一张现有基础牌；内容用到 `ECC/LOSSY/SWEEP/SHIELD/STRIKE/COMPRESS`。 |
| `card_random` | `{"type":"card_random","count":1}` | 收益 | 当前卡池随机 1–3 张直接入牌组。 |
| `upgrade_card` | `{"type":"upgrade_card"}`（可选 `key`） | 收益 | 把一张未升级牌设为 `Card.up=True`（++）。优先仓库/未落盘，其次牌组顺序；没有可升级牌时不产生变化。 |
| `remove_card` | `{"type":"remove_card","key":"ECC","count":1}` | 代价 | 交出指定牌；优先仓库/未放置副本，不够失败回滚。 |
| `lose_card` | `{"type":"lose_card","count":1}` | 代价 | 随机收回拥有的牌；空牌组什么也不发生。 |
| `repair_dead` | `{"type":"repair_dead","count":1}` | 收益 | 免费修最多 N 个坏死格，不足浪费，修好尝试回填仓库牌。 |
| `necro` | `{"type":"necro","count":1}` | 代价 | 随机把最多 N 个空闲格变坏死格。 |
| `grant_plugin` | `{"type":"grant_plugin","id":"PLG_OPTIMIZER"}` / `{"type":"grant_plugin","pool":"runtime_plugin"}` / `{"type":"grant_plugin","pool":"runtime_plugin","count":2}` | 收益 | 按 ID 或池授予。`count` 缺省 1，只允许 1 或 2；**count=2 只能按 pool 且逐枚安装**（#258 对 v0.2「单次只授予 1 枚」的显式扩展）。运行时负责唯一性、容量、顺序与套装自动合成。 |
| `lose_plugin` | `{"type":"lose_plugin","random":true,"count":1}` | 代价 | #258：从已装插件中按 `run.rng` 均匀随机失去（卸下即销毁，无退款）；没有足够已装插件时不可选/结算失败回滚；战斗内不可用。 |
| `plugin_capacity` | `{"type":"plugin_capacity","delta":1}` | 收益 | #258：`RunState.plugin_capacity` +N，初始 4、上限 6（整局最多扩 2 次）。仅作扩容事件的收益，必须搭配永久代价；奖励房不再免费给。 |

### 2.1 满容量替换 / 取消契约（#258）

- `event_effects.check_option(run, option, replacements=None)` 纯校验不改状态。普通 `grant_plugin` 在满容量且未给替换时不报「没有可获得的插件」，而是明确报「插件位已满…需要先替换」。
- `apply_option(run, option, replacements=...)` / `apply_effects(run, effects, replacements=...)` 的 `replacements` 为旧插件 ID（或列表，按会溢出的授予顺序消耗）。每枚授予仍走 `plugin_runtime.grant_plugin(..., replace_id=...)`：容量满时先卸旧再装新，保留被替换位置；若该枚触发套装合成则不消耗替换位。
- **取消替换 = 整项不执行**：不调用结算即可；若带着空/非法替换调用，返回 `{"ok": False, ...}` 且原子回滚，不扣生命/碎片/牌，不改插件列表/plugin_state/RNG。
- `EV_HOT_SWAP`（热插拔）净增 1 枚，满容量时 `check_option` 返回需要先替换 → 未提供替换时该选项不可选；正常交互需先腾出空位（或由 B 的替换 UI 收集 `replacements`）。失去 1 → 两枚依次授予：候选池实时更新、两枚不同、可以中途自动合成套装，结果占 1 名额。
- 商店购买接口 `RunState.buy_shop_item(item, replace_id=None)` / `buy_shop_plugin_item` 同样成功才扣碎片，容量满不带 `replace_id` 返回失败且零扣款；取消 = 不调用，零扣款零改动。

## 3. 插件目录与商店（#258）

- `memory_run/content/plugins/plugins.json`（schema 2）共 **22 枚**：21 枚可直接获取 + 1 枚合成结果 `PLG_DAEMON`。全部通过 main `run/plugin_runtime.py` 的 `validate_catalog`：固定 1 名额、无 `slots`、ID 唯一、含 `en/rarity/price/desc`。7 类触发全覆盖：
  - 首批：静态内联、编译器优化、内存整理、直写（`PLG_WRITE_THROUGH`）、离线同步、事件回执、时基调度、低内存保护、调试视图；
  - 无人值守 `PLG_UNATTENDED`（稀有/10）：伤害 +100%、20% 闪避、自动往返移动；
  - 守护进程套装 `SET_DAEMON`：内联缓存 `PLG_INLINE_CACHE`(A) + 冗余副本 `PLG_REDUNDANT_COPY`(B) + 校验位 `PLG_PARITY_BIT`(C，仅 CUT 的 Work −1) → 守护进程 `PLG_DAEMON`（`synthesis_only`，被动常驻 + 战斗开始修 2 格）；
  - v0.2 新增：复制 `PLG_COPY`、复利 `PLG_COMPOUND_INTEREST`、清场返现 `PLG_CLEAR_REBATE`、事件分红 `PLG_EVENT_DIVIDEND`、商店会员 `PLG_SHOP_MEMBER`、全功率、内存压缩、缓存预热。
- `pools.runtime_plugin` 含全部 21 枚可直接获取插件（组件在内，合成结果不在池）；`pools` 仍是运行时随机 `grant_plugin` 的唯一来源。
- `shop` 配置：`pool=runtime_plugin`、`default_slots=1`、`max_slots=2`、基础定价公式 `5 + rarity*2`（稀有度 0/1/2 → 5/7/9），插件可显式 `price` 覆盖（无人值守 10、复制 12；合成结果价格 0 且不售卖）。
- 按层稀有度权重：`runtime` 60/30/10、`application` 45/35/20、`kernel` 30/35/35（基础/进阶/稀有）。同层同 seed 可复现；同店不放回不重复。
- `RunState.make_shop_plugin_items(count=None, layer=None, pool=None)`：默认 1 位（可传 0–2，配置上限 2），候选由 `plugin_runtime.available_plugin_ids` 给出 → **排除已装、合成专用、已完成套装的组件与结果**；按层权重使用 `run.rng.choices` 不放回抽取。自定义关卡 `plugin_config.pool` 与 `shop_slots` 可覆盖本关商店范围与位数。
- `RunState.make_shop_items()` 仍只返回 3 个手牌商品（不破坏现 UI）；商店 UI/B 接入时调用上面的插件商品接口并把 `item["kind"]=="plugin"` 渲染为插件卡（B 的 UI 工作）。`shop_price` 常驻修正（商店会员 ×0.8）已同时作用于手牌和插件标价，向下取整最低 0。
- `plugin_pool.py` 为内容侧纯标准库读取器：目录读取、池、商店权重/定价/加权抽取。它不改 RunState；实际安装/存档由 runtime 负责。B 侧 UI、选关/自由选卡、游戏内编辑器入口仍由 #175 跟踪。

## 4. 当前内容（18 事件 / 4 奖励）

- **18 个事件全部三选一，共 54 选项**；`in_pool:true`，每局按 seed 不重复抽 6 个。9 篇概念角色交互（新增 17《热插拔》为 NPC 概念）+ 9 篇单人风险决策（新增 18《扩容的代价》为单人）。
- 原 #256 的 16 篇重写故事与选项保持不变；新增两篇只使用同一 `events.json` → `content_pools` → `RuntimeSession` → `event_effects` 结算链，没有第二套事件系统。
- **事件 17《热插拔》`EV_HOT_SWAP`**（#258 事件方向 1，正式采用）：
  - 选项 A：代价 `lose_plugin(random,count=1)`，收益 `grant_plugin(pool=runtime_plugin,count=2)`；失去对象为已装插件均匀随机（所有已装插件固定占 1 名额，不再按稀有度加权），获得对象为当前可用 `runtime_plugin` 候选均匀随机、逐枚不放回、排除已装与已移除套装件；同 seed 完全可复现。
  - 可选条件：至少已装 1 枚、失去后可用候选至少 2 枚、结算后不超当前名额；满容量时必须先替换/腾位（普通接口可用 `replacements`，正常 UI 无替换数据时选项不可选）。没有已装插件时不可选。
  - 两枚授予顺序安装，第二枚的候选基于第一枚后的状态；若第一枚凑齐第三件组件会先自动合成结果（结果不直接进候选池也不可再售），第二枚继续正常授予；复制体不推进套装，均沿用运行时。
  - 其余两选项：2 碎片买随机牌 / 移速 −4 离开（无收益），维持三选一结构。
- **事件 18《扩容的代价》`EV_PLUGIN_EXPANSION`**（#258 事件方向 2，正式采用）：
  - 选项 A：`cost max_hp −10` → `gain plugin_capacity +1`；
  - 选项 B：`cost speed −24` → `gain plugin_capacity +1`；
  - 选项 C：`cost hp −2` → 无收益（放弃）。
  - A/B 为同事件的**互斥选项**（只能选一个，不是同时扣两项）；每次访问最多扩 1 格，整局容量上限 6（初始 4，最多扩 2 次，第 3 次因 `plugin_capacity` 上限不可选并回滚）。降低的是 `RunState.max_hp` / `speed` 基础值（`max_hp` 同时夹紧当前 hp），永久生效并随存档保存；不采用手牌上限/内存基础改动——当前 A/Lead 没有「永久基础手牌上限 / 持久基础内存网格」的独立存档接口，故 v0.8-alpha 只落已有且已保存的 max_hp/speed 代价，避免出现表面文案生效但战斗不认的假效果。
  - 对应字段沿用已有 `plugin_capacity.delta`、`max_hp.delta`、`speed.delta`，未新增运行时字段/事件名。
- **奖励房**（纯收益、不给碎片、代价为空）：
  - `reward_link` 三选一：随机一张牌 / 插件「缓存预热」/ 插件「清场返现」（原免费「插件名额 +1」移除）；
  - `reward_backup` 四选二：生命上限 +8 / 升级一张牌 / 修复 2 坏死格 / 护盾 ×1；
  - `reward_compile` 三选一：插件「编译器优化」/ 随机两张牌 / 压缩 ×1；
  - `reward_last` 三选二：随机两张牌 / 插件「全功率」/ 插件「复利」（原免费「插件名额 +1」移除）。
- 固定授予仍用现有 16 事件里的原选项（时基调度/事件回执/校验位/复制/内存整理/离线同步/内存压缩）；未署名补丁包仍为 `grant_plugin(pool=runtime_plugin)` 单个随机。新事件让 `lose_plugin`、`plugin_capacity` 在事件侧也被覆盖；奖励不再提供免费扩槽。
- 唯一文案文件 `docs/RUNTIME_EVENT_STORIES.md` 已补齐 17/18 两篇与改后奖励行。

## 5. 自定义关卡插件配置（#258 C 侧 schema / 标准编辑器）

顶层可选对象 `plugin_config`（battle 与 shop 都合法；缺省时正式默认 0 已装/容量 4）：

```json
"plugin_config": {
  "pool": "runtime_plugin",
  "choices": ["PLG_OPTIMIZER", "PLG_FULL_POWER"],
  "initial": ["PLG_OPTIMIZER", "PLG_COPY"],
  "capacity": 5,
  "shop_slots": 2
}
```

| 字段 | 类型/范围 | 含义 |
|---|---|---|
| `pool` | 池名字符串（`runtime_plugin`）或插件 ID 数组 | 本关可获取范围：约束按池 `grant_plugin` 与商店候选；数组只能含可直接获取插件，可空。缺省 `runtime_plugin`。 |
| `choices` | 插件 ID 数组（可空） | 供选关/自由选卡的显式可选列表；每项须在 `pool` 内、可直接获取、不重复。缺省 = `pool` 的全部候选。 |
| `initial` | 插件 ID 数组（有序、默认空） | `RunState` 创建时按顺序调用 `install_plugin`；不可重复/不可为合成结果，数量 ≤ `capacity`；三组件初始齐全时按运行时自动合成 `PLG_DAEMON`。 |
| `capacity` | 1–6 整数，缺省 4 | 本关起始 `RunState.plugin_capacity`；后续仍可被正常事件扩到 6。 |
| `shop_slots` | 0–2 整数，缺省沿用商店配置 1 | 本关商店插件位数量（0 = 不显示插件商品）。 |

- 校验在 `memory_run/content/level_schema.py::validate_plugin_config`：未知字段、非法池/ID、重复、`choices` 不在 `pool`、`initial` 超容量、数值越界都拒绝；`normalize_level` 保留并规整 `plugin_config`，保存/读取 round-trip 保持字段。
- `RunState.__init__` 已接 `plugin_config.capacity/initial`（battle 与 shop 同一入口）；`make_shop_plugin_items` 已读取 `plugin_config.pool/shop_slots`。`choices` 留给 B 的选关/自由选卡/游戏内编辑器读取（C 不改 `memory_run/ui/`）。
- 标准编辑器 `tools/level_editor.py`：左侧新增 `P-POOL / P-CHOICE / P-INIT / P-CAP / P-SHOP` 可点击行（Enter 确认 / Esc 取消；列表逗号分隔，支持中英文逗号），输入后保存走同一 `save_level/validate_level`。
- 这是自定义关卡入口，不改变正式流程仅通过商店/事件获取插件的规则。
