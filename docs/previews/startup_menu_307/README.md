# 启动词标与标题 / 暂停图鉴入口（#307）

按 #286 `design286` 稿补齐默认场景启动：暗色 EXORIA 词标（深蓝底 `#040C17`、
径向渐变、80px 极淡网格、`logo_wordmark.png`、青色星芒、两侧线路、`R U N T I M E　 /　 0 1`、
`内 存 远 征`、右下 `Enter　跳过 ›`）。启动**一次**，1.8 秒自动进标题。

## 截图

2K 为 2560×1440 全画布；1080p 为同一画布整体 0.75×。启动三张来自真实
非 headless 默认场景 `App`（SDL dummy，窗口缩放 0.25，不影响画布）的 `App.screen`；
04 是 `App.update()` 跨过 1.8 秒后的真实标题；05 是同一套标题栏图鉴入口在暂停
菜单第三行的既有布局（用空 CodexStore 的真实 L2-4 战斗）。

| 状态 | 2K | 1080p |
|---|---|---|
| 冷启动淡入：t=0.09s，整体 50% | [01_boot_fade_in](01_boot_fade_in.jpg) | [1080p](01_boot_fade_in_1080p.jpg) |
| 冷启动停留：t=0.65s，完整词标 + 跳过热区 | [02_boot_hold](02_boot_hold.jpg) | [1080p](02_boot_hold_1080p.jpg) |
| 冷启动淡出：t=1.75s，整体约 23% | [03_boot_fade_out](03_boot_fade_out.jpg) | [1080p](03_boot_fade_out_1080p.jpg) |
| 1.8s 自动进标题：固定图鉴热区 `(1410,24,258,70)`、双人、远门/电脑/帮助/自定义仍在 | [04_title_with_codex_after_boot](04_title_with_codex_after_boot.jpg) | [1080p](04_title_with_codex_after_boot_1080p.jpg) |
| 暂停菜单：顺序为继续、操作与规则、敌人图鉴、放弃本局；返回后仍暂停 | [05_pause_with_codex](05_pause_with_codex.jpg) | [1080p](05_pause_with_codex_1080p.jpg) |

## 接入

- 新 `memory_run/ui/startup_scene.py`：只用现有 `assets/menu/home/logo_wordmark.png`
  和程序绘制；`prepare()` 缓存静态画面，`alpha_at(t)` 为 0.18s 淡入 / 1.40s
  停留 / 0.22s 淡出，`draw(screen, boot_t)` 按整体 alpha 贴到画布。
- `app.py`：默认非 headless、场景标题（非 `REAI_TITLE_STYLE=terminal`）且新标题
  /词标素材存在时 `App` 初始 `state="boot"`；`update(dt)` 推进 `boot_t` 并自动切
  `title`（返回标题不重播）；`handle_event` 在启动状态只处理 Enter / 小键盘
  Enter / 空格 / Esc / 左键，切到 title 后**直接 return**，同一次输入不会再传到标题
  （所以不会开局、退出、选人）。无头、terminal、词标缺失时仍直接 title。
- `title_scene.py` 只补公开的 `new_assets_ready()` 供启动判断；现有双人、四项
  互动、H/Tab、P 隐藏、远门/电脑/Enter → `open_entry`、自定义、帮助、退出原样。
- **复用已合并的 #292**：#292 已加标题栏图鉴热区、标题隐藏时撤热区、共用只读
  面板、暂停第三行图鉴、返回来源、查阅冻结；本单不重复造面板、不写图鉴数据。
  准备页/存档分支沿用当前 `entry`、`start_formal_run` 与 `continue_formal_run`；
  #291 教学入口未在 main，按 #307 约定保留当前新局流程、不加第二个教学按钮。

## 回归

```powershell
python tools\startup_scene_test.py   # STARTUP SCENE OK
python tools\title_scene_test.py     # TITLE SCENE OK
python tools\enemy_codex_test.py     # ENEMY CODEX OK
python tools\entry_test.py           # ENTRY OK
python tools\run_all.py              # ALL TESTS OK（本分支 75 个脚本）
```

`startup_scene_test.py` 覆盖 1.8s 三段 alpha、真画字/星芒、开始与结束黑场、
默认 `App` 初始 boot + 自动上标题、回标题不重播、四种跳过输入不穿透（Enter 不
开 entry、Esc 不退出）、无关键不抢跑、跳过后的新 Enter 正常、headless /
terminal / 词标缺失回退、回退时仍保留图鉴入口。标题隐藏撤图鉴热区由
`title_scene_test.py` 的 P 隐藏 UI 覆盖；暂停第三行/返回/冻结和图鉴空/已收录/
缺图/长列表/首次收录/重复遭遇/读档重开由 `enemy_codex_test.py` 覆盖；存档分支
由 `entry_test.py` 覆盖。本分支不含并行 #332 的图集（05 中仍是广告组占位）。
