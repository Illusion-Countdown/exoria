# 新增敌人（v0.6 运行时层 + v0.8 应用层）

> 范围：v0.6 运行时层新增的 7 种敌人及其内容层接入（#125），以及 v0.8 应用层新增的 9 种敌人及其内容层接入（#233）。
> 战斗行为与机制见 [`v0.6 运行时层敌人清单`](v0.6运行时层敌人清单.docx)，
> [`v0.8 应用层敌人清单`](v0.8应用层敌人清单.docx)，
> 角色分工见 [`v0.6 运行时层敌人分工`](v0.6运行时层敌人分工.docx)；
> 本文件记录内容、编辑器与关卡 JSON 的接入约定。
>
> **所有 HP、半径、伤害等数值均为暂定值**，后续按实际体验调整。
>
> 运行时内部区 Boss `REFSTORM`（引用风暴·溢出者）与战斗层生成的引用锚 `REF_ANCHOR` 不属于公开可编辑敌人，不进入 `KEEP_ENEMIES` / 编辑器面板；配置与路线见 [`CONTENT.md`](CONTENT.md) 和 `rt_08_refstorm`。

## 1. v0.6 新增 kind

普通敌人 4 种、精英敌人 3 种。旧 7 种（`MINION`、`PYLON`、`WARD`、
`CYCLER`、`ALLOCATOR`、`QUANTIZER`、`GC_CORE`）保持不变。

| kind | 中文名 | 分类 | 默认 HP（暂定） | 默认半径（暂定） | 编辑器快捷键 |
|---|---|---|---:|---:|---|
| `RUNNER` | 疾行体 | 普通 | 20 | 20 | 点击右列 / `Shift+1` |
| `BRUTE` | 重装体 | 普通 | 96 | 34 | 点击右列 / `Shift+2` |
| `MARKSMAN` | 狙击体 | 普通 | 48 | 24 | 点击右列 / `Shift+3` |
| `SHORT` | 短路者 | 普通 | 12 | 18 | 点击右列 / `Shift+4` |
| `SPLITTER` | 分裂体 | 精英 | 96 | 32 | 点击右列 / `Shift+5` |
| `GATE` | 双锁门 | 精英 | 96 | 32 | 点击右列 / `Shift+6` |
| `LOH` | 大对象 | 精英 | 320 | 56 | 点击右列 / `Shift+7` |

说明：

- 默认 HP 以 `memory_run/battle/constants.py` 的 `ENEMY_HP` 为准；
  `level_schema.py` 内置同一份兜底表，content 层不可用时仍能校验和编辑。
- 默认半径沿用 `battle/core.py` 的 1920 设计基准；编辑器按当前 2K 逻辑
  宽度等比换算后用于节点绘制和点击命中。
- 默认节点名继续使用 `KIND.nn`；编辑器中选中敌人时显示中文名和分类。
- `SHORT` 没有 STRONG 入边，只能伤害击杀；`LOH` 是 pinned 大对象，
  引用边不可 CUT / SWEEP / CLIP；`SPLITTER` 分裂出的子节点由战斗层生成。

## 2. v0.8 应用层新增 kind

v0.8 应用层把 9 个新 kind 纳入 `level_schema.KEEP_ENEMIES`，现在共 23 种敌人（旧 14 种 + 新 9 种）。`GEMINI`、更新缓存组不在本轮范围，不加入可编辑列表。

| kind | 中文名 | 分类 | 默认 HP（暂定） | 默认半径（暂定） | 编辑器快捷键 |
|---|---|---|---:|---:|---|
| `AD_SERVER` | 广告服务 | 精英 | 160 | 32 | 下方区块点击 / `Alt+1` |
| `AD_LOADER` | 广告加载器 | 普通 | 40 | 22 | 下方区块点击 / `Alt+2` |
| `POPUP` | 弹窗 | 普通 | 20 | 18 | 下方区块点击 / `Alt+3` |
| `AUTH_GATE` | 账号网关 | 精英 | 160 | 32 | 下方区块点击 / `Alt+4` |
| `LOGIN` | 登录窗口 | 普通 | 50 | 22 | 下方区块点击 / `Alt+5` |
| `CAPTCHA` | 人机验证 | 普通 | 60 | 24 | 下方区块点击 / `Alt+6` |
| `REQUEST` | 请求 | 普通 | 20 | 20 | 下方区块点击 / `Alt+7` |
| `ENDPOINT` | 端点 | 普通 | 80 | 24 | 下方区块点击 / `Alt+8` |
| `WORKER` | 工作线程 | 普通 | 24 | 20 | 下方区块点击 / `Alt+9` |

说明：

- 只有条款源 `AD_SERVER` / `AUTH_GATE` 是精英；`AD_LOADER`、`POPUP`、`LOGIN`、`CAPTCHA`（组内普通成员）与 `REQUEST`、`ENDPOINT`、`WORKER`（通用换皮怪）都是普通，不混入精英分组。
- 默认 HP 与半径和 `battle/constants.py` 的 `DEFAULT_HP` / `APP_ENEMY_RADIUS` 同值：content 层通过惰性读取 + `level_schema._FALLBACK_HP` 兜底，编辑器半径按 1920 设计基准换算到 2K。
- `REQUEST` / `ENDPOINT` / `WORKER` 分别复用 `RUNNER` / `PYLON` / `MINION` 的骨架，但不带条款，也不作为条款源或条款锚点。
- `POPUP` 可由 `AD_LOADER` 在运行时刷新，也允许在编辑器/关卡 JSON 中直接放置；直接放置的 `POPUP` 由战斗层分配遮挡槽并补 `ad_close`。
- 组内功能边 `ad_feed` / `ad_close` / `session` / `verify` / `clause_anchor` 由 A 在战斗构建时自动补齐为带同名标记的 `WEAK` 功能边，不参与 refcount / GC。关卡只需要写节点与普通 `STRONG` root 引用，**不要手写这些特殊边**。

