"""Visual regression for dialogue, combat states and item art. No persistent save."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import patch
import json

os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pygame as pg
from twin_cat_ui_test import make_battle as twins
from refstorm_ui_test import make_battle as storm
from shop_rewind_jump_test import _run, _map
from memory_run.ui import combat_pose as poses, twin_cat_art, refstorm_ui, enemy_art
from memory_run.ui import boss_intro, item_art, item_cards, npc_art, runtime_rooms, shopui
from memory_run.ui import title_scene, warehouse, settlement_scene
from memory_run.ui.render_core import BattleRenderer
from memory_run.run.shop import ShopSession, SHOPKEEPERS
from memory_run.core.model import Node

out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
screen = pg.display.set_mode((2560, 1440))
bg = (9, 16, 29)


def save(name):
    if out:
        out.mkdir(parents=True, exist_ok=True)
        pg.image.save(screen, out / (name + '.png'))
        pg.image.save(pg.transform.smoothscale(screen, (1920, 1080)), out / (name + '-1080.png'))
        pg.image.save(pg.transform.smoothscale(screen, (800, 450)), out / (name + '-small.png'))


def check_poses():
    assert len(poses._frames()) == 28
    for key in poses._frames():
        im, x, y = poses.frame(key)
        assert im.get_rect().collidepoint(x, y)
        assert im.get_bounding_rect(120).height > 40
    assert poses.frame('missing') is None
    _, x0, y0 = poses.frame('dash')
    im, x1, y1 = poses.frame('dash', True)
    assert x0 + x1 == im.get_width() and y0 == y1
    b = twins()
    st = b.twin_state
    n = st.flash
    screen.fill(bg)
    for row, action in enumerate(('dash', 'pounce', 'slash')):
        poses._forget(n)
        b.player_node.x = n.x + (100 if row == 1 else -100)
        for col, (phase, rem) in enumerate([('',0),('windup',0.54),('windup',0.3),
                ('windup',0.07),('dash' if not row else 'slash_followup' if row==2 else '',0.17),
                ('',0),('',0),('',0)]):
            st.flash_action = action if phase else ''
            st.flash_action_phase, st.flash_action_t = phase, rem
            st.flash_action_total = 0.6
            st.flash_action_aim_x = n.x + (100 if row == 1 else -100)
            b.time = col * 0.11
            twin_cat_art._draw_object_art(screen, b, n, st, 170+315*col, 138+245*row, 0, False)
        assert poses.flash(n, st, b.time, True, True) is None
        assert poses.flash(n, st, b.time, True, False) is None
    b, n = storm()
    for row in range(2):
        n.data['ref_phase2'] = bool(row)
        for col,rem in enumerate((3,.68,.32,.1,5,4.8,4.6,4.3)):
            b.time = 2*row + col*.14
            n.data.update(ref_overflow_t=rem,ref_exposed_t=.6 if col==7 else 0)
            refstorm_ui.draw_boss(screen,b,n,170+315*col,875+300*row,False,0)
        assert refstorm_ui.boss_art_frame(n)=='REFSTORM_open'
    save('boss-motion')
    n.data.update(ref_overflow_t=.35,ref_exposed_t=0)
    BattleRenderer().draw(screen,b,b.mouse,.016)
    save('storm-battle')
    screen.fill(bg)
    for row,(kind,mode) in enumerate([('SPLITTER',None),('GATE',None),('LOH','heavy'),('LOH','burst')]):
        node=Node(kind,100,100,r=75 if mode else 43)
        scene=NS(time=0,gate_lock_count=lambda n:2)
        for col,rem in enumerate((2,.66,.34,.12,2,1.9,1.7,1.4)):
            scene.time=col*.13
            node.timers['atk']=rem
            node.data.update(loh_mode=mode if rem<1 else None,heavy_windup=rem if mode and rem<1 else 0)
            assert enemy_art.draw_v06_new_elite(screen,node,170+315*col,200+330*row,scene)
        if kind=='GATE':
            scene.gate_lock_count=lambda n:1
        if kind=='SPLITTER':
            node.data['split_gen']=1
        if not mode:
            node.timers['atk']=.3
            with patch.object(poses,'frame',side_effect=AssertionError('invalid intact frame')):
                enemy_art.draw_v06_new_elite(pg.Surface((160, 160)),node,80,80,scene)
    save('elite-motion')
    assert poses.cast(n,4,1,.62) is poses.frame('1_0',diameter=0)
    assert poses.cast(n,4.1,1,5) is poses.frame('1_2',diameter=0)
    assert poses.cast(n,4.1,1,5) is poses.frame('1_2',diameter=0)
    assert poses.cast(n,4.31,1,4.8) is poses.frame('1_3',diameter=0)
    assert poses.cast(n,4.6,1,4.5) is None
    assert poses.cast(n,5,2,.3) is poses.frame('2_1',diameter=0)
    assert poses.cast(n,5.1,0,0) is None
    assert poses.cast(n,5.2,2,6) is None
    for mode, idx in [('heavy',1),('burst',2)]:
        assert poses.cast(n,6,5,.2,150,mode) is poses.frame('5_'+str(idx),diameter=150)
    print('PASS 28 frames, mirrored pivots, pose transitions, freeze, exposure, split, locks, artillery')


def check_scenes():
    for key in ('refstorm','twin_cat','final','captcha_vault','grok_rival'):
        screen.fill(bg)
        intro=boss_intro.BossIntroOverlay()
        intro.boss_id=key
        intro.active=True
        intro.t=1.2
        intro.draw(screen)
        assert len(intro._load_portraits(key))==1
        save(key)
    with patch.object(boss_intro,'_ROOT',ROOT/'no-art-here'):
        fallback=boss_intro.BossIntroOverlay()._load_portraits('refstorm')
        assert len(fallback)==1 and fallback[0].get_height()==880
    title_scene.draw_title_scene(screen,0.4,'deepseek',(0,0))
    save('title')
    run, ms=_run(),_map()
    run.refs=1
    ms.merge_left=ms.revert_left=1
    w=warehouse.WarehouseScene(run,ms)
    w.draw(screen)
    assert len(w._item_slots)==3
    save('warehouse')
    shop=ShopSession(run,ms,'runtime','测试店')
    shop.npc=dict(name='巴菲',concept='帧率缓冲馆',greet='欢迎光临。')
    shop.npc_line=shop.npc['greet']
    shopui.draw_shop_v2(screen,run,shop)
    save('shop')
    shop.npc = SHOPKEEPERS['application'][0]
    assert shop.npc['name'] == 'MiniMax'
    shop.npc_line = shop.npc['greet']
    shopui.draw_shop_v2(screen,run,shop)
    save('shop-minimax')
    screen.fill(bg)
    for i,key in enumerate(('ref_anchor','jump','rewind','memory','max_hp','work_cap','work_regen','write_power','speed')):
        col=shopui.TUNING_COL.get(key,(95,220,253))
        item_cards.draw_unified_item(screen,(80+490*(i%5),160+540*(i//5),330,460),key,
          ('REF','MERGE','REVERT','页框扩容','生命扩容','WORK 上限','总线提速','写入超频','线程提速')[i],
          'SYSTEM',color=col,price=i+1)
    settlement_scene._draw_shard_crest(screen,2205,912,(237,182,88),'+123','碎片战利品','')
    for key in item_art._FILES:
        assert item_art._load(key,32)
    save('items')
    count=0
    missing=set()
    seen=set()
    for file in ['events','events_layer2']:
        for e in json.loads((ROOT/'memory_run/content/events'/(file+'.json')).read_text(encoding='utf-8-sig'))['events']:
            name=runtime_rooms._npc_name(e)
            if not name:
                continue
            count+=1
            seen.add(name)
            if name not in ('Claude','LOH 大对象') and not npc_art.draw(screen,name,pg.Rect(0,0,620,730)):
                missing.add(name)
            sess=NS(content=e,kind='event',title=e['title'],phase='choose',dialogue_done=False,
                    dialogue_lines=e['body'],dialogue_idx=1)
            runtime_rooms.draw_runtime_session(screen,sess,run,1.2)
            if name in ('Claude','Grok','MiniMax','GPT','GLM','Qwen','皮查伊','双锁门兄弟','Gemini 残影','达里奥','奥特曼'):
                save(e['id'])
            runtime_rooms._draw_stage_characters(screen,sess,run,runtime_rooms.CYAN,'both',1,True)
    assert set(npc_art._HEIGHT) <= seen
    assert count==33 and not missing, (count,missing)
    print('PASS shop, warehouse, 10 icons, 5 boss intros + fallback, 33 dialogues / choice stages. Pending:',sorted(missing))


def check_cast():
    from memory_run.ui import dialogue_ui
    screen.fill(bg)
    for i, name in enumerate(npc_art._HEIGHT):
        stage = pg.Rect(30 + 500*i, 330, 490, 730)
        assert npc_art.draw(screen, name, stage)
        pg.draw.line(screen, (75, 105, 125), stage.bottomleft, stage.bottomright)
    save('cast')
    screen.fill(bg)
    for i, name in enumerate(('deepseek', 'claude')):
        raw = pg.image.load(ROOT/'assets'/name/'portrait.png')
        art = dialogue_ui.load_pilot_portrait(name, 1100)
        assert art.get_width() == round(raw.get_width()*1100/raw.get_height())
        screen.blit(art, art.get_rect(midbottom=(650+i*1260,1270)))
    save('pilots')
    screen.fill(bg)
    for i, kind in enumerate(enemy_art.V06_COMMON_KINDS):
        for j, size in enumerate((196, 72)):
            for warning in (0, 1):
                frame = enemy_art._signal_frame(i + 4*warning, size)
                assert frame and max(frame.get_size()) == size
                assert frame.get_bounding_rect(100).w > size//2
                screen.blit(frame, frame.get_rect(center=(530+500*i, 290+j*680+warning*300)))
            assert pg.image.tobytes(enemy_art._signal_frame(i,size),'RGBA') != pg.image.tobytes(frame,'RGBA')
    save('signal')


if __name__ == '__main__':
    check_cast()
    check_poses()
    check_scenes()


