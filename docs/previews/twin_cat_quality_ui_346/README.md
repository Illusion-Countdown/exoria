# 极其猫战画质反馈与上下文坍缩安全区（#346）

纯表现，不改 `memory_run/battle/` 数值或判定；只读 `battle.twin_state`、`battle.crash_t`
与 `battle.quality()`。截图从真实 `twin_cat_demo` 战斗用 `BattleRenderer.draw()` 的
世界→HUD 顺序取得（2560×1440；1080p 为同一画布整体 0.75×）。截图脚本仅将 A 侧
状态字段置到下列显示值、关掉进场延迟，未替换任何绘制函数。

| 状态 / 看点 | 2K | 1080p |
|---|---|---|
| 画质污染叠加 2 层：`praise_penalty=44` → QUAL 56%；右上粉金脉冲框 + 粉色斜线标出被压掉的 56→100 段，顶栏 `画质污染 -44（剪 pro 链净化）` | [01_quality_pollution_44](01_quality_pollution_44.jpg) | [1080p](01_quality_pollution_44_1080p.jpg) |
| 上下文坍缩 · 圈外：`collapse_active` 的粉紫暗幕/斜线只压安全区外；金色脉冲边、向内三角、`进入安全区 / 剪 pro 链打断`，并向胖猫画流动引力虚线 | [02_collapse_outside_guide](02_collapse_outside_guide.jpg) | [1080p](02_collapse_outside_guide_1080p.jpg) |
| 上下文坍缩 · 圈内：安全区保持清晰、薄荷微光与薄荷/金呼吸边；不再显示催进圈提示，引力虚线不再出现 | [03_collapse_inside_safe](03_collapse_inside_safe.jpg) | [1080p](03_collapse_inside_safe_1080p.jpg) |
| 低画质亢奋：`praise_penalty=66` → QUAL 34%、`rage_tier=1`；双猫脚下同步紫红狂化圈，顶栏 `过拟合亢奋`，屏幕外缘粉紫扫描线暗角 | [04_low_quality_rage_tier1](04_low_quality_rage_tier1.jpg) | [1080p](04_low_quality_rage_tier1_1080p.jpg) |
| `crash_t >= 0.8s` 持续掉血：HP 与 QUAL 的段条同步红闪（同相位同色）+ 红紫外缘暗角 | [05_render_crash_red_flash](05_render_crash_red_flash.jpg) | [1080p](05_render_crash_red_flash_1080p.jpg) |
| 防侵蚀：`quality_immune_t=2.7s` 且无污染 → QUAL 薄荷框（非红粉警报），顶栏薄荷绿 `画质净化 2.7s` | [06_quality_immune_mint](06_quality_immune_mint.jpg) | [1080p](06_quality_immune_mint_1080p.jpg) |

## 实现落点

- `memory_run/ui/twin_cat_art.py`
  - `hud_status_parts(st)`：顶栏右侧按真实 `praise_penalty` / `quality_immune_t` / `rage_tier` 生成动态徽标（污染粉、净化薄荷绿、亢奋红）；同步态状态文案补 `flash 护航 ×0.45`；不再用固定 `TWIN_PRAISE_PENALTY`。
  - `draw_quality_link()`：别处 `draw_top` 每帧调用，给 QUAL 段条外加粉金脉冲框（防侵蚀时薄荷）、按 `q → min(100,q+praise_penalty)` 在污染失落段画粉色斜线。
  - `draw_screen_fx()`：`render_hud.draw_ui` 在 HUD 之前调用；`collapse_active` 时用独立 alpha 层画安全区外暗幕+斜线并挖空圈内、圈内薄荷微光、呼吸边；圈外金色外扩脉冲/四向三角/提示；`pull_active` 时玩家→胖猫的 3 条相位流动虚线；`quality < 50` 或 `crash_t >= 0.8` 时外缘扫描线暗角（中心像素不变）。另有 `_draw_rage_floor()` 在 `draw_world` 的双猫脚下画两层紫红圈。
  - `draw_crash_bar_fx()` 给 HP/QUAL 条加同相红闪框。
- `memory_run/ui/render_hud.py`：`draw_top` 读取 `crash_t`，HP/QUAL 共用同一脉动红颜色；循环后调 `draw_quality_link` 与 `draw_crash_bar_fx`；`draw_ui` 最先调 `draw_screen_fx`（HUD 随后画，保持可读）。
- 新 `tools/twin_cat_quality_ui_test.py` 注册进 `run_all.py`；未新增字图/音频/素材资源，不改事件、存档、键位或战斗字段。

## 回归

```powershell
python tools\twin_cat_ui_test.py             # TWIN CAT UI OK
python tools\twin_cat_quality_ui_test.py     # TWIN CAT QUALITY UI OK
python tools\run_all.py                      # ALL TESTS OK（78 个脚本）
```

新测试覆盖：动态徽标全部文本与颜色、真实 `hud_texts` 捕获、QUAL 污染段斜线范围、HP/QUAL 红闪同色且随时间相位变化、rage_tier 1/2 狂化圈、边缘暗角不污染中心、高画质无暗角、collapse 内/外提示与暗幕、`pull_active` 画面差异且不改战斗状态、非 collapse 不抢画。
