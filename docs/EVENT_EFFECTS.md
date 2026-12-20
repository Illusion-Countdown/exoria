# 事件 / 奖励效果标准（程序世界重写 v3）

> 适用范围：`memory_run/content/events/events.json`、`memory_run/content/rewards/rewards.json`。
> 事实来源：`memory_run/run/event_effects.py`、`memory_run/content/plugin_pool.py` 与事件内容/运行时测试。
> 插件接口依据最新 main 的 `docs/PLUGIN_SYSTEM.md` v0.2（#175）：事件/奖励是纯数据效果；插件被授予后的触发效果属于插件运行时，不在事件 JSON 里直接写 `stat/buff/damage` 等。

## 1. 结算规则

- 事件选项用 `cost` / `gain` 数组；**代价必须非空**，收益可为空（当前 9 个选项为「无」）。奖励是纯收益，`cost` 必须为空。
- **原子事务**：数据非法、碎片不足、缺少指定牌、插件位满/重复插件、收益异常都整体回滚，零残留。
- 先执行全部代价，再执行全部收益。`hp`/`max_hp` 最低 1、回血不超上限；`speed` 最低 40；`shards` 不可为负；`plugin_capacity` 初始 4、上限 6；同一插件 ID 一局一枚。
- 事件/奖励直接可写的允许改动共 **13 种**：`hp / max_hp / speed / shards / card / card_random / upgrade_card / remove_card / lose_card / repair_dead / necro / grant_plugin / plugin_capacity`。当前 16 事件 + 4 奖励并集全覆盖（`event_content_test.py`）。

## 2. 效果表

| 类型 | JSON | 方向 | 说明 |
|---|---|---|---|
| `hp` | `{"type":"hp","delta":-4}` | 正负 | 当前生命；回血封顶，扣血最低 1。 |
| `max_hp` | `{"type":"max_hp","delta":5}` | 正负 | 上限；正数按旧上限补血再抬，负数夹紧当前生命，最低 1。 |
| `speed` | `{"type":"speed","delta":-4}` | 正负 | 移速，最低 40。 |
| `shards` | `{"type":"shards","delta":3}` | 正负 | 碎片；负数余额不足失败回滚。内容规定每次绝对值 ≤3。 |
| `card` | `{"type":"card","key":"ECC"}` | 收益 | 指定给一张现有基础牌；内容用到 `ECC/LOSSY/SWEEP/SHIELD/STRIKE/COMPRESS`。 |
| `card_random` | `{"type":"card_random","count":1}` | 收益 | 当前卡池随机 1–3 张直接入牌组。 |
| `upgrade_card` | `{"type":"upgrade_card"}`（可选 `key`） | 收益 | 把一张未升级牌设为 `Card.up=True`（++）。优先仓库/未落盘，其次牌组顺序；没有可升级牌时不产生变化。当前仅 09-B『强行把批注写回只读页』与「备份」各用一次。 |
| `remove_card` | `{"type":"remove_card","key":"ECC","count":1}` | 代价 | 交出指定牌；优先仓库/未放置副本，不够失败回滚。 |
| `lose_card` | `{"type":"lose_card","count":1}` | 代价 | 随机收回拥有的牌；空牌组什么也不发生。 |
| `repair_dead` | `{"type":"repair_dead","count":1}` | 收益 | 免费修最多 N 个坏死格，不足浪费，修好尝试回填仓库牌。 |
| `necro` | `{"type":"necro","count":1}` | 代价 | 随机把最多 N 个空闲格变坏死格。 |
| `grant_plugin` | `{"type":"grant_plugin","id":"PLG_OPTIMIZER"}` 或 `{"pool":"runtime_plugin"}` | 收益 | v0.2 §4.2：一次授予 1 枚插件写入 `RunState.plugins`；未知/已装/池空/满位失败回滚。只许指定 `id` 或 `pool` 之一。 |
| `plugin_capacity` | `{"type":"plugin_capacity","delta":1}` | 收益 | v0.2 §4.4：`RunState.plugin_capacity` 加 N，初始 4、上限 6。 |

