#!/usr/bin/env python3
"""Static checks for Dazzling Platinum content. No game build needed.

Usage: python3 tools/dazzling/test/static_checks.py [--root DIR] [--check NAME] [-v]
Exit 1 if any check fails. Each failure line is: <check>: <file>:<line>: <message>

Checks:
  script_targets   every GoTo/Call/movement target is a label in its file
                   (folds in tools/dazzling/check_script_targets.py)
  text_labels      every Message-family label used by a script exists in a
                   text bank that script includes (res/text/bank/<bank>.h ->
                   res/text/<bank>.json)
  event_scripts    every events.json "script" reference is a defined label
  json_data        events.json / header.json / data JSON validate
                   (required fields, types, known constants where a
                   generated constants list exists)
  curly            no curly apostrophes (U+2018/U+2019) in text/data beyond
                   the grandfathered baseline (tools/dazzling/test/
                   curly_baseline.json). Vanilla pret banks use U+2019 as
                   the in-game apostrophe glyph, so pre-existing files are
                   baselined by count; any NEW file or increased count fails.
                   Regenerate (review the diff!): --write-curly-baseline
  waitfanfare      after WaitFanfare: the next command must be a real script
                   command (known macro), and a GoTo/Call there must not
                   target movement data or a constant. Regression guard for
                   the pret-merge damage repaired in 02a21151a8.
  playfanfare_sfx  PlayFanfare called with SEQ_SE_* sound effect instead of PlaySE
  bgm_restore      map scripts calling CommonScript_SetRivalBGM / SetLookerBGM /
                   SetFollowMeBGM without a matching FadeToDefaultMusic /
                   PlayDefaultMusic / StartTrainerBattle / Warp / StopMusic
  admin_win        the Application window's Win Current Battle stays a queued,
                   per-battle request the battle server takes at a safe boundary,
                   and the subscript registries agree (tools/battle/test_admin_win.py)
  learnsets        level-up learnsets fit the counted member (254 entries,
                   real levels and moves) in every species and form
  move_traits      sound and punch traits in move data name real categories,
                   once each
  dialogue_scroll  no visible text on a third row after a scroll in a two-row
                   dialogue box, where the glyphs would be clipped
  battle_scripts   every battle opcode's word layout is decodable; call depth
                   itself needs the assembled archives, so the build checks it
                   (tools/battle/check_battle_scripts.py)
  map_integrity    Matrix 0 checks: unassigned chunk headers (Mystery Zone),
                   walkable-seam altitude jumps, missing BMD0 material textures
                   in areaData's texture set, and unswimmable interior water
"""
import argparse, glob, json, os, re, struct, sys
from collections import Counter

LABEL_RE = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*):\s*$')
IDENT_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
MSG_CMDS = ("Message", "MessageInstant", "MessageUnown", "NPCMessage", "EventMessage")
SCRIPT_GLOBS = ["res/field/maps/*/scripts.s", "res/field/maps/*/init.s", "res/field/scripts/*.s"]

def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()

def script_files(root):
    out = []
    for pat in SCRIPT_GLOBS:
        out += glob.glob(os.path.join(root, pat))
    return sorted(out)

def parse_script(path):
    labels, label_order = {}, []
    for i, line in enumerate(read_lines(path)):
        m = LABEL_RE.match(line)
        if m:
            labels[m.group(1)] = i + 1
            label_order.append((m.group(1), i))
    return labels, label_order

def strip_comment(line):
    return line.split("//")[0].strip()

# ---------------------------------------------------------------- commands
def load_command_names(root):
    """Real script commands = .macro names in asm/macros/scrcmd.inc (+ movement)."""
    names = set()
    for rel in ("asm/macros/scrcmd.inc", "asm/macros/movement.inc"):
        p = os.path.join(root, rel)
        if os.path.exists(p):
            for line in read_lines(p):
                m = re.match(r'\s*\.macro\s+([A-Za-z_][\w]*)', line)
                if m:
                    names.add(m.group(1))
    return names

_MOVE_CMDS = None
def movement_label_set(root, path, lines, labels):
    """Labels whose block is movement data (first commands are movement macros)."""
    global _MOVE_CMDS
    movement = set()
    if _MOVE_CMDS is None:
        _MOVE_CMDS = set()
        p = os.path.join(root, "asm/macros/movement.inc")
        if os.path.exists(p):
            for line in read_lines(p):
                m = re.match(r'\s*\.macro\s+([A-Za-z_][\w]*)', line)
                if m:
                    _MOVE_CMDS.add(m.group(1))
    move_cmds = _MOVE_CMDS
    starts = sorted(labels.items(), key=lambda kv: kv[1])
    for idx, (name, lineno) in enumerate(starts):
        end = starts[idx + 1][1] - 1 if idx + 1 < len(starts) else len(lines)
        for line in lines[lineno:end]:
            s = strip_comment(line)
            if not s:
                continue
            first = s.split()[0]
            if first in move_cmds or first.startswith("Movement"):
                movement.add(name)
            break
    return movement

