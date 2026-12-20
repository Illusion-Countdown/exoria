# 开发与协作

> 一页式入口：代码怎么分层、谁负责什么、怎么提交、怎么测试。
> 当前范围：单人不联机 · 可玩 Alpha。

---

## 1. 当前结构

```text
RE-AI/
├─ memory_run/
│  ├─ core/          Node / Edge / Graph / Card / Grid / Hand
│  ├─ content/       AI 娘、数据结构（世界内容）、卡牌、敌人、自定义关卡、刷怪接口
│  ├─ run/           远征状态、经济、商店
│  ├─ battle/        core / input / actions / gc / player / enemies / clock
│  ├─ ui/            app / render_* / screens / deckui / fx / battle_fx
│  ├─ platform/      程序化音频 / audio_feedback
│  └─ events.py      事件名注册表 + 每场战斗独立的 EventBus
├─ tools/            架构、事件、接线、机制、房间、流程、教程、界面、拖拽、音频测试
├─ docs/             本目录
├─ screenshots/
├─ run.py
├─ gameStart.bat
└─ requirements.txt
```

兼容 shim：

```text
memory_run/app.py      -> ui.app
memory_run/battle.py   -> battle.battle
memory_run/cards.py    -> core.cards
memory_run/model.py    -> core.model
memory_run/runstate.py -> run.runstate
memory_run/render.py   -> ui.render
memory_run/screens.py  -> ui.screens
memory_run/deckui.py   -> ui.deckui
memory_run/fx.py       -> ui.fx
memory_run/audio.py    -> platform.audio
```

新代码优先使用新路径；旧 shim 只用于兼容。

---

## 2. 分层规则

```text
ui/app.py
 ├─ ui/screens.py
 ├─ ui/deckui.py
 ├─ ui/render*.py
 ├─ ui/fx.py
 ├─ battle/battle.py
 ├─ run/runstate.py
 ├─ content/
 └─ platform/audio.py
```

约束：

- `battle` 不 import `ui`
- `content` 不 import `battle` / `ui`
- `ui` 只读 `battle` / `run` 状态
- `platform` 不 import 游戏逻辑
- `const.py` 只由维护者改
- 不在 `draw()` 里推进游戏状态

检查：

```powershell
python tools/architecture_test.py
```

---

## 3. 文件所有权

| 路径 | Owner | 内容 |
|---|---|---|
| `run.py` / `const.py` / `ui/app.py` | Lead | 入口、布局、状态机 |
| `core/model.py` / `core/cards.py` | A | 引用图、卡牌、网格 |
| `content/encounters.py` | A | 刷怪、波次、房间敌人编成 |
| `content/card_defs.py` / `content/pools.py` / `content/rooms.py` / `content/levels/*` | C | 手牌数据、房间排布、自定义关卡 |
| `run/runstate.py` | C | 单局状态、经济、商店 |
| `battle/*` | A | 卡牌动作、GC、敌人、Boss |
| `ui/*` | B | 战场、HUD、界面、整备、商店、FX |
| `platform/audio.py` | B | 音频、设备切换 |
| `memory_run/events.py` | 公共注册表 + 总线 | 任何人可加事件名；Lead 只审格式/重复 |
| `tools/level_editor.py` | C | 关卡编辑器 |
| `tools/*_test.py` | 各 Owner | 战斗测试 A，UI/音频 B，内容 C，CI/验收 Lead |
| `docs/*` | Lead 汇总 | Owner 提供内容；D 写世界观/叙事 |

默认不改别人的目录。必须改时先和 Owner 确认。

---

## 4. 分工

| 角色 | 成员 | 负责 | 不看 |
|---|---|---|---|
| **A 战斗与测试** | ZxYxFz0721 | 引用图、GC、卡牌动作、敌人/Boss 机制、刷怪逻辑、战斗测试 | 房间排布、UI、美术、叙事 |
| **B UI 与表现** | Aemeath-Y | 渲染、HUD、整备/商店界面、FX、音频、UI/音频测试 | 战斗规则、刷怪数量、经济数值 |
| **C 内容与经济** | wzy071226 | 卡牌数据、房间排布、事件、商店/经济、关卡编辑器 | `battle/`、`ui/`、敌人 AI、文档 |
| **D 角色与叙事** | mikusukia | 角色形象、美术、视觉规范、角色技能概念、世界观/剧情 | `battle/`、`ui/` 代码、文档索引 |
| **Lead** | Illusion-Countdown | 文档、接口、`app.py`、`const.py`、CI、合并、验收 | 不替队友写整块 |

