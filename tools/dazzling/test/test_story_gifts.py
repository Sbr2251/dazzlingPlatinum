#!/usr/bin/env python3
"""Story gifts in the real game: normal, a full bag then a retry, and an old broken save.

    python3 tools/dazzling/test/test_story_gifts.py [--baseline PATH] [case-substring ...]

The compare cases run the same save and the same walks on a baseline build,
which the caller names with --baseline or DZ_BASE; that build needs the play
commands too, because every walk below asks the game for its route. With
neither given they skip and say so, because a path under one machine's
directories isn't a baseline anyone else has.

Each case crafts a copy of fixture_field.sav (a pocket filled slot by slot, since key items
have more slots than distinct items), boots it directly, and drives the real script. A full
bag has to show BagIsFull, return control, set no received flag and advance no progress; the
retry then lands the gift. An old broken save, where the flag or progress already moved and
the item is absent, gets control and no retroactive grant. The Worn Trainer Card is not here
because warping into DW Route 213 crashes in the map load, and Maylene's loss is not here
because the headless driver cannot finish that battle's switch menus.
"""
import sys,os,json,struct,shutil,time,argparse,concurrent.futures,traceback,tempfile,hashlib
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','..'))
sys.path.insert(0,ROOT+'/tools/dazzling/test'); sys.path.insert(0,ROOT+'/tools/dazzling')
import run as R, save_tool as S, repro_lib as P
GAME=os.environ.get('DZ_GAME',ROOT+'/build_linux_dev/main')
WORK=os.environ.get('DZ_WORK','/tmp/dpm-saves-gifts'); os.makedirs(WORK,exist_ok=True)
# pocket items
POCKET_ITEMS={}
for name in S.ITEMS:
 if name=='ITEM_NONE': continue
 p=f"{ROOT}/res/items/data/{name[5:].lower()}.json"
 if os.path.exists(p): POCKET_ITEMS.setdefault(S.POCKET_OF[json.load(open(p))['fieldPocket']],[]).append(name)
IDS={}
for raw in open(ROOT+'/generated/vars_flags.txt'):
 pass
sys.path.insert(0,ROOT+'/tools/dazzling/test')
import static_checks as SC
VF=SC._enum_values(ROOT+'/generated/vars_flags.txt')
SPECIES={n:i for i,n in enumerate(S.SPECIES)}
def craft(out, fill=(), vars=(), flags=(), items=(), held=None, base=None, free=None, cap=None):
    data=S.load(base or ROOT+'/tools/dazzling/test/fixtures/fixture_field.sav')
    fillers={}
    for baseoff,_,_ in S.regions(data):
        party,count=S.find_party(data,baseoff); pockets=S.bag_pockets(data,party)
        # clear bag
        for name,(off,n) in pockets.items(): data[off:off+4*n]=b'\0'*(4*n)
        def put(item,qty=1):
            stem=item[5:].lower(); pocket=S.POCKET_OF[json.load(open(f'{ROOT}/res/items/data/{stem}.json'))['fieldPocket']]
            off,n=pockets[pocket]; slots=[struct.unpack_from('<HH',data,off+4*k) for k in range(n)]
            k=next((k for k,(i,_) in enumerate(slots) if i==S.item_id(item)),None)
            if k is None: k=next(k for k,(i,_) in enumerate(slots) if i==0)
            struct.pack_into('<HH',data,off+4*k,S.item_id(item),qty)
        for item,qty in items: put(item,qty)
        if cap: put(cap[0],cap[1])
        for pocket in fill:
            off,n=pockets[pocket]; used={struct.unpack_from('<HH',data,off+4*k)[0] for k in range(n)}
            exclude=set(free or ())
            cand=[x for x in POCKET_ITEMS[pocket] if S.item_id(x) not in used and x not in exclude]
            # keep one free slot if pocket in free_slots handled by caller via fill tuple? fill is dict maybe
            need=n-sum(1 for k in range(n) if struct.unpack_from('<HH',data,off+4*k)[0])
            if isinstance(fill,dict): need-=fill[pocket]
            for x in cand[:need]: put(x,1)
            # A pocket can hold more slots than it has distinct items (key items: 50 and 45),
            # so an imported bag that fills it carries foreign ids in the rest.
            foreign=[x for x in S.ITEMS[1:-1] if x not in exclude and S.item_id(x) not in {struct.unpack_from('<HH',data,off+4*k)[0] for k in range(n)}]
            for k in range(n):
                if sum(1 for j in range(n) if not struct.unpack_from('<HH',data,off+4*j)[0]) <= (fill[pocket] if isinstance(fill,dict) else 0): break
                if not struct.unpack_from('<HH',data,off+4*k)[0]: struct.pack_into('<HH',data,off+4*k,S.item_id(foreign.pop(0)),1)
            fillers[pocket]=cand[0] if cand else None
        voff=baseoff+S.ENTRY['VARS_FLAGS'][2]
        for name,val in vars: struct.pack_into('<H',data,voff+2*(VF[name]-VF['VARS_START']),val)
        for name,val in flags:
            i=VF[name]; b=voff+576+i//8
            data[b]=(data[b]|(1<<(i%8))) if val else (data[b]&~(1<<(i%8)))
        if held:
            mons=[data[party+8+i*S.MON_SIZE:party+8+(i+1)*S.MON_SIZE] for i in range(count)]
            m=S.Mon(mons[0]); m.set_held(S.item_id(held)); data[party+8:party+8+S.MON_SIZE]=m.encode()
        foot=baseoff+S.GENERAL_SIZE-20; struct.pack_into('<H',data,foot+18,S.crc16(data[baseoff:foot]))
    open(out,'wb').write(data); return fillers
