#!/usr/bin/env python3
"""Closed Nintendo WFC entry points refuse safely, and local play still works.

Every case drives the real game headlessly and talks to the person or machine
in the field, rather than calling a script command in isolation. A closed
interaction has to show its in-world message, return control so the player
can walk away, and leave the save file byte-identical: that last check covers
forced saves, fees, cooldowns and permanent flags written to disk, while the
named vars and flags are also read back from the running game.

The walkthrough runs twice. One copy is the plain fixture, and the other
carries an imported GameSpy profile (an authentic login ID, a profile ID, a
matching CRC and one friend), so the closures can't be passing merely because
a fresh save has no credentials. The attested console ID those credentials
were issued to lives in emulated firmware that no install of this port has,
which is why the command guards themselves don't consult the profile at all.

    python3 tools/dazzling/test/test_offline_services.py --game build_linux_dev/main
"""

import argparse
import concurrent.futures
import hashlib
import os
import struct
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
import save_tool  # noqa: E402
from offline_session import FIXTURE, open_session  # noqa: E402
from test_save_identity import active_half  # noqa: E402

# General-block entry offsets, from src/savedata/save_table.c with
# SaveTableEntry_BodySize's padding (each entry rounded up to four bytes,
# then four more). The total reaches save_tool.GENERAL_SIZE exactly.
FRONTIER = 0x68E0
WIFI_LIST = 0x9BF8
# BattleFrontierSave.unk_950 holds the Wi-Fi Tower record, the easy-chat
# messages and the download data, in that order.
TOWER_RECORD = FRONTIER + 0x954
TOWER_DOWNLOAD = TOWER_RECORD + 0x168 + 0x20
PROFILE_ID = 1234567
USER_ID = 0x123456789A

CLOSED = {
    "club": "can no longer be opened",
    "plaza": "Wi-Fi Plaza has closed",
    "gts": "Global\nTrade Station has closed",
    "machine": "machine is dark",
    "tower": "Nintendo Wi-Fi",
}
MACHINES = (
    ("battle-video-rankings", "MAP_HEADER_GLOBAL_TERMINAL_1F", 17, 9, "DIR_EAST"),
    ("trainer-rankings", "MAP_HEADER_GLOBAL_TERMINAL_1F", 17, 14, "DIR_EAST"),
    ("box-data", "MAP_HEADER_GLOBAL_TERMINAL_2F", 5, 7, "DIR_EAST"),
    ("dress-up-data", "MAP_HEADER_GLOBAL_TERMINAL_2F", 5, 13, "DIR_EAST"),
    ("battle-videos", "MAP_HEADER_GLOBAL_TERMINAL_3F", 9, 10, "DIR_WEST"),
)
WATCH_VARS = ["VAR_COMMUNICATION_LOAD_ACTION", "VAR_ENTERED_WIFI_PLAZA",
              "VAR_BATTLE_TOWER_LOBBY_LOAD_ACTION"]
