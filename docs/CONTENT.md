# 《内存远征》当前内容清单

> 版本：2026-12-20（v0.8 应用层 9 种敌人 #233；#258 插件内容/商店/事件奖励定稿：18 个选择事件、4 个奖励、22 枚插件；第一层 e7 接入引用风暴·溢出者 REFSTORM，Boss 解析与内部关卡 rt_08_refstorm）
> 范围：只统计当前代码实际存在的内容。
> 数据源：`memory_run/content/*`、`memory_run/battle/*`、`memory_run/platform/audio.py`
> 说明：当前只有自定义关卡，不是最终关卡编成。

---

## 0. 速览

| 类别 | 数量 |
|---|---:|
| AI 娘 | 4 名设定，2 名可选（DeepSeek / Claude） |
| 卡牌 | 16（基础牌 11 + 特殊牌 5；允许重复、允许 0 张） |
| 普通敌人 | 17 |
| 精英敌人 | 5 |
| 小BOSS 实体 | 1（`GC_CORE`，自定义关卡中可击杀） |
| 运行时内部区 Boss | 1（`REFSTORM` 引用风暴·溢出者；仅运行时 e7 使用，不进入公开编辑器） |
| 关卡 | 18 张（8 张自定义战斗关 + 8 张运行时试玩/Boss 关 + 2 张应用层试玩关） |
| 运行层偶遇事件 | 18 个选择事件全部进随机池（9 程序概念角色交互 + 9 单人风险决策，共 54 选项） |
| 插件目录（内容侧） | 22 枚（21 枚可直接获取 + 1 枚「守护进程」合成结果；含 7 类触发与商店按层权重配置） |
| 运行层奖励池 | 4 个奖励（段 2/1/1：三选一 / 四选二 / 三选一 / 三选二） |
| 程序化音效 | 27+ |
| 测试工具 | 见 `tools/run_all.py` |

---

## 1. 当前流程

```text
标题 → 选择自定义关卡 → 自由选卡 → 战斗 → 结算
```

- 当前没有正常关卡、教学关和 5 区流程。
- 商店/整备代码保留，但自定义关卡暂时不接入口。
- 通关不发碎片、不发模块、不发 Boss 规则。
- Boss 只是自定义关卡中的一个强敌；胜利条件仍是场上敌人全部清空/归零。

---

## 2. 卡牌

共 16 张：11 张基础牌 + 5 张特殊牌。所有牌只有基础形态，没有 `++`/单卡升格；当前定义与 `docs` 设计稿 v0.11 对齐。

### 基础牌（11）

| key | 名称 | 形状 | 目标 | 工作内存 | 每场次数 | 稀有度 | 作用 |
|---|---|---|---|---:|---:|---:|---|
| `CUT` | 单剪 | 1×2 | edge | 2 | 2 | 0 | 剪断划到的第一条引用边；引用归零触发 GC 级联 |
| `SWEEP` | 横扫 | 2×1 | area | 4 | 2 | 1 | 在鼠标处横扫，半径约 200px 内最多剪 3 条边 |
| `SLICE` | 连剪 | 1×2 | edge | 3 | 1 | 1 | 沿划线路径剪断前 2 条活边 |
| `COMPRESS` | 压缩 | 1×2 | self | 5 | 2 | 2 | 8 秒内伤害 +30%；结束后恢复 3 点工作内存 |
| `ECC` | 纠错码 | 1×1 | dead | 1 | 2 | 2 | 修复 1 个坏死格，画质随之回升 |
| `LOSSY` | 有损爆发 | 1×2 | area | 2 | 1 | 2 | 半径约 240px 内造成 80 伤害；永久毁掉 2 个空闲格 |
| `HEAL` | 回血 | 1×2 | self | 2 | 2 | 1 | 恢复 20 HP，不超过最大生命 |
| `SHIELD` | 护盾 | 1×1 | self | 2 | 2 | 1 | 获得 40 点临时护盾，持续 5 秒，优先吸收伤害 |
| `REGEN` | 持续回血 | 1×2 | self | 2 | 1 | 1 | 5 秒内每秒恢复 8 HP（共 40）；重复使用刷新，不叠加 |
| `STRIKE` | 直击 | 1×1 | node | 2 | 2 | 1 | 对单个目标造成 60 伤害 |
| `CORRODE` | 腐蚀 | 1×2 | area | 4 | 1 | 2 | 生成 4 秒腐蚀区，每 0.5 秒对范围内敌人造成 10 伤害，半径约 187px |

