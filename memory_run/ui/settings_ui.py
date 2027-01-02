# -*- coding: utf-8 -*-
"""游戏设置页（音量 / 亮度 / 显示模式 / 冲刺键位与操作速览）及轻量持久化存储。"""
import json
from pathlib import Path

import pygame

from memory_run.const import (
    W, H, WHITE, CYAN, GOLD, AMBER, GREEN, RED, DIM,
    blit_text, panel, glow, dim, mix, clamp,
)
from memory_run.platform import audio
from memory_run.ui import theme as T

DASH_KEY_OPTIONS = (
    ("E", "E 键（默认）", pygame.K_e),
    ("LSHIFT", "Left Shift", pygame.K_LSHIFT),
    ("SPACE", "Space 空格", pygame.K_SPACE),
)
DASH_KEY_MAP = {code: k for code, _lbl, k in DASH_KEY_OPTIONS}

DEFAULT_SETTINGS = {
    "volume": 85,          # 0..100
    "muted": False,
    "brightness": 100,     # 65..130
    "dash_key": "E",       # E | LSHIFT | SPACE
}


class SettingsStore:
    """持久化用户设置（读写 settings.json；无头测试时不污染本地文件）。"""

    def __init__(self, path=None, persist=True):
        self.persist = bool(persist)
        if path is None:
            self.path = Path(__file__).resolve().parents[2] / "save" / "settings.json"
        else:
            self.path = Path(path)
        self.data = dict(DEFAULT_SETTINGS)
        if self.persist:
            self.load()
        self.apply_audio()

    def load(self):
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data["volume"] = int(clamp(int(raw.get("volume", 85)), 0, 100))
                self.data["muted"] = bool(raw.get("muted", False))
                self.data["brightness"] = int(clamp(int(raw.get("brightness", 100)), 65, 130))
                dk = str(raw.get("dash_key", "E") or "E").upper()
                self.data["dash_key"] = dk if dk in DASH_KEY_MAP else "E"
        except Exception:
            pass

    def save(self):
        if not self.persist:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def apply_audio(self):
        audio.set_master_volume(self.data["volume"] / 100.0)
        audio.set_muted(bool(self.data["muted"]))

    @property
    def volume(self):
        return int(self.data["volume"])

    @property
    def muted(self):
        return bool(audio.is_muted())

    @property
    def brightness(self):
        return int(self.data["brightness"])

    @property
    def dash_key(self):
        return str(self.data.get("dash_key", "E"))

    @property
    def dash_pygame_key(self):
        return DASH_KEY_MAP.get(self.dash_key, pygame.K_e)

    def adjust_volume(self, delta):
        self.data["volume"] = int(clamp(self.volume + int(delta), 0, 100))
        if self.data["volume"] > 0 and self.data["muted"]:
            self.data["muted"] = False
        self.apply_audio()
        self.save()
        return self.data["volume"]

    def toggle_mute(self):
        self.data["muted"] = not bool(audio.is_muted())
        self.apply_audio()
        self.save()
        return self.data["muted"]

    def adjust_brightness(self, delta):
        self.data["brightness"] = int(clamp(self.brightness + int(delta), 65, 130))
        self.save()
        return self.data["brightness"]

    def set_dash_key(self, code):
        code = str(code or "E").upper()
        if code in DASH_KEY_MAP:
            self.data["dash_key"] = code
            self.save()
        return self.data["dash_key"]

    def reset_defaults(self):
        self.data = dict(DEFAULT_SETTINGS)
        self.apply_audio()
        self.save()


def apply_brightness(surface, brightness):
    """在画面呈现前按亮度百分比原地调节亮度（基于极速 BLEND_RGB_MULT / ADD，约 0.37ms）。"""
    b = int(clamp(int(brightness or 100), 65, 130))
    if b == 100:
        return
    if b < 100:
        v = int(round(255 * (b / 100.0)))
        surface.fill((v, v, v), None, pygame.BLEND_RGB_MULT)
    else:
        add = int(round((b - 100) * 1.45))
        surface.fill((add, add, add), None, pygame.BLEND_RGB_ADD)


def _btn(screen, rect, label, col, hover=False, active=False, size=22):
    fill = mix((13, 24, 38), col, 0.30 if active else (0.22 if hover else 0.08))
    line = WHITE if hover else (col if active else dim(col, 0.72))
    panel(screen, rect, fill=fill, line=line, radius=13, width=2 if (hover or active) else 1, alpha=244)
    blit_text(screen, label, rect.center, size,
              WHITE if (hover or active) else mix(col, WHITE, 0.35),
              bold=True, anchor="center")
    return rect