# ---------------------------------------------------------------- checks
def check_script_targets(root):
    errs = []
    for path in script_files(root):
        rel = os.path.relpath(path, root)
        lines = read_lines(path)
        labels, _ = parse_script(path)
        for i, line in enumerate(lines):
            s = strip_comment(line)
            if not s:
                continue
            op = s.split()[0]
            if re.match(r'^(GoTo|Call)(If\w*)?$', op) or op in ("ApplyMovement", "ApplyFreeCameraMovement"):
                args = [a.strip() for a in s[len(op):].split(",")]
                target = args[-1]
                if IDENT_RE.match(target) and target not in labels:
                    errs.append(f"script_targets: {rel}:{i+1}: {op} target '{target}' is not a label in this file")
    return errs

def check_text_labels(root):
    errs = []
    bank_cache = {}
    def bank_ids(bank):
        if bank not in bank_cache:
            p = os.path.join(root, "res/text", bank + ".json")
            ids = set()
            if os.path.exists(p):
                try:
                    data = json.load(open(p, encoding="utf-8"))
                    ids = {m.get("id") for m in data.get("messages", []) if m.get("id")}
                except Exception:
                    pass
            bank_cache[bank] = ids
        return bank_cache[bank]
    for path in script_files(root):
        rel = os.path.relpath(path, root)
        text = "\n".join(read_lines(path))
        banks = re.findall(r'res/text/bank/([\w]+)\.h', text)
        if not banks:
            continue
        allowed = set()
        for b in banks:
            allowed |= bank_ids(b)
        if not allowed:
            continue
        for i, line in enumerate(text.splitlines()):
            s = strip_comment(line)
            m = re.match(r'(?:' + "|".join(MSG_CMDS) + r')\s+([A-Za-z_][\w]*)', s)
            if m and m.group(1) not in allowed:
                errs.append(f"text_labels: {rel}:{i+1}: text label '{m.group(1)}' not in included bank(s) {banks} (res/text/<bank>.json)")
    return errs

def all_labels(root):
    labels = set()
    for path in script_files(root):
        labels |= set(parse_script(path)[0])
    return labels

def check_event_scripts(root):
    errs, labels = [], all_labels(root)
    for path in sorted(glob.glob(os.path.join(root, "res/field/maps/*/events.json"))):
        rel = os.path.relpath(path, root)
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"event_scripts: {rel}: invalid JSON: {e}")
            continue
        def walk(obj, where=""):
            if isinstance(obj, dict):
                ref = obj.get("script")
                if isinstance(ref, str) and ref and ref not in labels:
                    errs.append(f"event_scripts: {rel}: script reference '{ref}'{where} is not a defined script label")
                for v in obj.values():
                    walk(v, where)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v, where)
        walk(data)
    return errs

def load_consts(root, *relpaths):
    consts = set()
    for rel in relpaths:
        p = os.path.join(root, rel)
        if os.path.exists(p):
            if rel.endswith(".txt"):
                consts |= {l.strip() for l in read_lines(p) if l.strip()}
            else:
                for line in read_lines(p):
                    consts |= set(re.findall(r'\b([A-Z][A-Z0-9_]{2,})\s*(?:=[^,]*)?,?\s*(?://.*)?$', line.strip()))
    return consts

