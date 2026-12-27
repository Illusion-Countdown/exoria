# 正式入口改版：自机档案 / 主线简报 / 情报条（2026-12-26）

正式入口去掉地图路线预览，画面重新分配为：左侧「主线剧情 + 种子/出发」，右侧大幅自机档案（立绘 + 该角色的真实战斗特性），最下方一条随机轮播的「现在可以公布的情报」。全部 2K 图为 2560×1440 全画布截图；1080p 为同一张 2K 画布整体 0.75×，不重排 UI。种子 `#424242`。

| 场景 | 2K | 1080p |
|---|---|---|
| 改前（main c478 / #330）：右侧还是大块 `ROUTE // 第一层路线` 预览 | [00_before_main_entry_map_preview](00_before_main_entry_map_preview.jpg) | [1080p](00_before_main_entry_map_preview_1080p.jpg) |
| 改后 · 自机 DeepSeek（`深度思考 / 小蓝鲸同行`） | [01_deepseek_entry](01_deepseek_entry.jpg) | [1080p](01_deepseek_entry_1080p.jpg) |
| 改后 · 自机 Claude（`未完待续 / 续写副本`） | [02_claude_entry](02_claude_entry.jpg) | [1080p](02_claude_entry_1080p.jpg) |
| 有存档：`继续上次远征` 按钮出现，主线/自机/情报和出发按钮仍不重叠 | [03_claude_entry_with_save](03_claude_entry_with_save.jpg) | [1080p](03_claude_entry_with_save_1080p.jpg) |
| 情报轮播第 2 槽（t=9s）：文案、`INTEL 02 / 16` 自动切换 | [04_deepseek_intel_step2](04_deepseek_intel_step2.jpg) | [1080p](04_deepseek_intel_step2_1080p.jpg) |

## 改动

- **不再预览地图**：`memory_run/ui/entry.py` 删掉 `_draw_route` / `_draw_route_v2` 与 `map_layouts` 接线，正式入口不再画路线、节点或图例。rebase 到最新 main 后仍按 seed 调用 `expanded_maps.generate_default(seed, "runtime")` 生成 30 节点 `entry_layer`（情报条同步改为 30 个提交节点），`start_formal_run()` 仍用同一份数据进入正式地图；`entry_test.py` / `map_variants_test.py` 回归继续通过。`layer` 参数保留给 App / 旧调用兼容，但本页视觉不再依赖它。
- **左侧主线简报**：标题改为「正式远征 / 第一层 · 运行时层」，顶栏保留「法则：无人引用即消失。」；新增 `主线剧情 // 本局简报` 面板，三段正文覆盖这台机器正在换班、AI 娘从运行时层 c00 出发（穿过事件/商店/战斗与层守卫，再进入应用 / 运行时混合层，直到最终审核「梁文峰」）、全量回收之前要让某个东西仍引用你（3 次 REF 回滚）。原「本局目标」小卡片并入主线，不再重复。三条正文按语义手工换行（不拆词），2K/1080p 都读得顺。
- **右侧自机档案**：取代地图与旧的小自机条，占满右半屏。立绘从旧 333px 放大到约 520px 高；名字随所选 AI 娘变色，台词、`战斗特性 // KIT`、名称/英文/标签、两条编号说明和底部 `通用配置 // LOADOUT`（HP 106 · 移速 268 · 工作回复 4/s · 默认牌组 CUT / SWEEP / ECC）分别在两块安全区域。DeepSeek 写「深度思考」：小蓝鲸 5 秒充能、自动冲撞 24 点非致命伤害（至少留 1 HP）、击倒/GC 充能 −1 秒（每敌一次，命中后重新充能）；Claude 写「未完待续」：3~4 步 P/C 连招、最后一张 C 位基础牌变成「续写」副本、按 Q 再打一次（不占手牌，仍耗工作内存）。未开放角色用 `GENERIC_KIT`，不伪造专属技能。
- **底部情报条**：`现在可以公布的情报:` 前缀 + 单行正文 + 右端 `INTEL nn / 16`。16 条只取当前剧情/操作事实；按进入时 `seed` 洗牌，由 App 的 `t` 每 8 秒切下一槽（洗牌一轮内每条都播到、不重复；没有状态字段或网络请求）。`intel_order(seed)` / `intel_for_time(t, seed)` 纯函数可复现。
- **只改入口表现**：改 `memory_run/ui/entry.py`、新 `tools/entry_intro_test.py`，并更新 `tools/entry_layout_test.py` 的旧地图/目标断言。不写规则、不碰战斗/关卡/地图生成，不新增数据字段或资源。

## 测试

```powershell
python tools\entry_layout_test.py   # ENTRY LAYOUT OK
python tools\entry_intro_test.py    # ENTRY INTRO OK
python tools\entry_test.py          # ENTRY OK
python tools\map_variants_test.py   # MAP VARIANTS OK
python tools\run_all.py             # ALL TESTS OK（78 个脚本）
```

`entry_intro_test.py` 覆盖：两自机文案随 girl_id 切换且包含真实机制关键词（DeepSeek 24 点非致命 / 充能；Claude P/C、续写、Q）、主线段落包含换班/运行时层/梁文峰/全量回收/REF、正式入口不再出现路线预览文本、16 条情报去重可复现/逐槽无重复/8 秒切换且实际输入到 UI 的文案与计数同步；`entry_layout_test.py` 覆盖无存档/有存档按钮不重叠、占位提示、layer=None 仍可画、没有旧 ROUTE 与旧目标卡。
