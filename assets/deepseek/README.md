# DeepSeek 的跟班 · 小蓝鲸

小蓝鲸在 DeepSeek 身边游动，用姿势告诉玩家「深度思考」有没有准备好。充能完毕后它会自动加速冲向最近敌人，造成不致命的伤害。规则和验收例子见[深度思考](深度思考.md)。

## 三种状态

| 序号 | 状态 | 表现 |
|---|---|---|
| 0 | think · 思考 | 跟随角色，上下轻浮。设计稿中连锁回收时翻身游回肩边 |
| 1 | ready · 就绪 | 亮起、翘尾，保留至有效追击 |
| 2 | chase · 追击 | 设计稿要求冲向目标，留下短水痕，回到角色身旁。界面预设追击显示 0.45 秒 |

whale.png 为 2172 × 724 的透明横图，每态一张静态贴图。每格 724 × 724，横坐标依次为 0、724、1448。帧内锚点 (362, 724) 在底边中央。按目标高度除以 724 缩放。frames.json 只含 whale 节点，不能直接覆盖项目完整取帧表。

## 接入核对

当前绘制位置在角色右侧，靠近右边界时换到左侧。角色死亡时隐藏。追击位移、翻身和水痕在设计中有描述，当前跟随绘制函数只在身旁切换贴图和上下浮动。没有额外的逐帧水痕素材。

战斗端发出 BATTLE_DEEPSEEK_READY 和 BATTLE_DEEPSEEK_STRIKE。命中位置取 x、y，伤害由战斗端结算，表现层不再扣血。

### 已复现的显示问题

主分支 8c441a5 中，battle/player.py 写入的 deepseek_last_strike 是含 target、x、y、damage、t 的字典。ui/deepseek_art.py 中的 whale_state 直接将整条记录转成浮点数，转换失败后跳过追击。没有显式状态覆盖时，在战斗时间 5.1 秒、就绪为假、追击发生在 5.0 秒的条件下，传数字返回 chase，传实际字典结构返回 think。

建议兼容字典的 t 和旧数字时间戳。补测追击开始、0.45 秒后恢复、连续触发及靠边时的朝向。以上为函数级复现，尚未改动游戏或进行实机验收。

> 修复进度：PR #199 已将 A 侧 `deepseek_last_strike` 统一为 float 战斗时间，并补齐 CORRODE/OVERDUE 追击；待合入。

## 相关任务

[角色 #33](https://github.com/Illusion-Countdown/RE-AI/issues/33) · [战斗 #181](https://github.com/Illusion-Countdown/RE-AI/issues/181) · [画面 #182](https://github.com/Illusion-Countdown/RE-AI/issues/182) · [战斗实现 #191](https://github.com/Illusion-Countdown/RE-AI/pull/191)

[实现与测试摘录](实现与测试摘录.md) 保留原文件名与行号。

## DeepSeek 角色素材（原 README）

[立绘](portrait.png) 沿用项目提供的素材。角色动作和[小蓝鲸](whale.png)为配套生成美术。鲸鱼从左到右为思考、就绪、追击，结算规则见[深度思考](深度思考.md)。

| 动作图集 | 排列 | 播放 |
|---|---|---|
| idle、front、back、side | 各 3×2 | 待机、正跑、背跑、侧跑循环，向右时镜像侧跑 |
| shoot、die | 各 2×2 | 出牌后恢复，倒地停在末帧 |
| hurt | 3×1 | 受击播放一次 |

[frames.json](frames.json) 记录 35 帧角色动作和 3 帧鲸鱼的取景框与锚点。侧跑帧宽不一，按 rect（左、上、宽、高）取图，按帧内 pivot 对齐。缩放比例为目标高度除以 referenceHeight，镜像时同步翻转锚点。
