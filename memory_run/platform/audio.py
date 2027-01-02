# -*- coding: utf-8 -*-
"""音频层：复用《渐进记号》asymptote 的程序化合成器。

16bit 单声道/立体声自适应，启动时生成音色；不依赖外部素材。
"""
import array
import math
import random
import struct

import pygame

SR = 44100
_enabled = False
_muted = False
_master_vol = 1.0
_sounds = {}
_last = {}
_freq = SR
_ch = 1
_devices = []
_dev_idx = -1


def output_devices():
    """列出 Windows/SDL 的播放设备，供 F3 切换。"""
    global _devices
    try:
        from pygame._sdl2 import audio as sdl_audio
        _devices = list(sdl_audio.get_audio_device_names(False))
    except Exception:
        _devices = []
    return _devices


def current_device():
    if 0 <= _dev_idx < len(_devices):
        return _devices[_dev_idx]
    return None


def next_device():
    """依次切换输出设备；返回新设备名，失败返回 None。"""
    global _dev_idx
    names = output_devices()
    if not names:
        return None
    for _ in range(len(names)):
        _dev_idx = (_dev_idx + 1) % len(names)
        try:
            if _reinit(names[_dev_idx]):
                _devices = names
                return names[_dev_idx]
        except Exception:
            continue
    # 命名设备都失败时回退默认设备；真的出声了就返回可见提示。
    if _reinit(None):
        return "默认音频设备"
    return None


def _pack(buf, v):
    for _ in range(_ch):
        buf += struct.pack("<h", v)