### 特殊牌（5）

| key | 名称 | 形状 | 目标 | 工作内存 | 每场次数 | 稀有度 | 作用 |
|---|---|---|---|---:|---:|---:|---|
| `RECHARGE` | 回充 | 1×2 | self | 0 | 1 | 2 | 6 秒内工作内存恢复速度 ×4；不消耗工作内存 |
| `BIND` | 化敌为友 | 1×2 | node | 6 | 1 | 2 | 切断目标所有引用边并役使为友方；时限后强制 GC（Boss 分支见设计稿） |
| `OVERDUE` | 定时爆破 | 1×2 | node | 5 | 1 | 2 | 选择一名敌对单位，5 秒倒计时；期间只有该目标狂暴（伤害 +20%、移速 +40%；Boss 不狂暴）；倒计时结束以目标所在位置为中心造成范围爆炸伤害（半径约 293px、120 伤害） |
| `FULL_GC` | 全量回收 | 1×2 | self | 8 | 1 | 2 | 所有非 Boss 且 STRONG 入边 ≤1 的敌人立即强制 GC |
| `TIMESTOP` | 全场时停 | 1×2 | self | 7 | 1 | 2 | 3 秒内冻结全场敌方行动；Boss 只停止行动 1.5 秒 |

选择规则：

- 16 张全部可选（自定义关卡开局自由选卡界面列出全部基础牌与特殊牌，每张可配置 0 张或多张）；
- 可以重复；
- 可以一张都不选；
- 每局开始前选。

已删除的卡牌：`LINK`、`WEAK`、`CLIP`、`WEAKEN`、`ALIAS`、`VOID`、`TRUNC`、`DELAY`、`REFLECT`、`STEAL`、`DOWN`。
`REWIRE` 已取消，不实现。`++` 强化与单卡升格当前未上线。

---

## 3. 敌人

共 23 种：17 种普通敌人、5 种精英敌人、1 种小BOSS。默认 HP（暂定）
来自 `battle/constants.py` 的 `ENEMY_HP`；新增敌人的编辑器字段与
`GATE` 锁边配置见 [`ENEMIES.md`](ENEMIES.md)。

### 普通敌人（17）

| kind | 中文名 | 默认 HP（暂定） | 说明 |
|---|---|---:|---|
| `MINION` | 小兵 | 24 | 基础近程/远程小怪 |
| `PYLON` | 塔架 | 80 | 固定炮台，可单独放置 |
| `WARD` | 护盾守卫 | 100 | 支援位，给最近友军套盾 |
| `CYCLER` | 循环引用 | 50 | 可重建强引用环 |
| `ALLOCATOR` | 分配者 | 70 | 会召唤小怪 |
| `QUANTIZER` | 量化者 | 100 | 压制画质 |
| `RUNNER` | 疾行体 | 20 | 高速追击，突进撞击，不发射子弹 |
| `BRUTE` | 重装体 | 96 | 高 HP、低机动，蓄力冲撞，撞墙硬直 |
| `MARKSMAN` | 狙击体 | 48 | 固定不动，瞄准线锁定后发射激光 |
| `SHORT` | 短路者 | 12 | 快速接近后自爆，命中损坏 1 个内存格；无 STRONG 入边，只能伤害击杀 |
| `AD_LOADER` | 广告加载器 | 40 | 弹窗广告组刷新器：固定不移动，开场刷新 1 个 `POPUP`，之后每 4 秒刷新 1 个（上限 2）；CUT `ad_feed` 或击杀后停止刷新 |
| `POPUP` | 弹窗 | 20 | 弹窗广告组干扰单位：遮挡 1 个手牌槽，每个给 `AD_SERVER` +15 护盾；CUT `ad_close` 或伤害击杀即关闭 |
| `LOGIN` | 登录窗口 | 50 | 登录验证组会话提供者：`LOGIN → CAPTCHA` 的 `session` 边存在时 `CAPTCHA` 不可选中；CUT 会话边或击杀解除 |
| `CAPTCHA` | 人机验证 | 60 | 登录验证组验证对象：解除会话保护后 CUT `verify` 边或击杀即完成人机验证，令 `AUTH_GATE` 暴露 |
| `REQUEST` | 请求 | 20 | 通用换皮怪：复用 `RUNNER` 的高速追击、突进前摇与撞击；不带条款 |
| `ENDPOINT` | 端点 | 80 | 通用换皮怪：复用 `PYLON` 的固定位置炮台行为；不带条款 |
| `WORKER` | 工作线程 | 24 | 通用换皮怪：复用 `MINION` 的靠近射击行为；不带条款 |

