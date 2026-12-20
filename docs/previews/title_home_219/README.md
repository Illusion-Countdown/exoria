# EXORIA 双人沙发标题场景 · B 接入实机截图（#219）

素材与坐标说明见 `assets/menu/home/README.md`，原始交互预览见
`assets/menu/home/preview.html`。本目录是 B 按 #265 交付接入并复核后的运行截图。

- [2K 空闲 · DeepSeek](01_idle_deepseek_2k.jpg)
- [2K 选中 Claude](02_selected_claude_2k.jpg)
- [2K H 互动提示](03_hints_2k.jpg)
- [2K 电脑 / 地牌悬停](04_hover_formal_2k.jpg)
- [1080p 空闲](05_idle_deepseek_1080p.jpg)
- [2K P 隐藏界面](06_clean_ui_2k.jpg)
- [短录屏：点 Claude → 纸船移动 → 进入远征准备页](07_select_and_entry.gif)

截图与 GIF 由标题场景真实运行代码离屏渲染；2K 为 2560×1440 逻辑画布，1080p 按
应用的 0.75 等比缩放输出。人物与沙发为 D 的 `sofa_pair.png`，小蓝鲸复用
`assets/deepseek/whale.png` 中间一帧，四组小互动为程序叠加。`logo_wordmark.png`
由 D 的 `preview.html` 内联 EXORIA SVG 词标转成透明位图，星芒仍按当前角色色绘制。