## 3. 插件目录与运行时

- 目录 `memory_run/content/plugins/plugins.json`（schema 2）共 **10 枚本次投放插件**，已通过 main `run/plugin_runtime.py` 的 `validate_catalog`：`PLG_CRON_WRITE 时基调度`、`PLG_RECEIPT 事件回执`、`PLG_PARITY_BIT 校验位`、`PLG_COPY 复制`、`PLG_MEM_DEFRAG 内存整理`、`PLG_OFFLINE_SYNC 离线同步`、`PLG_MEMORY_COMPRESS 内存压缩`、`PLG_CACHE_WARMUP 缓存预热`、`PLG_OPTIMIZER 编译器优化`、`PLG_FULL_POWER 全功率`；池 `runtime_plugin` 含全部 10 枚。`plugin_pool.py` 只做目录展示封装。
- `grant_plugin` 直接调用 main `plugin_runtime.grant_plugin`：容量、同 ID 只能一枚、随机池、安装顺序与事务失败均由运行时负责；`plugin_capacity` 每次 +1，事件层上限 6。`RunState.plugins/plugin_capacity/plugin_state` 与 `mapsave` 存档也由 main 运行时维护，本 PR 不再重复定义字段。
- 事件 10『未署名的补丁包』直接装 -> `grant_plugin` 按 `runtime_plugin` 随机一枚（选前不知道具体哪枚插件）；其余固定授予：01 时基调度、02 事件回执、03 校验位、04 复制、05 内存整理、06 离线同步、08 内存压缩；奖励给 缓存预热/编译器优化/全功率。被动、主动、时间、事件、战斗外钩子实际效果均由 main 插件运行时消费目录；战斗层触发点是否全接入以 main/#260 为准。`upgrade_card` 的 `Card.up` 存档/UI++ 已存在，当前 16 张牌的 ++ 战斗数值增强仍归 A/Lead 确认，本层不伪造新卡。

## 4. 当前内容（v3 程序世界）

- **16 个事件全部三选一，共 48 选项**；不再有固定无分支《歌词》或 `exit_event`，全部进随机池，每局按 seed 不重复抽 6 个。
- **8 篇概念角色交互 + 8 篇单人风险决策**：01 死循环/02 循环变量 i/03 GATE/04 CYCLER/05 递归 dig(n)/06 孤儿进程/07 缓存雪崩/08 LOH；09 只读页/10 未署名补丁包/11 最后一个空闲格/12 回滚点/13 最后一帧/14 竞态窗口/15 缺页中断/16 GC 前夜。角色均为程序概念或现有敌人，不使用现实职业/人间姓名。
- 无净值列、无略赚/略亏字段；唯一文案文件 [RUNTIME_EVENT_STORIES.md](RUNTIME_EVENT_STORIES.md) 含全部奖励。代价必填、收益无共 12 项；同事件内代价/收益种类（指定牌按牌名、插件按 id）两两不同；碎片每次 ≤3。
- 奖励纯收益、不给碎片：`reward_link` 三选一（随机牌/缓存预热/插件名额+1）；`reward_backup` 四选二（生命上限+8/升级一张已有牌/修复2坏死格/护盾）；`reward_compile` 三选一（编译器优化/随机两张牌/压缩）；`reward_last` **三选二**（随机两张牌/全功率/插件名额+1），去掉有损爆发。
- 事件与奖励并集覆盖 13 类允许改动：hp、max_hp、speed、shards、card、card_random、upgrade_card、remove_card、lose_card、repair_dead、necro、grant_plugin、plugin_capacity。固定给牌只用现有牌（直击/护盾/压缩/回充/持续回血）；交出指定牌为横扫/单剪；升级牌仅 09-B 与备份两处。