WATCH_FLAGS = ["FLAG_TALKED_TO_GLOBAL_TERMINAL_1F_RECEPTIONIST_GTS",
               "FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def edited_save(work, name, edits):
    """A fixture copy with byte edits applied to both general blocks."""
    data = bytearray(open(FIXTURE, "rb").read())
    base = 0 if active_half(data) == "primary" else save_tool.REGION
    body = bytearray(data[base:base + save_tool.GENERAL_SIZE - 20])
    for offset, blob in edits(body):
        body[offset:offset + len(blob)] = blob
    for half in (0, save_tool.REGION):
        data[half:half + save_tool.GENERAL_SIZE - 20] = body
        foot = half + save_tool.GENERAL_SIZE - 20
        struct.pack_into("<H", data, foot + 18, save_tool.crc16(data[half:foot]))
    path = os.path.join(work, name + ".sav")
    open(path, "wb").write(data)
    return path


def login_id(user_id, player_id):
    # id_data: the user ID's high eleven bits, then the data type (1, a login
    # ID) at bit eleven. See DWC_ACC_* in dwc_account.h.
    return struct.pack("<III", (user_id >> 32) | (1 << 11), user_id & 0xFFFFFFFF, player_id)


def profile_edits(body):
    user = bytearray(body[WIFI_LIST:WIFI_LIST + 64])
    check(struct.unpack_from("<i", user)[0] == 64, f"WiFiList offset wrong: {user[:16].hex()}")
    user[16:28] = login_id(USER_ID, 0x0BADF00D)   # authentic login
    struct.pack_into("<i", user, 28, PROFILE_ID)   # gs_profile_id
    struct.pack_into("<I", user, 60, zlib.crc32(bytes(user[:60])) & 0xFFFFFFFF)
    friend = struct.pack("<III", 3 << 11, 7654321, 0)  # a GameSpy profile friend
    return [(WIFI_LIST, bytes(user)), (WIFI_LIST + 64, friend)]


def tower_edits(body):
    flags = struct.unpack_from("<H", body, TOWER_RECORD + 8)[0]
    return [
        # Bit 5 of the record flags is the pending-results flag that
        # BT_FUNC_UNK_12 reads; hasOpponentData/hasMatchListData put the
        # earlier-room row and the leaders display back on the menu.
        (TOWER_RECORD + 8, struct.pack("<H", flags | (1 << 5))),
        (TOWER_DOWNLOAD + 0xFE, bytes([1, 0, 1, 1, 0, 0])),
    ]


class Walk:
    def __init__(self, session, work, label):
        self.s = session
        self.label = label
        self.shots = os.path.join(work, "shots", label)
        os.makedirs(self.shots, exist_ok=True)

    def shot(self, name):
        self.s.screenshot(os.path.join(self.shots, name + ".bmp"))

    def drive(self, name):
        """Finish the script, capturing the first message it shows."""
        transcript, captured = [], False
        for _ in range(600):
            st = self.s.state()
            if not st.get("script") and not st.get("message_waiting") \
                    and not st.get("signpost_active"):
                if transcript or captured:
                    return transcript
                self.s.step(10)
                continue
            check(st.get("app") == "field", f"{name} left the field: {st}")
            check(not st.get("overlay") or st["overlay"] < 0,
                  f"{name} opened an application: {st}")
            if st.get("message_waiting"):
                text = (self.s.inspect("text").get("text") or "").strip()
                if text and (not transcript or transcript[-1] != text):
                    transcript.append(text)
                    if not captured:
                        self.s.step(150)
                        self.shot(name)
                        captured = True
                self.s.press("A", 6)
                self.s.step(14)
            else:
                self.s.step(14)
        raise AssertionError(f"{name} never finished: {self.s.state()} {transcript}")

    def closed(self, name, needle, start):
        """The refusal shows its message and changes nothing on disk."""
        before = digest(self.s.save_path)
        transcript = self.drive(name)
        joined = "\n".join(transcript)
        check(needle in joined, f"{name}: expected {needle!r}, saw {transcript}")
        for bad in ("save the game", "Saving", "connect", "Nintendo WFC?"):
            check(bad not in joined, f"{name}: reached {bad!r}: {transcript}")
        st = self.s.state(vars=WATCH_VARS, flags=WATCH_FLAGS)
        check(st.get("map") == start.get("map"), f"{name}: warped to {st.get('map')}")
        check(digest(self.s.save_path) == before, f"{name}: save file changed")
        check(not (st.get("flags") or {}).get("FLAG_COMMUNICATION_CLUB_ACCESSIBLE"),
              f"{name}: communication club left accessible")
        self.s.walk_away()
        return transcript

    def talk(self, name, localid, needle):
        reply = self.s.talk(localid)
        start = self.s.state()
        check(reply.get("ok") is not False, f"{name}: {reply}")
        return self.closed(name, needle, start)

    def tower_menu(self, name, downs, needle):
        """Talk to the Wi-Fi attendant and pick one menu row."""
        before = digest(self.s.save_path)
        self.s.talk("LOCALID_WIFI_ATTENDANT")
        seen = self.s.choose_menu("Would you like to take")
        self.shot(name + "-menu")
        for _ in range(downs):
            self.s.press("DOWN", 4)
            self.s.step(30)
        self.s.press("A", 10)
        self.s.step(30)
        transcript = seen + self.drive(name)
        if needle:
            check(needle in "\n".join(transcript), f"{name}: {transcript}")
        check(digest(self.s.save_path) == before, f"{name}: save file changed")
        check(self.s.state().get("map") == "MAP_HEADER_BATTLE_TOWER", f"{name} warped")
        self.s.walk_away()
        return transcript


def walkthrough(game, work, label, save):
    with open_session(game, work, label, direct=True) as s:
        s.boot(save, direct=True)
        w = Walk(s, work, label)
        s.cmd({"cmd": "set_var", "name": "VAR_VISITED_POKEMON_CENTER_B1F", "value": 1})

        s.warp("MAP_HEADER_JUBILIFE_CITY_POKECENTER_B1F", 8, 8)
        w.shot("b1f-before")
        for localid, name, needle in (
                ("LOCALID_TEALA_MIDDLE", "wifi-club", CLOSED["club"]),
                ("LOCALID_TEALA_EAST", "wifi-club-info", CLOSED["club"]),
                ("LOCALID_WIFI_PLAZA_ATTENDANT_F", "wifi-plaza", CLOSED["plaza"])):
            w.talk(name, localid, needle)
        st = s.state(vars=WATCH_VARS)
        check((st.get("vars") or {}).get("VAR_ENTERED_WIFI_PLAZA") == 0, f"B1F vars {st}")

        s.warp("MAP_HEADER_GLOBAL_TERMINAL_1F", 13, 12)
        w.talk("gts", "LOCALID_RECEPTIONIST_GTS", "Trade Station has closed")
        st = s.state(flags=WATCH_FLAGS, vars=WATCH_VARS)
        check(not (st.get("flags") or {}).get(WATCH_FLAGS[0]),
              "GTS set its talked-to flag before refusing")
        check((st.get("vars") or {}).get("VAR_COMMUNICATION_LOAD_ACTION") == 0, f"{st}")
        for name, map_name, x, z, direction in MACHINES:
            start = s.interact_bg(map_name, x, z, direction)
            w.closed("machine-" + name, CLOSED["machine"], start)

        s.warp("MAP_HEADER_BATTLE_TOWER", 15, 12)
        w.tower_menu("tower-download", 0, "has closed")
        s.warp("MAP_HEADER_BATTLE_TOWER", 15, 12)
        w.tower_menu("tower-leaders", 1, "has closed")
    return f"{label}: Club, Plaza, GTS, five machines and both Tower requests refused safely"


def tower_data(game, work):
    """Pending results and downloaded rooms stay in the save and on the menu."""
    save = edited_save(work, "tower-data",
                       lambda b: profile_edits(b) + tower_edits(b))
    with open_session(game, work, "tower-data", direct=True) as s:
        s.boot(save, direct=True)
        w = Walk(s, work, "tower-data")
        s.warp("MAP_HEADER_BATTLE_TOWER", 15, 12)
        # Pending results: the attendant refuses the upload, then still
        # offers the menu, where Exit (the fifth row, because downloaded
        # data adds the earlier room) returns the player to the lobby.
        transcript = w.tower_menu("tower-pending-exit", 4, None)
        check("has closed" in "\n".join(transcript), f"pending upload: {transcript}")
        s.warp("MAP_HEADER_BATTLE_TOWER", 15, 12)
        w.tower_menu("tower-pending-download", 0, "has closed")
        # The local displays next to her still open.
        for name, x in (("wifi-results", 17), ("frontier-records", 13)):
            s.interact_bg("MAP_HEADER_BATTLE_TOWER", x, 6, "DIR_NORTH")
            s.step(240)
            check(s.state().get("script"), f"{name} display did not open")
            w.shot(name)
            for _ in range(20):
                if s.state().get("field_ready"):
                    break
                s.press("B", 10)
                s.step(80)
            check(s.state().get("field_ready"), f"{name} display would not close")
            s.walk_away()
        s.interact_bg("MAP_HEADER_BATTLE_TOWER", 21, 6, "DIR_NORTH")
        w.drive("wifi-leaders-display")
        s.walk_away()
        # Nothing cleared the imported Tower data.
        data = open(s.save_path, "rb").read()
        base = 0 if active_half(data) == "primary" else save_tool.REGION
        check(struct.unpack_from("<H", data, base + TOWER_RECORD + 8)[0] & (1 << 5),
              "pending-results flag cleared")
        check(data[base + TOWER_DOWNLOAD + 0xFE] == 1, "downloaded room cleared")
    return "tower data: upload refused, earlier-room menu and local displays kept"


def recovery(game, work):
    """Saves left inside the GTS, the Plaza or a Plaza exit come back out."""
    with open_session(game, work, "recovery", direct=True) as s:
        s.boot(FIXTURE, direct=True)
        w = Walk(s, work, "recovery")
        s.cmd({"cmd": "set_var", "name": "VAR_VISITED_POKEMON_CENTER_B1F", "value": 1})

        # Saved inside the GTS room: the original exit script still runs.
        s.cmd({"cmd": "set_var", "name": "VAR_COMMUNICATION_LOAD_ACTION", "value": 6})
        s.cmd({"cmd": "warp", "map": "MAP_HEADER_GLOBAL_TERMINAL_1F", "x": 8, "z": 2,
               "dir": "DIR_SOUTH"})
        s.step(60)
        for _ in range(60):
            if s.state().get("field_ready"):
                break
            s.press("A", 6)
            s.step(60)
        st = s.state(vars=WATCH_VARS)
        check(st.get("field_ready") and st.get("map") == "MAP_HEADER_GLOBAL_TERMINAL_1F",
              f"GTS exit: {st}")
        check((st.get("vars") or {}).get("VAR_COMMUNICATION_LOAD_ACTION") == 0, f"{st}")
        s.walk_away()

        # Saved in the Plaza entrance, with and without a recorded center.
        s.cmd({"cmd": "set_var", "name": "VAR_WIFI_PLAZA_RETURN_WARP_ID", "value": 0})
        s.cmd({"cmd": "set_var", "name": "VAR_ENTERED_WIFI_PLAZA", "value": 1})
        s.cmd({"cmd": "warp", "map": "MAP_HEADER_WIFI_PLAZA_ENTRANCE", "x": 20, "z": 11,
               "dir": "DIR_NORTH"})
        s.step(60)
        transcript = w.drive("plaza-entrance")
        check("Plaza" in "\n".join(transcript), f"plaza entrance: {transcript}")
        for _ in range(60):
            if s.state().get("field_ready"):
                break
            s.step(60)
        st = s.state(vars=WATCH_VARS)
        check(st.get("map") == "MAP_HEADER_JUBILIFE_CITY_POKECENTER_B1F",
              f"plaza recovery landed on {st.get('map')}")
        check((st.get("vars") or {}).get("VAR_ENTERED_WIFI_PLAZA") == 0, f"{st}")
        w.shot("plaza-recovery")
        s.walk_away()

        # A Plaza visit that had already ended: the basement exit still plays.
        s.cmd({"cmd": "set_var", "name": "VAR_ENTERED_WIFI_PLAZA", "value": 1})
        s.cmd({"cmd": "warp", "map": "MAP_HEADER_JUBILIFE_CITY_POKECENTER_B1F", "x": 5,
               "z": 2, "dir": "DIR_SOUTH"})
        for _ in range(80):
            if s.state().get("field_ready"):
                break
            s.press("A", 6)
            s.step(60)
        st = s.state(vars=WATCH_VARS)
        check(st.get("field_ready"), f"Plaza exit: {st}")
        check((st.get("vars") or {}).get("VAR_ENTERED_WIFI_PLAZA") == 0, f"{st}")
        s.walk_away()
    return "recovery: GTS room, Plaza entrance and Plaza exit all return the player"


def use_key_item(s, item):
    """Open the bag's key pocket and use the third row (the item just given)."""
    s.cmd({"cmd": "give_item", "item": item, "qty": 1})
    s.press("X", 10)
    s.step(120)
    for _ in range(3):
        s.press("DOWN", 10)
        s.step(60)
    s.press("A", 10)
    s.step(240)
    s.cmd({"cmd": "touch", "x": 222, "y": 38, "frames": 10})
    s.step(180)
    for _ in range(2):
        s.press("DOWN", 4)
        s.step(60)
    s.press("A", 10)
    s.step(180)
    s.press("A", 10)  # USE
    s.step(240)


def wifi_run(game, work):
    """An imported Wi-Fi run resumes, retires, and its results aren't sent."""
    def edits(body):
        tower = FRONTIER + 0x8E0
        return profile_edits(body) + tower_edits(body) + [
            # didSave, challengeMode 4 (Wi-Fi), next opponent 2, party 0/1/2.
            (tower, bytes([(4 << 2) | 2, 0, 2, 0])),
            (tower + 8, bytes([0, 1, 2, 0xFF])),
            (tower + 12, struct.pack("<14H", *([0xFFFF] * 14))),
        ]
    save = edited_save(work, "wifi-run", edits)
    with open_session(game, work, "wifi-run", direct=True) as s:
        s.boot(save, direct=True)
        w = Walk(s, work, "wifi-run")
        s.cmd({"cmd": "set_var", "name": "VAR_BATTLE_TOWER_LOBBY_LOAD_ACTION", "value": 2})
        s.cmd({"cmd": "warp", "map": "MAP_HEADER_BATTLE_TOWER", "x": 19, "z": 6,
               "dir": "DIR_NORTH"})
        transcript = []
        # The frontier scene isn't a field script, so its menu gives no text
        # to wait on. Lobby dialogue takes A; once no field script has run
        # for a while the corridor walk is over and Retire is on screen.
        quiet = 0
        for _ in range(80):
            st = s.state()
            if st.get("message_waiting"):
                text = (s.inspect("text").get("text") or "").strip()
                if text and (not transcript or transcript[-1] != text):
                    transcript.append(text)
                s.press("A", 6)
            quiet = quiet + 1 if not st.get("script") else 0
            if quiet >= 10:
                break
            s.step(120)
        w.shot("battle-room-menu")
        for _ in range(2):
            s.press("DOWN", 4); s.step(40)
        s.press("A", 10)  # RETIRE
        s.step(360)
        s.press("UP", 4)
        s.step(40)
        s.press("A", 10)  # yes, cancel the challenge (No is the default)
        for _ in range(120):
            st = s.state()
            if st.get("message_waiting"):
                text = (s.inspect("text").get("text") or "").strip()
                if text and (not transcript or transcript[-1] != text):
                    transcript.append(text)
                s.press("A", 6)
            if st.get("field_ready") and st.get("map") == "MAP_HEADER_BATTLE_TOWER":
                break
            s.step(90)
        check(s.state().get("map") == "MAP_HEADER_BATTLE_TOWER", f"{s.state()}")
        check("has closed" in "\n".join(transcript),
              f"post-challenge upload wasn't refused: {transcript}")
        s.walk_away()
    return "wifi run: imported challenge resumed and retired, results not sent"


def local_items(game, work):
    with open_session(game, work, "underground", direct=True) as s:
        s.boot(FIXTURE, direct=True)
        w = Walk(s, work, "local")
        use_key_item(s, "ITEM_EXPLORER_KIT")
        for _ in range(40):
            if s.state().get("map") == "MAP_HEADER_UNDERGROUND":
                break
            s.press("A", 6)
            s.step(120)
        check(s.state().get("map") == "MAP_HEADER_UNDERGROUND",
              f"Explorer Kit: {s.state()}")
        for _ in range(60):
            if s.state().get("field_ready"):
                break
            s.press("A", 6)
            s.step(120)
        w.shot("underground")
        s.walk_away()
    with open_session(game, work, "vs-recorder", direct=True) as s:
        s.boot(FIXTURE, direct=True)
        w = Walk(s, work, "local")
        use_key_item(s, "ITEM_VS_RECORDER")
        s.step(300)
        s.cmd({"cmd": "touch", "x": 128, "y": 108, "frames": 10})
        s.step(300)
        check(not s.state().get("field_ready"), "VS Recorder did not open")
        w.shot("vs-recorder")
        s.cmd({"cmd": "touch", "x": 150, "y": 102, "frames": 10})  # CANCEL
        for _ in range(20):
            if s.state().get("field_ready"):
                break
            s.press("B", 10)
            s.step(120)
        check(s.state().get("field_ready"), f"VS Recorder would not close: {s.state()}")
        s.walk_away()
        # The Geonet globe is a local display, not a download.
        s.interact_bg("MAP_HEADER_GLOBAL_TERMINAL_1F", 9, 11, "DIR_NORTH")
        s.step(300)
        w.shot("geonet")
        for _ in range(20):
            if s.state().get("field_ready"):
                break
            s.press("B", 10)
            s.step(80)
        check(s.state().get("field_ready"), "Geonet would not close")
    return "local items: Underground, VS Recorder and Geonet still open and close"


def local_rooms(game, work):
    with open_session(game, work, "union", direct=True) as s:
        s.boot(FIXTURE, direct=True)
        w = Walk(s, work, "local")
        s.warp("MAP_HEADER_JUBILIFE_CITY_POKECENTER_2F", 7, 8)
        s.talk("LOCALID_TEALA_WEST")
        for _ in range(80):
            if s.state().get("map") == "MAP_HEADER_UNION_ROOM" and s.state().get("field_ready"):
                break
            s.press("A", 6)
            s.step(60)
        check(s.state().get("map") == "MAP_HEADER_UNION_ROOM", f"Union Room: {s.state()}")
        w.shot("union-room")
        s.walk_away()

    with open_session(game, work, "tower-single", direct=True) as s:
        s.boot(FIXTURE, direct=True)
        w = Walk(s, work, "local")
        s.warp("MAP_HEADER_BATTLE_TOWER", 15, 12)
        s.talk("LOCALID_SINGLE_ATTENDANT")
        for i in range(40):  # through the menus into party selection
            if i > 3 and not s.state().get("script"):
                break
            s.press("A", 6)
            s.step(60)
        s.step(180)
        w.shot("tower-single-select")
        # Chimchar, then Shinx below it, then Starly beside Chimchar.
        for keys in (("A", "A"), ("DOWN", "A", "A"), ("UP", "RIGHT", "A", "A")):
            for key in keys:
                s.press(key, 4 if key != "A" else 10)
                s.step(90)
        w.shot("tower-single-entered")
        for _ in range(60):  # confirm, save, and ride the elevator
            st = s.state()
            if st.get("map") not in ("MAP_HEADER_BATTLE_TOWER", None) or st.get("in_battle"):
                break
            s.press("A", 6)
            s.step(90)
        st = s.state()
        w.shot("tower-single-room")
        check(st.get("map") != "MAP_HEADER_BATTLE_TOWER" or st.get("in_battle"),
              f"single challenge never left the lobby: {st}")
    return "local rooms: Union Room entry and an ordinary Tower single challenge work"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", default="build_linux_dev/main")
    parser.add_argument("-j", "--jobs", type=int, default=4)
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--case", default="")
    args = parser.parse_args()
    game, work = os.path.abspath(args.game), args.work_root or tempfile.mkdtemp(prefix="dz-offline-")
    os.makedirs(work, exist_ok=True)
    profile = edited_save(work, "profile", profile_edits)
    cases = [
        ("fresh", walkthrough, (game, work, "fresh", FIXTURE)),
        ("profile", walkthrough, (game, work, "profile", profile)),
        ("tower-data", tower_data, (game, work)),
        ("recovery", recovery, (game, work)),
        ("local-items", local_items, (game, work)),
        ("local-rooms", local_rooms, (game, work)),
        ("wifi-run", wifi_run, (game, work)),
    ]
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
    print(f"test_offline_services: {len(cases) - len(failures)}/{len(cases)} passed (work {work})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
