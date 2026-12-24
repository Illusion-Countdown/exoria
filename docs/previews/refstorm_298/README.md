# REFSTORM 正式素材接入（#298 / #240）

使用真实关卡 `rt_08_refstorm` 的 `Battle`，经 `create_battle` 与完整
`BattleRenderer.draw` 输出。每张状态同时保留 `2560×1440`（2K 原生）
与 `1920×1080`（应用同款 0.75 最近邻缩放）两版。截图前已让关卡开场
横幅与裁剪特效自然结束，不改变战斗规则或数值。

| 状态 | 2K | 1080p | 验证点 |
|---|---|---|---|
| 开局常态 3/4 | [2K](01_initial_2k.jpg) | [1080p](01_initial_1080p.jpg) | 双炮 `REFSTORM`、两枚引用锚；局部血条/名字按 128 / 134 布局 |
| 补锚预警 | [2K](02_anchor_warning_2k.jpg) | [1080p](02_anchor_warning_1080p.jpg) | 青色虚环；左上倒计时；预警时隐藏重复局部血条与名字 |
| 补锚成功 4/4 | [2K](03_anchor_spawned_2k.jpg) | [1080p](03_anchor_spawned_1080p.jpg) | 由真实 `update_refstorm` 补出第四层与新锚，层数 HUD 同步 |
| 满层引用风暴预警 | [2K](04_storm_warning_2k.jpg) | [1080p](04_storm_warning_1080p.jpg) | 四层引用但仍是常态 `REFSTORM`（层数与二阶段独立，四炮只属于二阶段）；放射箭头与右侧 SAFE GAP 缺口，无外贴重复方向符 |
| 剪断打断 / 降层 | [2K](05_storm_interrupted_2k.jpg) | [1080p](05_storm_interrupted_1080p.jpg) | 剪一条引用锚边后 3/4：满层风暴与 SAFE GAP 立即撤掉，改为补锚预警 |
| 二阶段双发 | [2K](06_phase2_dual_shot_2k.jpg) | [1080p](06_phase2_dual_shot_1080p.jpg) | HP≤50% 后由真实 `update_refstorm` 切 `REFSTORM_p2`；HUD「二阶段」与两发指针弹同时出现 |
| 溢出中断 / 暴露 | [2K](07_exposed_2k.jpg) | [1080p](07_exposed_1080p.jpg) | 四层归零 → `REFSTORM_open`；暴露环、中断文案、倍率与剩余 2.4s；无残留锚 |
| 暴露后重建 | [2K](08_rebuilt_phase2_2k.jpg) | [1080p](08_rebuilt_phase2_1080p.jpg) | 4s 到期重建为 ROOT + 1 锚（2/4）；仍保持二阶段本体，不错误回到一阶段 |
| 击杀清场 | [2K](09_cleared_2k.jpg) | [1080p](09_cleared_1080p.jpg) | 真实 `kill_node` 后 BOSS 与锚均撤下，不残留血条、倒计时或预警 |

说明：D 交接中可选的 `layers_N` 图标未使用，继续采用已通过测试的四段
引用层数读条；`spawn_hint` 因没有来自 A 的可靠下一落点字段而省略；
`danger` / `gap` 也不重复贴，因为现有预警已经根据 `gap_angle` 画出射线
与缺口。缺图回退在 `tools/refstorm_ui_test.py` 中单独验证。

测试：`python tools/refstorm_test.py`、`python tools/refstorm_ui_test.py`、
`python tools/run_all.py`。
