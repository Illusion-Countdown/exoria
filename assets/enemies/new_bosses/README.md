# 第二层双 Boss 与浮游缓存卫星 · #371

[2560×1440 预览](preview/1440p.png) · [1920×1080 预览](preview/1080p.png) · [帧表](manifest.json)

9 张单帧透明 PNG。两张 portrait 供出场与图鉴使用，保持原比例。战斗帧的 pivot 是从左上角起算的归一化中心。按 max_edge_2k 等比缩放长边，使用 2K 逻辑画布时仅在最终输出到 1080p 时统一缩放一次。预览模拟硬链、弹幕、卫星连线、暖色描边和易伤环，这些提示不烘焙到角色图内。

| kind | 状态优先级 | 2K 显示长边 | 原碰撞半径 |
| --- | --- | --- | --- |
| CAPTCHA_BOSS | exposed 金绿亮核 > cast 红橙扫描 > idle 蓝色九宫格 | 184 | ws(38) |
| GROK_BOSS | overheat 过热跪地 > dash 斜斩 > idle 挑衅 | 184，斜斩 210 | ws(36) |
| GROK_CACHE | idle，连线由游戏绘制 | 48 | ws(18) |

- 验证码主宰读取 captcha_state.exposed_t，暴露优先。常规点射建议在未眩晕且 0 < atk_t ≤ 0.35 时显示 cast。
- Grok 读取 grok_state.overheat_t，过热优先。dash_phase 为 windup 或 dash 时使用斜斩图，原图向左，目标在右时水平镜像。斧刃及尾迹不扩展判定。
- 接入时保留原有进度、预警和可剪提示，按外观避让血条与状态环。缺图时保留原程序化占位。此目录只交付美术资源，不改变战斗逻辑。
- 图像为本项目按 #371 需求用生成式绘图工具制作，预览由 pygame 离屏绘制。