def draw_settings_screen(screen, store, t=0.0, fullscreen=False, mouse=None):
    """绘制 2K 原生设置页面，返回全部可点击热区 dict。"""
    screen.fill((7, 11, 18))
    glow(screen, 480, 320, 620, CYAN, 0.07)
    glow(screen, W - 460, H - 280, 600, AMBER, 0.06)
    ui = {}

    # 顶栏
    blit_text(screen, "> SYSTEM CONFIG  //  偏好设置", (178, 96), 22, dim(CYAN, 0.88), mono=True, bold=True)
    blit_text(screen, "游戏设置", (174, 134), 64, WHITE, bold=True)
    back_r = pygame.Rect(W - 418, 128, 242, 74)
    ui["back"] = _btn(screen, back_r, "返回  ESC", AMBER,
                      hover=(mouse is not None and back_r.collidepoint(mouse)), size=25)
    T.dotted(screen, (176, 232), (W - 176, 232), T.UI_AMBER_X, 10, 4, 2)

    # 左栏：音频 / 画面亮度 / 显示 / 冲刺键位
    left_p = pygame.Rect(176, 274, 1180, 960)
    panel(screen, left_p, fill=(10, 18, 28), line=(42, 64, 88), radius=22, width=2, alpha=236)
    lx = left_p.x + 56
    rw = left_p.w - 112

    # 1. 主音量
    y = left_p.y + 52
    blit_text(screen, "01 · 音频与主音量", (lx, y), 28, CYAN, bold=True)
    vol = store.volume
    muted = store.muted
    vol_txt = "已静音" if muted else ("%d%%" % vol)
    blit_text(screen, vol_txt, (lx + rw, y), 28, RED if muted else WHITE, bold=True, mono=True, anchor="topright")
    y += 56
    r_vm = pygame.Rect(lx, y, 76, 54)
    r_vp = pygame.Rect(lx + 536, y, 76, 54)
    bar_v = pygame.Rect(lx + 96, y + 12, 420, 30)
    panel(screen, bar_v, fill=(16, 28, 42), line=(48, 74, 98), radius=10, width=1, alpha=240)
    fill_vw = int(round((bar_v.w - 8) * (0.0 if muted else vol / 100.0)))
    if fill_vw > 0:
        pygame.draw.rect(screen, CYAN, (bar_v.x + 4, bar_v.y + 4, fill_vw, bar_v.h - 8), border_radius=7)
    ui["vol_down"] = _btn(screen, r_vm, "－", CYAN, hover=(mouse is not None and r_vm.collidepoint(mouse)), size=28)
    ui["vol_up"] = _btn(screen, r_vp, "＋", CYAN, hover=(mouse is not None and r_vp.collidepoint(mouse)), size=28)
    r_mute = pygame.Rect(lx + 636, y, 204, 54)
    r_test = pygame.Rect(lx + 858, y, 210, 54)
    ui["toggle_mute"] = _btn(screen, r_mute, "取消静音" if muted else "静音 (M)",
                             RED if muted else AMBER,
                             hover=(mouse is not None and r_mute.collidepoint(mouse)), active=muted, size=20)
    ui["test_audio"] = _btn(screen, r_test, "测试音效", GREEN,
                            hover=(mouse is not None and r_test.collidepoint(mouse)), size=20)

    # 2. 画面亮度
    y += 116
    pygame.draw.line(screen, (30, 48, 66), (lx, y - 24), (lx + rw, y - 24), 1)
    blit_text(screen, "02 · 画面亮度", (lx, y), 28, GOLD, bold=True)
    br = store.brightness
    blit_text(screen, "%d%%" % br, (lx + rw, y), 28, WHITE, bold=True, mono=True, anchor="topright")
    y += 56
    r_bm = pygame.Rect(lx, y, 76, 54)
    r_bp = pygame.Rect(lx + 536, y, 76, 54)
    bar_b = pygame.Rect(lx + 96, y + 12, 420, 30)
    panel(screen, bar_b, fill=(16, 28, 42), line=(48, 74, 98), radius=10, width=1, alpha=240)
    b_frac = (br - 65.0) / 65.0
    fill_bw = int(round((bar_b.w - 8) * clamp(b_frac, 0.0, 1.0)))
    if fill_bw > 0:
        pygame.draw.rect(screen, GOLD, (bar_b.x + 4, bar_b.y + 4, fill_bw, bar_b.h - 8), border_radius=7)
    ui["bright_down"] = _btn(screen, r_bm, "－", GOLD, hover=(mouse is not None and r_bm.collidepoint(mouse)), size=28)
    ui["bright_up"] = _btn(screen, r_bp, "＋", GOLD, hover=(mouse is not None and r_bp.collidepoint(mouse)), size=28)
    r_br_rst = pygame.Rect(lx + 636, y, 224, 54)
    ui["bright_reset"] = _btn(screen, r_br_rst, "恢复默认 100%", AMBER,
                              hover=(mouse is not None and r_br_rst.collidepoint(mouse)), size=20)

    # 3. 画面显示模式
    y += 116
    pygame.draw.line(screen, (30, 48, 66), (lx, y - 24), (lx + rw, y - 24), 1)
    blit_text(screen, "03 · 显示模式", (lx, y), 28, CYAN, bold=True)
    blit_text(screen, "当前：" + ("全屏模式" if fullscreen else "窗口模式"),
              (lx + rw, y), 24, (194, 218, 236), anchor="topright")
    y += 56
    r_fs = pygame.Rect(lx, y, 360, 56)
    ui["toggle_fullscreen"] = _btn(
        screen, r_fs,
        "切换为窗口模式 (F11)" if fullscreen else "切换为全屏模式 (F11)",
        CYAN, hover=(mouse is not None and r_fs.collidepoint(mouse)), active=fullscreen, size=21,
    )

    # 4. 冲刺键位方案
    y += 118
    pygame.draw.line(screen, (30, 48, 66), (lx, y - 24), (lx + rw, y - 24), 1)
    blit_text(screen, "04 · 战斗冲刺键位（立即生效）", (lx, y), 28, GREEN, bold=True)
    y += 58
    cur_dk = store.dash_key
    bw_k = (rw - 36) // 3
    for i, (code, lbl, _pk) in enumerate(DASH_KEY_OPTIONS):
        rk = pygame.Rect(lx + i * (bw_k + 18), y, bw_k, 60)
        ui["dash_" + code] = _btn(
            screen, rk, lbl, GREEN if cur_dk == code else CYAN,
            hover=(mouse is not None and rk.collidepoint(mouse)),
            active=(cur_dk == code), size=21,
        )

    # 左栏底部：恢复默认设置
    r_reset = pygame.Rect(lx, left_p.bottom - 92, 320, 58)
    ui["reset_all"] = _btn(screen, r_reset, "恢复全部默认设置", RED,
                           hover=(mouse is not None and r_reset.collidepoint(mouse)), size=21)

    # 右栏：全键位操作速览
    right_p = pygame.Rect(left_p.right + 44, 274, W - 176 - (left_p.right + 44), 960)
    panel(screen, right_p, fill=(10, 18, 28), line=(42, 64, 88), radius=22, width=2, alpha=236)
    rx = right_p.x + 52
    ry = right_p.y + 52
    blit_text(screen, "键位总览  //  CONTROLS", (rx, ry), 28, AMBER, bold=True)
    ry += 62
    dk_lbl = next((lbl.split("（")[0] for c, lbl, _p in DASH_KEY_OPTIONS if c == cur_dk), cur_dk)
    binds = [
        ("角色移动", "W A S D  /  方向键", CYAN),
        ("无敌冲刺（穿弹幕）", dk_lbl, GREEN),
        ("基础普攻（零耗能）", "按住 鼠标右键", CYAN),
        ("划断蓝线 / 打出手牌", "按住 鼠标左键", GOLD),
        ("切换手牌", "数字键 1–5  /  鼠标滚轮", WHITE),
        ("弃牌重抽", "G 键", WHITE),
        ("整备旋转卡牌", "拖拽时按 R 键", WHITE),
        ("打开机制手册", "H 键", AMBER),
        ("快速静音 / 切全屏", "M 键  /  F11", AMBER),
        ("暂停 / 返回", "ESC 键", DIM),
    ]
    for name, key_txt, col in binds:
        row_r = pygame.Rect(rx, ry, right_p.w - 104, 64)
        panel(screen, row_r, fill=(14, 24, 38), line=(32, 48, 66), radius=12, width=1, alpha=216)
        blit_text(screen, name, (row_r.x + 22, row_r.centery), 22, (220, 234, 246), anchor="midleft")
        blit_text(screen, key_txt, (row_r.right - 22, row_r.centery), 22, col, bold=True, mono=True, anchor="midright")
        ry += 76

    return ui
