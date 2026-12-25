#!/usr/bin/env python3
"""A save from another console keeps its identity and takes no clock penalty.

The test stages one real save through the game (a Sky Forme Shaymin in the
party and a daily flag set), then edits only the console fields, the saved
date and the penalty in copies of it. Each copy boots at a fixed daytime
clock through Continue and through the direct-save loader, and the test reads
the result back out of a fresh in-game save with save_tool.py, which shares no
code with the game. It also checks that ordinary elapsed time still runs: a
penalty the save already carried decays by the minutes that passed and still
pins yearly weather to January 2, and a new day still clears daily flags.

Route 212 (South) is the weather probe because its yearly table gives heavy
rain on 1 June and plain rain on 2 January, so a penalty is visible there.

    python3 tools/dazzling/test/test_save_identity.py --game build_linux_dev/main
"""

import argparse
import concurrent.futures
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
import save_tool  # noqa: E402
from offline_session import FIXTURE, open_session  # noqa: E402

RTC = "2026-06-01T12:00:00"
CONFIG_MAC = "98e255010203"
OTHER_MAC = "0009bf123456"
BIRTHDAY = (11, 9)
DAILY_FLAG = "FLAG_DAILY_RECEIVED_ROUTE_208_HOUSE_RANDOM_BERRY"
HEAVY_RAIN = 3   # OVERWORLD_WEATHER_HEAVY_RAIN, Route 212 South on 1 June
RAINING = 2      # OVERWORLD_WEATHER_RAINING, the same route under a penalty
SKY = 1
LAND = 0

# SystemData opens the general block (src/savedata/save_table.c), packed:
# s64 rtcOffset, u8 macAddress[6], birth month and day, then GameTime.
GENERAL_SIZE = save_tool.GENERAL_SIZE
BOXES_SIZE = 0x121E4
BLOCKS = (("general", 0, GENERAL_SIZE, 0), ("boxes", GENERAL_SIZE, BOXES_SIZE, 1))


def rtc_day(year, month, day):
    """RTC_ConvertDateToDay, so edited saves carry a day the game agrees with."""
    month_start = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    total = day - 1 + month_start[month - 1]
    if month >= 3 and year % 4 == 0:
        total += 1
    return total + year * 365 + (year + 3) // 4


def footer(data, base, offset, size):
    foot = base + offset + size - 20
    save_counter, block_counter, block_size, signature = struct.unpack_from("<IIII", data, foot)
    block_id = data[foot + 16]
    crc = struct.unpack_from("<H", data, foot + 18)[0]
    return {"save_counter": save_counter, "block_counter": block_counter, "size": block_size,
            "signature": signature, "block_id": block_id, "crc": crc,
            "crc_ok": save_tool.crc16(data[base + offset:foot]) == crc}


def block_footers(data):
    out = {}
    for half, base in (("primary", 0), ("backup", save_tool.REGION)):
        for name, offset, size, block_id in BLOCKS:
            got = footer(data, base, offset, size)
            got["valid"] = (got["signature"] == save_tool.SIGNATURE and got["size"] == size
                            and got["block_id"] == block_id and got["crc_ok"])
            out[(half, name)] = got
    return out


def active_half(data, block="general"):
    """The half SaveCheckInfo_CompareSectors picks: global counter, then block."""
    footers = block_footers(data)
    primary, backup = footers[("primary", block)], footers[("backup", block)]
    if primary["valid"] and not backup["valid"]:
        return "primary"
    if backup["valid"] and not primary["valid"]:
        return "backup"
    key = lambda f: (f["save_counter"], f["block_counter"])  # noqa: E731
    return "primary" if key(primary) >= key(backup) else "backup"


