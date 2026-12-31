# -*- coding: utf-8 -*-
from memory_run.const import CYAN, AMBER, GREEN, BLUE

# ---------------------------------------------------------------- AI 娘
# 玩家操控的是 AI 娘本人；每名角色拥有独立的初始战斗面板（ATK / 暴击率 / 暴伤），
# 保持共享基础 HP / 移速 / 工作回充以兼容既有基础规则。
GIRL_BASE_STATS = {
    "hp": 80, "speed": 268, "regen": 9.0,
    "atk": 18.0, "crit_rate": 0.14, "crit_dmg": 1.65,
}
DEFAULT_GIRL_ID = "deepseek"

GIRLS = [
    {
        "id": "deepseek", "name": "DeepSeek", "en": "DEEPSEEK", "color": CYAN,
        "hair": (58, 178, 220), "eye": CYAN,
        "role": "爆发协战 · 高暴伤",
        "stats": {"hp": 80, "speed": 268, "regen": 9.0,
                  "atk": 18.0, "crit_rate": 0.14, "crit_dmg": 1.75},
        "line": "别急着打血条。先看谁指着谁。",
    },
    {
        "id": "claude", "name": "Claude", "en": "CLAUDE", "color": AMBER,
        "hair": (212, 132, 84), "eye": AMBER,
        "role": "精准连招 · 高暴击",
        "stats": {"hp": 80, "speed": 268, "regen": 9.0,
                  "atk": 20.0, "crit_rate": 0.18, "crit_dmg": 1.65},
        "line": "结构比数值更诚实。",
    },
    {
        "id": "gpt", "name": "GPT", "en": "GPT", "color": GREEN,
        "hair": (92, 196, 150), "eye": GREEN,
        "role": "引用编排 · 均衡",
        "stats": {"hp": 80, "speed": 268, "regen": 9.0,
                  "atk": 18.0, "crit_rate": 0.15, "crit_dmg": 1.65},
        "line": "先建立引用，再谈所有权。",
    },
    {
        "id": "gemini", "name": "Gemini", "en": "GEMINI", "color": BLUE,
        "hair": (98, 142, 255), "eye": BLUE,
        "role": "多模态 · 暴击均衡",
        "stats": {"hp": 80, "speed": 268, "regen": 9.0,
                  "atk": 18.0, "crit_rate": 0.16, "crit_dmg": 1.70},
        "line": "同一条内存，不止一种看法。",
    },
]

GIRL_BY_ID = {g["id"]: g for g in GIRLS}
