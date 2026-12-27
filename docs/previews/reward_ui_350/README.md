# 第一层奖励房：模板文案、效果中文与自选目标 UI（#350）

在最新 main 上接入 A 的 `memory_run/run/reward_targets.py::prepare/commit`（#351/#359 已合入），
把 D 在已关闭草稿 PR #353 里的奖励画廊/选择器设计重接到最终接口。规则、数值和随机池不改；
UI 只调用 `prepare` 拿确定性候选并交给玩家选，最后由 `commit` 一次原子结算。

## 玩家看到的流程

1. **奖励房初始页**：显示当前奖励模板的 `title` 与完整 `text`，按 `pick` 展示 N 张奖励卡、已选/需选数量。
   每张卡片写实际收益，包括 21 类效果的新中文说明（`memory_cells / work_cap / work_regen_pct / write_power /
   write_damage_pct / backpack_capacity / card_draft / card_work_discount / grant_set_piece /
   uninstall_random_plugin / upgrade_card / rewind / jump` 等）。`背包容量` 现在写「存储扩容 N 格（每 2 格 +1 手牌上限）」。
2. **选奖励**：数字键 1–5 / 小键盘或鼠标点击，Enter 确认，Esc 在可返回时返回；选中可再点一次取消。
3. **自选目标**：若选中的选项含 `card_draft`、`card_work_discount`、无固定 key 的 `upgrade_card`、
   `grant_set_piece`、`uninstall_random_plugin`，按 Enter 后不结算，先调 `reward_targets.prepare(run, session)`
   显示候选目标。每个 group 逐步选择所需数量：卡牌/同名实例/插件都有名称与效果行，超过 5 个候选用 ← → 翻页。
   Esc 从第 1 步返回奖励选项卡，从后续步回上一组；`prepare` 与返回都不推进 `run.rng`、不改 `run`。
4. **核对与提交**：全部 group 选完后显示「确认本次补给」核对表（含非目标附带收益），再按 Enter 才调用
   `reward_targets.commit(run, session, plan, picks)`；成功进入反馈页并可继续，失败保留提示；stale
   会丢弃计划让玩家重新选。选牌/选插件/升级目标的结果就是玩家在该步选中的稳定 id（同名 CUT 用 `uid:` 区分）。

## 实现落点

- 新增 `memory_run/ui/reward_gallery.py`：全屏奖励房（奖励模板文案、卡片、选择/目标/核对/反馈）。
- 新增 `memory_run/ui/reward_picker.py`：`Picker`（计划、步、页、已选）、`advance()` 与 `handle()`；
  用最终 `reward_targets.prepare/commit`；没有自选目标的纯数值奖励仍走原结算器。
- `memory_run/ui/runtime_rooms.py`：奖励分支交给 `reward_gallery.draw`；补全效果中文并转义 `work`/`WRITE` 日志。
- `memory_run/ui/app.py`：奖励选择阶段输入交给 `reward_picker.handle`（其余事件/旧事件流程不变）。
- 新 `tools/reward_ui_350_test.py` 注册 `run_all.py`。不改 `memory_run/battle/`、奖励池、规则原子结算逻辑。

## 2K / 1080p 预览

全部从 `App(state="runtime_room").draw()` 的真实奖励房路径取得（2560×1440）；1080p 为同一画布整体 0.75×。

| 场景 | 2K | 1080p |
|---|---|---|
| 初始奖励房：模板 `text` + 4 选 2；卡片含新效果中文 | [01_reward_hub_template_text](01_reward_hub_template_text.jpg) | [1080p](01_reward_hub_template_text_1080p.jpg) |
| 插件/减费类选项：写入伤害、套装组件、自选卸插件等中文 | [02_reward_hub_plugin_effects](02_reward_hub_plugin_effects.jpg) | [1080p](02_reward_hub_plugin_effects_1080p.jpg) |
| 自选升级牌目标：`reward_final_throne@3` → card_draft（3 选 1，++） | [03_target_upgraded_card_draft](03_target_upgraded_card_draft.jpg) | [1080p](03_target_upgraded_card_draft_1080p.jpg) |
| 双卡永久减费：目标步 2，已选 2/2，同名牌以 #1/#2 区分 | [04_target_card_discount_selected](04_target_card_discount_selected.jpg) | [1080p](04_target_card_discount_selected_1080p.jpg) |
| 稀有牌 5 选 2：`reward_sky_vault@3` 真实 `card_draft` 候选 5 张 | [05_target_rare_draft_5_choose_2](05_target_rare_draft_5_choose_2.jpg) | [1080p](05_target_rare_draft_5_choose_2_1080p.jpg) |
| 自选套装组件：`grant_set_piece` 3 个组件 | [06_target_plugin_component](06_target_plugin_component.jpg) | [1080p](06_target_plugin_component_1080p.jpg) |
| 自选卸下已装插件：真实 2 枚已装插件 | [07_target_uninstall_installed_plugin](07_target_uninstall_installed_plugin.jpg) | [1080p](07_target_uninstall_installed_plugin_1080p.jpg) |
| 自选已有牌升 ++：`reward_heaven_forge@2` 真实 upgrade_card；同名 CUT #1/#2 | [08_target_upgrade_existing_card](08_target_upgrade_existing_card.jpg) | [1080p](08_target_upgrade_existing_card_1080p.jpg) |
| 提交前「确认本次补给」核对表（目标结果逐项列出） | [09_confirm_receipt](09_confirm_receipt.jpg) | [1080p](09_confirm_receipt_1080p.jpg) |
| `commit` 成功后的真实反馈页：精确写入选中的 ++ 牌与减费牌 | [10_reward_feedback](10_reward_feedback.jpg) | [1080p](10_reward_feedback_1080p.jpg) |

截图只固定 `App.run`、`App.runtime_session` 与状态机到对应步；画面由 App 的 `draw_runtime_room` 走真实路径。

## 回归

```powershell
python tools\event_runtime_test.py       # EVENT RUNTIME OK（旧事件/奖励 UI 回归）
python tools\reward_targets_test.py      # REWARD TARGETS OK（A 接口）
python tools\first_layer_rewards_test.py # FIRST LAYER REWARDS OK
python tools\reward_ui_350_test.py       # REWARD UI 350 OK
python tools\run_all.py                  # ALL TESTS OK（84 个脚本）
```

`reward_ui_350_test.py` 覆盖：21 类收益效果都有可读中文；20 个已解析奖励变体都可由新画廊绘制；模板 `text` 上屏；
五类目标（card_draft / card_work_discount / upgrade_card / grant_set_piece / uninstall_random_plugin）
都能经 prepare 打开、经 `Picker` 选择并按组回传、经 commit 结算；真实 App 鼠标/Enter/Esc 路径、核对页、
反馈页、选择前不改变 `run` 与 RNG、同名卡按 uid 精确命中、分页字段。
