# -*- coding: utf-8 -*-
from memory_run.const import *

# 战斗世界从 1920×1080 迁到 2560×1440：像素距离、半径、速度统一 ×4/3。
# 伤害、HP、时间、次数不在这里缩放。
WORLD_SCALE = W / 1920.0


def ws(v):
    """世界像素：1920 设计值 → 2560 逻辑值。"""
    return int(round(v * WORLD_SCALE))


def wf(v):
    """世界浮点距离：用于速度、半径等连续值。"""
    return v * WORLD_SCALE


PLAYER_R = ws(13)
WRITE_RANGE = ws(170)
SHORT_MOVE_SPEED = 310.0
BRUTE_CHARGE_SPEED = 360.0
BRUTE_CHARGE_DURATION = 0.70
#
# DeepSeek 跟班（小蓝鲸）的世界坐标跟随参数。A 只维护位置/速度，
# B 负责按这些坐标绘制；距离比旧渲染的 118*visual_scale 略远。
DEEPSEEK_WHALE_FOLLOW_DIST = wf(100.0)
DEEPSEEK_WHALE_FOLLOW_Y = -wf(6.0)
DEEPSEEK_WHALE_WANDER_RADIUS = wf(16.0)
DEEPSEEK_WHALE_WANDER_SPEED = 0.9
DEEPSEEK_WHALE_MAX_SPEED = wf(620.0)
DEEPSEEK_WHALE_ACCEL = wf(2600.0)
DEEPSEEK_WHALE_GAIN = 3.2
DEEPSEEK_WHALE_EDGE_MARGIN = wf(24.0)
# 深度思考充满后的自动冲撞。伤害非致命，至少给目标留 1 HP。
DEEPSEEK_WHALE_CHARGE_SPEED = wf(780.0)
DEEPSEEK_WHALE_CHARGE_ACCEL = wf(4200.0)
DEEPSEEK_WHALE_CHARGE_RADIUS = wf(24.0)
DEEPSEEK_WHALE_ATTACK_DAMAGE = 24.0
DEFAULT_HP = {
    "MINION": 24, "CYCLER": 50, "ALLOCATOR": 70, "WARD": 100,
    "PYLON": 80, "QUANTIZER": 100, "GC_CORE": 600,
    # v0.6 运行时层普通/精英
    "RUNNER": 20, "BRUTE": 96, "MARKSMAN": 48, "SHORT": 12,
    "SPLITTER": 96, "GATE": 96, "LOH": 320, "REFSTORM": 420,
    # #283 第一层双子守卫内部节点（仅 twin_cat_demo / 正式关卡使用）。
    "TWIN_A": 280, "TWIN_B": 280,
    # v0.8 应用层普通/精英（最终 Boss GEMINI 未实现）
    "AD_SERVER": 160, "AD_LOADER": 40, "POPUP": 20,
    "AUTH_GATE": 160, "LOGIN": 50, "CAPTCHA": 60,
    "REQUEST": 20, "ENDPOINT": 80, "WORKER": 24,
}
NODE_COLOR = {
    "MINION": RED, "CYCLER": PURPLE, "ALLOCATOR": TEAL,
    "WARD": BLUE, "PYLON": MAGENTA, "QUANTIZER": GREEN,
    "GC_CORE": MAGENTA, "ROOT": (96, 112, 132),
    # v0.6 新敌人颜色；具体视觉由 B 再统一
    "RUNNER": AMBER, "BRUTE": RED, "MARKSMAN": BLUE,
    "SHORT": GOLD, "SPLITTER": PURPLE, "GATE": CYAN,
    "LOH": TEAL, "REFSTORM": AMBER,
    "TWIN_A": CYAN, "TWIN_B": PURPLE, "TWIN_SYNC": GOLD,
    # v0.8 应用层；外观由 B/D 再统一
    "AD_SERVER": AMBER, "AD_LOADER": GOLD, "POPUP": CYAN,
    "AUTH_GATE": BLUE, "LOGIN": GREEN, "CAPTCHA": PURPLE,
    "REQUEST": AMBER, "ENDPOINT": MAGENTA, "WORKER": RED,
}
# 给关卡工具/新代码使用的别名
ENEMY_HP = DEFAULT_HP
ENEMY_COLORS = NODE_COLOR

# 应用层服务条款与第一/第二组的暂定参数。时间/HP/护盾等仍是占位值，
# 后续按 2K 实机体验调整；A 测试引用这些常量，B 只读运行状态。
APP_POPUP_CLAUSE_TIME = 6.0
APP_LOGIN_CLAUSE_TIME = 8.0
APP_CLAUSE_BREACH_DAMAGE = 8.0
APP_CLAUSE_BREACH_SHIELD = 20.0
APP_POPUP_INTERVAL = 4.0
APP_POPUP_MAX = 2
APP_POPUP_SHIELD = 15.0
APP_POPUP_HP = 20.0
APP_CONTRACT_EXPOSE_TIME = 4.0
APP_ENEMY_RADIUS = {
    "AD_SERVER": 32, "AD_LOADER": 22, "POPUP": 18,
    "AUTH_GATE": 32, "LOGIN": 22, "CAPTCHA": 24,
    "REQUEST": 20, "ENDPOINT": 24, "WORKER": 20,
}
