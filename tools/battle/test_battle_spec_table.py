#!/usr/bin/env python3
"""Every Battle Lab shape, flag and short side: start it or refuse it clearly.

The final battle type isn't the name in the spec. A trainer record can add
doubles, a redundant double flag changes nothing, and totem only means
something for wild shapes, so this walks the whole table rather than the
cases that happened to break. Accepted rows must reach the first command
menu and return to the field; refused rows must say why and move nothing.
"""
import argparse,concurrent.futures,glob,itertools,json,os,sys,tempfile
ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),"..",".."))
sys.path.insert(0,os.path.join(ROOT,"tools","dazzling"))
from repro_lib import ReproSession
MON=[{"species":"SPECIES_INFERNAPE","level":50,"moves":["MOVE_FLARE_BLITZ"]},
 {"species":"SPECIES_GARCHOMP","level":50,"moves":["MOVE_EARTHQUAKE"]}]
WILD=[{"species":"SPECIES_BIDOOF","level":10,"moves":["MOVE_TACKLE"]},
 {"species":"SPECIES_STARLY","level":10,"moves":["MOVE_QUICK_ATTACK"]}]
def rows():
 out=[]
 for typ in ("wild","trainer","double","totem","trainer_double","tag","partner","partner_trainer"):
  records=[10,237] if typ in ("trainer","trainer_double") else [None]
  for record,double,totem,player,opponent in itertools.product(records,(False,True),(False,True),(1,2),(1,2)):
   spec={"battle_type":typ,"seed":42,"player":MON[:player],"opponent":WILD[:opponent],
         "opponent2":WILD[1:]}
   if double: spec["double"]=True
   if totem: spec["totem"]=True
   if record: spec["trainer_id"]=record
   if typ in ("tag","partner_trainer"): spec.update(trainer_id=796,trainer_id2=797)
   if typ in ("partner","partner_trainer"): spec["partner_id"]=608
   out.append((f"{typ} record={record} double={int(double)} totem={int(totem)} player={player} opponent={opponent}",spec))
 return out
def worker(args):
 build,index,chunk=args;problems=[];accepted=rejected=0
 with tempfile.TemporaryDirectory() as out:
  with ReproSession(build_dir=build,save=os.path.join(ROOT,"tools/dazzling/test/fixtures/fixture_field.sav"),
    layout="wide",renderer="gpu",cine=False,resolution_scale=1,seed=12345,rtc="2026-01-02T12:00:00",
    out_dir=out,extra_env={"SIM_HEADLESS_INTERACTIVE_FX":"1","SIM_FX_REMASTER":"1","SIM_WATCHDOG_SEC":"0","SIM_BATTLE_FAST":"1"}) as s:
   s.boot_to_field()
   for name,spec in chunk:
    p=os.path.join(out,"spec.json");json.dump(spec,open(p,"w"))
    r=s.cmd({"cmd":"start_battle","spec_path":p})
    if not r.get("ok"):
     rejected+=1
     if not r.get("error","").startswith("start_battle:"): problems.append(f"{name}: unclear refusal {r}")
     if s.state().get("app")!="field": problems.append(f"{name}: refusal left the field")
     continue
    accepted+=1;menu=False
    for i in range(300):
     st=s.state()
     if st.get("app")=="battle" and (st.get("battle") or {}).get("waiting"): menu=True;break
     if i%4==3: s.press(["A"],frames=6)
     s.step(30)
    if not menu: problems.append(f"{name}: accepted but never reached the first menu");break
    s.cmd({"cmd":"win_current_battle"})
    for i in range(300):
     if s.state().get("app")=="field": break
     if i%4==3: s.press(["A"],frames=6)
     s.step(30)
    if s.state().get("app")!="field": problems.append(f"{name}: didn't return to the field");break
    s.step(60)
 return accepted,rejected,problems
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--build-dir",required=True);ap.add_argument("--jobs",type=int,default=4);a=ap.parse_args()
 table=rows()
 # Every spec the repository already ships has to keep working.
 for path in sorted(glob.glob(os.path.join(ROOT,"tools/battle/specs/*.json"))
                     +glob.glob(os.path.join(ROOT,"tools/dazzling/test/scenarios/route_dex/specs/*.json"))):
  table.append((os.path.basename(path),json.load(open(path))))
 for path in sorted(glob.glob(os.path.join(ROOT,"tools/battle/tests/*.json"))):
  table.append((os.path.basename(path),json.load(open(path))["spec"]))
 chunks=[table[i::a.jobs] for i in range(a.jobs)]
 with concurrent.futures.ThreadPoolExecutor(a.jobs) as x:
  results=list(x.map(worker,[(a.build_dir,i,c) for i,c in enumerate(chunks)]))
 accepted=sum(r[0] for r in results);rejected=sum(r[1] for r in results);problems=[p for r in results for p in r[2]]
 for p in problems: print("FAIL",p)
 print(f"battle spec table: {len(table)} rows, {accepted} reached the first menu, {rejected} refused clearly")
 return 1 if problems else 0
if __name__=="__main__": sys.exit(main())
