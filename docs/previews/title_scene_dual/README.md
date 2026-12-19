# 标题场景双人占位预览（#219）

本目录是 B 在现有双人标题场景程序上生成的 2K 预览，供 D 在精绘房间图层前确认构图与接口。房间图层仍是 `assets/menu/title_room_back.png` / `title_room_front.png` 的占位版。

- `01_dual_deepseek.png`：DeepSeek 选中。
- `02_dual_claude.png`：Claude 选中。
- `05_hover_computer.png`：悬停电脑入口。
- `07_interface_sheet.png`：人物锚点、目标高度、脚底/桌沿遮挡线、五处点击区、标签落点、电脑屏幕四角、杯口、灯芯、窗光与视差层级标注。

人物、鲸鱼、桌面与房间在运行时分层绘制：房间背景 → 人物/小蓝鲸 → 前景桌面 → 悬停标签。当前两位角色复用现有静态立绘（`assets/claude/portrait.png` / `assets/deepseek/portrait.png`），悬停光、选中标记、小蓝鲸回应和电脑屏幕名字均由程序叠加。