def read_system(data):
    base = 0 if active_half(data) == "primary" else save_tool.REGION
    party_off, count = save_tool.find_party(data, base)
    mons = []
    for i in range(count):
        mon = save_tool.Mon(data[party_off + 8 + i * save_tool.MON_SIZE:
                                 party_off + 8 + (i + 1) * save_tool.MON_SIZE])
        mons.append({"species": save_tool.SPECIES[mon.species], "valid": mon.valid(),
                     "form": (mon.blocks["B"][0x18] >> 3) & 31})
    return {
        "half": active_half(data),
        "rtc_offset": struct.unpack_from("<q", data, base)[0],
        "mac": data[base + 8:base + 14].hex(),
        "birthday": tuple(data[base + 14:base + 16]),
        "canary": struct.unpack_from("<i", data, base + 16)[0],
        "date": struct.unpack_from("<4I", data, base + 20),
        "time": struct.unpack_from("<3I", data, base + 36),
        "day": struct.unpack_from("<I", data, base + 48)[0],
        "start": struct.unpack_from("<q", data, base + 52)[0],
        "first_completion": struct.unpack_from("<q", data, base + 60)[0],
        "penalty": struct.unpack_from("<I", data, base + 68)[0],
        "dwc_profile": struct.unpack_from("<i", data, base + 76)[0],
        "party": mons,
        "footers": {f"{h}/{n}": f for (h, n), f in block_footers(data).items()},
    }


def edit_save(template, mac=OTHER_MAC, rtc_offset=0, penalty=0, when=(26, 6, 1, 1, 11, 0, 0),
              form=SKY):
    """One copy of the staged save with both general blocks in agreement.

    The body comes from whichever half the game last wrote, because the other
    half still holds the save before it. Each half keeps its own footer
    counters, so the game still picks between them the way it would have.
    """
    data = bytearray(template)
    base = 0 if active_half(data) == "primary" else save_tool.REGION
    body = bytearray(data[base:base + GENERAL_SIZE - 20])
    struct.pack_into("<q", body, 0, rtc_offset)
    body[8:14] = bytes.fromhex(mac)
    body[14:16] = bytes(BIRTHDAY)
    year, month, day, week, hour, minute, second = when
    struct.pack_into("<4I", body, 20, year, month, day, week)
    struct.pack_into("<3I", body, 36, hour, minute, second)
    struct.pack_into("<I", body, 48, rtc_day(year, month, day))
    struct.pack_into("<I", body, 68, penalty)
    party_off, count = save_tool.find_party(bytearray(body) + bytes(64), 0)
    for i in range(count):
        start = party_off + 8 + i * save_tool.MON_SIZE
        mon = save_tool.Mon(body[start:start + save_tool.MON_SIZE])
        if save_tool.SPECIES[mon.species] == "SPECIES_SHAYMIN":
            mon.blocks["B"][0x18] = (mon.blocks["B"][0x18] & 0x07) | (form << 3) | 1
            body[start:start + save_tool.MON_SIZE] = mon.encode()
    for half_base in (0, save_tool.REGION):
        data[half_base:half_base + GENERAL_SIZE - 20] = body
        foot = half_base + GENERAL_SIZE - 20
        struct.pack_into("<H", data, foot + 18, save_tool.crc16(data[half_base:foot]))
    return bytes(data)


def shaymin(system):
    return next(m for m in system["party"] if m["species"] == "SPECIES_SHAYMIN")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def load_case(game, work, name, path, direct, mac=CONFIG_MAC):
    """Boot one edited save, read Route 212 weather, and save it back out."""
    with open_session(game, work, name, direct=direct, rtc=RTC, mac=mac) as s:
        s.boot(path, direct=direct)
        flags = s.state(flags=[DAILY_FLAG]).get("flags") or {}
        s.warp("MAP_HEADER_ROUTE_212_SOUTH", 10, 10)
        weather = s.inspect("weather")
        saved = os.path.join(work, name + ".sav")
        shutil.copy(s.save_game(), saved)
        digest = open(path, "rb").read()
    return {"system": read_system(open(saved, "rb").read()), "weather": weather,
            "daily": flags.get(DAILY_FLAG), "input": digest, "saved": saved}


