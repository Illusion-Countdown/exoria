# 敌人图鉴契约（#292）

图鉴是跨局、跨角色的账号级已见记录：第一次遇到敌人时弹出简短介绍，
玩家确认后收录；以后重复遇到不再提示。菜单里的查看页只读，所有解锁都
只发生在战斗首次遭遇的确认动作中。本系统不修改战斗数值、战斗事件、
RunState 或单局存档。

## 1. 模块

| 路径 | 职责 |
|---|---|
| `memory_run/content/enemy_codex.py` | 静态目录：顺序、中文名、分类、图集键、介绍、应对文案、别名 |
| `memory_run/run/codex.py` | `CodexStore`：已收录集合、校验、原子持久化 |
| `memory_run/ui/codex_ui.py` | 共用只读查看页、首次遭遇介绍弹窗、标题栏入口 |
| `memory_run/ui/app.py` | 观察战场节点、排队首次介绍、确认后收录、查看页路由 |
| `tools/enemy_codex_test.py` | 目录/存储/首次遭遇/只读/缺失状态回归 |

## 2. 目录数据

`CODEX_ENTRIES` 的顺序就是查看页显示顺序，共 26 条：23 个 `KEEP_ENEMIES`
公开 kind，加 `REFSTORM`、`TWIN_CAT`（别名 `TWIN_A` / `TWIN_B`）、
`RUNTIME_FINAL`。

| 字段 | 说明 |
|---|---|
| `kind` | 稳定收录键；多数与战斗节点 kind 相同，双子守卫两条血条合并为 `TWIN_CAT` |
| `name` | 中文名；双子守卫固定为 `！？极其猫？！` |
| `rank` | `normal` / `elite` / `boss`，显示为普通 / 精英 / 首领 |
| `atlas_key` | 预览取图的稳定键；缺图由界面显示「图像资料暂缺」，不阻塞收录 |
| `intro` | 首次遭遇的「它是什么」文案 |
| `response` | 「怎么应对」文案 |
| `aliases` | 额外实际 kind；只用于把战场节点归并到同一收录键 |

读取辅助：`entry_for_kind(actual_kind)`、`canonical_kind(actual_kind)`、
`entry_at(index)`、`rank_label(entry)`。未知 kind（ROOT、玩家、FINAL_MARK、
REF_ANCHOR 等）返回 `None`，不会触发介绍。

## 3. 已收录记录

默认文件：`<仓库根>/save/codex.json`（`save/` 已在 `.gitignore`）。

```json
{
  "version": 1,
  "collected": ["RUNNER", "GATE", "TWIN_CAT"]
}
```

- `collected` 是稳定收录键，保留首次收录先后；重复收录不重复写入，
  别名按同一键去重。
- 只保存已完成首次介绍确认的条目。弹窗正在展示或尚未确认时不落盘，
  退出后下次遇到仍会介绍。
- 写入用同目录临时文件 + 原子替换；写入失败回滚内存中的本次收录。
- 文件缺失是 `empty`；损坏、非对象、版本不符、未知条目是 `unavailable`，
  不当作空记录，也不会静默覆盖损坏文件。
- `CodexStore(None)` 是纯内存记录。`App(headless=True)` 默认用它且不弹
  阻塞式首次介绍，避免旧的自动化流程被挂起或污染真实存档；显式传
  `codex_store` / `codex_path` 时启用完整交互。真实桌面运行始终启用。

`CodexStore` 只读接口：

```python
store.available          # 记录是否可读
store.status             # "empty" / "ready" / "unavailable"
store.load_error         # 读取失败原因，正常为 None
store.write_error        # 最近一次写盘失败原因
store.collected          # 已收录的稳定键（首次收录顺序）
store.contains(kind)     # 实际 kind 或稳定键是否已收录
store.is_collected(entry_or_kind)
store.catalog_rows()     # ((entry, 是否已收录), ...)，按目录顺序
len(store)               # 已收录数量
```

## 4. 首次遭遇

`App.start_battle()` 创建战斗后扫描 `battle.graph.nodes`；战斗中每帧
`battle.update()` 后再次只读扫描，因此后续波次、召唤、分裂、弹窗等
运行中出现的节点也会触发。扫描不新增事件总线事件。

1. 同一批未收录 kind 去重后进入队列；初始同时出现多个时按节点顺序逐条介绍。
2. 介绍呈阻塞式弹窗，`App.update()` 在确认完当前队列前不推进战斗。
3. 鼠标点「收录并继续」或按 Enter / 空格确认：调用 `store.record(kind)`
   成功后展示下一条，全部确认后回到原战斗。
4. 点弹窗外不确认；重复遭遇、读档、重开后已收录条目不再弹。
5. 记录不可用时遭遇照常进入战斗，但不弹假解锁、不写文件。

## 5. 只读查看页与入口

- 标题栏固定入口热区 `(1410, 24, 258, 70)`；场景标题、旧标题、终端标题
  都由 `App.draw()` 叠加同一入口。按 P 隐藏标题 UI 时入口一并隐藏。
- 暂停菜单第三行「敌人图鉴」位于「操作与规则」与「放弃本局」之间。
- 标题打开返回标题；暂停打开返回暂停，查阅期间战斗冻结，关闭后仍是暂停。
- 查看页不做任何收录或改写。默认定位到目录中第一条已收录条目；没有记录
  时定位第一条未收录。点未收录行只切换选中，不泄露名称、介绍或应对文案。
- 分状态：`empty` 显示「尚未收录任何敌人」；`ready` 左列已收录/未收录
  混合、右侧已收录条目展示预览与两段文案；缺图显示「图像资料暂缺」；
  `unavailable` 显示警告页且不绘制条目；长列表每页 10 条，支持 ↑↓、
  PgUp/PgDn、Home/End、滚轮与滚动条。

界面实现：`codex_ui.draw_codex_panel(...)` 返回 `back`、`rows`（可见目录
下标 -> Rect）；`codex_ui.draw_codex_intro(...)` 返回 `confirm` Rect。
这些只是查看页的区域数据，不是新的公共事件或存档字段。

## 6. 验证

```powershell
python tools/enemy_codex_test.py
python tools/run_all.py
```
