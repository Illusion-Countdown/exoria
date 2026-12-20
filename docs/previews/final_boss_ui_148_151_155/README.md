# 最终 BOSS 三阶段 UI / 表现 / 音效（#148 / #151 / #155）

以下均为实际 `App` 战斗渲染路径的 2560×1440 画布截图（交互状态由真实
`final_state` / `final_state.warning` / `final_hazards` 驱动）。

- [P1 投影阶段 · 无债务](01_p1_projection_no_debt.jpg)
- [P1 清理回声 · 两普一精债务](02_p1_clear_echoes_debt.jpg)
- [P2 清扫 · 三条连接 / 护盾 / 增益标签](03_p2_links_shield.jpg)
- [P2 行扫描预警（锁定朝向扇面）](04_p2_row_scan_warning.jpg)
- [P2 寻址突袭预警（五发扇 + 玩家连接）](05_p2_address_rush.jpg)
- [P3 压缩 · 四标记分段血条与 30% 寄存段](06_p3_idle_all_marks.jpg)
- [P3 引用牵引预警（CUT 可断）](07_p3_reference_pull.jpg)
- [P3 边界检查预警（四边缺口）](08_p3_boundary_check.jpg)

结构：
- 顶部：阶段、连接数、护盾、CUT 冷却、P3 30% 寄存与四标记耐久。
- 世界：P1 休眠/投影可见性、标记 Buff / CUT 冷却、P3 分格血条 / 回填虚格 /
  已回收暗槽、技能预警几何（锥、线、扇、径向、召唤、牵引、保留区等）。
- 过渡：Mark → Sweep、Sweep → Compact 的中央横幅；P1 内部由
  `p1_state` 的阶段面板与倒计时呈现。
- 音效：`final_projection`、`final_marks`、`final_cursor`、`final_echo`、
  `final_echo_clear`、`final_phase_clear`、`final_phase`、`final_warn`、
  `final_stun`、`final_mark_down`、`final_weak`、`final_address`、`final_victory`。
