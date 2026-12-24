#!/usr/bin/env python3
"""Cry playback test: the long cries reach the mixer, not just the allocator.

Usage: python3 tools/dazzling/test/test_cries.py [--build-dir DIR] [--keep-wav PATH]

One lockstep run stops the field music, then plays each cry on its own
through the same call a battle send-out uses and reads that stretch of the
recorded mix back. A cry counts only when the player heap accepted it, the
recording holds real signal, and the playing status clears again. The run
also covers the echo that uses both slots at once, stopping and reusing a
slot, the Pokedex preload path, a repeated cry, and a battle whose send-outs
are two of the cries that used to be silent.
"""

import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_capture import Capture, session, sound, wait_for  # noqa: E402

# Every cry that did not fit the old 24,200-byte slot, plus a short control.
# Jynx and Bouffalant belong here too: their wave archives look small enough
# until the bank, the sequence and the allocator's own overhead join them.
LONG_CRIES = [
    "SPECIES_BRAMBLEGHAST", "SPECIES_BRAMBLIN", "SPECIES_AURORUS", "SPECIES_YVELTAL",
    "SPECIES_DRAGALGE", "SPECIES_GOURGEIST", "SPECIES_DIANCIE", "SPECIES_ZYGARDE",
    "SPECIES_TREVENANT", "SPECIES_JYNX", "SPECIES_BOUFFALANT",
]
CONTROL = "SPECIES_PIKACHU"
CRY_FRAMES = 420          # seven seconds, well past the longest cry
FAILURES = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + ((" -- " + detail) if detail else ""))
    if not condition:
        FAILURES.append(name)


def align(game, period=120):
    """Step to a round frame, so two cries start at the same sound phase."""
    frame = sound(game, action="status")["frame"]
    if frame % period:
        game.step(period - frame % period)
    return sound(game, action="status")["frame"]