def identity_case(game, work, template, name, mac, rtc_offset, direct):
    path = os.path.join(work, f"{name}.in.sav")
    open(path, "wb").write(edit_save(template, mac=mac, rtc_offset=rtc_offset))
    got = load_case(game, work, name, path, direct)
    system = got["system"]
    check(system["mac"] == mac, f"{name}: MAC rewritten to {system['mac']}, expected {mac}")
    check(system["rtc_offset"] == rtc_offset,
          f"{name}: RTC offset {system['rtc_offset']}, expected {rtc_offset}")
    check(system["birthday"] == BIRTHDAY, f"{name}: birthday {system['birthday']}")
    check(system["penalty"] == 0, f"{name}: penalty {system['penalty']} minutes")
    check(shaymin(system)["form"] == SKY and shaymin(system)["valid"],
          f"{name}: Shaymin {shaymin(system)}")
    check(system["date"][:3] == (26, 6, 1) and system["time"][0] == 12,
          f"{name}: date {system['date']} {system['time']}")
    check(got["weather"]["field_weather"] == HEAVY_RAIN, f"{name}: weather {got['weather']}")
    check(got["daily"] is True, f"{name}: same-day daily flag cleared")
    return f"{name}: identity kept, no penalty, Sky Shaymin, heavy rain"


def penalty_case(game, work, template):
    path = os.path.join(work, "existing-penalty.in.sav")
    open(path, "wb").write(edit_save(template, mac=OTHER_MAC, rtc_offset=3600, penalty=600))
    got = load_case(game, work, "existing-penalty", path, direct=True)
    system = got["system"]
    # One hour of clock passed between the saved time and the fixed RTC.
    check(system["penalty"] == 540, f"penalty decayed to {system['penalty']}, expected 540")
    check(got["weather"]["field_weather"] == RAINING,
          f"penalty weather {got['weather']}, expected January 2 rain")
    check(system["mac"] == OTHER_MAC and system["birthday"] == BIRTHDAY, f"{system}")
    check(shaymin(system)["form"] == SKY, "daytime Shaymin reverted without a night passing")
    return "existing penalty: 600 -> 540 minutes, weather still January 2"


def daily_case(game, work, template):
    path = os.path.join(work, "new-day.in.sav")
    open(path, "wb").write(edit_save(template, mac=OTHER_MAC, rtc_offset=3600, penalty=1000,
                                     when=(26, 5, 31, 0, 23, 0, 0)))
    got = load_case(game, work, "new-day", path, direct=True)
    system = got["system"]
    check(got["daily"] is False, "daily flag survived a new day")
    check(system["penalty"] == 220, f"penalty {system['penalty']}, expected 1000 - 780")
    # Night genuinely passed, so the ordinary Shaymin rule still applies.
    check(shaymin(system)["form"] == LAND, "Shaymin stayed Sky after a night passed")
    check(system["date"][:3] == (26, 6, 1), f"date {system['date']}")
    return "new day: daily flags cleared, penalty 1000 -> 220, Shaymin lands for the night"