def check_json_data(root):
    errs = []
    text_banks = load_consts(root, "generated/text_banks.txt")
    weathers = load_consts(root, "include/constants/overworld_weather.h")
    map_types = set()
    mh = os.path.join(root, "include/constants/fieldmap.h")
    if os.path.exists(mh):
        map_types = {m for m in re.findall(r'\b(MAP_TYPE_[A-Z0-9_]+)', "\n".join(read_lines(mh)))}
    header_required = {"areaData": str, "mapGroup": str, "locationName": str, "textBank": str,
                       "weather": str, "cameraType": str, "mapType": str,
                       "musicDay": str, "musicNight": str, "isBikeAllowed": bool,
                       "isRunningAllowed": bool, "isEscapeRopeAllowed": bool, "isFlyAllowed": bool}
    for path in sorted(glob.glob(os.path.join(root, "res/field/maps/*/header.json"))):
        rel = os.path.relpath(path, root)
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"json_data: {rel}: invalid JSON: {e}"); continue
        for key, typ in header_required.items():
            if key not in data:
                errs.append(f"json_data: {rel}: header.json missing required field '{key}'")
            elif not isinstance(data[key], typ):
                errs.append(f"json_data: {rel}: header field '{key}' should be {typ.__name__}, got {type(data[key]).__name__}")
        if text_banks and data.get("textBank") not in text_banks:
            errs.append(f"json_data: {rel}: unknown textBank constant '{data.get('textBank')}'")
        if weathers and data.get("weather") not in weathers:
            errs.append(f"json_data: {rel}: unknown weather constant '{data.get('weather')}'")
        if map_types and data.get("mapType") not in map_types:
            errs.append(f"json_data: {rel}: unknown mapType constant '{data.get('mapType')}'")
    for path in sorted(glob.glob(os.path.join(root, "res/field/maps/*/events.json"))):
        rel = os.path.relpath(path, root)
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"json_data: {rel}: invalid JSON: {e}"); continue
        if not isinstance(data, dict):
            errs.append(f"json_data: {rel}: events.json top level must be an object"); continue
        for section, items in data.items():
            if not isinstance(items, list):
                errs.append(f"json_data: {rel}: events section '{section}' must be a list"); continue
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    errs.append(f"json_data: {rel}: {section}[{idx}] must be an object"); continue
                for coord in ("x", "z"):
                    if coord in item and not isinstance(item[coord], (int, float)):
                        errs.append(f"json_data: {rel}: {section}[{idx}].{coord} must be a number")
    # data JSON: moves / items / pokemon
    for path in sorted(glob.glob(os.path.join(root, "res/moves/*/data.json"))):
        rel = os.path.relpath(path, root)
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"json_data: {rel}: invalid JSON: {e}"); continue
        for key in ("name", "description", "class", "type", "power", "accuracy", "pp", "effect", "range"):
            if key not in d:
                errs.append(f"json_data: {rel}: move data missing required field '{key}'")
    for path in sorted(glob.glob(os.path.join(root, "res/items/data/*.json"))):
        rel = os.path.relpath(path, root)
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"json_data: {rel}: invalid JSON: {e}"); continue
        for key in ("name", "plural", "article", "description"):
            if key not in d:
                errs.append(f"json_data: {rel}: item data missing required field '{key}' (missing article/plural gives 'picked up ???')")
    for path in sorted(glob.glob(os.path.join(root, "res/pokemon/*/data.json"))):
        rel = os.path.relpath(path, root)
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            errs.append(f"json_data: {rel}: invalid JSON: {e}"); continue
        for key in ("base_stats", "types", "abilities"):
            if key not in d:
                errs.append(f"json_data: {rel}: pokemon data missing required field '{key}'")
        bs = d.get("base_stats") or {}
        for stat in ("hp", "attack", "defense", "speed", "special_attack", "special_defense"):
            if stat not in bs:
                errs.append(f"json_data: {rel}: pokemon base_stats missing '{stat}'")
    return errs

CURLY = ("\u2018", "\u2019")
def curly_counts(root):
    counts = Counter()
    pats = ["res/text/*.json", "res/moves/*/data.json", "res/items/data/*.json", "res/pokemon/*/data.json"]
    for pat in pats:
        for path in sorted(glob.glob(os.path.join(root, pat))):
            try:
                text = open(path, encoding="utf-8").read()
            except Exception:
                continue
            n = sum(text.count(c) for c in CURLY)
            if n:
                counts[os.path.relpath(path, root).replace(os.sep, "/")] = n  # baseline keys use / even on Windows
    return counts

def check_curly(root, args):
    baseline_path = os.path.join(root, "tools/dazzling/test/curly_baseline.json")
    counts = curly_counts(root)
    if args.write_curly_baseline:
        with open(baseline_path, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(counts.items())), f, indent=1, sort_keys=True)
            f.write("\n")
        print(f"curly: wrote baseline for {len(counts)} files to {baseline_path}")
        return []
    baseline = {}
    if os.path.exists(baseline_path):
        baseline = json.load(open(baseline_path, encoding="utf-8"))
    errs = []
    for rel, n in sorted(counts.items()):
        if n > baseline.get(rel, 0):
            errs.append(f"curly: {rel}: {n} curly apostrophe(s), baseline {baseline.get(rel, 0)}: use ASCII ' in new text (run with --write-curly-baseline only after review)")
    return errs

def check_waitfanfare(root):
    errs = []
    commands = load_command_names(root)
    for path in script_files(root):
        rel = os.path.relpath(path, root)
        lines = read_lines(path)
        labels, _ = parse_script(path)
        movement = movement_label_set(root, path, lines, labels)
        for i, line in enumerate(lines):
            if strip_comment(line) != "WaitFanfare":
                continue
            # next meaningful line: skip blanks/comments; a label starts a new block (ok)
            j = i + 1
            nxt = None
            while j < len(lines):
                s = strip_comment(lines[j])
                if s:
                    nxt = (j, s)
                    break
                j += 1
            if nxt is None:
                errs.append(f"waitfanfare: {rel}:{i+1}: WaitFanfare at end of file with no following command")
                continue
            j, s = nxt
            if LABEL_RE.match(lines[j]):
                continue
            op = s.split()[0].split(",")[0]
            if commands and op not in commands and not op.startswith("."):
                errs.append(f"waitfanfare: {rel}:{j+1}: command after WaitFanfare ('{op}' in '{s}') is not a real script command")
                continue
            if re.match(r'^(GoTo|Call)(If\w*)?$', op):
                target = [a.strip() for a in s[len(op):].split(",")][-1]
                if target in movement:
                    errs.append(f"waitfanfare: {rel}:{j+1}: {op} after WaitFanfare targets movement data '{target}', not a script label (pret-merge WaitFanfare damage)")
                elif IDENT_RE.match(target) and target not in labels:
                    errs.append(f"waitfanfare: {rel}:{j+1}: {op} after WaitFanfare targets '{target}', which is not a label in this file (constant used as jump target?)")
    return errs

