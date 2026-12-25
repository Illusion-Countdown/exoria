# 双子守卫正式图集来源

- 交付单：#313（D / mikusukia）
- 交付提交：`c3e7938dc803b8dee35257af19e9ecf9556af9fb`（PR #316 的仅素材稿）
- 目录：`assets/enemies/v09/twin_cat`
- `flash.png`：210×210，pivot (107,103)
- `pro.png`：218×218，pivot (99,111)
- `atlas.png` + `frames.json`：`TWIN_SYNC` / `split` / `relink` 及状态、技能、弹体图标帧

#311 的 UI 读取这些文件，不修改图集内容、不改变碰撞半径。缺少图集或帧时回退到 `memory_run/ui/twin_cat_art.py` 的程序化造型。