### 精英敌人（5）

| kind | 中文名 | 默认 HP（暂定） | 说明 |
|---|---|---:|---|
| `SPLITTER` | 分裂体 | 96 | 1→2→4 分裂，所有阶段不可移动，弹幕攻击 |
| `GATE` | 双锁门 | 96 | 有两条锁 STRONG 边；2 锁 80% / 1 锁 30% / 0 锁 0% 减伤 |
| `LOH` | 大对象 | 320 | pinned 大对象；引用链不可 CUT / SWEEP / CLIP，只能伤害击杀 |
| `AD_SERVER` | 广告服务 | 160 | 弹窗广告组条款源（精英）：发布「6 秒内关闭 1 个弹窗」；每个 `POPUP` 给自身 +15 护盾（上限 2 个）；履约后暴露 4 秒，CUT `clause_anchor` 可破解 |
| `AUTH_GATE` | 账号网关 | 160 | 登录验证组条款源（精英）：发布「8 秒内完成人机验证」；验证完成前不可选中，`clause_anchor` 仍可 CUT；履约后暴露 4 秒 |

### 小BOSS（1）

| kind | 中文名 | 默认 HP（暂定） | 说明 |
|---|---|---:|---|
| `GC_CORE` | 回收核心 | 600 | 塔架阶段、召唤与全屏环；可被伤害击杀，但不能被一次 CUT 触发 GC 直接抹掉 |

本轮新增（v0.6）：`RUNNER` / `BRUTE` / `MARKSMAN` / `SHORT` /
`SPLITTER` / `GATE` / `LOH`。上方 HP、半径等数值均为暂定值，后续按
实际体验调整。

应用层新增（v0.8，#233）：`AD_SERVER` / `AD_LOADER` / `POPUP` /
`AUTH_GATE` / `LOGIN` / `CAPTCHA` / `REQUEST` / `ENDPOINT` / `WORKER`。
其中只有 `AD_SERVER`、`AUTH_GATE` 是精英，其余 7 种为普通；最终 Boss
`GEMINI`、更新缓存组不在本轮范围。默认半径与 A 的 `APP_ENEMY_RADIUS`
同源（1920 设计基准），详细机制与暂定数值见 [`ENEMIES.md`](ENEMIES.md)。

### 运行时内部区 BOSS（1，不进入 `KEEP_ENEMIES` / 公开编辑器）

| kind | 中文名 | 默认 HP（暂定） | 说明 |
|---|---|---:|---|
| `REFSTORM` | 引用风暴 · 溢出者 | 420 | 第一层 `e7` 区 Boss；只能伤害击杀，不能被 GC 秒杀。初始 3 层引用（`ROOT→Boss` + 2 个引用锚），上限 4 层；每层减伤 12%、敌方伤害 +10%、攻击间隔 -4%。未满层时外溢补充引用锚，满层释放 12 发带 1 个安全缺口的环形弹幕；层数归零进入 4 秒暴露（停止攻击、受伤 ×1.5），随后重建 `ROOT→Boss` 1 条 + 1 个引用锚。HP ≤50% 进入二阶段。 |

