#!/usr/bin/env python3
"""Live script hot-reload: the game must run the rebuilt archives.

Usage: python3 tools/dazzling/test/test_reload_scripts.py [--game build_linux_dev/main]

The test gives the game its own copies of scr_seq and pl_msg, primes the
resident cache, then rewrites the current map's script and text between
reload_scripts calls. A tiny synthetic script sets a story var and shows
message 0, so both halves are observable from the protocol: the var proves
the script that ran, and inspect text proves the words on screen. It covers
a same-size edit, resized members, one-sided edits, a malformed candidate
that must move neither archive, and deferral while a script is running,
including below the map-change child a warp calls.
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
from test_narc_resident import member, parse_narc  # noqa: E402

SCRIPT_REL = "fielddata/script/scr_seq.narc"
TEXT_REL = "msgdata/pl_msg.narc"
VAR = "VAR_CINE_CITY_PENDING"
problems = []


def check(cond, message):
    print(("ok  " if cond else "FAIL") + " " + message)
    if not cond:
        problems.append(message)


def rebuild_narc(original, replacements):
    """The original archive with some members replaced, sizes and all."""
    fatb = struct.unpack_from("<H", original, 12)[0]
    fatb_size, count = struct.unpack_from("<IH", original, fatb + 4)
    btnf = fatb + fatb_size
    btnf_size = struct.unpack_from("<I", original, btnf + 4)[0]
    btnf_bytes = original[btnf:btnf + btnf_size]
    data, origin, spans = parse_narc_bytes(original)
    members = [replacements.get(i, member(data, origin, spans, i)) for i in range(count)]
    fatb_size = 12 + count * 8
    out = bytearray(16 + fatb_size + btnf_size + 8)
    out[:16] = original[:16]
    struct.pack_into("<H", out, 12, 16)
    out[16:20] = b"BTAF"
    struct.pack_into("<IH", out, 20, fatb_size, count)
    out[16 + fatb_size:16 + fatb_size + btnf_size] = btnf_bytes
    fimg = 16 + fatb_size + btnf_size
    out[fimg:fimg + 4] = b"GMIF"
    blob = bytearray()
    for i, content in enumerate(members):
        struct.pack_into("<II", out, 28 + i * 8, len(blob), len(blob) + len(content))
        blob += content
        while len(blob) % 4:
            blob.append(0xFF)
    struct.pack_into("<I", out, fimg + 4, 8 + len(blob))
    struct.pack_into("<I", out, 8, len(out) + len(blob))
    return bytes(out) + bytes(blob)


def parse_narc_bytes(data):
    fatb = struct.unpack_from("<H", data, 12)[0]
    fatb_size, count = struct.unpack_from("<IH", data, fatb + 4)
    btnf_size = struct.unpack_from("<I", data, fatb + fatb_size + 4)[0]
    origin = fatb + fatb_size + btnf_size + 8
    spans = [struct.unpack_from("<II", data, fatb + 12 + i * 8) for i in range(count)]
    return data, origin, spans


def script_commands():
    names = re.findall(r"ScriptCommand\((\w+),", open(os.path.join(ROOT, "include/data/scripts/scrcmd.h")).read())
    return {name: i for i, name in enumerate(names)}


def char_codes():
    text = open(os.path.join(ROOT, "include/constants/charcode.h")).read()
    body = text[text.index("enum CharCode {"):text.index("};", text.index("enum CharCode {"))]
    codes, value = {}, 0
    for line in body.splitlines():
        m = re.match(r"\s*(CHAR_\w+)(?:\s*=\s*(0x[0-9A-Fa-f]+|\d+))?\s*,", line)
        if m:
            if m.group(2):
                value = int(m.group(2), 0)
            codes[m.group(1)] = value
            value += 1
    return codes


def var_id(build):
    text = open(os.path.join(build, "generated/vars_flags.py")).read()
    return int(re.search(rf"\b{VAR}\s*=\s*(\d+)", text).group(1))


def make_script(cmd, var, size, value=None, warp=None):
    # Entry 0 is the map's transition script, so it stays a harmless End and
    # the test script lives at entry 1 (run_script id 2). A warp would
    # otherwise retrigger itself on arrival.
    body = bytearray()
    if warp:
        map_id, x, z = warp
        body += struct.pack("<6H", cmd["SCRCMD_WARP"], map_id, 0, x, z, 1)
    else:
        body += struct.pack("<H", cmd["SCRCMD_LOCKALL"])
        body += struct.pack("<3H", cmd["SCRCMD_SETVARFROMVALUE"], var, value)
        body += struct.pack("<HB", cmd["SCRCMD_MESSAGE"], 0)
        body += struct.pack("<H", cmd["SCRCMD_WAITBUTTON"])
        body += struct.pack("<H", cmd["SCRCMD_CLOSEMESSAGE"])
        body += struct.pack("<H", cmd["SCRCMD_RELEASEALL"])
    body += struct.pack("<H", cmd["SCRCMD_END"])
    # Two entry offsets, the end marker, entry 0's End, then the test script.
    # An entry holds (target - its own offset - 4).
    code = bytearray(struct.pack("<2iHH", 6, 4, 0xFD13, cmd["SCRCMD_END"]) + body)
    assert len(code) <= size, (len(code), size)
    return bytes(code) + bytes(size - len(code))


def make_bank(original, text, codes, size=None):
    """The original bank with message 0 replaced by text (padded to size)."""
    count, seed = struct.unpack_from("<HH", original, 0)
    entries = []
    for i in range(count):
        offset, length = struct.unpack_from("<II", original, 4 + i * 8)
        key = (seed * 765 * (i + 1)) & 0xFFFF
        key |= key << 16
        offset ^= key
        length ^= key
        entries.append(bytearray(original[offset:offset + length * 2]))
    chars = []
    for c in text:
        if c == " ":
            chars.append(codes["CHAR_SPACE"])
        elif c.isdigit():
            chars.append(codes["CHAR_" + c])
        else:
            chars.append(codes["CHAR_" + c])
    chars.append(codes["CHAR_EOS"])
    encoded = bytearray()
    stream = (1 * 596947) & 0xFFFF
    for c in chars:
        encoded += struct.pack("<H", c ^ stream)
        stream = (stream + 18749) & 0xFFFF
    entries[0] = encoded
    out = bytearray(4 + count * 8)
    struct.pack_into("<HH", out, 0, count, seed)
    blob = bytearray()
    for i, content in enumerate(entries):
        key = (seed * 765 * (i + 1)) & 0xFFFF
        key |= key << 16
        struct.pack_into("<II", out, 4 + i * 8,
                         (len(out) + len(blob)) ^ key, (len(content) // 2) ^ key)
        blob += content
    bank = bytes(out) + bytes(blob)
    if size is not None:
        assert len(bank) <= size, (len(bank), size)
        bank += bytes(size - len(bank))
    return bank


class Game:
    def __init__(self, run_dir, extra_env=None):
        env = dict(os.environ)
        env.update({"SIM_HEADLESS": "1", "SIM_CONTROL": "stdio", "SIM_SEED": "12345",
                    "SIM_FIXED_RTC": "2026-01-01T12:00:00", "LP_NUM_THREADS": "2",
                    "SIM_SAVE_PATH": os.path.join(run_dir, "save.bin")})
        env.setdefault("SIM_RENDERER", "gl")
        env.setdefault("SIM_G2_GPU", "0")
        if extra_env:
            env.update(extra_env)
        self.stderr = open(os.path.join(run_dir, "game.stderr.log"), "w")
        self.proc = subprocess.Popen(["./main"], cwd=run_dir, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.stderr, text=True, bufsize=1)

    def cmd(self, obj):
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError(f"game closed the stream (exit {self.proc.poll()}) on {obj}")
        return json.loads(line)

    def state(self):
        return self.cmd({"cmd": "state", "vars": [VAR]})

    def close(self):
        try:
            self.cmd({"cmd": "quit"})
        except Exception:
            pass
        try:
            self.proc.wait(timeout=15)
        except Exception:
            self.proc.kill()
            self.proc.wait()
        self.stderr.close()


def make_run_dir(game, work):
    build = os.path.dirname(os.path.abspath(game))
    run = os.path.join(work, "run")
    os.makedirs(run)
    for entry in os.listdir(build):
        if entry in ("save.bin", "sim_config.ini", "build.ninja", "compile_commands.json") \
                or entry.startswith(("meson-", "save.bin")) or entry.endswith((".p", ".log")) \
                or entry in ("fielddata", "msgdata", "poketool", "itemtool"):
            continue
        os.symlink(os.path.join(build, entry), os.path.join(run, entry))
    # These two trees hold real copies of the reload archives, with everything
    # else symlinked file by file.
    for tree in ("fielddata", "msgdata", "poketool", "itemtool"):
        for dirpath, _dirs, files in os.walk(os.path.join(build, tree)):
            rel = os.path.relpath(dirpath, build)
            os.makedirs(os.path.join(run, rel), exist_ok=True)
            for name in files:
                rel_file = os.path.join(rel, name)
                if rel_file in (SCRIPT_REL, TEXT_REL, "poketool/personal/wotbl2.narc", "itemtool/itemdata/pl_item_data.narc"):
                    shutil.copyfile(os.path.join(build, rel_file), os.path.join(run, rel_file))
                else:
                    os.symlink(os.path.join(build, rel_file), os.path.join(run, rel_file))
    with open(os.path.join(run, "sim_config.ini"), "w") as f:
        f.write("InternalResolutionScale=1\n")
    return run


def wait_for(game, predicate, what, frames=6000):
    waited = 0
    while waited < frames:
        state = game.state()
        if predicate(state):
            return state
        game.cmd({"cmd": "step", "frames": 30})
        waited += 30
    raise RuntimeError(f"timed out waiting for {what}: {game.state()}")


def run_and_read(game, during=None):
    """Run the test script, read the var and the on-screen text, then dismiss it."""
    reply = game.cmd({"cmd": "run_script", "id": 2})
    check(reply.get("ok") is True, f"run_script accepted ({reply})")
    text = None
    for _ in range(200):
        game.cmd({"cmd": "step", "frames": 30})
        info = game.cmd({"cmd": "inspect", "what": "text"}).get("data") or {}
        if info.get("text"):
            text = info["text"].strip()
            break
    state = game.state()
    value = (state.get("vars") or {}).get(VAR)
    if during:
        during()
    for _ in range(200):
        if game.state().get("script") is None:
            break
        game.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
        game.cmd({"cmd": "step", "frames": 60})
    check(game.state().get("script") is None, "the script finished after the button press")
    return value, text


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev/main"))
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    build = os.path.dirname(os.path.abspath(args.game))
    cmd, codes, var = script_commands(), char_codes(), var_id(build)
    work = tempfile.mkdtemp(prefix="reload-scripts-")
    run = make_run_dir(args.game, work)
    game = Game(run)
    try:
        save = os.path.join(HERE, "fixtures/fixture_field.sav")
        game.cmd({"cmd": "import_save", "path": save})
        # Title to field, the way the smoke scenario does it.
        game.cmd({"cmd": "step", "frames": 900})
        for _ in range(8):
            if game.state().get("app") == "field":
                break
            game.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
            game.cmd({"cmd": "step", "frames": 290})
        wait_for(game, lambda s: s.get("app") == "field", "the field")
        game.cmd({"cmd": "warp", "map": "MAP_HEADER_TWINLEAF_TOWN", "x": 10, "z": 10, "dir": "DIR_SOUTH"})
        game.cmd({"cmd": "step", "frames": 600})
        wait_for(game, lambda s: s.get("field_ready"), "a ready field")

        prime = game.cmd({"cmd": "reload_scripts"})
        check(prime.get("ok") is True, f"the cache primed through a reload ({prime})")
        archive, bank = prime["script_archive"], prime["text_bank"]
        script_size, text_size = prime["script_bytes"], prime["text_bytes"]
        map_id = game.state().get("map_id")
        original_scripts = open(os.path.join(run, SCRIPT_REL), "rb").read()
        original_text = open(os.path.join(run, TEXT_REL), "rb").read()
        _d, origin, spans = parse_narc_bytes(original_text)
        original_bank = member(_d, origin, spans, bank)

        def install(script=None, text=None, raw_text=None):
            if script is not None:
                open(os.path.join(run, SCRIPT_REL), "wb").write(
                    rebuild_narc(original_scripts, {archive: script}))
            if raw_text is not None:
                open(os.path.join(run, TEXT_REL), "wb").write(raw_text)
            elif text is not None:
                open(os.path.join(run, TEXT_REL), "wb").write(
                    rebuild_narc(original_text, {bank: text}))

        def reload(what):
            reply = game.cmd({"cmd": "reload_scripts"})
            print(f"reload {what}: {reply}")
            return reply

        # Same member sizes, different behaviour and words.
        install(make_script(cmd, var, script_size, value=111),
                make_bank(original_bank, "RELOAD ONE", codes, size=text_size))
        reply = reload("same size")
        check(reply.get("ok") is True and reply["script_bytes"] == script_size
              and reply["text_bytes"] == text_size, "a same-size edit reports the fresh sizes")

        def deferred_while_running():
            reply = game.cmd({"cmd": "reload_scripts"})
            check(reply.get("ok") is False and "deferred" in str(reply.get("error")),
                  f"a running script defers the reload ({reply})")
        value, text = run_and_read(game, during=deferred_while_running)
        check((value, text) == (111, "RELOAD ONE"), f"the same-size generation ran: var={value} text={text!r}")

        # Resized members in both archives.
        install(make_script(cmd, var, script_size + 128, value=222),
                make_bank(original_bank, "SECOND GENERATION", codes))
        reply = reload("resized")
        check(reply.get("ok") is True and reply["script_bytes"] == script_size + 128
              and reply["text_bytes"] != text_size, "resized members report their new sizes")
        value, text = run_and_read(game)
        check((value, text) == (222, "SECOND GENERATION"), f"the resized generation ran: var={value} text={text!r}")

        # One-sided edits.
        install(script=make_script(cmd, var, script_size + 128, value=230))
        check(reload("script only").get("ok") is True, "a script-only edit reloads")
        value, text = run_and_read(game)
        check((value, text) == (230, "SECOND GENERATION"), f"script-only: var={value} text={text!r}")
        install(text=make_bank(original_bank, "TEXT ONLY", codes))
        check(reload("text only").get("ok") is True, "a text-only edit reloads")
        value, text = run_and_read(game)
        check((value, text) == (230, "TEXT ONLY"), f"text-only: var={value} text={text!r}")

        # A malformed text archive must move neither archive.
        install(script=make_script(cmd, var, script_size, value=333),
                raw_text=original_text[:-500])
        reply = reload("malformed")
        check(reply.get("ok") is False, "a truncated text archive fails the reload")
        value, text = run_and_read(game)
        check((value, text) == (230, "TEXT ONLY"),
              f"neither archive advanced on failure: var={value} text={text!r}")

        # Short nonempty members with valid FATs don't evict the good pair,
        # and a real on-demand MessageLoader keeps its generation across swaps.
        game.cmd({"cmd": "archive_probe", "action": "message_open", "bank": bank})
        held = game.cmd({"cmd": "archive_probe", "action": "message_read", "entry": 0})
        bad_second = bytearray(make_script(cmd, var, script_size, value=333))
        struct.pack_into("<i", bad_second, 4, script_size)  # entry 1 jumps outside
        huge = bytearray(12 + 65536 * 2)
        struct.pack_into("<HHII", huge, 0, 1, 0, 12, 65536)
        for what, kwargs in (("one-byte bank", {"text": b"\x01"}), ("one-byte script", {"script": b"\x01"}),
                             ("bad second script target", {"script": bytes(bad_second)}),
                             ("65536-charcode bank", {"text": bytes(huge)})):
            install(make_script(cmd, var, script_size, value=333), make_bank(original_bank, "TEXT ONLY", codes))
            install(**kwargs)
            check(reload(what).get("ok") is False, f"a {what} fails the reload")
            value, text = run_and_read(game)
            check((value, text) == (230, "TEXT ONLY"), f"the previous pair still plays after {what}: var={value} text={text!r}")
        install(make_script(cmd, var, script_size, value=444), make_bank(original_bank, "FRESH WORDS", codes))
        check(reload("after shorts").get("ok") is True, "a good pair reloads after the shorts")
        again = game.cmd({"cmd": "archive_probe", "action": "message_read", "entry": 0})
        check(again == held, f"the held MessageLoader kept count, raw and string reads: {again} vs {held}")
        value, text = run_and_read(game)
        check((value, text) == (444, "FRESH WORDS"), f"fresh readers see the new pair: var={value} text={text!r}")
        game.cmd({"cmd": "archive_probe", "action": "message_close"})
        game.cmd({"cmd": "archive_probe", "action": "message_open", "bank": bank})
        fresh = game.cmd({"cmd": "archive_probe", "action": "message_read", "entry": 0})
        check(fresh["string"] != held["string"], "a loader opened after freeing the old one sees fresh text")
        game.cmd({"cmd": "archive_probe", "action": "message_close"})

        # A script below its map-change child still defers the reload.
        install(make_script(cmd, var, script_size, warp=(map_id, 10, 10)),
                make_bank(original_bank, "TEXT ONLY", codes))
        check(reload("warp script").get("ok") is True, "the warp script reloads")
        game.cmd({"cmd": "run_script", "id": 2})
        deferred = nested = 0
        for _ in range(600):
            game.cmd({"cmd": "step", "frames": 2})
            # The state reply only names a script when it's the top task, so a
            # refusal while it reads null is the nested case itself: the script
            # sat below the map-change child it called.
            top_script = game.state().get("script")
            reply = game.cmd({"cmd": "reload_scripts"})
            if reply.get("ok") is False and "deferred" in str(reply.get("error")):
                deferred += 1
                nested += top_script is None
            elif game.state().get("field_ready"):
                break
        check(nested > 0, f"the reload stayed deferred below the nested map change "
                          f"({deferred} refusals, {nested} of them nested)")
        wait_for(game, lambda s: s.get("field_ready"), "the field after the warp")
    finally:
        game.close()
        if args.keep or problems:
            print(f"run dir kept at {run}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    print(f"reload scripts test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
