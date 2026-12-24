#!/usr/bin/env python3
"""Bad Battle Lab specs must be rejected before anything live changes.

Battle Lab runs on the owner's own save, and the battle itself asserts on an
empty slot, so an incomplete double has to come back as one clear message
with the party, bag and random seeds exactly as they were and the field
still running. The positive cases start real battles, including the
documented opponent_party alias and a totem that's alone on screen.
"""
import argparse, json, os, sys, tempfile
ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),"..",".."))
sys.path.insert(0,os.path.join(ROOT,"tools","dazzling"))
from repro_lib import ReproSession
MON=[{"species":"SPECIES_INFERNAPE","level":50,"moves":["MOVE_FLARE_BLITZ"]},
 {"species":"SPECIES_GARCHOMP","level":50,"moves":["MOVE_EARTHQUAKE"]},
 {"species":"SPECIES_STARAPTOR","level":50,"moves":["MOVE_BRAVE_BIRD"]}]
WILD=[{"species":"SPECIES_BIDOOF","level":10,"moves":["MOVE_TACKLE"]},
 {"species":"SPECIES_STARLY","level":10,"moves":["MOVE_QUICK_ATTACK"]}]
BAD=[
 ("partner alias with no second wild mon",{"battle_type":"partner","partner_id":608,"player":MON,"opponent_party":WILD[:1]},"eligible opponent2 mons"),
 ("partner without opponent2",{"battle_type":"partner","partner_id":608,"player":MON,"opponent":WILD[:1]},"eligible opponent2 mons"),
 ("partner without partner_id",{"battle_type":"partner","player":MON,"opponent":WILD[:1],"opponent2":WILD[1:]},"needs partner_id"),
 ("partner_id out of range",{"battle_type":"partner","partner_id":99999,"player":MON,"opponent":WILD[:1],"opponent2":WILD[1:]},"isn't a trainer record"),
 ("partner_id zero",{"battle_type":"partner","partner_id":0,"player":MON,"opponent":WILD[:1],"opponent2":WILD[1:]},"isn't a trainer record"),
 ("trainer_double with one-mon Youngster Tyler",{"battle_type":"trainer_double","trainer_id":10,"player":MON},"2 eligible trainer_id mons"),
 ("trainer_double without trainer_id",{"battle_type":"trainer_double","player":MON},"needs trainer_id"),
 ("tag without trainer_id2",{"battle_type":"tag","trainer_id":796,"player":MON},"needs trainer_id2"),
 ("tag trainer_id2 out of range",{"battle_type":"tag","trainer_id":796,"trainer_id2":99999,"player":MON},"isn't a trainer record"),
 ("double with one player mon",{"battle_type":"double","player":MON[:1],"opponent":WILD},"2 eligible player"),
 ("tag with one player mon",{"battle_type":"tag","trainer_id":796,"trainer_id2":797,"player":MON[:1]},"2 eligible player"),
 ("totem with one opponent",{"battle_type":"totem","player":MON,"opponent":WILD[:1]},"2 eligible opponent"),
 ("double with one opponent",{"battle_type":"double","player":MON,"opponent":WILD[:1]},"2 eligible opponent"),
 ("wild with no opponent",{"battle_type":"wild","player":MON},"1 eligible opponent"),
 ("unknown type",{"battle_type":"triple","player":MON,"opponent":WILD},"unknown battle_type"),
]
def snapshot(s):
 st=s.cmd({"cmd":"state","bag":["ITEM_POTION","ITEM_KEY_STONE"],"seed":True})
 return {k:st.get(k) for k in ("app","party","bag","seed","map","player")}
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--build-dir",required=True);a=ap.parse_args()
 problems=[]
 with tempfile.TemporaryDirectory() as out:
  with ReproSession(build_dir=a.build_dir,save=os.path.join(ROOT,"tools/dazzling/test/fixtures/fixture_field.sav"),
    layout="wide",renderer="gpu",cine=False,resolution_scale=1,seed=12345,rtc="2026-01-02T12:00:00",
    out_dir=out,extra_env={"SIM_HEADLESS_INTERACTIVE_FX":"1","SIM_FX_REMASTER":"1","SIM_WATCHDOG_SEC":"0"}) as s:
   s.boot_to_field()
   before=snapshot(s)
   for name,spec,needle in BAD:
    spec=dict(spec,seed=424242,bag=[{"item":"ITEM_POTION","qty":9}],key_stone=True)
    p=os.path.join(out,"spec.json");json.dump(spec,open(p,"w"))
    r=s.cmd({"cmd":"start_battle","spec_path":p})
    s.step(30)
    after=snapshot(s)
    print(f"{name}: {r}")
    if r.get("ok") or needle not in r.get("error",""):
     problems.append(f"{name} wasn't rejected clearly: {r}")
    # The field keeps running, so its own random sequence may advance with
    # frames; what mustn't happen is the spec's seed landing in it.
    for key in ("app","party","bag","map","player"):
     if after[key]!=before[key]: problems.append(f"{name} changed {key}: {before[key]} -> {after[key]}")
    if after["seed"]["battle_override"]!=before["seed"]["battle_override"]:
     problems.append(f"{name} set the battle seed override")
    if after["seed"]["lcrng"] in (424242*2654435761%(1<<32)+0x5eed,424242*2246822519%(1<<32)+0xba77):
     problems.append(f"{name} seeded the LCRNG from the spec")
    before=after
   # Positive: the alias, then a real totem that's alone on screen.
   for name,spec in [
     ("partner alias",{"battle_type":"partner","partner_id":608,"seed":42,"player":MON,
       "opponent_party":WILD[:1],"opponent2":WILD[1:]}),
     ("totem",{"battle_type":"totem","seed":42,"player":MON,
       "opponent":[{"species":"SPECIES_HITMONLEE","level":18,"moves":["MOVE_CLOSE_COMBAT"]},
                   {"species":"SPECIES_MEDITITE","level":16,"moves":["MOVE_CONFUSION"]},
                   {"species":"SPECIES_MACHOP","level":16,"moves":["MOVE_KARATE_CHOP"]}]})]:
    p=os.path.join(out,"spec.json");json.dump(spec,open(p,"w"))
    r=s.cmd({"cmd":"start_battle","spec_path":p})
    if not r.get("ok"): problems.append(f"{name} was rejected: {r}");continue
    for _ in range(200):
     if s.state().get("app")=="battle": break
     s.step(10)
    s.step(200)
    st=s.state();b=st.get("battle") or {}
    print(name,st.get("app"),[(x.get("battler"),x.get("species")) for x in b.get("battlers") or []])
    if st.get("app")!="battle": problems.append(f"{name} never reached a battle")
    # Leave through the battle's own end so the next case starts clean.
    s.cmd({"cmd":"win_current_battle"})
    for _ in range(400):
     if s.state().get("app")=="field": break
     s.press(["A"],frames=6);s.step(20)
    if s.state().get("app")!="field": problems.append(f"{name} didn't return to the field")
 for p in problems: print("FAIL",p)
 print("battle spec validation: ok" if not problems else f"{len(problems)} failure(s)")
 return 1 if problems else 0
if __name__=="__main__": sys.exit(main())