def round_trip(game, work, template):
    """Save in game, export .sav, reimport it under another config, then .dsv."""
    path = os.path.join(work, "roundtrip.in.sav")
    open(path, "wb").write(edit_save(template, mac=OTHER_MAC, rtc_offset=3600))
    exported = os.path.join(work, "exported.sav")
    with open_session(game, work, "roundtrip-export", direct=True, rtc=RTC, mac=CONFIG_MAC,
                      env={"SIM_DEBUG_EXPORT_SAVE": f"900:{exported}"}) as s:
        s.boot(path, direct=True)
        s.save_game()
        for _ in range(60):
            if os.path.exists(exported) and os.path.getsize(exported) == save_tool.FLASH:
                break
            s.step(100)
    check(os.path.exists(exported), "export never wrote a file")
    data = open(exported, "rb").read()
    check(len(data) == save_tool.FLASH, f"export is {len(data)} bytes")
    check(save_tool.regions(data) and all(ok for _, _, ok in save_tool.regions(data)),
          f"save_tool regions {save_tool.regions(data)}")
    footers = block_footers(data)
    active = [footers[(active_half(data, b), b)] for b in ("general", "boxes")]
    check(all(f["valid"] for f in active), f"active block footers {active}")
    general = [f for (h, n), f in footers.items() if n == "general"]
    check(all(f["valid"] for f in general), f"general primary/backup footers {general}")
    system = read_system(data)
    check(system["mac"] == OTHER_MAC and system["rtc_offset"] == 3600
          and system["birthday"] == BIRTHDAY and system["penalty"] == 0, f"export {system}")

    again = load_case(game, work, "roundtrip-other-config", exported, direct=True,
                      mac="98e255aabbcc")
    check(again["system"]["mac"] == OTHER_MAC and again["system"]["penalty"] == 0
          and shaymin(again["system"])["form"] == SKY, f"second config {again['system']}")

    # DeSmuME wrapper: the raw image, then a 122-byte footer whose actual
    # size sits at +82 and whose cookie ends the file. Export only ever
    # writes .sav, so this covers the .dsv direction the game supports.
    dsv = os.path.join(work, "exported.dsv")
    footer_bytes = bytearray(122)
    struct.pack_into("<I", footer_bytes, 82, len(data))
    footer_bytes[-16:] = b"|-DESMUME SAVE-|"
    open(dsv, "wb").write(data + bytes(footer_bytes))
    check(save_tool.load(dsv) == bytearray(data), "save_tool read the .dsv wrapper differently")
    wrapped = load_case(game, work, "roundtrip-dsv", dsv, direct=True, mac="98e255aabbcc")
    check(wrapped["system"]["mac"] == OTHER_MAC and wrapped["system"]["penalty"] == 0,
          f".dsv {wrapped['system']}")
    # Each in-game save writes the inactive half one past the highest
    # block counter and leaves the other half alone. Asserting that
    # progression, rather than printing it, is what stops a stale export
    # from passing as a fresh one.
    def general_counters(blob):
        f = block_footers(blob)
        return {h: f[(h, "general")]["block_counter"] for h in ("primary", "backup")}
    steps = [general_counters(open(path, "rb").read()), general_counters(data),
             general_counters(open(again["saved"], "rb").read())]
    for before, after in zip(steps, steps[1:]):
        changed = [h for h in before if before[h] != after[h]]
        check(len(changed) == 1, f"save rewrote {changed}: {before} -> {after}")
        check(after[changed[0]] == max(before.values()) + 1,
              f"counter progression {before} -> {after}")
    return f"round trip: 512 KiB export, counters {steps}, second config and .dsv reload clean"


def stage(game, work):
    with open_session(game, work, "stage", direct=True, rtc=RTC, mac=CONFIG_MAC) as s:
        s.boot(FIXTURE, direct=True)
        s.cmd({"cmd": "set_party", "slot": 3, "species": "SPECIES_SHAYMIN", "level": 50})
        s.cmd({"cmd": "set_flag", "name": DAILY_FLAG, "value": True})
        staged = os.path.join(work, "staged.sav")
        shutil.copy(s.save_game(), staged)
    template = open(staged, "rb").read()
    check(len(template) == save_tool.FLASH, f"staged save is {len(template)} bytes")
    return template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", default="build_linux_dev/main")
    parser.add_argument("-j", "--jobs", type=int, default=4)
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--case", default="", help="run only cases whose name contains this")
    args = parser.parse_args()
    game = os.path.abspath(args.game)
    work = os.path.abspath(args.work_root) if args.work_root else tempfile.mkdtemp(prefix="dz-save-identity-")
    os.makedirs(work, exist_ok=True)
    template = stage(game, work)

    cases = []
    for label, mac, offset in (("matching", CONFIG_MAC, 0), ("mac-only", OTHER_MAC, 0),
                               ("rtc-only", CONFIG_MAC, 3600), ("both", OTHER_MAC, 3600)):
        for direct in (True, False):
            name = f"{label}-{'direct' if direct else 'continue'}"
            cases.append((name, identity_case, (game, work, template, name, mac, offset, direct)))
    cases.append(("existing-penalty", penalty_case, (game, work, template)))
    cases.append(("new-day", daily_case, (game, work, template)))
    cases.append(("roundtrip", round_trip, (game, work, template)))
    if args.case:
        cases = [c for c in cases if args.case in c[0]]

    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = {pool.submit(fn, *fn_args): name for name, fn, fn_args in cases}
        for future in concurrent.futures.as_completed(futures):
            try:
                print("PASS", future.result(), flush=True)
            except Exception as exc:  # noqa: BLE001 - report every case, then fail
                failures.append(futures[future])
                print(f"FAIL {futures[future]}: {exc}", flush=True)
    print(f"test_save_identity: {len(cases) - len(failures)}/{len(cases)} passed (work {work})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