def check_self_loops(root):
    """Flag any script label that jumps unconditionally back to itself
    (GoTo <same label>) with no conditional branch or exit instruction first.
    Catches bugs like Route209_OnTransition -> GoTo Route209_OnTransition."""
    errs = []
    branch_re = re.compile(
        r"^(GoToIf\w*|Return|End|Warp\w*|Switch\w*|Jump\w*|WaitButton\w*|WaitABPadPress|Message\w*|YesNo\w*|MultiChoice\w*)\b"
    )
    goto_re = re.compile(r"^GoTo\s+([A-Za-z_]\w*)\b")
    label_re = re.compile(r"^([A-Za-z_]\w*):$")
    paths = sorted(glob.glob(os.path.join(root, "res/field/maps/*/scripts.s"))) + \
            sorted(glob.glob(os.path.join(root, "res/field/scripts/*.s")))
    for path in paths:
        cur = None
        has_exit = False
        for lineno, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
            s = line.split("//", 1)[0].strip()
            if not s:
                continue
            lm = label_re.match(s)
            if lm:
                cur = lm.group(1)
                has_exit = False
                continue
            if not cur:
                continue
            if branch_re.match(s):
                has_exit = True
                continue
            gm = goto_re.match(s)
            if gm and gm.group(1) == cur and not has_exit:
                rel = os.path.relpath(path, root)
                errs.append(f"self_loops: {rel}:{lineno}: unconditional infinite self-loop '{cur} -> GoTo {cur}'")
    return errs


def check_playfanfare_sfx(root):
    """Flag PlayFanfare called with a SEQ_SE_* sound effect instead of PlaySE.
    PlayFanfare pauses BGM and sets fanfareDelay=15; without WaitFanfare it leaves
    fanfareDelay stuck and can deadlock subsequent map transitions."""
    errs = []
    pat = re.compile(r"^PlayFanfare\s+(SEQ_SE_\w+)\b")
    for path in script_files(root):
        rel = os.path.relpath(path, root)
        for lineno, line in enumerate(read_lines(path), 1):
            s = strip_comment(line)
            m = pat.match(s)
            if m:
                errs.append(
                    f"playfanfare_sfx: {rel}:{lineno}: PlayFanfare used with sound effect '{m.group(1)}' (use PlaySE / WaitSE instead)"
                )
    return errs