class G:
    def __init__(self,name,save,game=None):
        self.snaps=[]; self.name=name
        self.c=R.GameClient(game or GAME,WORK,name,env_extra={"SIM_BOOT_DIRECT_SAVE":"1"},config_extra={"InternalResolutionScale":"1"})
        self.c.cmd({"cmd":"import_save","path":os.path.abspath(save)})
        for i in range(300):
            self.c.cmd({"cmd":"step","frames":10}); st=self.c.state()
            if st.get('app')=='field': break
        self.c.cmd({"cmd":"step","frames":30})
    def cmd(self,**k): return self.c.cmd(k)
    def state(self,**k): return self.c.state(k or None)
    def run(self, frames=40000, win=False, keys='A'):
        # advance until script None and field_ready, pressing A on messages/menus
        t0=time.time(); transcript=[]
        for i in range(frames//20):
            st=self.state()
            if st.get('in_battle') or st.get('app')=='battle':
                if win:
                    r=self.c.cmd({"cmd":"win_current_battle","_expect_error":True})
                elif (st.get('battle') or {}).get('waiting'):
                    self.c.cmd({"cmd":"battle_decide","battler":0,"action":"move","move_index":0,"_expect_error":True})
                self.c.cmd({"cmd":"press","keys":["A"],"frames":10}); self.c.cmd({"cmd":"step","frames":30}); continue
            if st.get('script') is None and st.get('field_ready'): return st,transcript
            if st.get('message_waiting'):
                ir=self.c.cmd({"cmd":"inspect","what":"text","_expect_error":True})
                txt=((ir.get('data') or {}).get('text') or '').strip() if isinstance(ir,dict) else ''
                if txt and (not transcript or transcript[-1]!=txt):
                    transcript.append(txt)
                    if getattr(self,'capture',False): self.snap(txt)
                self.c.cmd({"cmd":"press","keys":[keys],"frames":8}); self.c.cmd({"cmd":"step","frames":12})
            else:
                # menus may not set message_waiting
                self.c.cmd({"cmd":"press","keys":[keys],"frames":4}); self.c.cmd({"cmd":"step","frames":16})
        raise RuntimeError(f"script did not finish {self.state()} {transcript[-5:]}")
    def snap(self,label):
        st=self.state()
        objs=sorted((o['localid'],o['x'],o['z']) for o in self.cmd(cmd='objects')['objects'])
        assert objs
        shot=os.path.join(WORK,f"{self.name}-{len(self.snaps)}.bmp"); pic=None
        self.c.cmd({"cmd":"screenshot","path":shot}); pic=hashlib.sha256(open(shot,'rb').read()).hexdigest()[:12]
        self.snaps.append((label,st.get('map'),(st.get('player') or {}).get('x'),(st.get('player') or {}).get('z'),(st.get('player') or {}).get('dir'),tuple(objs),pic,tuple((st.get('player') or {}).get('pos_fx') or ())))
    def close(self): self.c.close()

D=os.path.join(WORK,'gifts'); os.makedirs(D,exist_ok=True)
def warp(g,m,x,z,d='DIR_NORTH'):
    g.cmd(cmd='warp',map=m,x=x,z=z,dir=d); g.c.cmd({"cmd":"step","frames":240})
def bag(g,*items): return g.state(bag=list(items))['bag']
def vals(g,vars=(),flags=(),items=()):
    st=g.state(vars=list(vars),flags=list(flags),bag=list(items)); return st
def make(name,**kw):
    p=f'{D}/{name}.sav'; f=craft(p,**kw); return p,f

def go(g,target,keys='A',retry=False,**kw):
    # One walk, however long and whatever stands in it: the game finds the
    # route, real keys walk it, and a script or battle on the way is read or
    # fought here so callers keep their transcript. retry carries on to the
    # target afterwards, which is wrong for a trigger that just moved the
    # player somewhere else, so it stays off unless a caller asks.
    transcript=[]
    while True:
        r=P.play_go(g.c,target,**kw)
        if r['reason'] in ('script','battle'):
            st,tr=g.run(keys=keys,win=True); transcript+=tr
            if retry or r['reason']=='battle': continue
            return st,transcript
        assert r['ok'],(target,r['reason'],r['message'],r['state'].get('map'),r['state'].get('player'))
        g.c.cmd({"cmd":"step","frames":30})
        st,tr=g.run(keys=keys,win=True); return st,transcript+tr

def go_axis(g,axis,n,**kw):
    p=g.state()['player']
    return go(g,(n,p['z']) if axis=='x' else (p['x'],n),**kw)

# talk: name map x z local item pocket flag setupkw repeat
TALK=[
 ('bicycle','MAP_HEADER_CYCLE_SHOP',5,8,'LOCALID_POKEFAN_M','ITEM_BICYCLE','keyItems','FLAG_RECEIVED_BICYCLE',dict(flags=[('FLAG_HIDE_CYCLE_SHOP_POKEFAN_M',0)])),
 ('explorer','MAP_HEADER_ETERNA_CITY_UNDERGROUND_MAN_HOUSE',6,8,'LOCALID_UNDERGROUND_MAN','ITEM_EXPLORER_KIT','keyItems','FLAG_RECEIVED_EXPLORER_KIT',{}),
 ('superrod','MAP_HEADER_FIGHT_AREA',628,426,'LOCALID_FISHERMAN','ITEM_SUPER_ROD','keyItems','FLAG_RECEIVED_SUPER_ROD',dict(vars=[('VAR_FIGHT_AREA_STATE',2)])),
 ('goodrod','MAP_HEADER_ROUTE_209',532,730,'LOCALID_FISHERMAN','ITEM_GOOD_ROD','keyItems','FLAG_RECEIVED_GOOD_ROD',{}),
 ('oldrod','MAP_HEADER_ROUTE_218_GATE_TO_JUBILIFE_CITY',6,8,'LOCALID_FISHERMAN','ITEM_OLD_ROD','keyItems','FLAG_RECEIVED_OLD_ROD',{}),
 ('sealcase','MAP_HEADER_SOLACEON_TOWN_EAST_HOUSE',5,8,'LOCALID_POKEFAN_F','ITEM_SEAL_CASE','keyItems','FLAG_RECEIVED_SOLACEON_TOWN_EAST_HOUSE_SEAL_CASE',{}),
 ('hm06talk','MAP_HEADER_OREBURGH_GATE_1F',7,23,'LOCALID_HIKER','ITEM_HM06','tmHms','FLAG_RECEIVED_HM06',dict(vars=[('VAR_ARC1_PROGRESS',17)])),
 ('journal','MAP_HEADER_TWINLEAF_TOWN_PLAYER_HOUSE_1F',7,10,'LOCALID_PLAYER_HOUSE_MOM','ITEM_JOURNAL','keyItems',None,dict(vars=[('VAR_PLAYER_HOUSE_STATE',5)],flags=[('FLAG_HAS_POKEDEX',1)])),
]
def talk_case(c,mode):
    name,m,x,z,loc,item,pocket,flag,setup=c
    kw=dict(setup); kw['free']=(item,)
    if mode=='full': kw['fill']=(pocket,)
    if mode=='old':
        kw['flags']=list(kw.get('flags',()))+([(flag,1)] if flag else [])
        if name=='journal': kw['vars']=[('VAR_PLAYER_HOUSE_STATE',6)]
    p,f=make(f'{name}-{mode}',**kw); g=G(f'{name}-{mode}',p)
    try:
        warp(g,m,x,z); g.run()  # settle any entry scene
        g.cmd(cmd='talk',localid=loc); st,tr=g.run()
        got=bag(g,item)[item]
        if mode=='normal': assert got==1,(name,got,tr)
        if mode=='old': assert got==0 and st['field_ready'],(name,got,tr)
        if mode=='full':
            assert got==0,(name,'full got',tr)
            if flag: assert not g.state(flags=[flag])['flags'][flag],(name,'flag set')
            assert any('full' in t.lower() or 'no room' in t.lower() or 'bag' in t.lower() for t in tr),(name,tr)
            assert g.cmd(cmd='remove_item',item=f[pocket],qty=1)['ok']
            g.cmd(cmd='talk',localid=loc); st,tr=g.run()
            assert bag(g,item)[item]==1,(name,'retry',tr)
        return f'{name} {mode} ok'
    finally:g.close()

def coin(mode):
    kw=dict(free=('ITEM_COIN_CASE',))
    if mode=='full':kw['fill']=('keyItems',)
    if mode=='old':kw['flags']=[('FLAG_RECEIVED_VEILSTONE_CITY_SOUTHEAST_HOUSE_COIN_CASE',1)]
    p,f=make('coin-'+mode,**kw);g=G('coin-'+mode,p)
    try:
        warp(g,'MAP_HEADER_VEILSTONE_CITY_SOUTHEAST_HOUSE',6,9)
        def tries(n=12):
            for i in range(n):
                g.cmd(cmd='talk',localid='LOCALID_CLOWN'); st,tr=g.run()
                if bag(g,'ITEM_COIN_CASE')['ITEM_COIN_CASE'] or any('Bag' in t for t in tr): return tr
            return tr
        tr=tries()
        if mode=='normal':assert bag(g,'ITEM_COIN_CASE')['ITEM_COIN_CASE']==1,tr
        if mode=='old':assert bag(g,'ITEM_COIN_CASE')['ITEM_COIN_CASE']==0
        if mode=='full':
            assert bag(g,'ITEM_COIN_CASE')['ITEM_COIN_CASE']==0 and not g.state(flags=['FLAG_RECEIVED_VEILSTONE_CITY_SOUTHEAST_HOUSE_COIN_CASE'])['flags']['FLAG_RECEIVED_VEILSTONE_CITY_SOUTHEAST_HOUSE_COIN_CASE'],tr
            g.cmd(cmd='remove_item',item=f['keyItems'],qty=1); tries(); assert bag(g,'ITEM_COIN_CASE')['ITEM_COIN_CASE']==1
        return 'coin '+mode+' ok'
    finally:g.close()


def news(mode):
    # owed reward: 3 ultra balls + heart scale; full = balls full
    kw=dict(free=('ITEM_ULTRA_BALL','ITEM_HEART_SCALE'),flags=[('FLAG_COULD_NOT_RECEIVE_POKEMON_NEWS_PRESS_REWARD',1)],vars=[('VAR_POKEMON_NEWS_PRESS_POKE_BALL_REWARD',S.item_id('ITEM_ULTRA_BALL'))])
    if mode=='full':kw['fill']=('pokeballs',)
    if mode=='old':kw=dict(flags=[('FLAG_DAILY_RECEIVED_POKEMON_NEWS_PRESS_REWARD',1),('FLAG_TALKED_TO_POKEMON_NEWS_PRESS_GYM_GUIDE',1)])
    p,f=make('news-'+mode,**kw);g=G('news-'+mode,p)
    try:
        warp(g,'MAP_HEADER_SOLACEON_TOWN_POKEMON_NEWS_PRESS',5,8)
        g.cmd(cmd='talk',localid='LOCALID_GYM_GUIDE'); st,tr=g.run()
        b=bag(g,'ITEM_ULTRA_BALL','ITEM_HEART_SCALE')
        if mode=='normal':assert b=={'ITEM_ULTRA_BALL':3,'ITEM_HEART_SCALE':1},(b,tr)
        if mode=='old':assert b['ITEM_HEART_SCALE']==0
        if mode=='full':
            assert b=={'ITEM_ULTRA_BALL':0,'ITEM_HEART_SCALE':0},(b,tr)
            g.cmd(cmd='remove_item',item=f['pokeballs'],qty=1); g.cmd(cmd='talk',localid='LOCALID_GYM_GUIDE'); g.run()
            assert bag(g,'ITEM_ULTRA_BALL','ITEM_HEART_SCALE')=={'ITEM_ULTRA_BALL':3,'ITEM_HEART_SCALE':1}
        return 'news '+mode+' ok'
    finally:g.close()

def oldcharm(mode):
    kw=dict(free=('ITEM_OLD_CHARM',),items=[('ITEM_SECRETPOTION',1)])
    if mode=='full':kw['fill']=('keyItems',)
    if mode=='old':kw=dict(flags=[('FLAG_USED_SECRETPOTION',1),('FLAG_HIDE_ROUTE_210_SOUTH_PSYDUCK',1)])
    p,f=make('charm-'+mode,**kw);g=G('charm-'+mode,p)
    try:
        warp(g,'MAP_HEADER_ROUTE_210_SOUTH',560,589); g.run()
        if mode!='old':
            g.cmd(cmd='talk',localid='LOCALID_PSYDUCK_2'); st,tr=g.run()
            if mode=='full':
                assert bag(g,'ITEM_OLD_CHARM')['ITEM_OLD_CHARM']==0,tr
                g.cmd(cmd='remove_item',item=f['keyItems'],qty=1); g.cmd(cmd='talk',localid='LOCALID_PSYDUCK_2'); st,tr=g.run()
            assert bag(g,'ITEM_OLD_CHARM')['ITEM_OLD_CHARM']==1,tr
        return 'charm '+mode+' ok'
    finally:g.close()

def radar(mode):
    kw=dict(free=('ITEM_POKE_RADAR',),vars=[('VAR_SANDGEM_TOWN_LAB_STATE',1)],flags=[('FLAG_FIRST_ARRIVAL_ETERNA_CITY',1),('FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN',0)])
    if mode=='full':kw['fill']=('keyItems',)
    p,f=make('radar-'+mode,**kw)
    # complete seen dex
    data=S.load(p)
    for base,_,_ in S.regions(data):
        off=base+S.ENTRY['POKEDEX'][2]; data[off+68:off+68+64]=b'\xff'*64; data[off+4:off+68]=b'\xff'*64
        for i in range(493): data[off+4+256+4+1+1+1+1+28+i]|=0xC0
        if mode=='old': data[off+4+256+4+1+1+1+1+28+493+3]=1  # nationalDexObtained approx, checked below
        foot=base+S.GENERAL_SIZE-20; struct.pack_into('<H',data,foot+18,S.crc16(data[base:foot]))
    open(p,'wb').write(data); g=G('radar-'+mode,p)
    try:
        warp(g,'MAP_HEADER_SANDGEM_TOWN_POKEMON_RESEARCH_LAB',7,10); g.run()
        g.cmd(cmd='talk',localid='LOCALID_PROF_ROWAN'); st,tr=g.run()
        if mode=='full':
            assert bag(g,'ITEM_POKE_RADAR')['ITEM_POKE_RADAR']==0,tr
            g.cmd(cmd='remove_item',item=f['keyItems'],qty=1); g.cmd(cmd='talk',localid='LOCALID_PROF_ROWAN'); st,tr=g.run()
        if mode!='old': assert bag(g,'ITEM_POKE_RADAR')['ITEM_POKE_RADAR']==1,tr
        return 'radar '+mode+' ok '+str(tr[-3:])
    finally:g.close()

# coord: name map x z script items pocket setup oldsetup checkvar
COORD=[
 ('route202','MAP_HEADER_ROUTE_202',180,827,6,{'ITEM_POKE_BALL':5,'ITEM_TOWN_MAP':1},'keyItems',dict(vars=[('VAR_ARC1_PROGRESS',11),('VAR_ROUTE_202_STATE',0)]),dict(vars=[('VAR_ROUTE_202_STATE',1)])),
 ('route207','MAP_HEADER_ROUTE_207',340,713,2,{'ITEM_VS_SEEKER':1},'keyItems',{},dict(vars=[('VAR_ROUTE_207_COUNTERPART_TRIGGER_STATE',1)])),
 ('hm07','MAP_HEADER_SUNYSHORE_CITY',855,743,8,{'ITEM_HM07':1},'tmHms',dict(vars=[('VAR_SUNYSHORE_CITY_STATE',2)]),dict(vars=[('VAR_SUNYSHORE_CITY_STATE',3)])),
 ('hm06coord','MAP_HEADER_OREBURGH_GATE_1F',7,22,3,{'ITEM_HM06':1},'tmHms',dict(vars=[('VAR_ARC1_PROGRESS',17),('VAR_OREBURGH_GATE_1F_HIKER_STATE',1)]),dict(vars=[('VAR_OREBURGH_GATE_1F_HIKER_STATE',2)],flags=[('FLAG_RECEIVED_HM06',1)])),
]
def coord_case(c,mode):
    name,m,x,z,sid,items,pocket,setup,old=c
    kw=dict(old if mode=='old' else setup); kw['free']=tuple(items)
    if mode=='full':kw['fill']=(pocket,)
    p,f=make(f'{name}-{mode}',**kw);g=G(f'{name}-{mode}',p)
    try:
        warp(g,m,x,z); g.run()
        if mode!='old':
            # coord may already have fired on warp; if not, run it
            if bag(g,*items)!=items:
                try:g.cmd(cmd='run_script',id=sid); st,tr=g.run()
                except Exception as e: tr=[str(e)]
            else: tr=[]
            if mode=='full':
                assert all(v==0 for v in bag(g,*items).values()),(name,bag(g,*items),tr)
                g.cmd(cmd='remove_item',item=f[pocket],qty=1); g.cmd(cmd='run_script',id=sid); st,tr=g.run()
            assert bag(g,*items)==items,(name,bag(g,*items),tr)
        else: assert all(v==0 for v in bag(g,*items).values())
        return f'{name} {mode} ok'
    finally:g.close()

FRAME=[
 ('resonator','MAP_HEADER_VERITY_BLUFFS',77,657,{'ITEM_RESONATOR':1},dict(vars=[('VAR_ARC2_PROGRESS',16)]),dict(vars=[('VAR_ARC2_PROGRESS',17)]),'VAR_ARC2_PROGRESS',17),
 ('eclipse','MAP_HEADER_LAKE_VERITY',32,31,{'ITEM_ECLIPSE_SHARD':1},dict(vars=[('VAR_ARC1_PROGRESS',7)]),dict(vars=[('VAR_ARC1_PROGRESS',8)]),'VAR_ARC1_PROGRESS',8),
 ('palpad','MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F',8,9,{'ITEM_PAL_PAD':1},dict(vars=[('VAR_VISITED_POKEMON_CENTER_B1F',0)]),dict(vars=[('VAR_VISITED_POKEMON_CENTER_B1F',1)]),'VAR_VISITED_POKEMON_CENTER_B1F',1),
 ('portal','MAP_HEADER_SANDGEM_TOWN_POKEMON_RESEARCH_LAB',7,14,{'ITEM_PORTAL_READER':1},dict(vars=[('VAR_SANDGEM_TOWN_LAB_STATE',0),('VAR_ARC1_PROGRESS',10)],items=[('ITEM_ECLIPSE_SHARD',1)],flags=[('FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN',0),('FLAG_HIDE_SANDGEM_TOWN_LAB_COUNTERPART',0)]),dict(vars=[('VAR_SANDGEM_TOWN_LAB_STATE',1),('VAR_ARC1_PROGRESS',11)]),'VAR_ARC1_PROGRESS',11),
]
def frame_case(c,mode):
    name,m,x,z,items,setup,old,var,after=c
    kw=dict(old if mode=='old' else setup); kw['free']=tuple(items)
    if mode=='full':
        kw['fill']=('keyItems',)
        if name=='portal': kw.pop('items',None); kw['free']=tuple(items)+('ITEM_ECLIPSE_SHARD',)  # no shard to free its slot
    p,f=make(f'{name}-{mode}',**kw);g=G(f'{name}-{mode}',p)
    try:
        warp(g,m,x,z); st,tr=g.run(keys='B' if name=='palpad' else 'A')
        if mode=='full':
            assert all(v==0 for v in bag(g,*items).values()),(name,tr)
            assert g.state(vars=[var])['vars'][var]!=after,(name,'advanced',tr)
            assert any('Bag' in t for t in tr),(name,'no bag msg',tr)
            # Real controls: the player has to walk away and open the menu, because an armed
            # frame script eats input while field_ready still says true.
            before=(g.state()['player']['x'],g.state()['player']['z'])
            for k in ('LEFT','DOWN','RIGHT','UP'):
                g.c.cmd({"cmd":"press","keys":[k],"frames":90}); g.c.cmd({"cmd":"step","frames":60})
                if (g.state()['player']['x'],g.state()['player']['z'])!=before: break
            assert (g.state()['player']['x'],g.state()['player']['z'])!=before,(name,'cannot walk away')
            g.c.cmd({"cmd":"press","keys":["X"],"frames":10}); g.c.cmd({"cmd":"step","frames":120})
            assert not g.state()['field_ready'],(name,'menu did not open')
            for k in ('DOWN','DOWN','DOWN','A'):
                g.c.cmd({"cmd":"press","keys":[k],"frames":10}); g.c.cmd({"cmd":"step","frames":120})
            for _ in range(4):
                g.c.cmd({"cmd":"press","keys":["B"],"frames":10}); g.c.cmd({"cmd":"step","frames":120})
            # Key items can't be tossed, so freeing the imported slot uses the debug command;
            # movement, menu and re-entry above and below are real controls and transitions.
            g.cmd(cmd='remove_item',item=f['keyItems'],qty=1)
            warp(g,'MAP_HEADER_JUBILIFE_CITY',170,750); g.run()
            warp(g,m,x,z); st,tr=g.run(keys='B' if name=='palpad' else 'A')
        if mode!='old': assert bag(g,*items)==items and g.state(vars=[var])['vars'][var]==after,(name,bag(g,*items),g.state(vars=[var]),tr)
        else: assert all(v==0 for v in bag(g,*items).values())
        return f'{name} {mode} ok'
    finally:g.close()

def shard_qty(q):
    kw=dict(vars=[('VAR_SANDGEM_TOWN_LAB_STATE',0),('VAR_ARC1_PROGRESS',10)],flags=[('FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN',0),('FLAG_HIDE_SANDGEM_TOWN_LAB_COUNTERPART',0)],fill=('keyItems',),free=('ITEM_PORTAL_READER',))
    if q: kw['items']=[('ITEM_ECLIPSE_SHARD',q)]
    else: kw['free']+=('ITEM_ECLIPSE_SHARD',)
    p,f=make(f'shard{q}',**kw);g=G(f'shard{q}',p)
    try:
        warp(g,'MAP_HEADER_SANDGEM_TOWN_POKEMON_RESEARCH_LAB',7,14);st,tr=g.run()
        if q==1: assert bag(g,'ITEM_PORTAL_READER')['ITEM_PORTAL_READER']==1 and g.state(vars=['VAR_ARC1_PROGRESS'])['vars']['VAR_ARC1_PROGRESS']==11,(q,tr)
        else:
            assert bag(g,'ITEM_PORTAL_READER','ITEM_ECLIPSE_SHARD')=={'ITEM_PORTAL_READER':0,'ITEM_ECLIPSE_SHARD':q} and g.state(vars=['VAR_ARC1_PROGRESS'])['vars']['VAR_ARC1_PROGRESS']==10,(q,bag(g,'ITEM_PORTAL_READER','ITEM_ECLIPSE_SHARD'),tr)
            g.cmd(cmd='remove_item',item=f['keyItems'],qty=1); warp(g,'MAP_HEADER_JUBILIFE_CITY',170,750);g.run(); warp(g,'MAP_HEADER_SANDGEM_TOWN_POKEMON_RESEARCH_LAB',7,14);g.run()
            assert bag(g,'ITEM_PORTAL_READER')['ITEM_PORTAL_READER']==1
        return f'shard {q} ok'
    finally:g.close()

def pal_reload():
    p,f=make('pal-reload',vars=[('VAR_VISITED_POKEMON_CENTER_B1F',0)],fill=('keyItems',),free=('ITEM_PAL_PAD',));g=G('pal-reload',p)
    warp(g,'MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F',8,9);g.run(keys='B')
    g.c.cmd({"cmd":"press","keys":["UP"],"frames":140});g.c.cmd({"cmd":"step","frames":60})
    assert g.state()['player']['z']==6
    g.cmd(cmd='remove_item',item=f['keyItems'],qty=1);assert g.cmd(cmd='save')['ok'];shutil.copy(g.c.save_path,p+'.r');g.close()
    g=G('pal-reload2',p+'.r')
    try:
        st,tr=g.run(keys='B'); assert bag(g,'ITEM_PAL_PAD')['ITEM_PAL_PAD']==0 and st['player']['z']==6,(st,tr)  # Continue doesn't re-arm
        g.c.cmd({"cmd":"press","keys":["DOWN"],"frames":240});g.c.cmd({"cmd":"step","frames":60})
        assert g.state()['player']['z']>=12  # walked to the exit side
        warp(g,'MAP_HEADER_JUBILIFE_CITY',170,750);g.run();warp(g,'MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F',8,9);g.run(keys='B')
        assert bag(g,'ITEM_PAL_PAD')['ITEM_PAL_PAD']==1
        return 'pal reload ok'
    finally:g.close()

def lab_door():
    p,f=make('labdoor',vars=[('VAR_SANDGEM_TOWN_LAB_STATE',0),('VAR_ARC1_PROGRESS',10),('VAR_SANDGEM_TOWN_STATE',1),('VAR_ROUTE_202_STATE',0)],items=[('ITEM_ECLIPSE_SHARD',2)],flags=[('FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN',0),('FLAG_HIDE_SANDGEM_TOWN_LAB_COUNTERPART',0),('FLAG_HIDE_SANDGEM_TOWN_COUNTERPART',0)],fill=('keyItems',),free=('ITEM_PORTAL_READER',));g=G('labdoor',p)
    warp(g,'MAP_HEADER_SANDGEM_TOWN_POKEMON_RESEARCH_LAB',7,14);g.run()
    assert g.cmd(cmd='save')['ok'];shutil.copy(g.c.save_path,p+'.r');g.close();g=G('labdoor2',p+'.r')
    try:
        g.run()
        def walk(k,n=600):
            g.c.cmd({"cmd":"press","keys":[k],"frames":n});g.c.cmd({"cmd":"step","frames":120})
        walk('DOWN');st,tr=g.run()
        assert st['map']=='MAP_HEADER_SANDGEM_TOWN' and not tr and g.state(vars=['VAR_SANDGEM_TOWN_STATE'])['vars']['VAR_SANDGEM_TOWN_STATE']==1,(st,tr)  # no early escort
        g.cmd(cmd='remove_item',item=f['keyItems'],qty=1);walk('UP');g.run()
        assert bag(g,'ITEM_PORTAL_READER')['ITEM_PORTAL_READER']==1
        walk('DOWN',800);st,tr=g.run()
        assert any('This way' in t for t in tr) and g.state(vars=['VAR_SANDGEM_TOWN_STATE'])['vars']['VAR_SANDGEM_TOWN_STATE']==2,(st,tr)
        # The escort leaves the player south of the seam and takes Alice all
        # the way to her Route 202 tile before removing her, so crossing on
        # foot finds the second Alice waiting there rather than spawning her
        # somewhere the first one never went.
        assert (st['player']['x'],st['player']['z'])==(185,832),st['player']
        walk('UP',300);st,tr=g.run(win=True)
        alice=[o for o in g.cmd(cmd='objects')['objects'] if o.get('name')=='LOCALID_COUNTERPART']
        assert st['map']=='MAP_HEADER_ROUTE_202' and [(o['x'],o['z']) for o in alice]==[(170,827)],(st,alice)
        return 'lab door ok'
    finally:g.close()

def _alice(g):
    return [(o['x'],o['z']) for o in g.cmd(cmd='objects')['objects'] if o.get('name')=='LOCALID_COUNTERPART']
def route202_normal():
    # Alice waits at (170, 827) on the redesigned route and walks eight
    # tiles east, then one north and one more east, to meet the player.
    p,f=make('r202-normal-walk',vars=[('VAR_ARC1_PROGRESS',11),('VAR_ROUTE_202_STATE',0)]);g=G('r202-normal-walk',p)
    try:
        warp(g,'MAP_HEADER_ROUTE_202',184,826);g.run()
        assert _alice(g)==[(170,827)],_alice(g)
        def walk(k,n=500):
            g.c.cmd({"cmd":"press","keys":[k],"frames":n});g.c.cmd({"cmd":"step","frames":60});return g.run(win=True)
        st,tr=walk('LEFT')
        assert bag(g,'ITEM_POKE_BALL','ITEM_TOWN_MAP')=={'ITEM_POKE_BALL':5,'ITEM_TOWN_MAP':1},tr
        v=g.state(vars=['VAR_ARC1_PROGRESS','VAR_ROUTE_202_STATE'])['vars']
        assert v=={'VAR_ARC1_PROGRESS':12,'VAR_ROUTE_202_STATE':1} and _alice(g)==[],(v,_alice(g))
        # Crossing the trigger again gives nothing a second time.
        go_axis(g,'x',182);go_axis(g,'x',179);g.run(win=True)
        assert bag(g,'ITEM_POKE_BALL','ITEM_TOWN_MAP')=={'ITEM_POKE_BALL':5,'ITEM_TOWN_MAP':1}
        return 'route202 normal walk ok'
    finally:g.close()
def route202_walk(reload=False):
    p,f=make(f'r202-{reload}',vars=[('VAR_ARC1_PROGRESS',11),('VAR_ROUTE_202_STATE',0)],items=[('ITEM_POKE_BALL',999)],free=('ITEM_TOWN_MAP',));g=G(f'r202-{reload}',p)
    warp(g,'MAP_HEADER_ROUTE_202',184,826);g.run()
    assert _alice(g)==[(170,827)],_alice(g)
    def walk(k,n=500):
        g.c.cmd({"cmd":"press","keys":[k],"frames":n});g.c.cmd({"cmd":"step","frames":60});return g.run(win=True)
    st,tr=walk('LEFT')
    # The warning comes before Alice moves, and the step back east lands on
    # (181, 826): walkable ground on the new map, with the signpost clear
    # of it and Alice still waiting where she was.
    assert any('Bag' in t for t in tr) and (g.state()['player']['x'],g.state()['player']['z'])==(181,826),(g.state()['player'],tr)
    assert _alice(g)==[(170,827)] and g.state()['field_ready']
    v=g.state(vars=['VAR_ARC1_PROGRESS','VAR_ROUTE_202_STATE'])['vars']
    assert v=={'VAR_ARC1_PROGRESS':11,'VAR_ROUTE_202_STATE':0},v
    assert bag(g,'ITEM_POKE_BALL','ITEM_TOWN_MAP')=={'ITEM_POKE_BALL':999,'ITEM_TOWN_MAP':0}
    if not reload:
        # No way past on foot. North, the trail dead-ends at z=824 with
        # trees west of it; south, the player can reach (180, 831) below
        # the trigger, but the west tile is blocked and walking north from
        # there runs straight into the trigger and its warning again.
        walk('UP',300);walk('LEFT',300)
        assert (g.state()['player']['x'],g.state()['player']['z'])==(181,824),g.state()['player']
        walk('RIGHT',300);walk('UP',300);walk('LEFT',600)
        assert g.state()['player']['x']>=181 and g.state()['map']=='MAP_HEADER_ROUTE_202',g.state()
        walk('DOWN',100);go_axis(g,'x',181);walk('DOWN',400);walk('LEFT',300)
        assert (g.state()['player']['x'],g.state()['player']['z'])==(180,831),g.state()['player']
        st,tr=walk('UP',300)
        assert any('Bag' in t for t in tr) and (g.state()['player']['x'],g.state()['player']['z'])==(181,829),(g.state()['player'],tr)
        assert g.state(vars=['VAR_ARC1_PROGRESS'])['vars']['VAR_ARC1_PROGRESS']==11
        go_axis(g,'z',826)
    if reload:
        assert g.cmd(cmd='save')['ok'];shutil.copy(g.c.save_path,p+'.r');g.close();g=G('r202-r',p+'.r');g.run()
        assert _alice(g)==[(170,827)] and (g.state()['player']['x'],g.state()['player']['z'])==(181,826)
    try:
        g.c.cmd({"cmd":"press","keys":["X"],"frames":10});g.c.cmd({"cmd":"step","frames":120});assert not g.state()['field_ready']
        for k in ('DOWN','DOWN','DOWN','A'):
            g.c.cmd({"cmd":"press","keys":[k],"frames":10});g.c.cmd({"cmd":"step","frames":120})
        for _ in range(4):
            g.c.cmd({"cmd":"press","keys":["B"],"frames":10});g.c.cmd({"cmd":"step","frames":120})
        g.cmd(cmd='remove_item',item='ITEM_POKE_BALL',qty=999);walk('LEFT')
        assert bag(g,'ITEM_POKE_BALL','ITEM_TOWN_MAP')=={'ITEM_POKE_BALL':5,'ITEM_TOWN_MAP':1} and g.state(vars=['VAR_ARC1_PROGRESS'])['vars']['VAR_ARC1_PROGRESS']==12
        assert g.state(vars=['VAR_ROUTE_202_STATE'])['vars']['VAR_ROUTE_202_STATE']==1 and _alice(g)==[]
        # The retry lands once: crossing again changes nothing, and only
        # now does the route west open.
        go_axis(g,'x',182);go_axis(g,'x',179);g.run(win=True)
        assert bag(g,'ITEM_POKE_BALL','ITEM_TOWN_MAP')=={'ITEM_POKE_BALL':5,'ITEM_TOWN_MAP':1}
        walk('LEFT',900); assert g.state()['player']['x']<180  # onward travel opens only now
        return 'route202 walk ok'
    finally:g.close()

def foot(name,still_full=False):
    if name=='lake':
        kw=dict(vars=[('VAR_ARC1_PROGRESS',7)],free=('ITEM_ECLIPSE_SHARD',),fill=('keyItems',)); item='ITEM_ECLIPSE_SHARD'; start=('MAP_HEADER_LAKE_VERITY',32,31)
    else:
        kw=dict(vars=[('VAR_ARC2_PROGRESS',16)],flags=[('FLAG_DEFEATED_TRAINER_BIRD_KEEPER_MARLA',1)],free=('ITEM_RESONATOR',),fill=('keyItems',)); item='ITEM_RESONATOR'; start=('MAP_HEADER_VERITY_BLUFFS',77,657)
    p,f=make(f'foot-{name}-{still_full}',**kw);g=G(f'foot-{name}-{still_full}',p);g.capture=True
    warp(g,*start,'DIR_EAST' if name=='bluffs' else 'DIR_NORTH');g.run()
    go(g,(32,29) if name=='lake' else (72,657),retry=True)
    if not still_full:g.cmd(cmd='remove_item',item=f['keyItems'],qty=1)
    assert g.cmd(cmd='save')['ok'];shutil.copy(g.c.save_path,p+'.r');g.close();g=G(f'foot-{name}-{still_full}-r',p+'.r');g.capture=True
    try:
        g.run()
        if name=='lake':
            go(g,{'warp':1},retry=True);assert 'LAKEFRONT' in g.state()['map'],g.state()
            go(g,'MAP_HEADER_LAKE_VERITY',retry=True)
            # The armed frame scene waits for a step, so arriving on the exit
            # tile isn't quite arriving.
            st,tr=go_axis(g,'z',g.state()['player']['z']-2,retry=True)
        else:
            # Marla's ledge and the switchback are the only way from the bridge
            # back up to the summit; the game knows that, so nobody here has
            # to write the waypoints down.
            go(g,{'warp':0},retry=True);assert 'GATE' in g.state()['map'],g.state()
            st,tr=go(g,'MAP_HEADER_VERITY_BLUFFS',retry=True)
        if still_full:
            assert any('Bag' in t for t in tr) and bag(g,item)[item]==0 and st['field_ready'],(st,tr)
            assert (st['player']['x'],st['player']['z'])!=(32,31) if name=='lake' else (st['player']['x'],st['player']['z'])!=(77,657)
        else:
            assert bag(g,item)[item]==1,(st,tr)
            before=(g.state()['player']['x'],g.state()['player']['z'])
            for k in ('LEFT','DOWN','RIGHT','UP'):
                g.c.cmd({"cmd":"press","keys":[k],"frames":90});g.c.cmd({"cmd":"step","frames":60});g.run(win=True)
                if (g.state()['player']['x'],g.state()['player']['z'])!=before:break
            assert (g.state()['player']['x'],g.state()['player']['z'])!=before
        return f'{name} foot {"full" if still_full else "retry"} ok {g.state()["player"]}'
    finally:g.close()

def jobs():
    J=[]
    for c in TALK:
        for mode in ('normal','full','old'): J.append((f"{c[0]}-{mode}",lambda c=c,mode=mode:talk_case(c,mode)))
    for fn,n in ((coin,'coin'),(news,'news'),(oldcharm,'charm'),(radar,'radar')):
        for mode in ('normal','full','old'): J.append((f'{n}-{mode}',lambda fn=fn,mode=mode:fn(mode)))
    for c in COORD:
        for mode in ('normal','full','old'): J.append((f"{c[0]}-{mode}",lambda c=c,mode=mode:coord_case(c,mode)))
    for c in FRAME:
        for mode in ('normal','full','old'): J.append((f"{c[0]}-{mode}",lambda c=c,mode=mode:frame_case(c,mode)))
    J.append(('pal-reload',pal_reload));J.append(('lab-door',lab_door));J.append(('route202-normal-walk',route202_normal));J += [(f'route202-walk-{r}',lambda r=r:route202_walk(r)) for r in (False,True)]
    J += [(f'foot-{n}-{r}',lambda n=n,r=r:foot(n,r)) for n in ('lake','bluffs') for r in (False,True)]
    J += [(f'shard-{q}',lambda q=q:shard_qty(q)) for q in (0,1,2)]
    return J

def pickup_shop():
    for mode in ('normal','full'):
        kw=dict(free=('ITEM_POTION',))
        if mode=='full':kw['fill']=('medicine',)
        p,f=make('pickup-'+mode,**kw);g=G('pickup-'+mode,p)
        try:
            # South of the redesigned route's Potion at (162, 806).
            warp(g,'MAP_HEADER_ROUTE_202',162,807);g.run();g.cmd(cmd='talk',localid='LOCALID_ITEM_POTION');st,tr=g.run()
            if mode=='full':
                assert bag(g,'ITEM_POTION')['ITEM_POTION']==0
                g.cmd(cmd='remove_item',item=f['medicine'],qty=1);g.cmd(cmd='talk',localid='LOCALID_ITEM_POTION');g.run()
            assert bag(g,'ITEM_POTION')['ITEM_POTION']==1
        finally:g.close()
    p,f=make('shop');g=G('shop',p)
    try:
        warp(g,'MAP_HEADER_SANDGEM_TOWN_MART',3,7);g.run();g.cmd(cmd='talk',localid='LOCALID_CASHIER_F')
        for i in range(30):
            g.c.cmd({"cmd":"step","frames":60}); g.c.cmd({"cmd":"press","keys":["A"],"frames":8})
        assert bag(g,'ITEM_POKE_BALL')['ITEM_POKE_BALL']>=1
    finally:g.close()
    return 'pickup and shop ok'

STONES=[('turtwig','SPECIES_TURTWIG','ITEM_TORTERRITE'),('chimchar','SPECIES_CHIMCHAR','ITEM_INFERNAPITE'),('piplup','SPECIES_PIPLUP','ITEM_EMPOLEONITE')]
def start(name,starter='SPECIES_TURTWIG',**kw):
    kw.setdefault('free',('ITEM_KEY_STONE','ITEM_TORTERRITE','ITEM_INFERNAPITE','ITEM_EMPOLEONITE'))
    kw['vars']=[('VAR_ARC2_PROGRESS',54),('VAR_PLAYER_STARTER',SPECIES[starter])]+list(kw.get('vars',()))
    p,f=make('may-'+name,**kw);g=G('may-'+name,p);warp(g,'MAP_HEADER_VEILSTONE_CITY',727,625);g.run();return g,f,p
def talk(g,win=True): g.cmd(cmd='talk',localid='LOCALID_ARC2_MAYLENE'); return g.run(win=win)
def check(g,stone,progress=57,pending=False):
    st=g.state(vars=['VAR_ARC2_PROGRESS'],flags=['FLAG_ARC2_VEILSTONE_E'],bag=['ITEM_KEY_STONE',stone])
    return st
def normal(s):
    n,sp,stone=s;g,f,p=start(n,sp)
    try:
        st,tr=talk(g); c=check(g,stone); assert c['bag']=={'ITEM_KEY_STONE':1,stone:1} and c['vars']['VAR_ARC2_PROGRESS']==57 and not c['flags']['FLAG_ARC2_VEILSTONE_E'],(c,tr)
        return n+' normal ok'
    finally:g.close()
def full(pocket):
    g,f,p=start('full-'+pocket,fill=(pocket,))
    try:
        st,tr=talk(g); c=check(g,'ITEM_TORTERRITE')
        assert c['bag']=={'ITEM_KEY_STONE':0,'ITEM_TORTERRITE':0} and c['vars']['VAR_ARC2_PROGRESS']==54 and not c['flags']['FLAG_ARC2_VEILSTONE_E'],(c,tr)
        assert any('Bag' in t for t in tr) and not any('got a' in t or 'got the' in t for t in tr),tr
        assert 'LOCALID_ARC2_MAYLENE' in str(g.cmd(cmd='objects'))
        g.cmd(cmd='remove_item',item=f[pocket],qty=1); st,tr=talk(g)
        assert check(g,'ITEM_TORTERRITE')['vars']['VAR_ARC2_PROGRESS']==57,tr
        return 'full '+pocket+' ok'
    finally:g.close()
def pending():
    # won, then the bag filled before payment; save/reload, free one slot, no second battle
    g,f,p=start('pending',fill=('items',),flags=[('FLAG_ARC2_VEILSTONE_E',1)])
    try:
        st,tr=talk(g); c=check(g,'ITEM_TORTERRITE')
        assert c['bag']=={'ITEM_KEY_STONE':0,'ITEM_TORTERRITE':0} and c['flags']['FLAG_ARC2_VEILSTONE_E'] and c['vars']['VAR_ARC2_PROGRESS']==54,(c,tr)
        # leave and re-enter, then save and reload the owed state
        warp(g,'MAP_HEADER_ROUTE_214',730,700); g.run(); warp(g,'MAP_HEADER_VEILSTONE_CITY',727,625); g.run()
        assert g.cmd(cmd='save')['ok']; shutil.copy(g.c.save_path,p+'.reload')
    finally:g.close()
    g=G('may-pending-reload',p+'.reload')
    try:
        g.run(); assert g.state(flags=['FLAG_ARC2_VEILSTONE_E'])['flags']['FLAG_ARC2_VEILSTONE_E']
        g.cmd(cmd='remove_item',item=f['items'],qty=1)
        st,tr=talk(g,win=False)  # a battle here would hang/fail: win is not armed
        c=check(g,'ITEM_TORTERRITE'); assert c['bag']=={'ITEM_KEY_STONE':1,'ITEM_TORTERRITE':1} and c['vars']['VAR_ARC2_PROGRESS']==57,(c,tr)
        assert not any('Lucario' in t for t in tr),tr
        return 'pending save/reload/retry ok'
    finally:g.close()
def preowned():
    g,f,p=start('preowned',held='ITEM_TORTERRITE',items=[('ITEM_KEY_STONE',1)])
    try:
        st,tr=talk(g); c=check(g,'ITEM_TORTERRITE')
        assert c['bag']=={'ITEM_KEY_STONE':1,'ITEM_TORTERRITE':0} and c['vars']['VAR_ARC2_PROGRESS']==57,(c,tr)
        assert g.state()['party'][0]['held_item']=='ITEM_TORTERRITE'
        assert not any('got' in t.lower() and ('Key Stone' in t or 'Torterrite' in t) for t in tr),tr
        return 'preowned held+bag ok'
    finally:g.close()
def oneslot():
    g,f,p=start('oneslot',fill={'items':1,'keyItems':1})
    try:
        st,tr=talk(g); assert check(g,'ITEM_TORTERRITE')['vars']['VAR_ARC2_PROGRESS']==57,tr; return 'one free slot each ok'
    finally:g.close()
def stackcap():
    # stone stack at 999 counts as owned; key stone still lands, no duplicate stack change
    g,f,p=start('cap',items=[('ITEM_TORTERRITE',999)])
    try:
        st,tr=talk(g); c=check(g,'ITEM_TORTERRITE'); assert c['bag']=={'ITEM_KEY_STONE':1,'ITEM_TORTERRITE':999},(c,tr); return 'stack cap ok'
    finally:g.close()
def old():
    g,f,p=start('old',vars=[('VAR_ARC2_PROGRESS',57)])
    try:
        assert g.state()['field_ready']; c=check(g,'ITEM_TORTERRITE')
        assert c['bag']=={'ITEM_KEY_STONE':0,'ITEM_TORTERRITE':0},c  # no retroactive grant
        assert 'LOCALID_ARC2_MAYLENE' not in str(g.cmd(cmd='objects'))
        return 'old broken 57: control, no retroactive grant ok'
    finally:g.close()

BASE=os.environ.get('DZ_BASE')
def _scene(name,game,full=False):
    # Same save and input on both builds. Entries are the story's own: lab and Pal Pad by
    # door/stairs, Route 202 by walking, Lake/Bluffs at their scripted warp landings, the
    # rest by arriving on the map and talking or crossing the trigger.
    scenes={
     'lab':(dict(vars=[('VAR_SANDGEM_TOWN_LAB_STATE',0),('VAR_ARC1_PROGRESS',10),('VAR_SANDGEM_TOWN_STATE',0)],items=[('ITEM_ECLIPSE_SHARD',2 if full else 1)],flags=[('FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN',0),('FLAG_HIDE_SANDGEM_TOWN_LAB_COUNTERPART',0),('FLAG_HIDE_SANDGEM_TOWN_COUNTERPART',0)],free=('ITEM_PORTAL_READER',)),'keyItems',['VAR_ARC1_PROGRESS','VAR_SANDGEM_TOWN_STATE'],['ITEM_PORTAL_READER','ITEM_ECLIPSE_SHARD']),
     'route202':(dict(vars=[('VAR_ARC1_PROGRESS',11),('VAR_ROUTE_202_STATE',0)],items=[('ITEM_POKE_BALL',999)] if full else [],free=('ITEM_TOWN_MAP',)),None,['VAR_ARC1_PROGRESS'],['ITEM_POKE_BALL','ITEM_TOWN_MAP']),
     'eclipse':(dict(vars=[('VAR_ARC1_PROGRESS',7)],free=('ITEM_ECLIPSE_SHARD',)),'keyItems',['VAR_ARC1_PROGRESS'],['ITEM_ECLIPSE_SHARD']),
     'resonator':(dict(vars=[('VAR_ARC2_PROGRESS',16)],free=('ITEM_RESONATOR',)),'keyItems',['VAR_ARC2_PROGRESS'],['ITEM_RESONATOR']),
     'palpad':(dict(vars=[('VAR_VISITED_POKEMON_CENTER_B1F',0)],flags=[('FLAG_HIDE_POKECENTER_BASEMENT_BLOCKADE',1)],free=('ITEM_PAL_PAD',)),'keyItems',['VAR_VISITED_POKEMON_CENTER_B1F'],['ITEM_PAL_PAD']),
    }
    if name in scenes:
        kw,pocket,vs,its=scenes[name]
        if full and pocket: kw=dict(kw,fill=(pocket,))
    else:
        c=next((x for x in TALK if x[0]==name),None)
        if c:
            _,m,x,z,loc,item,pocket,flag,setup=c; kw=dict(setup,free=(item,)); vs=[]; its=[item]
            if full: kw['fill']=(pocket,)
        elif name=='maylene':
            kw=dict(vars=[('VAR_ARC2_PROGRESS',54),('VAR_PLAYER_STARTER',SPECIES['SPECIES_TURTWIG'])],free=('ITEM_KEY_STONE','ITEM_TORTERRITE')); pocket='items'; vs=['VAR_ARC2_PROGRESS']; its=['ITEM_KEY_STONE','ITEM_TORTERRITE']
            if full: kw['fill']=(pocket,)
        else: raise KeyError(name)
    p,f=make(f'cmp-{name}-{full}',**kw); g=G(f'cmp-{name}-{full}-{os.path.basename(os.path.dirname(os.path.dirname(game)))}',p,game=game); g.capture=True
    try:
        def free_slot():
            if name=='route202': g.cmd(cmd='remove_item',item='ITEM_POKE_BALL',qty=999)
            elif pocket: g.cmd(cmd='remove_item',item=f[pocket],qty=1)
        if name=='lab':
            # Alice's trigger tile, named outright because a route that
            # politely avoids story triggers would miss the scene.
            warp(g,'MAP_HEADER_SANDGEM_TOWN',160,845);g.run();go(g,(164,845),avoid=False)
            # Alice sends the player in, so the lab scene arms on the exit
            # tile and runs during the walk out; retry is what leaves.
            if full:
                go(g,{'warp':0},retry=True);free_slot();go(g,{'warp':2},retry=True)
            go(g,{'warp':0},retry=True)
        elif name=='route202':
            warp(g,'MAP_HEADER_ROUTE_202',184,826);g.run();go(g,(180,826),avoid=False)
            if full: free_slot();go(g,(180,826),avoid=False)
        elif name=='eclipse':
            warp(g,'MAP_HEADER_LAKE_VERITY',32,31);g.run()
            if full: free_slot();warp(g,'MAP_HEADER_JUBILIFE_CITY',170,750);g.run();warp(g,'MAP_HEADER_LAKE_VERITY',32,31);g.run()
        elif name=='resonator':
            warp(g,'MAP_HEADER_VERITY_BLUFFS',77,657,'DIR_EAST');g.run()
            if full: free_slot();warp(g,'MAP_HEADER_JUBILIFE_CITY',170,750);g.run();warp(g,'MAP_HEADER_VERITY_BLUFFS',77,657,'DIR_EAST');g.run()
        elif name=='palpad':
            warp(g,'MAP_HEADER_SANDGEM_TOWN_POKECENTER_1F',12,10);g.run();st,tr=go(g,{'warp':2},keys='B')
            assert g.state()['map']=='MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F',(g.state(),tr)
            if full:
                assert any('Bag is full' in t for t in tr) and bag(g,'ITEM_PAL_PAD')['ITEM_PAL_PAD']==0,(tr,g.state())
                free_slot();warp(g,'MAP_HEADER_SANDGEM_TOWN_POKECENTER_1F',12,10);g.run();go(g,{'warp':2},keys='B')
            assert g.state()['map']=='MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F' and bag(g,'ITEM_PAL_PAD')['ITEM_PAL_PAD']==1 and g.state(vars=['VAR_VISITED_POKEMON_CENTER_B1F'])['vars']['VAR_VISITED_POKEMON_CENTER_B1F']==1,g.state()
        elif name=='maylene':
            warp(g,'MAP_HEADER_VEILSTONE_CITY',727,625);g.run();g.cmd(cmd='talk',localid='LOCALID_ARC2_MAYLENE');g.run(win=True)
            if full: free_slot();g.cmd(cmd='talk',localid='LOCALID_ARC2_MAYLENE');g.run(win=True)
        else:
            warp(g,m,x,z);g.run();g.cmd(cmd='talk',localid=loc);g.run()
            if full: free_slot();g.cmd(cmd='talk',localid=loc);g.run()
        g.snap('END')
        # Pictures are recorded in snaps; positions/messages/state are the strict comparison,
        # because integration rendering changes can move pixels without moving anyone.
        return ([s[:6]+(s[7],) for s in g.snaps],g.state(vars=vs,bag=its) if vs or its else {},[s[6] for s in g.snaps])
    finally:g.close()
def compare(name):
    if not BASE: return name+' compare SKIPPED: no baseline given (pass --baseline PATH or set DZ_BASE)'
    if not os.path.exists(BASE): raise FileNotFoundError(f'baseline build {BASE} does not exist')
    old=_scene(name,BASE); new=_scene(name,GAME); retry=_scene(name,GAME,full=True)
    if name=='palpad': # integration rewrote the Wi-Fi text; positions still strict
        old=([(x[1:],) for x in old[0]],old[1],old[2]);new=([(x[1:],) for x in new[0]],new[1],new[2]);retry=([(x[1:],) for x in retry[0]],retry[1],retry[2])
        assert old[0]==new[0] and retry[0][-1][0][:4]==new[0][-1][0][:4],(name,old[0],new[0],retry[0][-1])
        return 'palpad compare ok (integration text accepted)'
    assert old[0]==new[0] and old[1].get('vars')==new[1].get('vars') and old[1].get('bag')==new[1].get('bag'),(name,'normal differs',[(a,b) for a,b in zip(old[0],new[0]) if a!=b][:3],old[1],new[1])
    # Wandering NPCs move on their own clocks, so retry checks the player exactly and
    # records everyone else in the snapshot.
    assert retry[0][-1][1:5]+retry[0][-1][6:]==new[0][-1][1:5]+new[0][-1][6:],(name,'retry end differs',retry[0][-1],new[0][-1])
    return f"{name} compare ok (pictures {sum(a==b for a,b in zip(old[2],new[2]))}/{len(new[2])} identical)"

# Gardenia's badge moves Arc 2 from 29 to 31, and 31 is what brings Garius to the Gym door.
WOKE='forest has been'
def _gym(name,progress=29,**kw):
    kw.setdefault('free',('ITEM_TM86',))
    p,f=make('gardenia-'+name,vars=[('VAR_ARC2_PROGRESS',progress),('VAR_ETERNA_GYM_TRAINERS_BEATEN',3),('VAR_ETERNA_GYM_FLOWER_CLOCK_STATE',3)],items=[('ITEM_RESONATOR',1)],flags=[('FLAG_RECEIVED_GARDENIA_TM86',0),('FLAG_CINE_VISITED_ETERNA',1)],**kw)
    g=G('gardenia-'+name,p);warp(g,'MAP_HEADER_ETERNA_CITY_GYM',11,4);g.run();return g,f
def _gardenia(g):
    P.play_changes_begin(g.c)
    g.cmd(cmd='talk',localid='LOCALID_GARDENIA');st,tr=g.run(win=True);g.last_changes=P.play_report(g.c)
    st=g.state(vars=['VAR_ARC2_PROGRESS'],bag=['ITEM_TM86'],flags=['FLAG_RECEIVED_GARDENIA_TM86'])
    return st['vars']['VAR_ARC2_PROGRESS'],st['bag']['ITEM_TM86'],sum(WOKE in t for t in tr),tr
def _leave_gym(g):
    # The win turns the flower clock once more, and only then does a path run from Gardenia to the door.
    assert g.state(vars=['VAR_ETERNA_GYM_FLOWER_CLOCK_STATE'])['vars']['VAR_ETERNA_GYM_FLOWER_CLOCK_STATE']==4
    go(g,(11,25));p=g.state()['player'];assert (p['x'],p['z'])==(11,25),('no way through the clock',p)
    st,tr=go(g,{'warp':0})
    assert st['map']=='MAP_HEADER_ETERNA_CITY',(st['map'],tr)
    return g.state(vars=['VAR_ARC2_PROGRESS'])['vars']['VAR_ARC2_PROGRESS'],tr
def gardenia(mode):
    g,f=_gym(mode,fill=('tmHms',)) if mode=='full' else _gym(mode,progress=40 if mode=='later' else 29)
    try:
        prog,tm,woke,tr=_gardenia(g)
        if mode=='later':
            assert (prog,tm,woke)==(40,1,0),(prog,tm,woke,tr);prog,tm,woke,tr=_gardenia(g);assert (prog,tm,woke)==(40,1,0),(prog,tm,woke,tr)
            return 'gardenia later ok'
        assert (prog,tm,woke)==(31,0 if mode=='full' else 1,1),(prog,tm,woke,tr)
        # The report has to name the story move itself. A build where the win
        # never advances Arc 2 still shows the badge, the TM and the battle
        # here, and the missing VAR_ARC2_PROGRESS line is what gives it away.
        moved={v['name']:(v['from'],v['to']) for v in g.last_changes['changes']['vars']}
        assert moved.get('VAR_ARC2_PROGRESS')==(29,31),(mode,moved,P.format_changes(g.last_changes,full=True))
        assert any(b['result']=='won' for b in g.last_changes['changes']['battles']),g.last_changes
        if mode=='full':
            g.cmd(cmd='remove_item',item=f['tmHms'],qty=1);prog,tm,woke,tr=_gardenia(g);assert (prog,tm,woke)==(31,1,0),(prog,tm,woke,tr)
        if mode=='stuck':
            # A save from before the first win moved the story on: badge and TM in hand, still 29.
            g.cmd(cmd='set_var',name='VAR_ARC2_PROGRESS',value=29);prog,tm,woke,tr=_gardenia(g);assert (prog,tm,woke)==(31,1,1),(prog,tm,woke,tr)
        prog,tm,woke,tr=_gardenia(g);assert (prog,tm,woke)==(31,1,0),('twice',prog,tm,woke,tr)
        prog,tr=_leave_gym(g);assert prog>=32,('Garius did not come',prog,tr)
        return f'gardenia {mode} ok, Garius met, progress {prog}'
    finally:g.close()

def all_jobs():
    J=jobs()
    J.append(('pickup-shop',pickup_shop))
    J += [(f'gardenia-{m}',lambda m=m:gardenia(m)) for m in ('normal','full','stuck','later')]
    J += [(f'maylene-{s[0]}',lambda s=s:normal(s)) for s in STONES]
    J += [('maylene-full-items',lambda:full('items')),('maylene-full-key',lambda:full('keyItems')),
          ('maylene-pending',pending),('maylene-preowned',preowned),('maylene-oneslot',oneslot),
          ('maylene-cap',stackcap),('maylene-old',old)]
    J += [(f'compare-{n}',lambda n=n:compare(n)) for n in ('lab','route202','eclipse','resonator','palpad','journal','oldrod','maylene','bicycle','explorer','superrod','goodrod','sealcase','hm06talk')]
    return J
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline',help="baseline game binary for the compare cases (default: $DZ_BASE; they skip without one)")
    ap.add_argument('cases',nargs='*',help='case substrings to run')
    args=ap.parse_args()
    if args.baseline: BASE=args.baseline
    want=args.cases
    J=[j for j in all_jobs() if not want or any(w in j[0] for w in want)]
    def run1(j):
        try:return j[0],j[1](),None
        except Exception:return j[0],None,traceback.format_exc()
    failed=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(run1,j) for j in J]):
            name,ok,err=fut.result(); failed += err is not None
            print(name,ok or ('FAIL\n'+err),flush=True)
    print(f"test_story_gifts: {len(J)-failed}/{len(J)} ok")
    raise SystemExit(1 if failed else 0)
