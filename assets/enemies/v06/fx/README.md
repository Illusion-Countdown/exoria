# 运行时层敌人特效 · #205

给 [#213](https://github.com/Illusion-Countdown/RE-AI/issues/213) 的接入说明。沿用 [common.png](../common.png)、[elite.png](../elite.png) 和 [rects.json](../rects.json)，取图索引从 0 起。普通怪依次取 0–3，预警各加 4。精英依次取 0–2、3–5、6–8。主体按取图框中心对齐，长边匹配实际直径 2r。

## 取帧

[fx.json](fx.json) 的 clips 以文件名去掉 .png 为键，路径相对本目录。16 张单行 RGBA 图集，共 117 帧。每帧的 rect 为原图左、上、宽、高，pivot 为帧内坐标。先裁帧，按 width2k 等比缩放，再绕缩放后的 pivot 转向。原图朝右，普通透明混合。2K 逻辑画布整体输出到 1080p 时只缩放一次。宽度是建议显示值，不影响判定。

用战斗毫秒取 floor(已过时间 × 帧数 / durationMs)。单次播放到期移除。仅冲撞气浪和眩晕循环，离开状态立即停。trigger 描述现有触发条件，不能当作新的事件名。记录状态变化，避免每帧重启。按引用线、尾迹、主体、瞬时特效、标记的顺序绘制。

## 四种普通怪

| 对象 | 贴图 ID | 接入 |
|---|---|---|
| RUNNER | runner_dash | dash_windup 切预警。dash_t 开始时按速度方向画在身后，pivot 对准本体中心。 |
| BRUTE | brute_charge / brute_stun | charge_windup 切预警。charge_t 期间气浪锚点沿速度向前偏移 0.31r，放在主体下方。只在 charge_stun 为正时于头顶显示金星。 |
| MARKSMAN | marksman_beam / marksman_end | aim_t 期间指向已保存的 aim_x/y。收到该敌人的 BATTLE_ENEMY_SHOT 后，光束横向比例取线段距离除以 352，纵向比例取 0.5。起点和 endPivot 对准两端。零长度跳过。灼痕留在瞄准点，不代表打中玩家。超出 ws(900) 不画有效命中。 |
| SHORT | short_blast | fuse 非空切预警。BATTLE_NODE_KILLED 的 source 为 suicide 才在死亡坐标放电。提前击破走普通碎片。 |

## 三种精英

| 对象 | 贴图 ID | 接入 |
|---|---|---|
| SPLITTER | splitter_break | 按 split_gen 切图。仅 0、1 代死亡时散开两瓣，末代走普通碎片。BATTLE_EXPLODE 只沿实际 radius 画范围反馈，避免重复爆裂。残骸跟随 split_debris。 |
| GATE | gate_unlock | 图集索引为 5 减 gate_lock_count。锁数下降时在消失的锁上播放。默认右锁先碎，后碎左锁，两锁同掉播两处。锁位置约为中心横向 ±0.16 倍直径、向下 0.13 倍直径。若有左右边绑定，单锁帧按剩余侧镜像。 |
| LOH | loh_pin / loh_heavy / loh_burst | pinned 铆钉常驻，能识别被拒的剪线目标时才闪铆钉。无可靠目标则略过。按 loh_mode 选择重弹或弹幕预警，前摇分别 0.7、0.9 秒。发射瞬间保存模式，不能等到下一帧再读清空后的值。重弹按实际方向旋转。弹幕按出手时战斗秒数 × 0.15 弧度顺时针旋转，18 个方向跳过 0、6、12。贴图只画出膛瞬间。 |

## 共用与扩展

- enemy_shot 用于分裂体、双锁门及基础怪的常规发弹。一次齐射只闪一次。狙击和大对象使用各自专属效果。
- enemy_break 用于普通击破，宽度可按主体直径的 1.6 倍调整。分裂、自爆、GC 分开处理，已播放专属效果就跳过。
- 另附基础怪可选效果。CYCLER 在 BATTLE_CYCLER_LINK 的 node、other 两端各放一次 cycler_link。ALLOCATOR 生成碎片、SENTINEL 增援按 BATTLE_MINION_SPAWN、BATTLE_REINFORCEMENT 的 x、y 放 spawn_in。WARD 按 BATTLE_WARD 的 target 放 ward_shield，宽度随目标直径调整。三组扩展不阻塞七种敌人接入。

## 保留实时绘制的内容

- 虚线、双轨、准星、引信、范围圈随目标、半径和剩余时间变化，固定图片容易指错方向或范围。
- 飞行中的弹体、弹幕缺口和引用边由战斗数据决定。GEN、LOCK、PINNED 及持续护盾由 UI 显示，避免特效消退时丢失状态。
- 受击沿主体透明轮廓短暂提亮，GC 碎块朝实际断点吸回。二者复用原图与现有绘制，不另交一套固定朝向图片。
- 发射或击破若已有通用闪光，按对象选一套播放，避免两次闪屏。未修改战斗事件、数值或 UI。