def check_gen5_move_cam(root):
    """include/battle/battle_gen5_move_cam_table.h is generated from res/moves/*/anim.s by
    tools/battle_stage/gen5_move_cam.py: flag it when a move animation changed without a rerun."""
    import subprocess
    tool = os.path.join(root, "tools", "battle_stage", "gen5_move_cam.py")
    if not os.path.exists(tool):
        return []
    r = subprocess.run([sys.executable, tool, "--check"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [f"gen5_move_cam: {line}" for line in (r.stdout + r.stderr).splitlines() if line.strip()] if r.returncode else []


def check_route_dex(root):
    """include/generated/route_dex_table.h and tools/route_dex/route_dex_bits.json are generated
    from res/field/maps/*/encounters.json by tools/route_dex/gen_route_dex.py: flag them when a
    map's encounters changed without a rerun (or a map exceeds ROUTE_DEX_MAX_SPECIES)."""
    import subprocess
    tool = os.path.join(root, "tools", "route_dex", "gen_route_dex.py")
    if not os.path.exists(tool):
        return []
    r = subprocess.run([sys.executable, tool, "--check"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [f"route_dex: {line}" for line in (r.stdout + r.stderr).splitlines() if line.strip()] if r.returncode else []


def _nns_dict_names(data, offset):
    n = data[offset + 1]
    dh = offset + struct.unpack_from("<H", data, offset + 6)[0]
    _esz, name_off = struct.unpack_from("<HH", data, dh)
    return [
        data[dh + name_off + 16 * i : dh + name_off + 16 * (i + 1)].rstrip(b"\0").decode("latin1")
        for i in range(n)
    ]


def _nsbtx_tex_names(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 16:
        return set()
    n = struct.unpack_from("<H", data, 14)[0]
    offs = struct.unpack_from(f"<{n}I", data, 16)
    t = next((o for o in offs if data[o : o + 4] == b"TEX0"), None)
    if t is None:
        return set()
    tex_dict = struct.unpack_from("<H", data, t + 0x0E)[0]
    return set(_nns_dict_names(data, t + tex_dict))


def _bmd_tex_names(bmd):
    if len(bmd) < 16 or bmd[:4] != b"BMD0":
        return None
    n = struct.unpack_from("<H", bmd, 14)[0]
    offs = struct.unpack_from(f"<{n}I", bmd, 16)
    mdl_o = next((o for o in offs if bmd[o : o + 4] == b"MDL0"), None)
    if mdl_o is None:
        return None
    mn = bmd[mdl_o + 8 + 1]
    mdh = (mdl_o + 8) + struct.unpack_from("<H", bmd, mdl_o + 8 + 6)[0]
    mesz, _mno = struct.unpack_from("<HH", bmd, mdh)
    tex_names = set()
    for i in range(mn):
        m_rel = struct.unpack_from("<I", bmd, mdh + 4 + mesz * i)[0]
        mo = mdl_o + m_rel
        ofs_mat = struct.unpack_from("<I", bmd, mo + 8)[0]
        mat_o = mo + ofs_mat
        ofs_tex = struct.unpack_from("<H", bmd, mat_o)[0]
        tex_names.update(_nns_dict_names(bmd, mat_o + ofs_tex))
    return tex_names


def check_map_integrity(root):
    """Catch custom-map regressions in Matrix 0:
    1. Non-filler map chunks with MAP_HEADER_EVERYWHERE ('Mystery Zone' hazard)
    2. Matrix altitude jumps >= 4 across walkable seams
    3. BMD0 material textures missing from the chunk's areaData map_texture_set
    4. Strictly-interior unswimmable water tiles (0x15 + 0x8000 surrounded by 0x15)
    """
    groups_path = os.path.join(root, "res/field/maps/groups.json")
    if not os.path.exists(groups_path):
        return []
    with open(groups_path, encoding="utf-8") as f:
        groups = json.load(f)
    if not groups:
        return []

    m0 = groups[0]
    maps_grid = m0.get("maps", [])
    headers_grid = m0.get("headers", [])
    alts_grid = m0.get("altitudes", [])
    rows = len(maps_grid)
    cols = len(maps_grid[0]) if rows else 0

    # Vanilla Sinnoh border/filler chunks that legitimately carry MAP_HEADER_EVERYWHERE
    filler_maps = {"MAP_NONE", "MAP_173", "MAP_174", "MAP_175", "MAP_176", "MAP_177", "MAP_178", "MAP_179"}
    # Snow/mountain border fillers use MAP_HEADER_EVERYWHERE (area_data_000) in groups.json
    # and are only rendered when an adjacent snow/mountain zone's areaData is active.
    texset_exceptions = {
        ("MAP_176", "MAP_HEADER_EVERYWHERE"),
        ("MAP_177", "MAP_HEADER_EVERYWHERE"),
        ("MAP_179", "MAP_HEADER_EVERYWHERE"),
    }

    map_cache = {}

    def load_map_bin(mp):
        if mp in map_cache:
            return map_cache[mp]
        if not mp or mp == "MAP_NONE" or "_" not in mp:
            map_cache[mp] = None
            return None
        try:
            num = int(mp.split("_", 1)[1])
        except ValueError:
            map_cache[mp] = None
            return None
        p = os.path.join(root, f"res/field/mapmodels/data/map_data_{num:03d}.bin")
        if not os.path.exists(p):
            map_cache[mp] = None
            return None
        with open(p, "rb") as f:
            raw = f.read()
        if len(raw) < 16:
            map_cache[mp] = None
            return None
        per_len, bld_len, mdl_len, _bdg_len = struct.unpack_from("<4I", raw, 0)
        terrain = struct.unpack_from("<1024H", raw, 16) if per_len >= 0x800 and len(raw) >= 16 + 0x800 else None
        bmd = raw[16 + per_len + bld_len : 16 + per_len + bld_len + mdl_len] if mdl_len > 0 else b""
        bmd_texs = _bmd_tex_names(bmd) if bmd else None
        map_cache[mp] = (num, terrain, bmd_texs)
        return map_cache[mp]

    texset_cache = {}
    header_texset_cache = {}

    def get_texset_for_header(hd):
        if hd in header_texset_cache:
            return header_texset_cache[hd]
        if not hd.startswith("MAP_HEADER_"):
            header_texset_cache[hd] = None
            return None
        dname = hd[len("MAP_HEADER_") :].lower()
        hp = os.path.join(root, f"res/field/maps/{dname}/header.json")
        if not os.path.exists(hp):
            header_texset_cache[hd] = None
            return None
        with open(hp, encoding="utf-8") as f:
            area = json.load(f).get("areaData")
        if not area:
            header_texset_cache[hd] = None
            return None
        ap = os.path.join(root, f"res/field/area_data/{area}.json")
        if not os.path.exists(ap):
            header_texset_cache[hd] = None
            return None
        with open(ap, encoding="utf-8") as f:
            ts = json.load(f).get("mapTextureSet")
        if not ts:
            header_texset_cache[hd] = None
            return None
        tp = os.path.join(root, f"res/field/mapmodels/texture_sets/{ts}.nsbtx")
        if not os.path.exists(tp):
            header_texset_cache[hd] = None
            return None
        if ts not in texset_cache:
            texset_cache[ts] = _nsbtx_tex_names(tp)
        header_texset_cache[hd] = (ts, texset_cache[ts])
        return header_texset_cache[hd]

    errs = []
    seen_pairs = set()
    seen_maps = set()

    for r in range(rows):
        for c in range(cols):
            mp = maps_grid[r][c]
            hd = headers_grid[r][c]

            # 1. Unassigned custom chunk headers ("Mystery Zone" hazard)
            if hd == "MAP_HEADER_EVERYWHERE" and mp not in filler_maps:
                errs.append(
                    f"map_integrity: res/field/maps/groups.json: Matrix 0 (col={c}, row={r}) "
                    f"has non-filler map '{mp}' with header 'MAP_HEADER_EVERYWHERE' (Mystery Zone hazard)"
                )

            if mp == "MAP_NONE":
                continue

            info = load_map_bin(mp)
            if not info:
                continue
            num, terrain, bmd_texs = info

            # 2. Matrix altitude anomalies across walkable seams
            if hd != "MAP_HEADER_EVERYWHERE" and terrain is not None:
                aa = alts_grid[r][c]
                if c + 1 < cols:
                    hb = headers_grid[r][c + 1]
                    mb = maps_grid[r][c + 1]
                    if hb != "MAP_HEADER_EVERYWHERE" and mb != "MAP_NONE":
                        ab = alts_grid[r][c + 1]
                        if abs(aa - ab) >= 4:
                            ib = load_map_bin(mb)
                            if ib and ib[1] is not None:
                                tb = ib[1]
                                if any((terrain[z * 32 + 31] & 0x8000) == 0 and (tb[z * 32] & 0x8000) == 0 for z in range(32)):
                                    errs.append(
                                        f"map_integrity: res/field/maps/groups.json: Matrix 0 walkable seam "
                                        f"({c},{r}) {mp} (alt={aa}) <-> ({c+1},{r}) {mb} (alt={ab}) has altitude jump {abs(aa - ab)}"
                                    )
                if r + 1 < rows:
                    hb = headers_grid[r + 1][c]
                    mb = maps_grid[r + 1][c]
                    if hb != "MAP_HEADER_EVERYWHERE" and mb != "MAP_NONE":
                        ab = alts_grid[r + 1][c]
                        if abs(aa - ab) >= 4:
                            ib = load_map_bin(mb)
                            if ib and ib[1] is not None:
                                tb = ib[1]
                                if any((terrain[31 * 32 + x] & 0x8000) == 0 and (tb[x] & 0x8000) == 0 for x in range(32)):
                                    errs.append(
                                        f"map_integrity: res/field/maps/groups.json: Matrix 0 walkable seam "
                                        f"({c},{r}) {mp} (alt={aa}) <-> ({c},{r+1}) {mb} (alt={ab}) has altitude jump {abs(aa - ab)}"
                                    )

            # 3. Missing ground/material textures in chunk's own areaData
            pair = (mp, hd)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                if pair not in texset_exceptions and bmd_texs:
                    ts_info = get_texset_for_header(hd)
                    if ts_info is not None:
                        ts_name, ts_texs = ts_info
                        miss = sorted(bmd_texs - ts_texs)
                        if miss:
                            errs.append(
                                f"map_integrity: res/field/mapmodels/data/map_data_{num:03d}.bin: "
                                f"material texture(s) missing in {ts_name}.nsbtx (via {hd}): {', '.join(miss)}"
                            )

            # 4. Unswimmable strictly-interior water tiles (0x15 + 0x8000)
            if mp not in seen_maps:
                seen_maps.add(mp)
                if terrain is not None:
                    bad_water = [
                        (lx, lz)
                        for lz in range(2, 30)
                        for lx in range(2, 30)
                        if (terrain[lz * 32 + lx] & 0xFF) == 0x15
                        and (terrain[lz * 32 + lx] & 0x8000)
                        and all(
                            (terrain[(lz + dz) * 32 + (lx + dx)] & 0xFF) == 0x15
                            for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1))
                        )
                    ]
                    if bad_water:
                        errs.append(
                            f"map_integrity: res/field/mapmodels/data/map_data_{num:03d}.bin: "
                            f"{len(bad_water)} unswimmable strictly-interior water tile(s) (0x8015) "
                            f"surrounded by water (e.g. {bad_water[0]})"
                        )

    return errs


def check_canalave_harbor_trees(root):
    """MAP_048's custom trees must use tree01 the way the stock trees do.

    tree01 is an atlas of four transparent cutouts, not a tileable foliage
    texture. Mapping the whole thing onto pyramids once drew all four
    cutouts on every face, which is the floating blobs that used to flank
    the yacht. Every tree01_cn face has to be a quad sampling one of the
    sub-rectangles tree01_lm40 samples, with stock back-face culling.
    """
    path = os.path.join(root, "res/field/mapmodels/data/map_data_048.bin")
    if not os.path.exists(path):
        return []
    sys.path.insert(0, os.path.join(root, "tools/lake_verity"))
    import mapdata
    import nsbmd

    with open(path, "rb") as f:
        model = nsbmd.parse_bmd(mapdata.unpack(f.read())["model"])["models"][0]
    mesh = nsbmd.model_to_mesh(model, (1, 22))
    mats = {m["name"]: m for m in mesh["materials"]}
    meshes = {m["material"]: m for m in mesh["meshes"]}
    if "tree01_cn" not in meshes or "tree01_lm40" not in meshes:
        return ["canalave_harbor_trees: MAP_048 lost tree01_cn or the stock tree01_lm40"]

    def uv_rects(me):
        return {
            tuple(round(c, 5) for c in (
                min(me["uvs"][i][0] for i in f), min(me["uvs"][i][1] for i in f),
                max(me["uvs"][i][0] for i in f), max(me["uvs"][i][1] for i in f)))
            for f in me["tris"] + me["quads"]
        }

    errs = []
    trees = meshes["tree01_cn"]
    if trees["tris"]:
        errs.append(
            f"canalave_harbor_trees: tree01_cn has {len(trees['tris'])} triangles; "
            "stock tree01 cutouts are quads (see tools/canalave/fix_harbor_trees.py)")
    stray = uv_rects(trees) - uv_rects(meshes["tree01_lm40"])
    if stray:
        errs.append(
            f"canalave_harbor_trees: tree01_cn samples UV rectangles the stock trees "
            f"never use: {sorted(stray)}")
    if mats["tree01_cn"]["polygon_attr"]["cull"] != "back":
        errs.append("canalave_harbor_trees: tree01_cn must cull back faces like tree01_lm40")
    return errs


SPECIAL_BGM_CALLS = (
    "CommonScript_SetRivalBGM",
    "CommonScript_SetLookerBGM",
    "CommonScript_SetFollowMeBGM",
)
BGM_RESTORE_TOKENS = (
    "FadeToDefaultMusic",
    "PlayDefaultMusic",
    "StartTrainerBattle",
    "Warp",
    "FadeScreenOut",
    "StopMusic",
)

def check_bgm_restore(root):
    """Flag map scripts that start a special cutscene BGM without restoring field music."""
    errs = []
    for path in sorted(glob.glob(os.path.join(root, "res/field/maps/*/scripts.s"))):
        rel = os.path.relpath(path, root)
        lines = read_lines(path)
        stripped = [strip_comment(line) for line in lines]
        body = "\n".join(stripped)
        if any(tok in body for tok in BGM_RESTORE_TOKENS):
            continue
        for i, s in enumerate(stripped):
            for bgm in SPECIAL_BGM_CALLS:
                if bgm in s:
                    errs.append(
                        f"bgm_restore: {rel}:{i+1}: calls {bgm} with no "
                        f"FadeToDefaultMusic/PlayDefaultMusic/StartTrainerBattle/Warp in file"
                    )
    return errs


def check_dialogue_scroll(root):
    """Visible text must stay inside the two-row field message box.

    The box is two rows high. A scroll (\\f) leaves the printer on the
    bottom row, so a newline after it moves off the bottom and the
    glyphs are clipped, even though the buffered text looks fine to a
    headless test. Only messages that scroll are dialogue in this sense;
    descriptions and other taller windows legitimately use more rows.
    Line width isn't judged here, because the font is proportional and a
    character count would flag good lines; captures cover that.
    """
    errs = []
    for path in sorted(glob.glob(os.path.join(root, "res/text/*.json"))):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        for msg in data.get("messages", []):
            text = msg.get("en_US", "")
            if isinstance(text, list):
                text = "".join(text)
            if "\f" not in text:
                continue
            row = 0
            for char in text:
                if char == "\r":
                    row = 0
                elif char == "\f":
                    row = 1
                elif char == "\n":
                    row += 1
                elif row > 1 and not char.isspace():
                    errs.append(f"dialogue_scroll: {os.path.relpath(path, root)}: "
                                f"{msg.get('id')} puts {char!r} on a third row after a scroll")
                    break
    return errs


def check_admin_win(root):
    """tools/battle/test_admin_win.py owns the invariants; its live half needs a build."""
    import subprocess
    tool = os.path.join(root, "tools", "battle", "test_admin_win.py")
    if not os.path.exists(tool):
        return []
    r = subprocess.run([sys.executable, tool], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [line for line in (r.stdout + r.stderr).splitlines() if line.strip()] if r.returncode else []


def check_learnsets(root):
    """Level-up learnsets fit the counted member and name real moves.

    The packer and the game share one encoder/decoder, so this mirrors its
    invariants where an author sees them early: at most 254 entries (the
    reminder counts rows in a byte, Cancel included), real levels, and moves
    that exist. Order and duplicates are the author's business.
    """
    errs = []
    moves = load_consts(root, "generated/moves.txt")
    for path in sorted(glob.glob(os.path.join(root, "res/pokemon/**/data.json"), recursive=True)):
        rel = os.path.relpath(path, root)
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue  # json_data reports it
        learnset = (d.get("learnset") or {}).get("by_level")
        if learnset is None:
            errs.append(f"learnsets: {rel}: no learnset.by_level"); continue
        if len(learnset) > 254:
            errs.append(f"learnsets: {rel}: {len(learnset)} level-up moves, the limit is 254")
        for i, entry in enumerate(learnset):
            if not (isinstance(entry, list) and len(entry) == 2):
                errs.append(f"learnsets: {rel}: by_level[{i}] isn't a [level, move] pair"); continue
            level, move = entry
            if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 100:
                errs.append(f"learnsets: {rel}: by_level[{i}] level {level!r} isn't 1..100")
            if move not in moves or move in ("MOVE_NONE", "MAX_MOVES"):
                errs.append(f"learnsets: {rel}: by_level[{i}] move {move!r} isn't a real move")
    return errs


def check_move_traits(root):
    """Sound and punch traits name real categories, once each.

    Traits feed a generated lookup beside the packed move table, so a typo
    here would quietly unclassify a move. The trainer AI keeps its own
    Soundproof list without Hyper Voice; test_move_traits.py compares the
    two classifications move by move.
    """
    errs = []
    traits = load_consts(root, "generated/move_traits.txt")
    for path in sorted(glob.glob(os.path.join(root, "res/moves/*/data.json"))):
        rel = os.path.relpath(path, root)
        try:
            d = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        listed = d.get("traits", [])
        if not isinstance(listed, list):
            errs.append(f"move_traits: {rel}: traits isn't a list"); continue
        for trait in listed:
            if trait not in traits:
                errs.append(f"move_traits: {rel}: unknown trait {trait!r}")
        if len(set(listed)) != len(listed):
            errs.append(f"move_traits: {rel}: a trait is listed twice")
    return errs


def check_poketch_unload(root):
    """A Poketch app frees its own data before it tells the system it has
    unloaded, so the notification has to go through a pointer the app cached
    first. Reading appData->poketchSys at the call is a use after free, and
    the arena allocator usually leaves the bytes looking right."""
    errs = []
    for path in sorted(glob.glob(os.path.join(root, "src/applications/poketch/**/main.c"),
                                 recursive=True)):
        rel = os.path.relpath(path, root)
        lines = read_lines(path)
        for i, line in enumerate(lines):
            if re.search(r"NotifyAppUnloaded\(\w+->poketchSys\)", line):
                errs.append(f"poketch_unload: {rel}:{i+1}: reads the owner out of freed app data")
            if "NotifyAppUnloaded(poketchSys)" in line and not any(
                    "PoketchSystem *poketchSys =" in prev for prev in lines[max(0, i - 5):i]):
                errs.append(f"poketch_unload: {rel}:{i+1}: no cached owner pointer before the free")
    return errs
    return errs


def check_battle_scripts(root):
    """Call depth needs assembled members, so the build owns it. Here we only
    make sure a new command or macro hasn't left the decoder blind."""
    import subprocess
    tool = os.path.join(root, "tools", "battle", "check_battle_scripts.py")
    if not os.path.exists(tool):
        return []
    r = subprocess.run([sys.executable, tool, "--root", root, "--layouts-only"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [line for line in r.stderr.splitlines() if line.strip()] if r.returncode else []


CHECKS = {
    "admin_win": check_admin_win,
    "battle_scripts": check_battle_scripts,
    "gen5_move_cam": check_gen5_move_cam,
    "route_dex": check_route_dex,
    "script_targets": check_script_targets,
    "text_labels": check_text_labels,
    "event_scripts": check_event_scripts,
    "json_data": check_json_data,
    "learnsets": check_learnsets,
    "move_traits": check_move_traits,
    "curly": check_curly,
    "waitfanfare": check_waitfanfare,
    "self_loops": check_self_loops,
    "playfanfare_sfx": check_playfanfare_sfx,
    "bgm_restore": check_bgm_restore,
    "map_integrity": check_map_integrity,
    "canalave_harbor_trees": check_canalave_harbor_trees,
    "poketch_unload": check_poketch_unload,
    "dialogue_scroll": check_dialogue_scroll,
}

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--check", action="append", choices=list(CHECKS), help="run only this check (repeatable)")
    ap.add_argument("--write-curly-baseline", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    names = args.check or list(CHECKS)
    total = 0
    for name in names:
        fn = CHECKS[name]
        errs = fn(root, args) if name == "curly" else fn(root)
        for e in errs:
            print(e)
        if args.verbose or errs:
            print(f"{name}: {len(errs)} problem(s)")
        total += len(errs)
    if not args.write_curly_baseline:
        print(f"static_checks: {total} problem(s) across {len(names)} check(s)")
    return 1 if total else 0

if __name__ == "__main__":
    sys.exit(main())
