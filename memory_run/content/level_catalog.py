# -*- coding: utf-8 -*-
"""正式/历史试玩关卡清单与地图 Boss 路由的唯一常量来源。

本模块只含静态常量，不 import battle / ui / run，供内容层、App 与地图预览共用。
"""

# #312：第一层终点守卫 → 双子守卫「！？极其猫？！」正式关卡。
TWIN_CAT_GUARDIAN_CODE = "twin_cat_guardian"
TWIN_CAT_BOSS_ID = "twin_cat"

# 第二层最终守卫继续使用原 boss id，保持既有第二层梁文峰路由不变。
FINAL_BOSS_CODE = "rt_07"
FINAL_BOSS_ID = "runtime_layer_boss"

# #333：历史应用层试玩关只保留在自定义关卡列表；不进入任何正式地图池。
LEGACY_APP_PLAYTEST_LEVEL_CODES = (
    "rt_08_app_popup_ad",
    "rt_09_app_login_verify",
)
# 正式入口实际接入弹窗广告组的两场第二层关卡。
FORMAL_POPUP_LEVEL_CODES = ("l2_04_c8u", "l2_06_c10u")

# 第二层两个全新专属区段 Boss（九宫门禁 · 验证码主宰 & 毒舌刺头 · Grok）
CAPTCHA_BOSS_ID = "captcha_vault"
CAPTCHA_BOSS_CODE = "l2_boss_captcha"
GROK_BOSS_ID = "grok_rival"
GROK_BOSS_CODE = "l2_boss_grok"

# 地图 commit.boss → 本地关卡 code；未知 boss id 回退 GC_CORE 的 custom_01。
BOSS_LEVEL_CODES = {
    "gc_core": "custom_01",
    "refstorm": "rt_08_refstorm",
    CAPTCHA_BOSS_ID: CAPTCHA_BOSS_CODE,
    GROK_BOSS_ID: GROK_BOSS_CODE,
    TWIN_CAT_BOSS_ID: TWIN_CAT_GUARDIAN_CODE,
    FINAL_BOSS_ID: FINAL_BOSS_CODE,
}
BOSS_FALLBACK_LEVEL = "custom_01"