def _render(dur, fn, vol=0.5, attack=0.004, decay=3.0, curve=1.0,
            release=0.016):
    n = max(8, int(_freq * dur))
    buf = bytearray()
    a_n = max(1, int(attack * _freq))
    r_n = min(max(1, int(_freq * release)), max(1, n // 3))
    for i in range(n):
        t = i / n
        s = fn(t)
        env = min(1.0, i / a_n) * math.exp(-decay * (t ** curve))
        if i >= n - r_n:
            # 末尾升余弦收尾，避免 16bit 波形在短暂淡出中突然截断的 click。
            k = (n - 1 - i) / float(r_n)
            env *= k * k * (3.0 - 2.0 * k)
        v = s * env * vol
        if v > 1.0:
            v = 1.0
        elif v < -1.0:
            v = -1.0
        _pack(buf, int(v * 32000))
    return pygame.mixer.Sound(buffer=bytes(buf))


def _sweep(f0, f1, dur, vol=0.4, kind="sine", decay=3.0, noise=0.0, curve=1.0,
           noise_smooth=0.42, sub=0.0):
    phase = [0.0]
    nbuf = [0.0]
    seed = (int(abs(f0) * 100) * 1103515245
            + int(abs(f1) * 100) * 12345
            + int(abs(dur) * 1000000)) & 0x7fffffff
    rng = random.Random(seed)

    def fn(t):
        f = f0 * (f1 / f0) ** t
        phase[0] += 2 * math.pi * f / _freq
        p = phase[0]
        if kind == "square":
            s = 1.0 if math.sin(p) > 0 else -1.0
        elif kind == "saw":
            s = 2.0 * ((p / (2 * math.pi)) % 1.0) - 1.0
        elif kind == "tri":
            s = 4.0 * abs((p / (2 * math.pi)) % 1.0 - 0.5) - 1.0
        else:
            s = math.sin(p)
        if noise > 0:
            # 噪声先做一阶柔化：去掉白噪的尖刺，但保留气流/爆裂的粗粝轮廓。
            white = rng.uniform(-1, 1)
            nbuf[0] += (white - nbuf[0]) * noise_smooth
            s = s * (1 - noise) + nbuf[0] * 1.28 * noise
        if sub:
            s += math.sin(p * 0.5) * sub
        return s

    return _render(dur, fn, vol, decay=decay, curve=curve)


def _chord(freqs, dur, vol=0.4, decay=2.6, gap=0.0, warmth=0.0,
           release=0.020):
    total = dur + gap * (len(freqs) - 1)
    n = max(8, int(_freq * total))
    buf = bytearray()
    phases = [0.0] * len(freqs)
    starts = [int(gap * i * _freq) for i in range(len(freqs))]
    r_n = min(max(1, int(_freq * release)), max(1, n // 3))
    for i in range(n):
        s = 0.0
        for k, f in enumerate(freqs):
            j = i - starts[k]
            if j < 0:
                continue
            t = j / _freq
            phases[k] += 2 * math.pi * f / _freq
            env = min(1.0, j / max(1, int(0.004 * _freq))) * math.exp(-decay * t)
            phase = phases[k]
            # 少量二/三次泛音：纯正弦合弦太“薄”，补点电子管风琴的暖度。
            tone = (math.sin(phase)
                    + warmth * 0.72 * math.sin(2.0 * phase + 0.31)
                    + warmth * 0.35 * math.sin(3.0 * phase + 0.67))
            s += tone * env
        s /= max(1, len(freqs)) * 1.4
        if i >= n - r_n:
            k = (n - 1 - i) / float(r_n)
            s *= k * k * (3.0 - 2.0 * k)
        _pack(buf, int(max(-1.0, min(1.0, s * vol)) * 32000))
    return pygame.mixer.Sound(buffer=bytes(buf))


LOUDNESS_TARGET = 0.075
LOUDNESS_CURVE = 0.30


def _master_sounds():
    """对全部 cue 做温和的响度压缩（不改短音效优先级）。

    原始 cue 峰值从 0.02 到 0.53：UI 轻音可以保留，但大阶段/胜利的
    合弦过轻、爆裂噪声过强。这里按 RMS 做 0.30 次幂压缩，把安静的
    音乐性 cue 提到可听范围，同时压低最刺耳的噪声 cue。峰值不越界。
    """
    for name in list(_sounds):
        snd = _sounds[name]
        try:
            buf = array.array("h")
            buf.frombytes(snd.get_raw())
            if not buf:
                continue
            # 原合成结果几乎没有直流偏移；直接用原始 RMS 省去一次全量遍历。
            rms = math.sqrt(
                sum(v * v for v in buf) / float(len(buf))) / 32768.0
            if rms <= 1e-6:
                continue
            gain = (LOUDNESS_TARGET / rms) ** LOUDNESS_CURVE
            gain = max(0.80, min(1.55, gain))
            peak = max(max(buf), -min(buf))
            if peak > 0:
                gain = min(gain, 0.97 * 32768.0 / peak)
            if 0.985 <= gain <= 1.015:
                continue
            scaled = array.array("h", [int(v * gain) for v in buf])
            _sounds[name] = pygame.mixer.Sound(buffer=scaled.tobytes())
        except Exception:
            # 声音不能因为美化失败而消失；保留原始合成结果即可。
            continue


def _reinit(devicename=None):
    """强制重建混音器；devicename 非空时只尝试该设备。"""
    global _enabled, _freq, _ch
    last = None
    base = [
        {"frequency": SR, "size": -16, "channels": 1, "buffer": 512},
        {"frequency": SR, "size": -16, "channels": 2, "buffer": 512},
        {"frequency": 48000, "size": -16, "channels": 2, "buffer": 1024},
        {"frequency": SR, "size": -16, "buffer": 1024},
        {},
    ]
    if devicename:
        # 有些设备只接受 48k/单声道；命名设备也要遍历全部格式再放弃。
        base = [dict(kw, devicename=devicename) for kw in base]
    for kw in base:
        try:
            try:
                pygame.mixer.quit()
            except Exception:
                pass
            pygame.mixer.init(**kw)
            got = pygame.mixer.get_init()
            if not got:
                raise RuntimeError("mixer not ready")
            _freq = got[0]
            _ch = got[2]
            try:
                pygame.mixer.set_num_channels(24)
            except Exception:
                pass
            _build()
            _enabled = True
            return True
        except Exception as exc:
            last = exc
            _enabled = False
    try:
        if last:
            print("[audio] disabled:", last)
    except Exception:
        pass
    return False


def init():
    global _enabled, _freq, _ch
    # 如果 App 在 pygame.init() 前 pre_init 过低延迟缓冲区，直接复用
    try:
        got = pygame.mixer.get_init()
        if got:
            _freq = got[0]
            _ch = got[2]
            try:
                pygame.mixer.set_num_channels(24)
            except Exception:
                pass
            _build()
            _enabled = True
            return True
    except Exception:
        pass
    return _reinit()


def _bell(f0, dur, vol=0.32, decay=5.2, ratio=2.0, shimmer=0.30,
          f1=None, attack=0.0025, release=0.018):
    """清脆温润的现代电子风铃 / 玻璃晶振音色（替代刺耳的方波嘟嘟声）。"""
    phase = [0.0]
    target = f0 if f1 is None else f1

    def fn(t):
        f = f0 * ((target / f0) ** t) if target != f0 else f0
        phase[0] += 2.0 * math.pi * f / _freq
        p = phase[0]
        # 基频 + 清亮偶次/泛音 + 极轻快衰金属感
        overtone = math.sin(p * ratio) * shimmer * math.exp(-3.2 * t)
        sparkle = math.sin(p * (ratio + 1.0)) * (shimmer * 0.35) * math.exp(-7.5 * t)
        return math.sin(p) + overtone + sparkle

    return _render(dur, fn, vol, attack=attack, decay=decay, release=release)


def _punch(f0, f1, dur, vol=0.38, decay=4.5, noise=0.18, sub=0.22,
           noise_smooth=0.36, attack=0.002):
    """紧实有打击感的瞬态冲击音（无刺耳方波毛刺，兼具清晰起音与浑厚低频）。"""
    phase = [0.0]
    nbuf = [0.0]
    seed = (int(abs(f0) * 131) + int(abs(f1) * 977) + int(dur * 10000)) & 0x7fffffff
    rng = random.Random(seed)

    def fn(t):
        # 前段快速下潜制造打击瞬态
        f = f0 * ((f1 / max(1.0, f0)) ** (t ** 0.55))
        phase[0] += 2.0 * math.pi * f / _freq
        p = phase[0]
        body = math.sin(p) + 0.28 * math.sin(2.0 * p) * math.exp(-4.0 * t)
        if sub > 0:
            body += math.sin(p * 0.5) * sub
        if noise > 0:
            white = rng.uniform(-1.0, 1.0)
            nbuf[0] += (white - nbuf[0]) * noise_smooth
            n_env = math.exp(-5.0 * t)
            body = body * (1.0 - noise * 0.55) + nbuf[0] * 1.35 * noise * n_env
        return body

    return _render(dur, fn, vol, attack=attack, decay=decay)


def _build():
    s = _sounds
    # ---- 战斗与引用图核心音效（保持原《渐进记号》统一合成音色，协调一致）
    s["link"] = _chord([520, 780, 1046], 0.28, 0.30, decay=4.6, gap=0.025)
    s["cut"] = _sweep(1400, 240, 0.12, 0.32, "saw", decay=7.0, noise=0.30)
    s["weak"] = _sweep(320, 460, 0.16, 0.28, "tri", decay=4.6)
    s["gc"] = _sweep(720, 120, 0.22, 0.28, "sine", decay=4.0, noise=0.10)
    s["gcstart"] = _chord([220, 330, 440], 0.42, 0.34, decay=2.4, gap=0.08)
    s["boom"] = _sweep(92, 38, 0.60, 0.52, "saw", decay=2.8, noise=0.78,
                       sub=0.24)
    s["write"] = _sweep(240, 150, 0.08, 0.26, "square", decay=9.0, noise=0.32)
    s["hurt"] = _sweep(160, 78, 0.20, 0.34, "sine", decay=4.6, noise=0.30)
    s["death"] = _sweep(320, 36, 1.05, 0.44, "saw", decay=1.4, noise=0.15,
                        sub=0.18)
    s["cast"] = _chord([620, 880, 1180, 1560], 0.30, 0.34, decay=3.6, gap=0.018)
    s["alias"] = _chord([440, 554, 659, 880], 0.42, 0.30, decay=2.6, gap=0.04)
    s["hijack"] = _chord([660, 880, 1100, 1320], 0.48, 0.28, decay=2.4, gap=0.04)
    s["dash"] = _sweep(600, 1500, 0.14, 0.20, "sine", decay=6.0, noise=0.48)
    s["clear"] = _chord([523, 659, 784, 1046], 0.56, 0.34, decay=2.4,
                        gap=0.065, warmth=0.20)
    s["win"] = _chord([523, 659, 784, 1046, 1318], 1.2, 0.38, decay=1.4,
                      gap=0.08, warmth=0.22)
    s["glitch"] = _sweep(120, 1200, 0.18, 0.28, "square", decay=5.0, noise=0.75)
    s["meta"] = _sweep(300, 760, 0.18, 0.24, "sine", decay=5.0)
    s["corehit"] = _sweep(90, 45, 0.30, 0.42, "saw", decay=3.4, noise=0.42,
                          sub=0.22)
    s["corebreak"] = _sweep(70, 28, 1.25, 0.56, "saw", decay=1.6, noise=0.55,
                            sub=0.28)
    s["battle"] = _chord([110, 165, 220, 330], 0.90, 0.38, decay=1.8,
                         gap=0.10, warmth=0.16)
    s["anchor"] = _chord([392, 523, 659], 0.42, 0.30, decay=2.6,
                         gap=0.05, warmth=0.16)
    s["warn"] = _sweep(220, 180, 0.32, 0.30, "square", decay=2.4, noise=0.10)

    # ---- 克制柔和的 UI 与地图交互音效（无“成功感”上扬旋律，与原音色同源）
    s["ui"] = _sweep(760, 620, 0.036, 0.14, "tri", decay=13.0)
    s["select"] = _sweep(600, 520, 0.046, 0.15, "tri", decay=11.0, noise=0.04)
    s["back"] = _sweep(460, 330, 0.068, 0.14, "sine", decay=9.5)
    s["hover"] = _sweep(1080, 1140, 0.030, 0.11, "sine", decay=12.0)
    s["place"] = _sweep(300, 520, 0.11, 0.22, "sine", decay=6.5, noise=0.05)
    s["deny"] = _sweep(210, 115, 0.18, 0.26, "tri", decay=4.2, noise=0.16)
    s["travel"] = _sweep(340, 500, 0.15, 0.13, "sine", decay=6.5, noise=0.14)
    s["buy"] = _chord([523, 659], 0.18, 0.22, decay=6.0, gap=0.03, warmth=0.14)
    s["sell"] = _chord([659, 523], 0.18, 0.20, decay=6.0, gap=0.03, warmth=0.12)
    s["merge_up"] = _chord([440, 554, 659, 880], 0.38, 0.30, decay=3.2,
                           gap=0.04, warmth=0.20)
    s["ref_revive"] = _chord([262, 392, 523, 659], 0.68, 0.36, decay=2.0,
                             gap=0.055, warmth=0.22)
    s["boss_intro"] = _chord([82, 123, 165, 247], 0.95, 0.42, decay=1.5,
                             gap=0.05, warmth=0.26)

    # ---------------------------------------------------------- 第一波机制音效
    s["shield_up"] = _chord([660, 990, 1320], 0.34, 0.28, decay=3.0,
                            gap=0.02, warmth=0.18)
    s["shield_hit"] = _sweep(900, 520, 0.10, 0.30, "tri", decay=6.0, noise=0.25)
    s["shield_break"] = _sweep(520, 180, 0.35, 0.40, "square", decay=3.0,
                               noise=0.45)
    s["boss_phase"] = _chord([110, 165, 220, 440], 1.00, 0.44, decay=1.6,
                             gap=0.10, warmth=0.22)
    s["boss_invuln"] = _sweep(150, 150, 0.12, 0.30, "square", decay=8.0,
                              noise=0.50)
    s["ring_warn"] = _sweep(300, 900, 0.50, 0.26, "tri", decay=2.0)
    # Shared radial salvo: brief, rounded discharge with a filtered transient.
    s["ring_fire"] = _punch(540, 102, 0.285, 0.43, decay=4.3, noise=0.12,
                            sub=0.30, noise_smooth=0.18, attack=0.004)
    s["core_burst"] = _sweep(60, 24, 1.00, 0.55, "saw", decay=1.5, noise=0.60,
                             sub=0.26)
    s["pylon_down"] = _chord([330, 247, 165], 0.50, 0.34, decay=2.2, gap=0.06)

    # ---------------------------------------------------------- 新卡牌音效
    s["heal"] = _chord([523, 659, 784], 0.42, 0.26, decay=2.6,
                       gap=0.035, warmth=0.20)
    s["regen"] = _chord([392, 523, 659], 0.55, 0.20, decay=2.2, gap=0.10)
    s["strike"] = _sweep(1200, 240, 0.18, 0.36, "saw", decay=4.2, noise=0.35)
    s["corrode"] = _sweep(260, 70, 0.60, 0.28, "tri", decay=2.0, noise=0.45)
    s["slice"] = _sweep(1800, 360, 0.13, 0.34, "saw", decay=6.0, noise=0.25)
    s["recharge"] = _chord([392, 523, 659, 784], 0.42, 0.28, decay=2.8,
                           gap=0.03, warmth=0.18)
    s["bind"] = _chord([440, 554, 740, 880], 0.36, 0.30, decay=2.8,
                       gap=0.025, warmth=0.18)
    s["overdue"] = _sweep(520, 160, 0.35, 0.32, "tri", decay=3.2,
                          noise=0.10)
    s["full_gc"] = _sweep(1800, 70, 0.75, 0.42, "saw", decay=1.8,
                          noise=0.45)
    s["timestop"] = _sweep(1200, 180, 0.55, 0.32, "sine", decay=2.4,
                           noise=0.04)
    s["bind_expire"] = _sweep(360, 90, 0.35, 0.34, "tri", decay=3.2,
                              noise=0.18)

    # ---------------------------------------------------------- 最终 BOSS
    s["final_projection"] = _sweep(84, 190, 0.95, 0.34, "tri", decay=1.8,
                                   noise=0.12, sub=0.22)
    s["final_marks"] = _chord([330, 440, 554, 740], 0.46, 0.28, decay=3.0,
                              gap=0.055, warmth=0.20)
    s["final_cursor"] = _sweep(1500, 620, 0.20, 0.25, "square", decay=5.5,
                               noise=0.38)
    s["final_echo"] = _sweep(520, 260, 0.26, 0.24, "tri", decay=3.8,
                             noise=0.20)
    s["final_echo_clear"] = _sweep(860, 300, 0.24, 0.26, "sine", decay=3.3,
                                   noise=0.22)
    s["final_phase_clear"] = _chord([392, 523, 659, 988], 0.52, 0.30,
                                    decay=2.3, gap=0.05, warmth=0.20)
    s["final_phase"] = _chord([98, 146, 196, 392], 0.88, 0.36, decay=1.6,
                              gap=0.075, warmth=0.22)
    s["final_warn"] = _sweep(132, 260, 0.30, 0.28, "square", decay=2.2,
                             noise=0.10, sub=0.15)
    s["final_stun"] = _sweep(570, 92, 0.50, 0.36, "saw", decay=2.2,
                             noise=0.24, sub=0.22)
    s["final_mark_down"] = _chord([330, 247, 147], 0.42, 0.34, decay=2.4,
                                  gap=0.045)
    s["final_weak"] = _sweep(330, 520, 0.30, 0.28, "tri", decay=3.0,
                             noise=0.08, sub=0.12)
    s["final_address"] = _sweep(180, 600, 0.30, 0.28, "sine", decay=2.4,
                                noise=0.22)
    s["final_victory"] = _chord([392, 523, 659, 784, 1046], 0.90, 0.34,
                                decay=1.6, gap=0.06, warmth=0.22)
    _master_sounds()


def toggle_mute():
    global _muted
    _muted = not _muted
    if _muted:
        try:
            pygame.mixer.stop()
        except Exception:
            pass
    return _muted


def is_muted():
    return _muted


def set_muted(flag):
    global _muted
    _muted = bool(flag)
    if _muted:
        try:
            pygame.mixer.stop()
        except Exception:
            pass
    return _muted


def set_master_volume(vol):
    global _master_vol
    try:
        _master_vol = max(0.0, min(1.0, float(vol)))
    except (TypeError, ValueError):
        _master_vol = 1.0
    return _master_vol


def get_master_volume():
    return _master_vol


def play(name, vol=1.0, gap=0.045):
    if not _enabled or _muted or _master_vol <= 0.001:
        return
    snd = _sounds.get(name)
    if snd is None:
        return
    now = pygame.time.get_ticks() / 1000.0
    if now - _last.get(name, -9) < gap:
        return
    _last[name] = now
    eff_vol = max(0.0, min(1.0, float(vol) * _master_vol))
    try:
        ch = pygame.mixer.find_channel()
        if ch is None:
            snd.set_volume(eff_vol)
            snd.play()
            return
        ch.set_volume(eff_vol)
        ch.play(snd)
    except Exception:
        pass


def play_cast(sig, strength=0.6):
    play("cast", 0.55 + 0.45 * strength, gap=0.03)