协作 Issue 规则见 [`COLLABORATION.md`](COLLABORATION.md)：

- 多角色需求：父 Issue + A/B/C/D 子 Issue
- 父 Issue Assign 给提需求的人自己，加入 Project；只放子 Issue 链接和 Owner，不 @队友
- 子 Issue Assign 给 Owner，不加入 Project；一个子 Issue 一个 Owner、一个目录、一个 PR
- 不知道找谁先问 Lead/AI；功能做不做、范围、优先级由 Lead 决定
- 只在公共接口、事件总线、跨 Owner 决策、功能取舍时 `@lead`；事件名按 [`EVENT_NAMING.md`](EVENT_NAMING.md) 自助注册

---

## 5. 依赖

```text
Lead 冻结接口与关卡 schema
  → A 保持 Battle 门面与刷怪接口稳定
    → C 用关卡编辑器产出房间/刷怪/事件
      → B 接只读状态做表现与音频
        → Lead 跑全量回归并验收
```

硬依赖：

| 需要 | 提供方 | 交付 |
|---|---|---|
| C 的关卡刷怪 | A | `content/encounters.py` schema |
| A 的战斗数据 | C | 房间 JSON / 卡牌数据 |
| B 的 HUD | A | Battle 只读字段 / 事件 |
| B 的音效 | A | 战斗事件 |
| 所有合并 | Lead | `run_all.py` 全绿 |

关键路径只有三个阻塞点：

1. Lead 的接口与关卡 schema 冻结
2. A 的 Battle 门面
3. Lead 的一键回归

---

## 6. 接口

### Battle 只读

```python
battle.graph
battle.player_node
battle.projectiles
battle.time
battle.state
battle.quality
battle.quality_band()
battle.deck
battle.clock       # 只读时间控制：hitstop / slow / time_scale
battle.fx          # 渲染层只读 FX 句柄
```

UI 不能直接改 `node.hp`、`edge.kind`、`graph.nodes`。

### Battle 命令

```python
battle.update(dt, input_state)
battle.on_mouse_down(pos, button, mods)
battle.on_mouse_move(pos)
battle.on_mouse_up(pos, button, mods)
battle.select_slot(i)
battle.select_reserve(i)
battle.select_overflow(i)
battle.drop_card_at(pos)
battle.use_card(card, where, target=None)
```

构造：

```python
Battle(run, fx, bus=None)   # App 传入每场战斗独立的 EventBus
```

### 内容 schema

```python
RoomDef(code, title, cn, zone, danger, nodes, edges, boss=False, intro="", hint="")
NodeDef(id, kind, pos, name=None, hp=None, **data)
EdgeDef(src, dst, kind=STRONG)
CardDef(key, cn, en, category, shape, color, target, rarity, work, uses, desc)
```

### RunState

```python
run.shards
run.hp
run.deck
run.room
run.zone
run.zone_name
run.make_card_rewards(...)
run.make_shop_items(...)
run.buy_shop_item(item)
run.sell_card(card)
run.repair_dead(n, cost_per)
run.advance()
```

### FX / Audio

```python
fx.add_flash(...); fx.add_shake(...); fx.add_parts(...)
fx.add_ring(...); fx.add_text(...)

audio.play(name, vol=1.0, gap=0.045)
audio.toggle_mute()
audio.next_device()
```

`battle/` **不直接调用 FX / audio**。战斗只发事件：

```text
battle/*.py
   └─ Battle.bus.emit(events.XXX, ...)
        ├─ ui/battle_fx.py       → FX.add_*
        └─ platform/audio_feedback.py → audio.play(...)
```

音效 cue 名仍注册在 `platform/audio.py`；事件到 cue 的映射在 `audio_feedback.py`。

### 事件 / Events

事件名注册表：

```text
memory_run/events.py
```

当前已注册 50+ 个 `BATTLE_*` 事件，事件总线是 `events.EventBus`。
payload 契约见 [`BATTLE_EVENTS.md`](BATTLE_EVENTS.md)。

规则见 [`EVENT_NAMING.md`](EVENT_NAMING.md)：