def play(game, marks, label, frames=CRY_FRAMES, **request):
    """Play one cry on its own and remember where it sits in the recording."""
    start = align(game)
    reply = sound(game, action="cry", **request)
    status, stepped = wait_for(game, frames, lambda s: not s["cry_playing"] and s["players"][0] == 0)
    marks[label] = (start, reply["frame"] + stepped, reply, status)
    return reply, status, stepped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-dir")
    parser.add_argument("--keep-wav", help="keep the recording here instead of a temp file")
    args = parser.parse_args()
    wav = args.keep_wav or os.path.join(tempfile.mkdtemp(prefix="dz-cries-"), "cries.wav")
    marks = {}

    game = session(wav, build=args.build_dir)
    game.start()
    try:
        state = game.boot_to_field()
        print("field at frame %d on %s" % (state["frame"], state.get("map")))
        sound(game, action="stop_all")
        game.step(60)
        quiet = sound(game, action="status")
        check("the field goes quiet first", quiet["players"] == [0] * 8, str(quiet["players"]))

        # Cold starts. Nothing preloads these, and each one clears the slot
        # the previous cry used, so this is the battle send-out path.
        for species in LONG_CRIES + [CONTROL]:
            reply, status, stepped = play(game, marks, species, species=species)
            check("%s starts cold" % species, reply["started"] is True, str(reply["players"]))
            check("%s finishes" % species, not status["cry_playing"] and stepped < CRY_FRAMES,
                  "%d frames" % stepped)
        # Shaymin's sky form has its own bank, past the end of the species list.
        reply, _status, _s = play(game, marks, "shaymin_sky", species="SPECIES_SHAYMIN", form=1)
        check("Shaymin Sky starts cold", reply["started"] is True)

        # Both slots at once: the field-event cry layers an echo of the same
        # long cry, so each slot has to hold the whole thing.
        start = align(game)
        reply = sound(game, action="cry", species="SPECIES_BRAMBLEGHAST", mod="echo")
        check("the echo cry fills both slots", reply["players"][0] == 2, str(reply["players"]))
        status, stepped = wait_for(game, CRY_FRAMES, lambda s: s["players"][0] == 0)
        marks["echo"] = (start, reply["frame"] + stepped, reply, status)
        check("the echo cry finishes", stepped < CRY_FRAMES, "%d frames" % stepped)

        # Stop a long cry early, then reuse the slot straight away.
        align(game)
        reply = sound(game, action="cry", species="SPECIES_BRAMBLEGHAST")
        game.step(30)
        sound(game, action="stop_cries")
        game.step(30)
        stopped = sound(game, action="status")
        check("a stopped cry releases its slot", stopped["players"][0] == 0, str(stopped["players"]))
        reply, _status, _s = play(game, marks, "after_stop", species="SPECIES_AURORUS")
        check("the slot is reusable after a stop", reply["started"] is True)

        # The Pokedex preload registers the wave in the main heap, and the
        # cry after it has to keep working.
        preload = sound(game, action="preload_pokedex", species="SPECIES_YVELTAL")
        check("the Pokedex preload finds the wave", preload["wave"] is True)
        reply, _status, _s = play(game, marks, "preloaded", species="SPECIES_YVELTAL")
        check("a preloaded cry still plays", reply["started"] is True)
        reply, _status, _s = play(game, marks, "after_preload", species="SPECIES_BRAMBLIN")
        check("the next cold cry still plays", reply["started"] is True)

        # The same cry twice from the same phase, for the recording compare.
        play(game, marks, "repeat_a", species="SPECIES_JYNX")
        play(game, marks, "repeat_b", species="SPECIES_JYNX")

        # A real battle, with two of the silent cries sent out.
        spec = {"battle_type": "wild", "seed": 7,
                "player": [{"species": "SPECIES_BRAMBLIN", "level": 50,
                            "moves": ["MOVE_SCRATCH", "MOVE_EMBER"]}],
                "opponent": [{"species": "SPECIES_JYNX", "level": 30,
                              "moves": ["MOVE_POUND", "MOVE_GROWTH"]}]}
        spec_path = os.path.join(os.path.dirname(wav), "cry_battle.json")
        with open(spec_path, "w") as f:
            json.dump(spec, f)
        battle_start = sound(game, action="status")["frame"]
        reply = game.cmd({"cmd": "start_battle", "spec_path": spec_path})
        check("the battle starts", bool(reply.get("ok")), str(reply))
        waiting = False
        for _ in range(240):
            game.step(30)
            state = game.state()
            if state.get("app") == "battle" and (state.get("battle") or {}).get("waiting"):
                waiting = True
                break
        check("the battle reaches its command menu", waiting, str(state.get("app")))
        game.cmd({"cmd": "battle_decide", "battler": 0, "action": "move", "move_index": 0})
        damaged = False
        for _ in range(240):
            game.step(30)
            events = game.cmd({"cmd": "battle_events"}).get("events") or []
            if any(e.get("type") == "damage" for e in events):
                damaged = True
                break
        check("the battle progresses past a move", damaged)
        marks["battle"] = (battle_start, sound(game, action="status")["frame"], {}, {})
        final = sound(game, action="status")["frame"]
    finally:
        game.close()

    capture = Capture(wav)
    print("recorded %d stereo samples for %d frames" % (capture.frames(), final))
    for label in LONG_CRIES + [CONTROL, "shaymin_sky", "echo", "after_stop",
                               "preloaded", "after_preload", "battle"]:
        start, end, _reply, _status = marks[label]
        stats = capture.stats(start, end)
        # A cry is 8-bit PCM at full scale, so real signal is nowhere near
        # the noise floor. Silence between cries reads as exactly zero.
        check("%s reaches the mixer" % label, stats["peak"] > 1000 and stats["rms"] > 100,
              "peak %d rms %.0f clipped %d" % (stats["peak"], stats["rms"], stats["clipped"]))

    a = capture.segment(*marks["repeat_a"][:2])
    b = capture.segment(*marks["repeat_b"][:2])
    check("a repeated cry records identically", a == b,
          "%d vs %d samples" % (len(a[0]), len(b[0])))
    print("test_cries: %s" % ("all passed" if not FAILURES else "%d failed" % len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
