# -*- coding: utf-8 -*-
"""DeepSeek 静态美术接入测试（#182）。

覆盖：
- frames.json 元数据、多行图集 rect/pivot 取帧、侧跑不等宽帧；
- 循环 / 单次动作与停在末帧（hurt / die）；
- 向右镜像后的 pivot 翻转；
- 立绘、标题自机与选角卡片接线（Claude 仍走旧图）；
- 小蓝鲸三态 API 与可选占位状态字段；
- 战斗 draw_player 的 idle / 移动 / 出牌 / 受击 / 倒地接线；
- 素材缺失时回落到旧立绘与旧条带。

`--shots` 会额外用无头 App 生成 2K 截图到 screenshots/deepseek_static/，
截图目录在 .gitignore 里，只作人工验收用。
"""
import contextlib
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.const import H, W  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import deepseek_art as art  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render import BattleRenderer, draw_girl  # noqa: E402
from memory_run.ui.screens import draw_title  # noqa: E402


@contextlib.contextmanager
def _patched(obj, name, new):
    old = getattr(obj, name)
    setattr(obj, name, new)
    try:
        yield
    finally:
        setattr(obj, name, old)


def _pixels(surf):
    return pygame.mask.from_surface(surf).count()


def _test_level():
    return {
        "code": "deepseek_art_test", "title": "DEEPSEEK ART",
        "cn": "DeepSeek 美术测试", "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }


def _new_battle(girl_id="deepseek"):
    run = RunState(level=_test_level(), deck_keys=[], girl_id=girl_id)
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return battle


def _render_state(pose, t):
    surf = pygame.Surface((360, 360), pygame.SRCALPHA)
    ok = art.draw_action(surf, (180, 330), pose, t, 220)
    assert ok, pose
    return pygame.image.tobytes(surf, "RGBA")


# ---------------------------------------------------------------- 素材与取帧

def test_assets_and_metadata():
    assert art.available()
    meta = art.meta()
    expected = {"idle": 4, "side": 8, "front": 8, "back": 8,
                "shoot": 4, "hurt": 4, "die": 4}
    for pose, count in expected.items():
        assert pose in meta, pose
        assert art.frame_count(pose) == count, (pose, art.frame_count(pose))
        spec = meta[pose]
        assert (art.ASSET_DIR / spec["file"]).is_file(), spec["file"]
        assert float(spec["referenceHeight"]) > 0
        for frame in spec["frames"]:
            x, y, w, h = frame["rect"]
            px, py = frame["pivot"]
            assert w > 0 and h > 0
            assert 0 <= px <= w and 0 <= py <= h, (pose, frame)
    assert art.frame_count("whale") == 3
    assert art.meta().get("whale", {}).get("file") == "whale.png"
    assert (art.ASSET_DIR / "whale.png").is_file()
    assert (art.ASSET_DIR / "portrait.png").is_file()

    # 侧跑帧宽不等宽，按 rect 宽度缩放，而不是假设等宽。
    side_spec = meta["side"]
    widths = [f["rect"][2] for f in side_spec["frames"]]
    assert len(set(widths)) > 1, widths
    for i, w in enumerate(widths):
        surf, pivot = art.frame_surface("side", i, side_spec["referenceHeight"])
        assert surf.get_width() == w
        assert surf.get_height() == side_spec["frames"][i]["rect"][3]
        assert abs(pivot[0] - side_spec["frames"][i]["pivot"][0]) < 1e-6
        assert abs(pivot[1] - side_spec["frames"][i]["pivot"][1]) < 1e-6
    scaled = [art.frame_surface("side", i, 300)[0].get_width()
              for i in range(art.frame_count("side"))]
    want = [max(1, int(round(w * 300 / side_spec["referenceHeight"]))) for w in widths]
    assert scaled == want, (scaled, want)
    assert len(set(scaled)) > 1

    for pose in art.POSES:
        surf, _pivot = art.frame_surface(pose, 0, 260)
        assert surf is not None, pose
        assert _pixels(surf) > 0, pose
    assert art.frame_count("nope") == 0
    assert art.frame_for("nope", 0.0, 100) is None
    blank = pygame.Surface((64, 64), pygame.SRCALPHA)
    assert not art.draw_action(blank, (32, 32), "nope", 0.0, 80)


def test_playback_and_mirror():
    n = art.frame_count("idle")
    assert art.frame_index("idle", 0.0, fps=3.0) == 0
    assert art.frame_index("idle", 1.0, fps=3.0) == 3 % n
    assert art.frame_index("idle", 99.0, fps=3.0) == int(99.0 * 3.0) % n
    # 单个动作只播一遍，停在末帧。
    for pose in ("shoot", "hurt", "die"):
        assert art.is_once(pose), pose
        last = art.frame_count(pose) - 1
        assert art.frame_index(pose, 0.0) == 0
        assert art.frame_index(pose, 99.0) == last
        assert art.frame_index(pose, 99.0) == art.frame_index(pose, 500.0)
    # 渲染层同样停住末帧。
    assert _render_state("die", 99.0) == _render_state("die", 100.0)
    assert _render_state("die", 0.0) != _render_state("die", 99.0)
    assert _render_state("hurt", 99.0) == _render_state("hurt", 100.0)
    assert _render_state("shoot", 99.0) == _render_state("shoot", 100.0)
    # 循环动作按时间循环：idle 眨眼周期两秒。
    assert art.frame_index("idle", 1.05) == 2
    for k in ("side", "front", "back"):
        assert art.pose_seconds(k) == 0.6
        assert art.frame_index(k, 0.599) == 7
        assert art.frame_index(k, 0.6) == 0
    assert _render_state("idle", 0.0) == _render_state("idle", 2.0)
    assert _render_state("idle", 0.0) != _render_state("idle", 1.0)

    # 右侧镜像：宽度不变，pivot.x 翻到 width - x，pivot.y 不变。
    for i in range(art.frame_count("side")):
        s0, p0 = art.frame_surface("side", i, 300)
        s1, p1 = art.frame_surface("side", i, 300, flip=True)
        assert s0.get_width() == s1.get_width()
        assert abs(p1[0] - (s0.get_width() - p0[0])) < 1e-6, (i, p0, p1)
        assert abs(p1[1] - p0[1]) < 1e-6
        # 镜像帧确实翻了像素。
        assert pygame.image.tobytes(s0, "RGBA") != pygame.image.tobytes(
            pygame.transform.flip(s0, True, False), "RGBA")

    # 锚点对齐：把同一帧画在左右锚点，内容应关于锚点镜像（pivot 生效）。
    left = pygame.Surface((320, 320), pygame.SRCALPHA)
    right = pygame.Surface((320, 320), pygame.SRCALPHA)
    art.draw_action(left, (160, 300), "side", 0.0, 220, flip=False)
    art.draw_action(right, (160, 300), "side", 0.0, 220, flip=True)
    a_rect = pygame.mask.from_surface(left).get_bounding_rects()[0]
    b_rect = pygame.mask.from_surface(right).get_bounding_rects()[0]
    assert abs((a_rect.left + a_rect.right) / 2.0 - 160) < 20
    assert abs((b_rect.left + b_rect.right) / 2.0 - 160) < 20


# ---------------------------------------------------------------- 立绘 / 标题

def test_portrait_and_title_wiring():
    size = art.portrait_size(300)
    assert size is not None
    assert abs(size[0] / float(size[1]) - 520.0 / 1021.0) < 0.01
    surf = pygame.Surface((420, 520), pygame.SRCALPHA)
    assert art.draw_portrait(surf, 210, 500, 300)
    assert _pixels(surf) > 0
    small = pygame.Surface((420, 520), pygame.SRCALPHA)
    draw_girl(small, 210, 400, 2.0, portrait=True, gid="deepseek")
    assert _pixels(small) > 0

    # 标题页改用 D 的双人/沙发合绘；不再运行时叠 DeepSeek 立绘。
    calls = []
    orig = art.draw_portrait

    def spy(*args, **kwargs):
        calls.append(1)
        return orig(*args, **kwargs)

    title = pygame.Surface((W, H))
    with _patched(art, "draw_portrait", spy):
        draw_title(title, 0.5, "deepseek")
    assert len(calls) == 0, calls
    assert _pixels(title) > 0, "title rendered empty"

    calls.clear()
    with _patched(art, "draw_portrait", spy):
        draw_title(title, 0.5, "claude")
    # 标题场景双人同屏由 D 的 sofa_pair 提供，不再依赖运行时立绘。
    assert len(calls) == 0, calls
    assert _pixels(title) > 0


# ---------------------------------------------------------------- 小蓝鲸

def test_whale_states():
    assert art.WHALE_STATES == ("think", "ready", "chase")

    class _B:
        pass

    battle = _B()
    assert art.whale_state(battle) == art.WHALE_THINK
    assert art.whale_state(None) == art.WHALE_THINK

    battle.deepseek_ready = True
    assert art.whale_state(battle) == art.WHALE_READY

    battle.time = 10.0
    battle.deepseek_last_strike = 9.8
    assert art.whale_state(battle) == art.WHALE_CHASE
    battle.deepseek_last_strike = 1.0
    assert art.whale_state(battle) == art.WHALE_READY
    battle.deepseek_last_strike = None
    battle.deepseek_whale_state = "chase"
    assert art.whale_state(battle) == art.WHALE_CHASE
    battle.deepseek_whale_state = "think"
    assert art.whale_state(battle) == art.WHALE_THINK
    # 只读：不会往战斗对象里写字段。
    fresh = _B()
    art.whale_state(fresh)
    assert not hasattr(fresh, "deepseek_ready")
    assert not hasattr(fresh, "deepseek_last_strike")

    images = set()
    for state in art.WHALE_STATES:
        s = pygame.Surface((360, 360), pygame.SRCALPHA)
        assert art.draw_whale(s, (180, 340), state, 300), state
        assert _pixels(s) > 0, state
        images.add(pygame.image.tobytes(s, "RGBA"))
    assert len(images) == 3
    # 三帧的 ready 姿态内容最高（尾巴翘起 + 星标）。
    assert art.whale_frame_index(art.WHALE_READY) == 1
    assert art.whale_frame_index("bogus") == 0


# ---------------------------------------------------------------- 战斗接线

def test_battle_pose_and_whale_wiring():
    battle = _new_battle("deepseek")
    renderer = BattleRenderer()
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    seen = []
    whale_states = []
    orig_frame_for = art.frame_for
    orig_draw_whale = art.draw_whale

    def spy_frame_for(pose, t, *args, **kwargs):
        seen.append((pose, kwargs.get("flip"), kwargs.get("once")))
        return orig_frame_for(pose, t, *args, **kwargs)

    def spy_draw_whale(screen, anchor, state=art.WHALE_THINK, **kwargs):
        whale_states.append(state)
        return orig_draw_whale(screen, anchor, state=state, **kwargs)

    node = battle.player_node
    renderer._player_facing = "down"
    with _patched(art, "frame_for", spy_frame_for), \
            _patched(art, "draw_whale", spy_draw_whale):
        seen.clear()
        whale_states.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("idle", False, False), seen
        assert whale_states[-1] == art.WHALE_THINK, whale_states

        # 三向跑动 + 左右镜像。
        node.vx, node.vy = -320.0, 0.0
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("side", False, False), seen

        node.vx, node.vy = 320.0, 0.0
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("side", True, False), seen

        node.vx, node.vy = 0.0, -320.0
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("back", False, False), seen

        node.vx, node.vy = 0.0, 320.0
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("front", False, False), seen

        node.vx = node.vy = 0.0
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("idle", False, False), seen

        # 受击：一次性 hurt。
        battle.hurt_flash = 0.6
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("hurt", False, True), seen
        battle.hurt_flash = 0.0

        # 出牌：现有 stats["cards"] 增量触发一次性 shoot（纯表现）。
        battle.stats["cards"] += 1
        seen.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("shoot", False, True), seen

        # 小蓝鲸：可选占位字段就绪 / 追击。
        renderer._ds_shoot_t0 = None
        battle.deepseek_ready = True
        whale_states.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert whale_states[-1] == art.WHALE_READY, whale_states
        battle.time = 5.0
        battle.deepseek_last_strike = 4.8
        whale_states.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert whale_states[-1] == art.WHALE_CHASE, whale_states
        del battle.deepseek_last_strike
        battle.deepseek_ready = False

        # 倒地：一次性 die，且不再画小蓝鲸。
        battle.state = "dead"
        battle.hp = 0.0
        seen.clear()
        whale_states.clear()
        renderer.draw_player(surf, battle, 0, 0)
        assert seen[-1] == ("die", False, True), seen
        assert whale_states == [], whale_states
        assert _pixels(surf) > 0

    # Claude 走自己的 #243 美术，不调用 DeepSeek 新素材。
    claude = _new_battle("claude")
    renderer2 = BattleRenderer()
    claude.player_node.vx = -320.0
    seen.clear()
    whale_states.clear()
    with _patched(art, "frame_for", spy_frame_for), \
            _patched(art, "draw_whale", spy_draw_whale):
        renderer2.draw_player(surf, claude, 0, 0)
    assert seen == [], seen
    assert whale_states == [], whale_states


def test_missing_assets_fallback():
    old_meta, old_portrait = art.META_PATH, art.PORTRAIT_PATH
    try:
        art.META_PATH = ROOT / "assets" / "deepseek" / "__missing_frames__.json"
        art.PORTRAIT_PATH = ROOT / "assets" / "deepseek" / "__missing_portrait__.png"
        art.reset_cache()
        assert not art.available()
        assert art.portrait_size(200) is None
        assert art.frame_surface("idle", 0, 100) is None

        portrait = pygame.Surface((420, 520), pygame.SRCALPHA)
        draw_girl(portrait, 210, 400, 2.0, portrait=True, gid="deepseek")
        assert _pixels(portrait) > 0, "portrait fallback drew nothing"

        battle = pygame.Surface((420, 520), pygame.SRCALPHA)
        draw_girl(battle, 210, 400, 2.0, gid="deepseek",
                  facing="left", moving=True)
        assert _pixels(battle) > 0, "strip fallback drew nothing"
    finally:
        art.META_PATH, art.PORTRAIT_PATH = old_meta, old_portrait
        art.reset_cache()
    assert art.available()


# ---------------------------------------------------------------- 截图（可选）

def _use_a_card(b, preferred=("SHIELD", "HEAL", "SWEEP", "ECC")):
    """截图用：用真实 use_card 触发一次出牌，优先不伤画质的自目标卡。"""
    hand = [(idx, card) for idx, card in enumerate(list(b.hand.slots))
            if card is not None]
    rank = {key: i for i, key in enumerate(preferred)}
    hand.sort(key=lambda pair: rank.get(pair[1].key, len(preferred)))
    for idx, card in hand:
        mode = card.d["target"]
        try:
            if mode == "self":
                if card.key == "HEAL" and b.hp >= b.max_hp - 0.001:
                    b.hp -= 20.0
                ok = b.use_card(card, ("slot", idx))
            elif mode == "dead":
                ok = b.use_card(card, ("slot", idx))
            elif mode == "area":
                ok = b.use_card(card, ("slot", idx),
                                target=(b.player_node.x + 80,
                                        b.player_node.y - 80))
            elif mode == "edge":
                edges = [e for e in b.graph.edges if e.alive]
                ok = (b.use_card(card, ("slot", idx), target=edges[0])
                      if edges else False)
            elif mode == "node":
                nodes = b.graph.hostiles()
                ok = (b.use_card(card, ("slot", idx), target=nodes[0])
                      if nodes else False)
            else:
                ok = False
        except Exception:
            ok = False
        if ok:
            return card.key
    return None


def _save_crop(app, b, outdir, name, w=760, h=520):
    ox, oy = b.fx.offset()
    px = int(b.player_node.x + ox)
    py = int(b.player_node.y + oy)
    area = pygame.Rect(px - w // 2, py - int(h * 0.72), w, h)
    area = area.clip(app.screen.get_rect())
    crop = app.screen.subsurface(area).copy()
    pygame.image.save(crop, str(outdir / name))


def _shot(app, b, outdir, name):
    app.draw()
    pygame.image.save(app.screen, str(outdir / name))
    _save_crop(app, b, outdir, "crop_" + name)


def _montage(outdir, names):
    from memory_run.const import blit_text
    cols = 4
    tile_w, tile_h = 600, 411
    gap, header = 16, 90
    rows = (len(names) + cols - 1) // cols
    width = cols * tile_w + (cols + 1) * gap
    height = header + rows * (tile_h + gap) + gap
    montage = pygame.Surface((width, height))
    montage.fill((6, 8, 12))
    blit_text(montage, "DeepSeek #182 // battle action crops (2K headless App)",
              (width // 2, 44), 28, (92, 228, 255), anchor="center",
              mono=True)
    for i, (crop_name, label) in enumerate(names):
        path = outdir / crop_name
        if not path.is_file():
            continue
        img = pygame.image.load(str(path)).convert_alpha()
        img = pygame.transform.smoothscale(img, (tile_w, tile_h))
        col, row = i % cols, i // cols
        x = gap + col * (tile_w + gap)
        y = header + row * (tile_h + gap)
        montage.blit(img, (x, y))
        blit_text(montage, label, (x + 10, y + 8), 16, (255, 214, 120),
                  mono=True)
    return montage


def make_shots(outdir=None):
    """无头 App 生成 2K 实机截图到 screenshots/deepseek_static/。"""
    from memory_run.const import blit_text
    from memory_run.ui.app import App
    from memory_run.ui.screens import draw_title_bg

    outdir = Path(outdir) if outdir else ROOT / "screenshots" / "deepseek_static"
    outdir.mkdir(parents=True, exist_ok=True)
    app = App(fullscreen=False, headless=True)
    app.t = 0.8

    # 标题当前自机 + 选择卡片（Claude 对照）。
    app.state = "title"
    app.girl_id = "deepseek"
    app.draw()
    pygame.image.save(app.screen, str(outdir / "01_title_deepseek.png"))
    app.girl_id = "claude"
    app.draw()
    pygame.image.save(app.screen, str(outdir / "02_title_claude.png"))

    # 正式入口右侧自机卡（同样走 portrait=True）。
    app.girl_id = "deepseek"
    app.state = "entry"
    app.entry_seed = 123456
    app.entry_has_save = False
    app.draw()
    pygame.image.save(app.screen, str(outdir / "03_entry_pilot.png"))

    # 战斗：默认 2K 画布，安全的三张自目标卡（避免丢失画质影响观感）。
    app.state = "title"
    app.new_run(app.levels[app.level_index], ["SHIELD", "HEAL", "COMPRESS"])
    b = app.battle
    b.state = "playing"
    b.intro_t = 0.0
    renderer = app.renderer
    renderer._bt_obj = b
    renderer._intro_t0 = -999.0
    renderer._intro_frames = 999
    for _ in range(70):
        b.fx.update(1.0 / 60.0)
        b.update(1.0 / 60.0, {"mvx": 0, "mvy": 0, "mouse": (1280, 300),
                              "dash": False, "plan": False})
    b.hurt_flash = 0.0
    b.iframe = 0.0
    b.player_node.x, b.player_node.y = 1280, 700
    b.player_node.vx = b.player_node.vy = 0.0
    renderer.t = 1.0
    app.t = 1.0
    renderer._player_facing = "down"

    _shot(app, b, outdir, "04_battle_idle.png")

    for name, vx, vy in (
            ("05_battle_move_side_right.png", 300.0, 0.0),
            ("06_battle_move_side_left.png", -300.0, 0.0),
            ("07_battle_move_front.png", 0.0, 300.0),
            ("08_battle_move_back.png", 0.0, -300.0)):
        b.hurt_flash = 0.0
        b.iframe = 0.0
        b.player_node.x, b.player_node.y = 1280, 700
        b.player_node.vx, b.player_node.vy = vx, vy
        renderer.t += 0.17
        _shot(app, b, outdir, name)

    b.player_node.vx = b.player_node.vy = 0.0
    b.player_node.x, b.player_node.y = 1280, 700
    b.hurt_flash = 0.0
    b.iframe = 0.0
    used = _use_a_card(b)
    if used is None:
        b.stats["cards"] += 1
        used = "stats"
    app.draw()            # 让渲染层看到 cards 增量并开始 shoot 计时
    renderer.t += 0.13
    _shot(app, b, outdir, "09_battle_shoot.png")
    print("  shoot triggered by card:", used)

    b.hurt_flash = 0.875
    b.iframe = 0.0
    renderer.t += 0.10
    _shot(app, b, outdir, "10_battle_hurt.png")
    b.hurt_flash = 0.0

    # 鲸鱼可选的占位状态（#191 字段就绪前，只用于证明接入点）。
    b.player_node.vx = b.player_node.vy = 0.0
    b.deepseek_ready = True
    renderer.t += 0.3
    _shot(app, b, outdir, "11_battle_whale_ready.png")
    b.time = max(float(b.time), 5.0)
    b.deepseek_last_strike = b.time - 0.2
    renderer.t += 0.3
    _shot(app, b, outdir, "12_battle_whale_chase.png")
    del b.deepseek_last_strike
    b.deepseek_ready = False

    # 倒地：第一次绘制记录倒地动画起点，推进时间后应停在末帧。
    b.hurt_flash = 0.0
    b.iframe = 0.0
    b.die("hp")
    app.draw()
    renderer.t += 2.0
    _shot(app, b, outdir, "13_battle_die.png")

    # 小蓝鲸三态总览（直接使用 draw_whale API）。
    gallery = pygame.Surface((W, H))
    draw_title_bg(gallery, 0.4)
    blit_text(gallery, "小蓝鲸 // DEEPSEEK WHALE", (W // 2, 120), 44,
              (92, 228, 255), bold=True, anchor="center")
    blit_text(gallery, "assets/deepseek/whale.png · frames 0 / 1 / 2",
              (W // 2, 184), 20, (108, 122, 143), anchor="center", mono=True)
    cards = (
        (art.WHALE_THINK, "思考 THINK", "在 DeepSeek 身旁游动，默认状态", (92, 228, 255)),
        (art.WHALE_READY, "就绪 READY", "尾巴上翘、星标亮起，等待出手", (255, 214, 120)),
        (art.WHALE_CHASE, "追击 CHASE", "冲向目标的一帧，命中后回到思考", (255, 96, 178)),
    )
    for i, (state, label, desc, color) in enumerate(cards):
        cx = 480 + i * 800
        panel = pygame.Rect(cx - 340, 260, 680, 900)
        pygame.draw.rect(gallery, (12, 16, 24), panel, border_radius=10)
        pygame.draw.rect(gallery, (48, 68, 88), panel, 2, border_radius=10)
        art.draw_whale(gallery, (cx, 900), state, 560)
        blit_text(gallery, label, (cx, 980), 38, color, bold=True,
                  anchor="center")
        blit_text(gallery, desc, (cx, 1044), 22, (232, 240, 250),
                  anchor="center")
    pygame.image.save(gallery, str(outdir / "14_whale_three_states.png"))

    # 战斗动作裁切拼图，方便快速查看角色动作细节。
    montage = _montage(outdir, [
        ("crop_04_battle_idle.png", "IDLE"),
        ("crop_05_battle_move_side_right.png", "MOVE SIDE RIGHT (mirror)"),
        ("crop_06_battle_move_side_left.png", "MOVE SIDE LEFT"),
        ("crop_07_battle_move_front.png", "MOVE FRONT"),
        ("crop_08_battle_move_back.png", "MOVE BACK"),
        ("crop_09_battle_shoot.png", "SHOOT (card cast)"),
        ("crop_10_battle_hurt.png", "HURT"),
        ("crop_13_battle_die.png", "DIE (last frame)"),
    ])
    pygame.image.save(montage, str(outdir / "15_battle_actions_montage.png"))
    print("  screenshots saved to", outdir)
    return outdir


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_assets_and_metadata()
    print("[ok] frames.json / 多行图集 / 侧跑不等宽帧")
    test_playback_and_mirror()
    print("[ok] 循环、单次停末帧、镜像 pivot")
    test_portrait_and_title_wiring()
    print("[ok] 立绘/选角接线；标题改用 D 双人合绘, Claude 使用自己的新图")
    test_whale_states()
    print("[ok] 小蓝鲸三态与可选占位字段")
    test_battle_pose_and_whale_wiring()
    print("[ok] 战斗 idle/移动/出牌/受击/倒地接线")
    test_missing_assets_fallback()
    print("[ok] 缺素材回落旧立绘/旧条带")
    if "--shots" in sys.argv:
        make_shots()
    print("DEEPSEEK ART OK")


if __name__ == "__main__":
    main()