`REFSTORM` 与运行时由战斗层生成的 `REF_ANCHOR`（引用锚）只作为运行时 Boss 内部数据：不出现在 `KEEP_ENEMIES` / `VALID_KINDS` / `ENEMY_NAMES` / 公开编辑器面板中，公开自定义关卡写这两种 kind 会被校验拒绝。`REFSTORM` 仅允许出现在内部关卡 `rt_08_refstorm`（`boss: true`，节点 `scope → refstorm` 的普通 STRONG 引用）；`REF_ANCHOR` 不由关卡 JSON 编写，由战斗层初始/外溢时生成，不计入清场、不可选中，Boss 死亡时一并清除。

已删除的敌人：`SENTINEL`、`BOMB`、`CRAWLER`、`ERASER`、`AUDITOR`、`KERNEL`、`GLITCH`、`TEAR`、`SLASHER`、`LUNGER`、`EXECUTOR`。

振刀/`PARRY` 机制已删除。

---

## 4. 自定义关卡

关卡文件：

```text
memory_run/content/levels/*.json
```

格式：

```json
{
  "code": "custom_01",
  "title": "CUSTOM 01",
  "cn": "自定义关卡 01",
  "zone": 0,
  "danger": 1,
  "boss": false,
  "nodes": [
    {"id": "scope", "kind": "ROOT", "p": [0.5, 0.07], "name": "SCOPE"},
    {"id": "m1", "kind": "MINION", "p": [0.3, 0.5], "name": "MINION.01", "hp": 24}
  ],
  "edges": [["scope", "m1", "STRONG"]],
  "extra_waves": [
    {
      "wait": 1.5,
      "nodes": [
        {"id": "w2", "kind": "MINION", "p": [0.4, 0.5], "name": "WAVE.02", "hp": 24}
      ],
      "edges": []
    }
  ]
}
```

规则：

- `p` 是相对战斗区域的 0..1 坐标；
- 至少一个 `ROOT`；
- 边只能是 `STRONG` / `WEAK`；
- 不允许自环、重复边、未知 kind；
- `extra_waves` 是后续波次，每项包含 `nodes` / `edges` / `wait`；
- 第一波清空后按 `wait` 秒刷下一波；最后一波清空才结算；
- `boss` 字段只是关卡标记；Boss 实体不再有独立奖励。
- `GATE` 节点可用 `gate_id` 标识，并用 `gate_locks` 指定两条锁边来源；
  两条都必须是 STRONG 入边，规则和例子见 [`ENEMIES.md`](ENEMIES.md)。
- 敌人节点可加 `"marked": true` 挂上 Boss 一阶段的“被标记敌人”状态；战斗中
  敌人带金色脉冲环和带底色的 `BOSS P1 标记` 牌签，顶部 HUD 显示
  `BOSS P1 MARKED xN`，并补齐 `mark_source`（默认 `custom_level`）、
  `clean`、`visited`、`origin_node_id`、`debt_type`、`echo_candidate` 字段。
- 正式两层扩容地图（#290 / #300 / #301 / #312 / #333）：入口由
  `content/expanded_maps.py` 生成第一层 5 张、第二层 5 张，每张 15 列 30 节点。
  第一层 9 个普通战斗槽使用 `l1_01_c1l`、`l1_02_c2l`、`l1_03_c4u`、`l1_04_c5u`、
  `l1_05_c7l`、`l1_06_c8l`、`l1_07_c10l`、`l1_08_c11l`、`l1_09_c13l`；第二层 8 个
  普通战斗槽使用 `l2_01_c1l`、`l2_02_c4u`、`l2_03_c5l`、`l2_04_c8u`、`l2_05_c9u`、
  `l2_06_c10u`、`l2_07_c12u`、`l2_08_c14l`。17 场正式战斗的槽位、目标模式与验收见
  `tools/layer_battle_levels_test.py`。
