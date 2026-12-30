# -*- coding: utf-8 -*-
"""第二层新 Boss 正式素材加载（#371 / 交付 PR #372）。

素材由 D 交付到 ``assets/enemies/new_bosses/``，包含单帧透明 PNG 与
``manifest.json``。本模块只做读取、按 manifest 等比缩放和立绘适配；不改写
Battle/RunState。缺 manifest、缺图、坏图或帧数不符时一律返回 ``None``，
调用方继续使用原有程序化占位，不阻塞战斗。
"""
import json
import math
import pathlib

import pygame


_ART_DIR = (pathlib.Path(__file__).resolve().parents[2]
            / "assets" / "enemies" / "new_bosses")
_MANIFEST_UNSET = object()
_MANIFEST = _MANIFEST_UNSET
_FRAMES = {}
_PORTRAIT_RAW = {}
_PORTRAITS = {}

PORTRAIT_BOSS_KINDS = {
    "captcha_vault": "CAPTCHA_BOSS",
    "grok_rival": "GROK_BOSS",
}


def reset_art_cache():
    """清空 manifest、战斗帧与立绘缓存（测试替换素材目录时使用）。"""
    global _MANIFEST
    _MANIFEST = _MANIFEST_UNSET
    _FRAMES.clear()
    _PORTRAIT_RAW.clear()
    _PORTRAITS.clear()


def _manifest():
    global _MANIFEST
    if _MANIFEST is not _MANIFEST_UNSET:
        return _MANIFEST
    try:
        data = json.loads(
            (_ART_DIR / "manifest.json").read_text(encoding="utf-8"))
    except Exception:
        data = {}
    _MANIFEST = data if isinstance(data, dict) else {}
    return _MANIFEST


def _entry(kind, state):
    for value in _manifest().values():
        if not isinstance(value, dict):
            continue
        if (str(value.get("kind") or "").upper() == str(kind).upper()
                and str(value.get("state") or "") == state):
            return value
    return None


def _single_frame(entry):
    if not isinstance(entry, dict):
        return False
    try:
        return int(entry.get("frames", 1)) == 1
    except (TypeError, ValueError):
        return False


def _load_image(entry):
    """读取单张图片；透明 PNG 优先转成当前显示格式，失败则让调用方回退。"""
    filename = entry.get("file") if isinstance(entry, dict) else None
    if not isinstance(filename, str) or not filename:
        return None
    path = _ART_DIR / filename
    try:
        if not path.is_file():
            return None
        img = pygame.image.load(str(path))
        if img.get_width() <= 0 or img.get_height() <= 0:
            return None
        if pygame.display.get_surface() is not None:
            try:
                img = img.convert_alpha()
            except pygame.error:
                pass
        return img
    except Exception:
        return None


def _fit_to_edge(img, max_edge_2k):
    try:
        edge = float(max_edge_2k)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(edge) or edge <= 0.0:
        return None
    w, h = img.get_size()
    scale = edge / float(max(w, h))
    size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    if size == (w, h):
        return img
    try:
        return pygame.transform.smoothscale(img, size)
    except Exception:
        return None


def get_frame(kind, state, flip=False):
    """返回按 2K 逻辑画布长边缩放后的单帧；缺图/坏图返回 None。"""
    key = (str(kind), str(state))
    if key not in _FRAMES:
        entry = _entry(kind, state)
        result = None
        if _single_frame(entry):
            img = _load_image(entry)
            if img is not None:
                result = _fit_to_edge(img, entry.get("max_edge_2k"))
        _FRAMES[key] = result
    frame = _FRAMES[key]
    if frame is None:
        return None
    if not flip:
        return frame
    flip_key = (key[0], key[1], "flip")
    if flip_key not in _FRAMES:
        _FRAMES[flip_key] = pygame.transform.flip(frame, True, False)
    return _FRAMES[flip_key]


def _portrait_source(kind):
    if kind in _PORTRAIT_RAW:
        return _PORTRAIT_RAW[kind]
    entry = _entry(kind, "portrait")
    img = None
    if _single_frame(entry):
        img = _load_image(entry)
    _PORTRAIT_RAW[kind] = img
    return img


def portrait(boss_id, target_height=None, max_width=None, max_height=None):
    """返回保持原比例的正式立绘。

    ``target_height`` 用于出场演出；``max_width/max_height`` 用于图鉴预览框，
    在框内等比 contain。无素材或尺寸非法时返回 None，由调用方回退矢量立绘。
    """
    kind = PORTRAIT_BOSS_KINDS.get(str(boss_id))
    if kind is None:
        return None
    key = (boss_id, target_height, max_width, max_height)
    if key in _PORTRAITS:
        return _PORTRAITS[key]
    result = None
    raw = _portrait_source(kind)
    try:
        if raw is not None:
            w, h = raw.get_size()
            if target_height is not None:
                target_h = float(target_height)
                if math.isfinite(target_h) and target_h > 0.0:
                    scale = target_h / float(h)
                    size = (max(1, int(round(w * scale))),
                            max(1, int(round(h * scale))))
                    result = pygame.transform.smoothscale(raw, size)
            elif max_width is not None and max_height is not None:
                box_w, box_h = float(max_width), float(max_height)
                if (math.isfinite(box_w) and math.isfinite(box_h)
                        and box_w > 0.0 and box_h > 0.0):
                    scale = min(box_w / float(w), box_h / float(h))
                    size = (max(1, int(round(w * scale))),
                            max(1, int(round(h * scale))))
                    result = pygame.transform.smoothscale(raw, size)
    except Exception:
        result = None
    _PORTRAITS[key] = result
    return result