## 3. 编辑器

`tools/level_editor.py` 的敌人列表为两列、分组区块：

- 左列：旧 7 种，快捷键 `1-7`；
- 右列：v0.6 新增 7 种，快捷键 `Shift+1-7`，也可直接点击；
- 下方独立 `APPLICATION v0.8` 区块：v0.8 新增 9 种，快捷键 `Alt+1-9`（`Ctrl+1-9` 同效），也可直接点击；标签显示为 `A1`…`A9`；
- 选中敌人后状态栏显示 `KIND / 中文名 / 普通|精英|小BOSS`；
- 节点圆环按默认半径绘制（例如 `LOH` 明显大于 `SHORT`）。
- 游戏内关卡编辑器的敌人背包同步读取全部 23 种，排成 8 列 × 3 行；新 kind 的美术未接入前显示类型色占位环，美术到位后自动替换。

### GATE 双锁边配置

`GATE` 节点支持两个可选字段：

```json
{
  "id": "gate_1",
  "kind": "GATE",
  "p": [0.5, 0.5],
  "name": "GATE.01",
  "hp": 96,
  "gate_id": "gate_1",
  "gate_locks": ["scope", "runner_1"]
}
```

- `gate_id`：同一波次内唯一的 GATE 标识；缺省时归一化为节点 id。
- `gate_locks`：锁边来源节点 id，最多两条；每条都必须是对应 GATE 的
  STRONG 入边。显式给出时数量必须等于
  `min(2, 该 GATE 的 STRONG 入边数)`，与战斗层自动选锁的数量一致。
- 编辑器按 `L` 进入锁边模式，点击 GATE 的 STRONG 入边切换锁；加边、
  删边、删节点后会自动补足/清理锁边，保存通过 `validate_level`。
- 战斗层固定取场上前两条 STRONG 入边作为锁（`gate_lock=True`），所以
  `normalize_level` 会把 `gate_locks` 指定的锁边排到边列表前面；
  不写 `gate_locks` 时按边顺序自动取前两条。自定义关卡会经过加载/归一化
  后再进入战斗，因此以上约定与战斗结果一致。
- 锁边被剪断后，剩余锁数决定减伤档位（2 锁 80% / 1 锁 30% / 0 锁 0%），
  没有 CUT 也可以靠伤害击杀。

## 4. 应用层关卡数据

`memory_run/content/levels/` 新增两张应用层试玩房间，均只写节点、默认 HP 和普通 `STRONG` root 引用：

| code | 名称 | 编成 | 验证重点 |
|---|---|---|---|
| `rt_08_app_popup_ad` | 应用层 01 · 弹窗广告组 | `AD_SERVER`（精英条款源）+ `AD_LOADER` + `POPUP` + `REQUEST` + `WORKER` | 弹窗遮挡/关闭链路；`REQUEST`、`WORKER` 两个通用换皮怪 |
| `rt_09_app_login_verify` | 应用层 02 · 登录验证组 | `AUTH_GATE`（精英条款源）+ `LOGIN` + `CAPTCHA` + `ENDPOINT` | 会话保护/验证链路；`ENDPOINT` 通用换皮怪 |

- 九个新 kind 在两张房间中全部出现；普通房间只放一组条款源，不把两组混进同一间。
- 加载后由战斗层自动生成 `ad_feed` / `ad_close` / `session` / `verify` / `clause_anchor` 和对应 `WEAK` 功能边；普通 `STRONG` root 引用保留，校验与归一化不会删除或改写它们。
- 用户本地的 `custom_01.json` 改动不纳入提交；新增房间不使用 `custom_` 前缀，不改变第一层路线与旧的 8 张自定义战斗关集合。

## 5. 验证

```powershell
python tools/level_editor.py --check
python tools/content_test.py
python tools/run_all.py
```

`content_test.py` 覆盖：

- v0.6 7 种新 kind 的默认 HP / 名称 / 半径、编辑器槽位与 `Shift+1-7` 快捷键、`gate_id` / `gate_locks` 的保存加载与运行时锁边落点，以及含全部新 kind 的自定义关卡生成和清场；
- v0.8 9 种新 kind 的默认 HP / 半径 / 中文名 / 普通或精英分组；
- 工具编辑器 23 个槽位均可点击，旧 `1-7`、`Shift+1-7` 与应用层 `Alt+1-9`（含 `Ctrl+1-9` 别名）选择；
- 9 种新 kind 在编辑器放置、只连普通 `STRONG` root 边后的校验、保存/加载往返；
- 游戏内编辑器背包 23 种都在面板内且 9 种新 kind 均可点选；
- `rt_08_app_popup_ad` / `rt_09_app_login_verify` 的加载、默认 HP、普通 `STRONG` 引用保留与战斗构建后的自动功能边。