- 格式 `DOMAIN_ACTION[_STATE]`，全大写，2–5 段
- 常量名与字符串值完全一致
- 同一个 PR 里注册并使用，不预埋空事件
- 业务模块只使用 `events.XXX`，不写裸字符串
- 事件是同步的：`emit` 当场按订阅顺序调用监听方，保证和旧直接调用同一帧
- payload 及节点/边引用只读；监听方不改战斗状态、不长期持有
- 总线按战斗创建，不全局复用；避免跨房间订阅泄漏
- 游戏内总线 `strict=False`：监听器异常记录后继续，不打断已经发生的状态迁移
- 测试/开发总线 `strict=True`：监听器异常直接暴露
- 事件只承载表现/音频/反馈，不承载伤害、GC、卡牌结算等确定性规则
- `Battle` 必须传入事件总线；统一走 `create_battle(run)`，避免“能跑但没有监听器”的静默路径

装配位置：

```python
# ui/battle_factory.py
fx = FX()
bus = EventBus(strict=False)
BattleFx(bus, fx)       # C
BattleAudio(bus)        # D
battle = Battle(run, fx, bus)
```

App 和测试都使用 `create_battle(run)`；不要在测试里直接构造无总线 Battle。

性能边界：

- 只在动作/伤害/GC 等离散时刻 `emit`，不是每帧同步整张图
- UI 仍然每帧只读 `battle.graph` / `battle.player_node`，不做事件快照复制
- `BattleClock` 把顿帧/慢放从 FX 中拆出，Battle 只依赖窄接口

检查：

```powershell
python tools/events_test.py
python tools/feedback_test.py
```

---

## 7. 提交与 PR

分支：

```text
feat/<name>
fix/<name>
docs/<name>
refactor/<name>
test/<name>
```

提交信息示例：

```text
feat: 新增回滚卡
fix: 修复 WARD 计时器
docs: 合并开发文档
refactor: 拆分 render
test: 增加 ECC 回归
```

提交前：

```powershell
python tools/run_all.py
```

PR 必须写：

- 改了什么
- 为什么
- 事件契约（没有写“无”）
- 怎么测
- 影响哪些文件
- 关联 Issue，以及 `Parent: #父`（单点需求写 `Parent: 无`）
- UI 截图（如适用）

不要：

- 直接 push `main`
- force push
- 一张 PR 同时改四个目录
- 提交 `crash.log` / `__pycache__` / 临时截图
- 为了过测试删断言

---

## 8. 测试

```powershell
python tools/run_all.py
```

包含：

- 分层依赖
- 事件命名与注册表
- 事件总线、监听器接线
- 16 张手牌（11 张基础牌 + 5 张特殊牌）与 23 种敌人（含 v0.8 应用层 9 种）
- 自定义关卡 JSON 校验
- 标题 → 选关 → 自由选卡 → 战斗
- 示例关卡清场
- 音频与音效 cue

单独跑：

```powershell
python tools/events_test.py
python tools/feedback_test.py
python tools/content_test.py
python tools/flow_test.py
python tools/rooms_test.py
python tools/audio_test.py
python tools/audio_cue_test.py
python tools/level_editor.py --check
```

验收：

- `custom_01.json` 可加载
- 示例关卡可清场
- 0 张/重复卡组都能进入战斗
- 编辑器可放置敌人、连边、保存
- 无新增 `crash.log`

---

## 9. 程序化世界生成

Owner：A
校验：B
接口：Lead
种子回归：D

```text
content/procgen/
  seed.py
  templates.py
  room_graph.py
  encounter.py
  pacing.py
  validate.py
```

阶段：

1. 自定义关卡 + 种子选择商店/奖励
2. 模板 + 遭遇槽位随机
3. 房间图变体
4. 整局 `RunPlan`

硬约束：

- 可通关
- 至少一种解法
- 不超预算
- 不连续 3 房无卡
- Boss 不在第一房
- 同种子同结果

---

## 10. 文档维护

- 内容改动 → `docs/CONTENT.md`
- 结构/所有权/流程 → 本文件
- 协作 Issue / 通知 / @lead 边界 → `docs/COLLABORATION.md`
- 路线/版本 → `ROADMAP.md` / `CHANGELOG.md`
- 新功能需求 → `docs/FEATURE_REQUESTS.md`
- 设计历史 → `docs/DESIGN.md`

当前内容以 `docs/CONTENT.md` 为准；设计稿只作历史归档。