- 正式入口的弹窗广告组（#333）：第二层的 `l2_04_c8u`（弹窗风暴，`TIMED_CLEAR`）与
  `l2_06_c10u`（关闭广告源，`TIMED_BREAK_CORE`）包含 `AD_SERVER / AD_LOADER / POPUP`；
  每张第二层地图的 8 个战斗槽均会分到这两场，不再依赖旧试玩关或单独应用层入口。
- 历史应用层试玩房间（#233）：`rt_08_app_popup_ad` 标记为
  `status: "legacy_playtest"` / `formal_entry: false`，正式职责由 `l2_04_c8u` 与
  `l2_06_c10u` 承接；`rt_09_app_login_verify` 标记为
  `status: "deprecated_playtest"` / `formal_entry: false`，登录验证组已废弃。
  两关只保留在自定义关卡列表与历史兼容回归，不进入任何正式地图池。
- Boss 路由统一在 `content/level_catalog.py`：`d4` 的 `gc_core` → `custom_01`；
  `e7` 的 `refstorm` → `rt_08_refstorm`（引用风暴·溢出者）；第一层守卫使用
  `boss: "twin_cat"` → `twin_cat_guardian`（双子守卫「！？极其猫？！」）；
  第二层守卫继续使用 `boss: "runtime_layer_boss"` → `rt_07`（梁文峰）。
  未知 boss id（含旧占位 `auditor`）仍回退 `gc_core` 的 `custom_01`。
  第一层 5 张扩容图、5 张骨架与旧 25 节点兼容图均已切到双子猫；第二层 5 张仍为梁文峰。
- 双子守卫正式关 `twin_cat_guardian`（#312）：`ROOT scope` 位于上方，`TWIN_A` /
  `TWIN_B` 分列左右作为初始位置；`TWIN_SYNC`（`ROUTER ✦`）只由战斗层生成，不写进
  关卡 JSON。A 的本地展示关 `twin_cat_demo` 保留不动，不参与正式路由。
- 梁文峰 P1 债务回声：未访问战斗节点的 marked 敌人记 `unvisited`，战斗中伤害击杀的
  marked 敌人清场后记 `damage_killed`，两者都会进入 `run.final_debt` 并在梁文峰 P1
  变成债务回声；CUT/GC 干净回收不记债。
- v0.8 应用层九个 kind 仍可被公开编辑器放置、保存、加载；历史关与正式关的 JSON
  只写节点、默认 HP 与普通 `STRONG` root 引用，`ad_feed` / `ad_close` 等功能边由
  A 在战斗构建时自动补齐为 `WEAK`，不手写、不参与 refcount / GC。

编辑器：

```text
python tools/level_editor.py
python tools/level_editor.py --load memory_run/content/levels/custom_01.json
python tools/level_editor.py --check
```

编辑器支持放置、拖动、删除、Boss 标记、手动 `STRONG` / `WEAK` 连边、
波次切换/新增/删除、保存/加载。

- 工具版 `tools/level_editor.py`：上方两列保留旧 7 种（`1-7`）与 v0.6
  新增 7 种（`Shift+1-7`）；下方独立 `APPLICATION v0.8` 区块放 9 种应用层
  敌人（`Alt+1-9`，`Ctrl+1-9` 同效，也可直接点击）；`L` 进入 GATE 锁边
  模式，点击 GATE 的 STRONG 入边切换锁。
- 游戏内编辑器通过背包选择当前全部 23 种敌人（8 列 × 3 行）；从选关界面进入，也可以
  运行 `python run.py --editor`。背包不暴露 `TWIN_A` / `TWIN_B` / `TWIN_SYNC`；
  载入 `twin_cat_demo` 或 `twin_cat_guardian` 时可直接查看并移动已配置的双子节点。

