#!/usr/bin/env python3
"""Soundproof and Iron Fist in deterministic live battles.

Usage: python3 tools/dazzling/test/test_move_traits_live.py [--build-dir DIR]

Every case runs the same seeded spec with one thing changed, and the player
flees after a single attack, so the opponent's missing HP is exactly what
that attack did. Hyper Voice carries the Soundproof case because it's the
move the trainer AI treats differently, and Mold Breaker has to keep getting
through. The Iron Fist pair also runs Tackle, so a boost that leaked onto
every move wouldn't pass.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools/battle"))
os.chdir(ROOT)
from sim import DEFAULT_SAVES, BattleRunner  # noqa: E402

problems = []


def check(cond, message):
    print(("ok  " if cond else "FAIL") + f" {message}")
    if not cond:
        problems.append(message)


IVS = [31] * 6
ENEMY = {"species": "SPECIES_CHANSEY", "level": 50, "nature": "NATURE_HARDY",
         "moves": ["MOVE_SPLASH"], "ivs": IVS, "evs": [0] * 6}
PLAYER = {"species": "SPECIES_EXPLOUD", "level": 50, "nature": "NATURE_HARDY",
          "ivs": IVS, "evs": [0] * 6}


def one_attack(runner, move, player_ability=None, enemy_ability=None):
    player = dict(PLAYER, moves=[move])
    enemy = dict(ENEMY)
    if player_ability:
        player["ability"] = player_ability
    if enemy_ability:
        enemy["ability"] = enemy_ability
    result = runner.run_battle({
        "battle_type": "wild", "seed": 4242, "player": [player], "opponent": [enemy],
        "decisions": [{"type": "move", "index": 0}, {"type": "run"}],
    })
    foe = result["final_battle"]["battlers"][1]
    return foe["max_hp"] - foe["hp"], result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-dir", default="build_linux_dev")
    args = ap.parse_args()
    save = next(c for c in DEFAULT_SAVES if os.path.exists(c))
    runner = BattleRunner(args.build_dir, save, seed=4242, fast=True)
    try:
        blocked, _ = one_attack(runner, "MOVE_HYPER_VOICE", enemy_ability="ABILITY_SOUNDPROOF")
        open_hit, _ = one_attack(runner, "MOVE_HYPER_VOICE")
        mold, _ = one_attack(runner, "MOVE_HYPER_VOICE", "ABILITY_MOLD_BREAKER", "ABILITY_SOUNDPROOF")
        print(f"Hyper Voice damage: Soundproof {blocked}, plain {open_hit}, Mold Breaker {mold}")
        check(blocked == 0, "Soundproof blocks Hyper Voice")
        check(open_hit > 0 and mold == open_hit, "Mold Breaker gets the full hit through")

        growl, _ = one_attack(runner, "MOVE_GROWL", enemy_ability="ABILITY_SOUNDPROOF")
        check(growl == 0, "a status sound move doesn't break the Soundproof path")

        plain_punch, _ = one_attack(runner, "MOVE_MACH_PUNCH")
        fist_punch, _ = one_attack(runner, "MOVE_MACH_PUNCH", "ABILITY_IRON_FIST")
        plain_tackle, _ = one_attack(runner, "MOVE_TACKLE")
        fist_tackle, _ = one_attack(runner, "MOVE_TACKLE", "ABILITY_IRON_FIST")
        print(f"Mach Punch {plain_punch} -> {fist_punch} with Iron Fist; "
              f"Tackle {plain_tackle} -> {fist_tackle}")
        check(fist_punch > plain_punch, "Iron Fist boosts the punch")
        # *12/10 on base power, then the same roll; allow the rounding the
        # damage formula does on the way through.
        check(abs(fist_punch * 10 - plain_punch * 12) <= 20,
              "the boost is the old fifth, not some other multiplier")
        check(fist_tackle == plain_tackle and plain_tackle > 0, "Iron Fist leaves Tackle alone")

        again, _ = one_attack(runner, "MOVE_MACH_PUNCH", "ABILITY_IRON_FIST")
        check(again == fist_punch, "the same seeded battle replays identically")
    finally:
        runner.close()
    print(f"move traits live test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
