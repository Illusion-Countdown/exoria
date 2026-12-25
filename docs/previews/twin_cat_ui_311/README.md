# 双子守卫「！？极其猫？！」正式战斗表现（#311）

以下均为 `memory_run/ui/render_core.BattleRenderer` 的 2560×1440 全画布截图，直接读取真实 `TwinBossState`、节点、功能边和弹体。状态由 `twin_cat_demo` 的实际逻辑/转移构成；测试里为避免通用战斗钟未推进而留下的旧闪光、飘字和旧提示，只在取证时清掉了瞬态 `fx`。每个状态同时有 1080p（2K 画布整体 0.75×，不重排 UI）版本。

| 阶段 | 2K | 1080p |
|---|---|---|
| 协同态 / 开场 | [01_synced_opening](01_synced_opening.jpg) | [1080p](01_synced_opening_1080p.jpg) |
| 单断 · flash 幻觉 | [02_single_break_flash](02_single_break_flash.jpg) | [1080p](02_single_break_flash_1080p.jpg) |
| 单断 · pro 断思 | [03_single_break_pro](03_single_break_pro.jpg) | [1080p](03_single_break_pro_1080p.jpg) |
| 双断 · 易伤/僵直 | [04_split](04_split.jpg) | [1080p](04_split_1080p.jpg) |
| 重铸 1.5s | [05_rebuilding_link](05_rebuilding_link.jpg) | [1080p](05_rebuilding_link_1080p.jpg) |
| 倒地 · 内存回卷 | [06_downed_rewind](06_downed_rewind.jpg) | [1080p](06_downed_rewind_1080p.jpg) |
| 构建圆环 · 分叉预告 | [07_build](07_build.jpg) | [1080p](07_build_1080p.jpg) |
| 剪重构连线 · −3s/重连 | [08_build_cut_relink](08_build_cut_relink.jpg) | [1080p](08_build_cut_relink_1080p.jpg) |
| flash 脱圈 · 构建暂停 | [09_build_paused](09_build_paused.jpg) | [1080p](09_build_paused_1080p.jpg) |
| 第一次复活短闪 + 台词 | [10_revive_flash](10_revive_flash.jpg) | [1080p](10_revive_flash_1080p.jpg) |
| 复活后 65% 损毁区 + 护盾 | [11_revived_shield](11_revived_shield.jpg) | [1080p](11_revived_shield_1080p.jpg) |
| 多模态推演 · THINKING | [12_synergy_thinking](12_synergy_thinking.jpg) | [1080p](12_synergy_thinking_1080p.jpg) |
| 多模态推演 · 落地扑击 | [13_synergy_after](13_synergy_after.jpg) | [1080p](13_synergy_after_1080p.jpg) |
| flash 快反冲刺预警 | [14_flash_dash](14_flash_dash.jpg) | [1080p](14_flash_dash_1080p.jpg) |
| flash 闪现扑击预警 | [15_flash_pounce](15_flash_pounce.jpg) | [1080p](15_flash_pounce_1080p.jpg) |
| flash 急躁爪击预警 | [16_flash_slash](16_flash_slash.jpg) | [1080p](16_flash_slash_1080p.jpg) |
| pro 思考护身环预警/缺口 | [17_pro_ring](17_pro_ring.jpg) | [1080p](17_pro_ring_1080p.jpg) |
| 环形弹实际缺口 | [18_pro_ring_shot](18_pro_ring_shot.jpg) | [1080p](18_pro_ring_shot_1080p.jpg) |
| pro 极其赞美 · 粉金扇形 | [19_pro_praise](19_pro_praise.jpg) | [1080p](19_pro_praise_1080p.jpg) |
| 扇弹实际弹体 | [20_pro_fan_shot](20_pro_fan_shot.jpg) | [1080p](20_pro_fan_shot_1080p.jpg) |
| 完整击杀 / 对话重置 | [21_complete_kill](21_complete_kill.jpg) | [1080p](21_complete_kill_1080p.jpg) |
| pro 赞美台词气泡 | [22_praise_dialogue](22_praise_dialogue.jpg) | [1080p](22_praise_dialogue_1080p.jpg) |

## 实现对照

- **顶栏双血条**：`draw_hud` / `_draw_hp_slot`，固定按初始 280 刻度画两条独立当前 HP；1/2 次复活后的 35% / 60% 区用灰斜线、断裂边和压暗留作永久损毁区。协同 ×0.75、双断易伤 ×1.35、共享复活 2/2，以及临时护盾的独立亮描边均直接读 `TwinBossState` / `Node.data`。护盾不会覆盖损毁区。
- **内存分叉预告**：`_fork_preview` / 血条上的虚线刻度，按 `base_max_hp * TWIN_REVIVE_SCALES[next]`、`max(45%, pre_hp × 60%)` 与 `min(45, overcap)` 读取下一档上限、倒地者复活 HP、存活者裁切 HP 与护盾。只用于显示，不写回。
- **ROUTER ✦**：正式 `TWIN_SYNC` / `split` / `relink` 图集帧；`twin_link` 走上层的功能边绘制（flash 青粉、pro 紫金），断侧保留淡虚线 + 断口 X。单断用星外弧显示 6.0s 重连；双断切碎星，猫身外圈为 3.0/2.5/2.0s 僵直环；重铸读 `link_rebuild_t/1.5s`。
- **构建/复活**：`_draw_downed_ground` 画实际 220 半径圆环与剩余进度，`rebuild_paused` 时换琥珀并加 260 脱圈虚线；`rebuild_relink_t` 出现「重连」计数，重构连线被剪仍显示实际 `rebuild_cuts_used`。`_draw_revive_fx` 是第一次复活完成的短闪。
- **招式**：flash 冲刺条/落点圆/爪扇、pro 思考环（按 A 的 `b.time * 0.25` 开火相位标两个薄荷色缺口）、极其赞美粉金渐变扇、多模态推演双扫描线与落地圆都由真实 `flash_action_* / pro_action_* / synergy_*` 字段推得；没有可靠数据时不伪造额外落点。`draw_bullet_overlay` 只给 A 已生成的真实弹体换清晰轮廓（金扇弹、紫环弹、粉金赞美波）。
- **台词**：`_observe` 仅对状态切换触发：开场、双断、构建开始、第一次复活、完整击杀，以及两句轮换的极其赞美；不使用随机，不刷屏。开场在战斗 intro 后才出现，避免被 intro 画面盖住或误播。
- **完整击杀**：`active` 从真到假触发 2 秒碎星扩散与「对话已重置」横幅，然后让位现有 ROOM CLEARED / 结算。
- **素材与回退**：`assets/enemies/v09/twin_cat` 采用 D #313 已交接的图集与 `frames.json`（原交付 commit c3e7938；`flash.png` 210×210、`pro.png` 218×218、atlas 帧按 rect/pivot/size2k 裁切）。缺文件、缺帧或加载失败时，两猫/星标回退到原有程序化占位；测试会临时把素材目录指向不存在路径走一遍回退。

## 测试

```powershell
python tools/twin_cat_ui_test.py
python tools/twin_cat_boss_test.py
python tools/run_all.py
```

`twin_cat_ui_test.py` 覆盖：图集清单/回退；初始双血条；单断两侧与双断/重铸；倒地→回卷→构建→剪退→重连→复活→护盾全链；脱圈暂停；分叉预告数值；协同技与 flash 三招/思考环/赞美扇；实际弹体 overlay；台词单次触发与两句轮换；`BattleRenderer` 集成及 1080p 整幅缩放。