`REFSTORM` / `REF_ANCHOR` 不开放给公开编辑器与 `KEEP_ENEMIES`；`rt_08_refstorm` 是运行时内部 Boss 关卡，由地图 `e7` 的 `refstorm` 解析进入。`TWIN_A` / `TWIN_B` 同样不属于 23 种公开敌人，仅 `twin_cat_demo`、`twin_cat_guardian` 两个白名单关卡可通过校验；`TWIN_SYNC` 任何关卡 JSON 都不能手写。普通自定义关卡写入这些内部节点都会被校验拒绝。

---

## 5. 经济 / 商店

- 当前自定义关卡不产出碎片。
- 正式远征商店改为 `run/shop.py::ShopSession` 的 **2×2 四格库存**，按商店所在段位（1 前端：起点→Boss1；2 中段：Boss1→Boss2；3 后端：Boss2→层守卫）取分类权重：段 1 `card 55% / plugin 15% / rewind 15% / jump 15%`，段 2 `45% / 25% / 15% / 15%`，段 3 `35% / 35% / 15% / 15%`。抽中卡牌后，稀有档（`rarity == 2`）的条件概率按段位为 **40% / 55% / 70%**；已拥有 55 / 未拥有 20 的权重只在稀有/非稀有组内生效。回退与跳跃同轮各最多 1 个；刷新每次 1 碎片、每店最多 4 次，已售出的格子保持售罄。插件档位内继续使用 `plugins.json` 的层权重，满容量时通过选择旧插件替换购买。旧 `RunState.make_shop_items()` 的 3 张手牌接口保留给自定义关卡/旧回归；正式流程不再使用它。
- 自定义关卡可携带 `plugin_config`（pool/choices/initial/capacity/shop_slots）；`RunState` 已应用 battle/shop 的 capacity/initial 与商店 pool/shop_slots，B 的选关/自由选卡/游戏内编辑器入口待接。
- `make_module_rewards()` / `make_rule_rewards()` 保留空接口，方便以后接正常关卡。
- 运行层 Git 地图的 6 个事件槽、4 个奖励槽已接内容；两层 30 节点扩容地图的商店槽已接 `ShopSession`（每个节点独立店名、库存、段位与刷新次数，可刷新 4 次）。扩容地图生成时即把店名（`content/shop_names.py`：运行时层 6 个、应用层 6 个）落到商店节点的 `name`，地图标签、右侧预览与进店标题共用；旧存档/旧骨架缺名时按商店出现顺序补齐。
- 回溯/跳跃是商店购买的库存行动：开局 0；价格分别为 2 / 3 碎片，持有上限 3 / 2；回溯撤销上一个已结算房间并恢复进房前 RunState 快照，跳跃只能从已结算事件房跳到同 rank 另一支线的未探索普通节点；次数不随快照返还，随 MapState 存档。
- 事件选项可让碎片收支（每次 ≤3）、当前生命/上限、移速、指定牌、随机牌、坏死格变化；奖励是纯收益，不给碎片。

### 运行层事件与奖励

- 事件数据：`memory_run/content/events/events.json`（schema 3，18 个选择事件 / 54 个选项，每篇 3 个；不再有固定无分支《歌词》）。
  - #256 的 16 篇程序世界版原样保留：8 篇 `mode:"npc"` + 8 篇 `mode:"solo"`；#258 追加 17《热插拔》（npc 概念交互，随机失去 1 枚已装换 2 枚随机插件）与 18《扩容的代价》（solo，以永久 max_hp −10 或 speed −24 换插件名额 +1，互斥、每次最多 1 格、整局上限 6），现在共 9+9，仍在同一事件结算链。
  - 全部 `in_pool:true`，每局按 seed 不重复抽 6 个；唯一文案文件 [RUNTIME_EVENT_STORIES.md](RUNTIME_EVENT_STORIES.md)（含 4 个奖励）。每篇 4 列表：选项/选择前代价/选择前收益/选择后反馈；无净值或赚亏字段。02《完蛋了我没女朋友了》为作者自写分支：暴力清除/置之不理/劝说它，插件「事件回执」。
- 奖励数据：`memory_run/content/rewards/rewards.json`（schema 2，**三选一 / 四选二 / 三选一 / 三选二**，纯收益、不给碎片、无代价）：`reward_link` 随机牌/插件「缓存预热」/插件「清场返现」；`reward_backup` 生命上限+8/升级一张牌/修复2格/护盾；`reward_compile` 插件「编译器优化」/随机两张牌/压缩牌；`reward_last` 随机两张牌/插件「全功率」/插件「复利」。#258 移除了两个奖励里的免费「插件名额 +1」，扩槽改为事件永久代价换取。
- 插件目录：`memory_run/content/plugins/plugins.json`（schema 2，22 枚 = 21 直接获取 + 合成结果 `PLG_DAEMON`，含 `runtime_plugin` 池、`SET_DAEMON` 配方与 `shop` 按层权重/定价配置）。全部通过 main `run/plugin_runtime.py::validate_catalog`：固定 1 名额、无 slots。`plugin_pool.py` 负责目录、池、定价与加权抽取；`RunState.make_shop_plugin_items/buy_shop_item` 负责商店发放/满容量替换；`event_effects.py` 负责 `grant_plugin`（支持 pool count=2）、`lose_plugin`、`plugin_capacity` 与原子回滚。详见 [EVENT_EFFECTS.md](EVENT_EFFECTS.md) §2–§5。
- 效果白名单与变量见 [EVENT_EFFECTS.md](EVENT_EFFECTS.md)：14 种允许改动全覆盖（新增 `lose_plugin`）；卡牌升级仅保留 09-B 与奖励「备份」两处；插件获取只通过商店/事件（含自定义关卡初始配置入口）。实现在 `memory_run/run/event_effects.py`，会话 `runtime_flow.py`，内容池 `content_pools.py`，面板 `ui/runtime_rooms.py`。B 的 UI/自由选卡/游戏内编辑器与 A/B 的插件表现仍归 #175。

---

## 6. 测试

当前 `python tools/run_all.py` 覆盖：

- 架构边界；
- 事件总线；
- 战斗反馈接线；
- 16 张卡牌的最终定义、与 v0.11 对齐的数值、五区卡池、商店与奖励抽样（`card_expansion_test.py`、`card_content_test.py` 等）；
- 自定义选卡界面展示全部 16 张并可配置数量（`card_ui_test.py`）；
- 自定义关卡格式；
- 新敌人的战斗行为与内容/编辑器接入（`enemy_v06_test.py`、
  `application_enemies_test.py`、`application_ui_test.py`、`content_test.py`）；
- 标题 → 选关 → 选卡 → 战斗；
- 房间清空；
- 运行层事件/奖励内容、结算边界、原子回滚、抽取与 headless 面板流程（`event_content_test.py`、`event_runtime_test.py`、`mapgen_test.py`）；
- 插件内容/套装/商店权重/定价/购买替换/自定义关卡初始化与编辑器字段（`plugin_content_test.py`、`custom_level_test.py`）；
- 音频与音效 cue。

已移除只适用于旧 22 房间、旧 16 卡牌和旧振刀机制的测试。

---

## 7. 维护提示

- 加卡牌：只改 `content/card_defs.py`、`content/pools.py` 和对应动作；同步本文件卡表、相关测试；不要恢复已删除的 key。
- 加敌人：先改 `battle/constants.py` 的 HP/颜色，再在 `battle/enemies.py` 加行为；内容层把 kind 加入 `level_schema.KEEP_ENEMIES`，同步默认半径/中文名、编辑器槽位和 [`ENEMIES.md`](ENEMIES.md)。
- 加关卡：用编辑器保存 JSON，运行 `python tools/level_editor.py --check` 和 `python tools/run_all.py`。
- 改事件/奖励：改 `content/events/events.json` / `content/rewards/rewards.json`，同步 `EVENT_EFFECTS.md`、对应文案文档与测试；效果只能使用 [EVENT_EFFECTS.md](EVENT_EFFECTS.md) 第 2 节白名单。
- 设计文档（`docs/worldbuilding`）不随本次内容删减修改。
