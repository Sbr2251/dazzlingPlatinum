"""Case definitions of the Gen 5 battle suite: moves (both directions), stat changes / status /
weather, species (as foe and as player, plus forms) and battle flows.

A case knows its battle spec, its decision plan and its own checks. The suite runner
(gen5_suite.py) runs it through driver.battle(), applies the layout rules to every sample, and
calls case.evaluate(run) for the case-specific findings.
"""
import glob
import json
import os
import random

from . import checks as C
from . import driver as D
from . import img as I
from .driver import REPO

STAT_NAMES = ["hp", "atk", "def", "spe", "spa", "spd", "acc", "eva"]

# ---------------------------------------------------------------------------- game data


def _enum(path):
    with open(os.path.join(REPO, path)) as f:
        return [l.strip() for l in f if l.strip()]


MOVES = _enum("generated/moves.txt")  # index = move id
MOVE_ID = {m: i for i, m in enumerate(MOVES)}
SPECIES = _enum("generated/species.txt")
SPECIES_ID = {s: i for i, s in enumerate(SPECIES)}


def move_data(move):
    p = os.path.join(REPO, "res", "moves", move[len("MOVE_"):].lower(), "data.json")
    try:
        with open(p) as f:
            return json.load(f)
    except OSError:
        return None


def species_sprite_data(species):
    p = os.path.join(REPO, "res", "pokemon", species[len("SPECIES_"):].lower(), "sprite_data.json")
    try:
        with open(p) as f:
            return json.load(f)
    except OSError:
        return None


def species_data(species):
    p = os.path.join(REPO, "res", "pokemon", species[len("SPECIES_"):].lower(), "data.json")
    try:
        with open(p) as f:
            return json.load(f)
    except OSError:
        return None


def testable_moves():
    out = []
    for m in MOVES[1:]:
        if m.startswith("MAX_") or m in ("MOVE_STRUGGLE",):
            continue
        if move_data(m) is None:
            continue
        out.append(m)
    return out


def testable_species():
    out = []
    for s in SPECIES[1:]:
        if s in ("SPECIES_EGG", "SPECIES_BAD_EGG") or s.startswith("MAX_"):
            continue
        if species_data(s) is None:
            continue
        out.append(s)
    return out


# Alternate forms the spec can set ("form"); a representative set, not every Unown letter
FORMS = [("SPECIES_DEOXYS", f) for f in (1, 2, 3)] + [("SPECIES_BURMY", f) for f in (1, 2)] + \
    [("SPECIES_WORMADAM", f) for f in (1, 2)] + [("SPECIES_SHELLOS", 1), ("SPECIES_GASTRODON", 1)] + \
    [("SPECIES_ROTOM", f) for f in (1, 2, 3, 4, 5)] + [("SPECIES_GIRATINA", 1), ("SPECIES_SHAYMIN", 1)] + \
    [("SPECIES_UNOWN", f) for f in (1, 13, 26, 27)] + [("SPECIES_ARCEUS", f) for f in (1, 9, 17)] + \
    [("SPECIES_CHERRIM", 1), ("SPECIES_CASTFORM", 1)]


def placement_class(move):
    """user: the effect plays on the user; target: it must reach the target; field: screen-wide."""
    d = move_data(move) or {}
    rng = d.get("range", "")
    eff = (d.get("effect") or {}).get("type", "")
    if "WEATHER" in eff or eff in ("BATTLE_EFFECT_RESET_STAT_CHANGES", "BATTLE_EFFECT_ALL_FAINT_3_TURNS",
                                   "BATTLE_EFFECT_HALVE_ELECTRIC_DAMAGE"):
        return "field"
    if rng in ("RANGE_USER", "RANGE_USER_SIDE", "RANGE_ALLY", "RANGE_USER_OR_ALLY"):
        return "user"
    if rng == "RANGE_FIELD":
        return "field"
    return "target"


# ---------------------------------------------------------------------------- results


class Finding:
    def __init__(self, rule, severity, detail, frame=None, shot=None, gen5=None, points=None):
        self.rule = rule
        self.severity = severity  # fail | warn | info
        self.detail = detail
        self.frame = frame
        self.shot = shot
        self.gen5 = gen5
        self.points = points or []

    def to_json(self):
        return {"rule": self.rule, "severity": self.severity, "detail": self.detail, "frame": self.frame,
                "shot": self.shot}


class Case:
    layer = "?"
    shot_every = 0  # frames between screenshots during any animation (0 = only want_shot)
    max_frames = 14000
    idle_limit = 2400
    max_turns = 12

    def __init__(self, cid, settings, title):
        self.id = cid
        self.settings = settings
        self.title = title
        self.extra = {}
        self.shot_frames = {}  # frame -> bmp, taken by on_sample
        self.thumb_frame = None

    def spec(self):
        raise NotImplementedError

    def plan(self, ctx):
        return None

    def want_shot(self, run, frame, gen5, waiting):
        """Screenshot this sample for the report (contact sheet / evidence)?"""
        if self.shot_every and (gen5.get("anim") or {}).get("active"):
            last = getattr(self, "_last_anim_shot", -999)
            if frame - last >= self.shot_every:
                self._last_anim_shot = frame
                return True
        return False

    def evaluate(self, run):
        return []

    # Battles run in the same game process before the case's own battle (not layout-checked):
    # run_pre(session, spec_dir, shot_dir) or None. The runner does not retry the case's battle
    # in a fresh process when a case has one, since the state they leave is what is tested.
    run_pre = None


def _mon(species, level, moves, **kw):
    m = {"species": species, "level": level, "moves": moves}
    m.update(kw)
    return m


def _seed(cid):
    return 1000 + (sum(ord(c) for c in cid) % 9000)


def _anim_points(anim):
    pts = []
    for frame, g in anim["samples"]:
        for kind, x, y in C.effect_points(g):
            pts.append((frame, kind, x, y, g))
    return pts


def _first_waiting_after(run, frame):
    """The settled command menu after frame (the sample the driver decided on)."""
    for f, g in run.menu_samples:
        if f > frame:
            return f, g
    return None, None


def _stat_events(run):
    # BattleEvents_Poll's first poll of a battle diffs against the previous battle's stages (or
    # zeros): it emits jumps to raw 0 or back to neutral 6 before anything happened. Drop them.
    first_menu = run.menu_samples[0][0] if run.menu_samples else 10 ** 9
    out = []
    for e in run.events:
        if e.get("type") != "stat_stage" or not 0 < abs(e.get("delta", 0)) <= 3:
            continue
        if e.get("stage") == 0 or (e.get("stage") == 6 and e.get("_frame", 0) < first_menu and e.get("turn", 0) == 0):
            continue
        out.append(e)
    return out


def _placement_findings(move, anim, pclass, attacker_slot, defender_slot):
    """Checks that the effect sits on/near the attacker or the target, as the move's range says."""
    out = []
    pts = _anim_points(anim)
    if not pts:
        return out, None
    near_att = near_def = near_any = 0
    worst = None
    last = {}
    for frame, g in anim.get("before", []) + anim["samples"]:
        for b in g.get("battlers") or []:
            if b.get("rect"):
                last.setdefault(b["b"], b["rect"])
    for frame, kind, x, y, g in pts:
        # a battler hidden by its own animation (Double Team, Fly, Dig) keeps its last drawn rect
        for b in g.get("battlers") or []:
            if b.get("rect"):
                last[b["b"]] = b["rect"]
        ra = last.get(attacker_slot)
        rd = last.get(defender_slot)
        ina = ra is not None and C.contains(C.grow(ra, C.EFFECT_TOL_PX, C.EFFECT_TOL_FRAC), x, y)
        ind = rd is not None and C.contains(C.grow(rd, C.EFFECT_TOL_PX, C.EFFECT_TOL_FRAC), x, y)
        near_att += ina
        near_def += ind
        near_any += (ina or ind)
        if not (ina or ind):
            d = min(C.dist_to_rect(ra, x, y) if ra else 999, C.dist_to_rect(rd, x, y) if rd else 999)
            if worst is None or d > worst[0]:
                worst = (d, frame, kind, x, y, g)
    n = len(pts)
    frac = near_any / n
    detail = f"{n} effect samples: {near_att} near the user, {near_def} near the target, {n - near_any} near neither"
    if worst is not None and frac < 0.6:
        out.append(Finding("effect_misplaced", "fail", f"{detail} (worst {worst[2]} at ({worst[3]:.0f},{worst[4]:.0f}), "
                           f"{worst[0]:.0f}px from both battlers)", frame=worst[1], gen5=worst[5],
                           points=[(worst[3], worst[4])]))
    elif pclass == "target" and near_def == 0:
        out.append(Finding("effect_misses_target", "fail" if near_att == 0 else "warn",
                           f"{detail}: no effect sample reaches the target", frame=pts[-1][0], gen5=pts[-1][4]))
    elif pclass == "user" and near_att < 0.5 * n:
        out.append(Finding("effect_not_on_user", "fail", f"{detail}: a user move should play on the user",
                           frame=pts[0][0], gen5=pts[0][4]))
    return out, detail


def _after_anim_findings(run, anim, fainted_slots, hidden_ok_slots):
    """After the move: camera home, HUD and strip back, nothing left drawn (at the next menu)."""
    out = []
    if anim["end"] is None:
        return out
    f, g = _first_waiting_after(run, anim["end"])
    if g is None:
        return out
    cam = g.get("cam") or {}
    if not cam.get("at_home"):
        out.append(Finding("camera_not_home", "fail", f"at the next command menu the camera is not home "
                           f"(phase={cam.get('phase')}, away={cam.get('away')}, moving={cam.get('moving')})", frame=f, gen5=g))
    hud = g.get("hud") or {}
    for hb in hud.get("healthboxes") or []:
        if hb["b"] in fainted_slots:
            continue
        if not hb.get("visible"):
            out.append(Finding("hud_not_back", "fail", f"healthbox {hb['b']} hidden at the next command menu", frame=f, gen5=g))
    strip = hud.get("strip") or {}
    if strip.get("gen5") and not strip.get("visible") and not (hud.get("hd") or {}).get("active"):
        out.append(Finding("strip_not_back", "fail", "the text strip is hidden at the next command menu", frame=f, gen5=g))
    menu_up = (hud.get("menu") or {}).get("visible") or bool(((hud.get("hd") or {}).get("buttons")))
    if not menu_up:
        out.append(Finding("menu_not_back", "warn", "no command menu drawn at the next command menu", frame=f, gen5=g))
    left = C.leftovers(g)
    if left:
        out.append(Finding("anim_leftover", "fail", "still drawn at the next command menu: " + ", ".join(left), frame=f, gen5=g))
    for b in g.get("battlers") or []:
        if b["b"] in fainted_slots or b["b"] in hidden_ok_slots:
            continue
        if not b.get("visible"):
            out.append(Finding("battler_hidden_after_move", "fail", f"battler {b['b']} not drawn at the next command menu",
                               frame=f, gen5=g))
    return out


def _is_charge(move):
    eff = ((move_data(move) or {}).get("effect") or {}).get("type", "")
    return eff in TWO_TURN_EFFECTS or "CHARGE_TURN" in eff or eff == "BATTLE_EFFECT_SKIP_CHARGE_TURN_IN_SUN" \
        or move == "MOVE_SHADOW_FORCE"


TWO_TURN_EFFECTS = ("BATTLE_EFFECT_FLY", "BATTLE_EFFECT_DIG", "BATTLE_EFFECT_DIVE", "BATTLE_EFFECT_HIT_FLY")
SUBSTITUTE_MOVES = ("MOVE_SUBSTITUTE",)


# ---------------------------------------------------------------------------- moves

# Moves whose animation needs a set-up move first (slot order matters)
SETUPS = {
    "MOVE_DREAM_EATER": ["MOVE_SPORE"],
    "MOVE_NIGHTMARE": ["MOVE_SPORE"],
    "MOVE_SNORE": ["MOVE_BELLY_DRUM", "MOVE_REST"],
    "MOVE_SLEEP_TALK": ["MOVE_BELLY_DRUM", "MOVE_REST"],
    "MOVE_SPIT_UP": ["MOVE_STOCKPILE"],
    "MOVE_SWALLOW": ["MOVE_STOCKPILE", "MOVE_BELLY_DRUM"],
    "MOVE_LAST_RESORT": ["MOVE_SPLASH"],
    "MOVE_RECYCLE": ["MOVE_FLING"],
}
# Moves that end a wild battle or the user: always last in their batch
LAST_IN_BATCH = ("MOVE_EXPLOSION", "MOVE_SELF_DESTRUCT", "MOVE_MEMENTO", "MOVE_HEALING_WISH", "MOVE_LUNAR_DANCE",
                 "MOVE_TELEPORT", "MOVE_ROAR", "MOVE_WHIRLWIND", "MOVE_PERISH_SONG", "MOVE_U_TURN", "MOVE_BATON_PASS")
FIRST_IN_BATCH = ("MOVE_FAKE_OUT",)
# The foe's move these need (a hit to counter, a status move to reflect / steal, a protect to feint)
FOE_MOVE_FOR = {
    "MOVE_COUNTER": "MOVE_SUPER_FANG", "MOVE_MIRROR_COAT": "MOVE_SONIC_BOOM", "MOVE_METAL_BURST": "MOVE_SONIC_BOOM",
    "MOVE_BIDE": "MOVE_SONIC_BOOM", "MOVE_SUCKER_PUNCH": "MOVE_SONIC_BOOM", "MOVE_MAGIC_COAT": "MOVE_GROWL",
    "MOVE_SNATCH": "MOVE_SWORDS_DANCE", "MOVE_FEINT": "MOVE_PROTECT", "MOVE_ME_FIRST": "MOVE_SONIC_BOOM",
    "MOVE_REVENGE": "MOVE_SONIC_BOOM", "MOVE_AVALANCHE": "MOVE_SONIC_BOOM", "MOVE_PAYBACK": "MOVE_SONIC_BOOM",
    "MOVE_ASSURANCE": "MOVE_SONIC_BOOM", "MOVE_MIRROR_MOVE": "MOVE_SONIC_BOOM", "MOVE_COPYCAT": "MOVE_SONIC_BOOM",
}
USER_ITEM_FOR = {"MOVE_FLING": "ITEM_ORAN_BERRY", "MOVE_NATURAL_GIFT": "ITEM_ORAN_BERRY", "MOVE_TRICK": "ITEM_ORAN_BERRY",
                 "MOVE_SWITCHEROO": "ITEM_ORAN_BERRY", "MOVE_RECYCLE": "ITEM_ORAN_BERRY"}
FOE_ITEM_FOR = {"MOVE_THIEF": "ITEM_ORAN_BERRY", "MOVE_COVET": "ITEM_ORAN_BERRY", "MOVE_KNOCK_OFF": "ITEM_ORAN_BERRY",
                "MOVE_BUG_BITE": "ITEM_ORAN_BERRY", "MOVE_PLUCK": "ITEM_ORAN_BERRY"}
OHKO = ("MOVE_FISSURE", "MOVE_GUILLOTINE", "MOVE_HORN_DRILL", "MOVE_SHEER_COLD")
GENDERED = ("MOVE_ATTRACT", "MOVE_CAPTIVATE")
NEEDS_PARTY = ("MOVE_U_TURN", "MOVE_BATON_PASS", "MOVE_ASSIST")

TEST_USER = "SPECIES_MEW"  # genderless; the spec does not check learnsets
TEST_FOE = "SPECIES_BLISSEY"


def _group_key(move):
    if move in OHKO:
        return "ohko"
    if move in GENDERED:
        return "gendered"
    if move in FOE_MOVE_FOR:
        return "foe:" + FOE_MOVE_FOR[move]
    if move in FOE_ITEM_FOR:
        return "foeitem"
    return "plain"


TRAPS_USER = ("MOVE_INGRAIN",)  # the user can no longer run: end that battle with Memento


def move_batches(moves):
    """Pack player-direction test moves into battles of up to 4 move slots."""
    groups = {}
    out_traps = [("plain", [m, "MOVE_MEMENTO"]) for m in moves if m in TRAPS_USER]
    moves = [m for m in moves if m not in TRAPS_USER]
    for m in moves:
        groups.setdefault(_group_key(m), []).append(m)
    batches = []
    for key, ms in sorted(groups.items()):
        cur = []
        for m in ms:
            need = SETUPS.get(m, []) + [m]
            if len(cur) + len(need) > 4 or (cur and (cur[-1] in LAST_IN_BATCH)) or m in USER_ITEM_FOR:
                if cur:
                    batches.append((key, cur))
                cur = []
            if m in USER_ITEM_FOR:
                batches.append((key, need))
                continue
            if m in FIRST_IN_BATCH:
                cur = need + cur
            else:
                cur = cur + need
        if cur:
            batches.append((key, cur))
    # keep the battle-ending moves last inside their batches
    out = []
    for key, ms in batches:
        tail = [m for m in ms if m in LAST_IN_BATCH]
        head = [m for m in ms if m not in LAST_IN_BATCH]
        out.append((key, head + tail[:1]))
        for t in tail[1:]:
            out.append((key, [t]))
    return out + out_traps


class MoveCase(Case):
    """Player -> foe: up to 4 test moves in one battle. Foe -> player: the foe's one move."""
    layer = "moves"

    def __init__(self, settings, direction, moves, group="plain"):
        self.direction = direction
        self.moves = list(moves)
        setups = set()
        for t in self.moves:
            setups.update(SETUPS.get(t, []))
        self.tests = [m for m in self.moves if m not in setups] or list(self.moves)
        self.group = group
        name = "+".join(m[5:].lower() for m in self.tests)
        super().__init__(f"move_{direction}_{name}", settings, f"{direction} {', '.join(self.tests)}")
        self.turn_moves = []
        self._last_shot = -999

    def spec(self):
        seed = _seed(self.id)
        if self.direction == "p2f":
            ulevel, flevel = (100, 50) if self.group == "ohko" else (30, 100)
            user = _mon("SPECIES_NIDOKING" if self.group == "gendered" else TEST_USER, ulevel, self.moves,
                        ability="ABILITY_RUN_AWAY")
            item = next((USER_ITEM_FOR[m] for m in self.moves if m in USER_ITEM_FOR), None)
            if item:
                user["held_item"] = item
            foe_move = self.group[4:] if self.group.startswith("foe:") else "MOVE_SPLASH"
            foe = _mon(TEST_FOE, flevel, [foe_move])
            if any(m in FOE_ITEM_FOR for m in self.moves):
                foe["held_item"] = "ITEM_ORAN_BERRY"
            party = [user]
            if any(m in NEEDS_PARTY for m in self.moves):
                party.append(_mon("SPECIES_BIDOOF", 30, ["MOVE_SPLASH", "MOVE_TACKLE"], ability="ABILITY_RUN_AWAY"))
            return {"battle_type": "wild", "seed": seed, "player": party, "opponent": [foe]}
        # foe -> player: a weak foe with the one move; a bulky player that only splashes
        foe = _mon(TEST_USER, 5, self.moves)
        player = _mon(TEST_FOE, 100, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")
        party = [player]
        if any(m in ("MOVE_ROAR", "MOVE_WHIRLWIND") for m in self.moves):
            party.append(_mon("SPECIES_BIDOOF", 100, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY"))
        return {"battle_type": "wild", "seed": seed, "player": party, "opponent": [foe]}

    def plan(self, ctx):
        if self.direction == "p2f":
            i = len(self.turn_moves)
            if i < len(self.moves):
                self.turn_moves.append(self.moves[i])
                return {"action": "move", "move": self.moves[i]}
            return None
        # foe direction: splash until the foe's move animation has played (charge moves play twice)
        done = [a for a in ctx.run.anims if a["is_move"] and a["attacker"] == 1 and a["end"] is not None
                and 0 <= a["move"] < len(MOVES) and MOVES[a["move"]] in self.moves]
        need = 2 if any(_is_charge(m) for m in self.moves) else 1
        if len(done) >= need or ctx.run.turns >= 4:
            return None
        return {"action": "move", "move": "MOVE_SPLASH"}

    def want_shot(self, run, frame, gen5, waiting):
        anim = gen5.get("anim") or {}
        if not anim.get("active") or not anim.get("is_move"):
            return False
        mv = anim.get("move")
        if mv is None or mv >= len(MOVES) or MOVES[mv] not in self.tests:
            return False
        if frame - self._last_shot >= 12:
            self._last_shot = frame
            return True
        return False

    def evaluate(self, run):
        out = []
        att_slot, def_slot = (0, 1) if self.direction == "p2f" else (1, 0)
        fainted = {e.get("battler") for e in run.events if e.get("type") == "faint"}
        self.extra["moves"] = {}
        for m in self.tests:
            mid = MOVE_ID.get(m)
            anims = [a for a in run.anims if a["is_move"] and a["move"] == mid and a["attacker"] == att_slot]
            used = [e for e in run.events if e.get("type") == "move_used" and e.get("move_id") == mid and e.get("battler") == att_slot]
            info = {"used": len(used), "anims": len(anims)}
            self.extra["moves"][m] = info
            if not anims:
                reason = "the move was used but no animation played" if used else "the move was never used"
                out.append(Finding("move_not_exercised", "info", f"{m}: {reason}"))
                continue
            for a in anims:
                if a["end"] is None:
                    out.append(Finding("anim_not_finished", "fail", f"{m}: the animation never ended", frame=a["start"]))
            # Fly / Dig / Dive / Bounce / Shadow Force leave the screen on purpose in their first turn:
            # judge the strike. Other charge turns (Solar Beam, Skull Bash...) are judged too.
            eff0 = ((move_data(m) or {}).get("effect") or {}).get("type", "")
            vanish = eff0 in TWO_TURN_EFFECTS or m == "MOVE_SHADOW_FORCE"
            a = anims[-1] if vanish else anims[0]
            info["frames"] = (a["end"] or run.frames) - a["start"]
            pclass = placement_class(m)
            info["placement"] = pclass
            if pclass != "field":
                judged = [a] if vanish else anims[:2]
                details = []
                for k, aa in enumerate(judged):
                    fs, detail = _placement_findings(m, aa, pclass, att_slot, def_slot)
                    details.append(detail or "no particle / copy effect")
                    for f in fs:
                        turn = " (charge turn)" if len(judged) > 1 and k == 0 and _is_charge(m) else ""
                        f.detail = f"{m}{turn}: {f.detail}"
                    out.extend(fs)
                    if not _is_charge(m):
                        break
                info["effect"] = "; ".join(details)
            eff = ((move_data(m) or {}).get("effect") or {}).get("type", "")
            hidden_ok = set()
            if eff in TWO_TURN_EFFECTS or eff == "BATTLE_EFFECT_SET_SUBSTITUTE":
                hidden_ok.add(att_slot)
            if any(x in self.moves for x in SUBSTITUTE_MOVES):
                hidden_ok.add(att_slot)
            last = anims[-1]
            fs = _after_anim_findings(run, last, fainted, hidden_ok)
            for f in fs:
                f.detail = f"{m}: {f.detail}"
            out.extend(fs)
        return out


# ---------------------------------------------------------------------------- stats / status / weather

LOWER = [("MOVE_GROWL", 1, -1), ("MOVE_LEER", 2, -1), ("MOVE_TAIL_WHIP", 2, -1), ("MOVE_SCREECH", 2, -2),
         ("MOVE_CHARM", 1, -2), ("MOVE_STRING_SHOT", 3, -1), ("MOVE_SAND_ATTACK", 6, -1), ("MOVE_FAKE_TEARS", 5, -2),
         ("MOVE_SCARY_FACE", 3, -2), ("MOVE_SWEET_SCENT", 7, -1)]
RAISE = [("MOVE_HARDEN", 2, 1), ("MOVE_SWORDS_DANCE", 1, 2), ("MOVE_AGILITY", 3, 2), ("MOVE_DOUBLE_TEAM", 7, 1),
         ("MOVE_TAIL_GLOW", 4, 2), ("MOVE_AMNESIA", 5, 2), ("MOVE_GROWTH", 4, 1), ("MOVE_MINIMIZE", 7, 1)]
STATUS = [("MOVE_WILL_O_WISP", "burn"), ("MOVE_POISON_POWDER", "poison"), ("MOVE_TOXIC", "toxic"),
          ("MOVE_THUNDER_WAVE", "paralysis"), ("MOVE_SPORE", "sleep"), ("MOVE_CONFUSE_RAY", "confusion"),
          ("MOVE_BLIZZARD", "freeze")]
WEATHER = ["MOVE_RAIN_DANCE", "MOVE_SUNNY_DAY", "MOVE_SANDSTORM", "MOVE_HAIL"]
X_ITEMS = [("ITEM_X_ATTACK", 1), ("ITEM_X_DEFENSE", 2), ("ITEM_X_SPEED", 3), ("ITEM_X_SPECIAL", 4),
           ("ITEM_X_SP_DEF", 5), ("ITEM_X_ACCURACY", 6)]


def _effect_on(anim, slot):
    """Fraction of the animation's effect samples near battler slot, and the sample count."""
    pts = _anim_points(anim)
    if not pts:
        return None, 0
    near = 0
    for frame, kind, x, y, g in pts:
        b = next((b for b in g.get("battlers") or [] if b.get("b") == slot), None)
        r = b.get("rect") if b else None
        if r and C.contains(C.grow(r, C.EFFECT_TOL_PX, C.EFFECT_TOL_FRAC), x, y):
            near += 1
    return near / len(pts), len(pts)


def _stat_findings(run, expect):
    """expect: list of (battler, stat, sign) the case should produce. Checks the events and that
    the stat-change animation (a non-move animation) plays on that battler."""
    out = []
    evs = _stat_events(run)
    for battler, stat, sign in expect:
        got = [e for e in evs if e.get("battler") == battler and e.get("stat") == stat and (e.get("delta", 0) > 0) == (sign > 0)]
        wrong = [e for e in evs if e.get("battler") != battler and e.get("stat") == stat and (e.get("delta", 0) > 0) == (sign > 0)]
        if not got:
            out.append(Finding("stat_event_missing", "fail",
                               f"no stat_stage event for battler {battler} {STAT_NAMES[stat]} {'+' if sign > 0 else '-'} "
                               f"(saw {[(e['battler'], STAT_NAMES[e['stat']], e['delta']) for e in evs][:6]})"))
            continue
        if wrong:
            out.append(Finding("stat_wrong_battler", "fail", f"{STAT_NAMES[stat]} changed on battler {wrong[0]['battler']} "
                               f"instead of {battler}"))
        for e in got:
            fr = e.get("_frame", 0)
            cands = [a for a in run.anims if not a["is_move"] and a["start"] >= fr - 240 and a["start"] <= fr + 400]
            if not cands:
                out.append(Finding("stat_anim_missing", "warn", f"no stat-change animation around the "
                                   f"{STAT_NAMES[stat]} stage {e.get('stage', 6) - 6:+d} event", frame=fr))
                continue
            a = cands[0]
            if a["attacker"] != battler:
                out.append(Finding("stat_anim_wrong_battler", "fail", f"the stat-change animation for battler {battler} "
                                   f"plays as battler {a['attacker']}", frame=a["start"]))
                continue
            frac, n = _effect_on(a, battler)
            if n and frac < 0.5:
                pts = _anim_points(a)
                out.append(Finding("stat_effect_off_battler", "fail", f"stage {e.get('stage', 6) - 6:+d} "
                                   f"{STAT_NAMES[stat]}: only {frac:.0%} of {n} effect samples are on battler {battler}",
                                   frame=pts[len(pts) // 2][0], gen5=pts[len(pts) // 2][4]))
    return out


class StatCase(Case):
    layer = "stats"
    shot_every = 12

    def __init__(self, settings, direction, move, stat, delta, uses=3):
        self.direction, self.move, self.stat, self.delta, self.uses = direction, move, stat, delta, uses
        super().__init__(f"stat_{direction}_{move[5:].lower()}", settings,
                         f"{direction} {move} x{uses} ({STAT_NAMES[stat]} {delta:+d} per use)")

    def spec(self):
        seed = _seed(self.id)
        if self.direction == "p2f":
            return {"battle_type": "wild", "seed": seed,
                    "player": [_mon(TEST_USER, 30, [self.move], ability="ABILITY_RUN_AWAY")],
                    "opponent": [_mon(TEST_FOE, 60, ["MOVE_SPLASH"])]}
        return {"battle_type": "wild", "seed": seed,
                "player": [_mon(TEST_FOE, 60, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")],
                "opponent": [_mon(TEST_USER, 30, [self.move])]}

    def plan(self, ctx):
        mv = self.move if self.direction == "p2f" else "MOVE_SPLASH"
        return {"action": "move", "move": mv} if ctx.run.turns < self.uses else None

    def evaluate(self, run):
        user = 0 if self.direction == "p2f" else 1
        target = user if self.delta > 0 else 1 - user
        evs = [e for e in _stat_events(run) if e.get("battler") == target and e.get("stat") == self.stat]
        self.extra["stages"] = [e.get("stage", 6) - 6 for e in evs]
        out = _stat_findings(run, [(target, self.stat, self.delta)])
        want = [self.delta * k for k in range(1, self.uses + 1) if abs(self.delta * k) <= 6]
        got = [e.get("stage", 6) - 6 for e in evs]
        if got and got[:len(want)] != want[:len(got)]:
            out.append(Finding("stat_stage_sequence", "warn", f"stages {got}, expected {want}"))
        return out


class IntimidateCase(Case):
    layer = "stats"
    shot_every = 12

    def __init__(self, settings, side):
        self.side = side
        super().__init__(f"stat_intimidate_{side}", settings, f"Intimidate on the {side} side")

    def spec(self):
        # neither species has Intimidate natively (Staraptor and Gyarados do)
        mine = _mon("SPECIES_BIDOOF", 30, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")
        foe = _mon("SPECIES_BIBAREL", 30, ["MOVE_SPLASH"], ability="ABILITY_SIMPLE")
        if self.side == "player":
            mine["ability"] = "ABILITY_INTIMIDATE"
        else:
            foe["ability"] = "ABILITY_INTIMIDATE"
        return {"battle_type": "wild", "seed": _seed(self.id), "player": [mine], "opponent": [foe]}

    def plan(self, ctx):
        return None

    def evaluate(self, run):
        target = 1 if self.side == "player" else 0
        return _stat_findings(run, [(target, 1, -1)])


class ItemStatCase(Case):
    layer = "stats"
    shot_every = 12

    def __init__(self, settings, item, stat):
        self.item, self.stat = item, stat
        super().__init__(f"stat_item_{item[5:].lower()}", settings, f"{item} on the player")

    def spec(self):
        return {"battle_type": "wild", "seed": _seed(self.id),
                "player": [_mon(TEST_USER, 30, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")],
                "opponent": [_mon(TEST_FOE, 60, ["MOVE_SPLASH"])],
                "bag": [{"item": self.item, "qty": 3}]}

    def plan(self, ctx):
        return {"action": "item", "item": self.item} if ctx.run.turns < 1 else None

    def evaluate(self, run):
        return _stat_findings(run, [(0, self.stat, 1)])


class StatusCase(Case):
    layer = "stats"
    shot_every = 12

    def __init__(self, settings, direction, move, kind):
        self.direction, self.move, self.kind = direction, move, kind
        super().__init__(f"status_{direction}_{kind}", settings, f"{direction} {move} ({kind}) and its per-turn animation")

    def spec(self):
        seed = _seed(self.id)
        user = _mon(TEST_USER, 30, [self.move], ability="ABILITY_RUN_AWAY")
        foe = _mon(TEST_FOE, 60, ["MOVE_SPLASH"])
        if self.direction == "p2f":
            return {"battle_type": "wild", "seed": seed, "player": [user], "opponent": [foe]}
        user.pop("ability")
        foe["ability"] = "ABILITY_RUN_AWAY"
        return {"battle_type": "wild", "seed": seed, "player": [foe], "opponent": [user]}

    def plan(self, ctx):
        target = 1 if self.direction == "p2f" else 0
        hit = [e for e in ctx.run.events if e.get("type") == "status" and e.get("battler") == target]
        limit = 6 if self.kind == "freeze" else 3
        if (hit and ctx.run.turns >= (len([1 for _ in hit]) + 2)) or ctx.run.turns >= limit:
            return None
        mv = self.move if self.direction == "p2f" else "MOVE_SPLASH"
        if self.direction == "p2f" and hit and self.kind != "confusion":
            mv = self.move  # a second use fails ("already ..."); the turn still runs the per-turn animation
        return {"action": "move", "move": mv}

    def evaluate(self, run):
        out = []
        target = 1 if self.direction == "p2f" else 0
        sts = [e for e in run.events if e.get("type") == "status" and e.get("battler") == target]
        wrong = [e for e in run.events if e.get("type") == "status" and e.get("battler") != target]
        self.extra["status_events"] = [(e.get("battler"), e.get("status")) for e in run.events if e.get("type") == "status"]
        if self.kind == "confusion":
            pass
        elif not sts:
            out.append(Finding("status_not_inflicted", "info" if self.kind == "freeze" else "fail",
                               f"no status event on battler {target} after {self.move}"))
        if wrong:
            out.append(Finding("status_wrong_battler", "fail", f"status landed on battler {wrong[0]['battler']}"))
        # per-turn / condition animations (non-move) must play on the afflicted battler
        first = min([e.get("_frame", 0) for e in sts] or [0])
        for a in run.anims:
            if a["is_move"] or a["start"] < first or a["attacker"] not in (0, 1):
                continue
            frac, n = _effect_on(a, a["attacker"])
            if n and frac < 0.5:
                pts = _anim_points(a)
                # rising particles (sleep Zs, burn embers) leave the sprite on purpose: a warning
                out.append(Finding("status_effect_off_battler", "warn",
                                   f"a condition animation for battler {a['attacker']} has only {frac:.0%} of {n} effect "
                                   f"samples on it", frame=pts[len(pts) // 2][0], gen5=pts[len(pts) // 2][4]))
                break
        cond = [a for a in run.anims if not a["is_move"] and a["start"] >= first and a["attacker"] == target]
        self.extra["condition_anims"] = len(cond)
        if (sts or self.kind == "confusion") and not cond and self.kind not in ("paralysis", "toxic"):
            out.append(Finding("status_anim_missing", "warn", f"no condition animation on battler {target} after the {self.kind}"))
        return out


class WeatherCase(Case):
    layer = "stats"
    shot_every = 12

    def __init__(self, settings, move=None, field_weather=None):
        self.move, self.field_weather = move, field_weather
        name = move[5:].lower() if move else f"field{field_weather}"
        super().__init__(f"weather_{name}", settings, f"weather: {move or 'field weather %d' % field_weather}")

    def spec(self):
        s = {"battle_type": "wild", "seed": _seed(self.id),
             "player": [_mon(TEST_USER, 30, [self.move or "MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")],
             "opponent": [_mon(TEST_FOE, 60, ["MOVE_SPLASH"])]}
        if self.field_weather is not None:
            s["field_weather"] = self.field_weather
        return s

    def plan(self, ctx):
        return {"action": "move", "move": self.move or "MOVE_SPLASH"} if ctx.run.turns < 3 else None

    def evaluate(self, run):
        out = []
        w = [e for e in run.events if e.get("type") == "weather"]
        self.extra["weather_events"] = [e.get("weather") for e in w]
        if self.move and not w:
            out.append(Finding("weather_event_missing", "fail", f"no weather event after {self.move}"))
        if self.field_weather is not None and not w:
            out.append(Finding("weather_event_missing", "warn", "no weather event for the field weather"))
        cond = [a for a in run.anims if not a["is_move"]]
        self.extra["weather_anims"] = len(cond)
        if (w or self.field_weather) and not cond:
            out.append(Finding("weather_anim_missing", "warn", "no per-turn weather animation"))
        return out


# ---------------------------------------------------------------------------- species


# The command menu's idle camera drift (battle_gen5_cam.c StepIdleCameraDrift) plays 4 tracks of 3
# segments, about 44.5 s from the menu opening: a species case holds its menu this long, so the
# layout rules (the HUD and the player's back sprite over the foe) see every drift pose
IDLE_CYCLE_FRAMES = 2700


class SpeciesCase(Case):
    layer = "species"
    max_frames = 4000 + IDLE_CYCLE_FRAMES

    def __init__(self, settings, foe, player, foe_form=0, player_form=0, hold=IDLE_CYCLE_FRAMES, background=None,
                 prefix="species"):
        self.foe, self.player, self.foe_form, self.player_form = foe, player, foe_form, player_form
        fl = foe[8:].lower() + (f"_f{foe_form}" if foe_form else "")
        pl = player[8:].lower() + (f"_f{player_form}" if player_form else "")
        super().__init__(f"{prefix}_{fl}__{pl}", settings, f"foe {fl} / player {pl}"
                         + (f" (background {background})" if background is not None else ""))
        self.hold = hold
        self.background = background
        self.rest = None
        self.rest_frame = None
        self.waiting_since = None
        self.occ = []  # (frame, player-over-foe fraction) at rest while the menu is held

    def spec(self):
        foe = _mon(self.foe, 40, ["MOVE_SPLASH"])
        pl = _mon(self.player, 40, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")
        if self.foe_form:
            foe["form"] = self.foe_form
        if self.player_form:
            pl["form"] = self.player_form
        spec = {"battle_type": "wild", "seed": _seed(self.id), "player": [pl], "opponent": [foe]}
        if self.background is not None:
            spec["background"] = self.background  # BACKGROUND_*: 1 is the water / lake arena
        return spec

    def plan(self, ctx):
        # the settled rest frame first, then the menu held through the idle drift's tracks
        if self.rest is None:
            return "wait"
        if ctx.run.samples and self.waiting_since is not None and ctx.run.samples[-1][0] - self.waiting_since < self.hold:
            return "wait"
        return None

    def on_sample(self, run, frame, g, waiting, sess):
        if waiting and self.waiting_since is not None and C.at_rest(g):
            o = C.enemy_occlusion(g)
            if o is not None:
                self.occ.append((frame, o))

    def want_shot(self, run, frame, gen5, waiting):
        if self.rest is not None or not waiting:
            return False
        if self.waiting_since is None:
            self.waiting_since = frame
        cam = gen5.get("cam") or {}
        if frame - self.waiting_since >= 40 and cam.get("at_home") and C.rest_settled(cam):
            self.rest = gen5
            self.rest_frame = frame
            self.thumb_frame = frame
            return True
        if frame - self.waiting_since >= 160:  # the camera never settles: keep the evidence anyway
            self.rest = gen5
            self.rest_frame = frame
            self.thumb_frame = frame
            return True
        return False

    def evaluate(self, run):
        out = []
        g = self.rest
        if self.occ:
            # the player's back sprite over the foe through the held menu (the rule itself is
            # checks.layout_violations' enemy_occluded_by_player)
            above = [f for f, o in self.occ if o > C.ENEMY_OCCLUDED_MAX]
            self.extra["occlusion"] = {"samples": len(self.occ), "worst": round(max(o for f, o in self.occ), 4),
                                       "above_frames": len(above) * 4}
        if g is None:
            out.append(Finding("no_rest_frame", "fail", "never reached a settled command menu"))
            return out
        for slot, species, role in ((1, self.foe, "foe"), (0, self.player, "player")):
            b = next((b for b in g.get("battlers") or [] if b.get("b") == slot), None)
            if not b or not b.get("visible") or not b.get("rect"):
                out.append(Finding("sprite_missing", "fail", f"{role} {species} not drawn at the command menu",
                                   frame=self.rest_frame, gen5=g))
                continue
            r = b["rect"]
            if C.area(r) < 30:
                out.append(Finding("sprite_tiny", "fail", f"{role} sprite rect {r} is tiny", frame=self.rest_frame, gen5=g))
            if role == "player":
                so = b.get("send_out") or {}
                if not so.get("landed") or not so.get("done"):
                    out.append(Finding("send_out_not_landed", "fail", f"player send-out state {so} at the command menu",
                                       frame=self.rest_frame, gen5=g))
            sh, pad = b.get("shadow"), b.get("pad")
            lift = None
            if sh:
                scx, scy = C.centre(sh)
                lift = scy - (r[1] + r[3])
                if pad and not C.contains(pad, scx, scy):
                    out.append(Finding("shadow_off_pad", "fail", f"{role} shadow centre ({scx:.0f},{scy:.0f}) is off its pad",
                                       frame=self.rest_frame, gen5=g))
                if not (r[0] - 6 <= scx <= r[0] + r[2] + 6):
                    out.append(Finding("shadow_not_under_sprite", "warn", f"{role} shadow centre x {scx:.0f} outside the "
                                       f"sprite x range {r[0]:.0f}-{r[0] + r[2]:.0f}", frame=self.rest_frame, gen5=g))
            sd = species_sprite_data(species) or {}
            addl = (sd.get("front") or {}).get("addl_y_offset", 0) if role == "foe" else 0
            px_per_row = (b["quad"][3] / b["tex"][1]) if b.get("quad") and b.get("tex") and b["tex"][1] else 0
            self.extra[role] = {"species": species, "rect": r, "elev": b.get("elev"), "lift_px": lift,
                                "addl_y_offset": (sd.get("front") or {}).get("addl_y_offset", 0),
                                "px_per_row": px_per_row}
            if role == "foe" and addl >= C.FLOATER_MIN_ADDL_Y and lift is not None:
                expect = 0.5 * addl * px_per_row
                self.extra[role]["expected_lift_px"] = expect
                # grounded = neither a raised world position nor a visible gap over the shadow
                if lift < expect and (b.get("elev") or 0) <= C.GROUND_ELEV + 0.05:
                    out.append(Finding("floater_grounded", "fail", f"{species} floats in Platinum (addl_y_offset {addl}) "
                                       f"but its sprite bottom is only {lift:.1f}px above its shadow centre "
                                       f"(expected >= {expect:.1f}px; elev {b.get('elev')})", frame=self.rest_frame, gen5=g))
        return out


# ---------------------------------------------------------------------------- flows


class FlowCase(Case):
    layer = "flows"
    idle_limit = 1800
    max_frames = 16000

    def __init__(self, settings, name, title, spec, plan, check, max_turns=12):
        super().__init__(f"flow_{name}", settings, title)
        self._spec, self._plan, self._check = spec, plan, check
        self.max_turns = max_turns
        self._last_shot = -999

    def spec(self):
        s = json.loads(json.dumps(self._spec))
        s.setdefault("seed", _seed(self.id))
        return s

    def plan(self, ctx):
        return self._plan(self, ctx)

    def want_shot(self, run, frame, gen5, waiting):
        if frame - self._last_shot >= 120 and len(self.shot_frames) < 24:
            self._last_shot = frame
            return True
        return False

    def evaluate(self, run):
        return self._check(self, run)


class LoseThenBattleCase(FlowCase):
    """A lost spec battle (Explosion: the player's only mon faints) must bring the field back at
    the same spot, drawn and ready; the next start_battle in the same process must run normally.
    It used to leave the field black with the map unloaded, and the next start_battle segfaulted
    in FieldBattleDTO_Init -> GetTileAttributes."""

    LOSE_SPEC = {"battle_type": "wild", "seed": 4242,
                 "player": [_mon("SPECIES_GOLEM", 30, ["MOVE_EXPLOSION"])],
                 "opponent": [_mon("SPECIES_BLISSEY", 100, ["MOVE_SPLASH"])]}

    def run_pre(self, session, spec_dir, shot_dir):
        pre = {}
        self.extra["pre"] = pre
        before = (session.state() if session.alive() else {}) or {}
        run = D.battle(session, dict(self.LOSE_SPEC), lambda ctx: {"action": "move", "move": "MOVE_EXPLOSION"},
                       spec_dir, f"{self.id}@{self.settings.label()}_lose", max_frames=6000, idle_limit=1500)
        pre.update(outcome=run.outcome, detail=run.detail, lost=run.lost, result=run.result)
        if run.outcome != "ended" or not session.alive():
            pre["stderr"] = run.stderr[-600:]
            return
        pre["field_ready_in_time"] = session.wait_field(budget=600)
        st = session.state()
        pre["field_ready"] = st.get("field_ready")
        pre["same_map"] = st.get("map_id") == before.get("map_id") and \
            (st.get("player") or {}).get("x") == (before.get("player") or {}).get("x") and \
            (st.get("player") or {}).get("z") == (before.get("player") or {}).get("z")
        bmp = session.screenshot(os.path.join(shot_dir, "after_loss.bmp"))
        w, h, rgb = I.load_bmp(bmp)
        pre["field_brightness"] = round(sum(rgb[::97]) / max(1, len(rgb[::97])), 1)
        self.shot_frames[-1] = (bmp, {})


def _lose_then_battle_check(case, run):
    out = []
    pre = case.extra.get("pre") or {}
    if pre.get("outcome") != "ended":
        out.append(Finding("lost_battle_not_ended", "fail",
                           f"the Explosion battle did not end normally: {pre.get('outcome')} {pre.get('detail', '')}"))
        return out
    if not pre.get("lost"):
        out.append(Finding("battle_not_lost", "fail", "the Explosion battle was not lost (the case tests a loss)"))
    if not pre.get("field_ready_in_time") or pre.get("field_ready") is not True:
        out.append(Finding("field_not_restored", "fail",
                           f"after the loss the field never became ready (field_ready={pre.get('field_ready')})"))
    if pre.get("field_brightness", 0) < 16:
        f = Finding("field_black_after_loss", "fail",
                    f"the field is black after the loss (mean brightness {pre.get('field_brightness')})")
        f.shot = (case.shot_frames.get(-1) or (None,))[0]
        out.append(f)
    if not pre.get("same_map"):
        out.append(Finding("moved_after_loss", "warn", "the player is not where they were before the lost spec battle"))
    if not any(e.get("type") == "battle_start" for e in run.events):
        out.append(Finding("next_battle_not_started", "fail",
                           f"the battle after the loss never started ({run.outcome}: {run.detail})"))
    elif run.outcome == "ended" and not any(e.get("type") == "battle_end" for e in run.events):
        out.append(Finding("no_battle_end", "fail", "the battle after the loss has no battle_end event"))
    return out


class DecisionBudgetCase(FlowCase):
    """More than 64 battle_decide decisions in one game process. The queue only marked consumed
    decisions done and never removed them, so from the 65th on every decision was dropped and the
    command menu waited forever: suite cases late in a long-lived worker process timed out (and
    passed when rerun alone), soak battles stuck at the menu. A 70-turn Splash battle (no
    animations, fast text) runs first, then the case's own battle must still be decided and end."""

    NOOP_MOVES = ["MOVE_SPLASH", "MOVE_GROWL", "MOVE_TAIL_WHIP", "MOVE_LEER"]  # 140 PP: no Struggle
    PRE_SPEC = {"battle_type": "wild", "seed": 5150, "battle_scene": "off", "text_speed": "fast",
                "player": [_mon("SPECIES_BLISSEY", 100, NOOP_MOVES, ability="ABILITY_RUN_AWAY")],
                "opponent": [_mon("SPECIES_MAGIKARP", 100, NOOP_MOVES)]}
    PRE_TURNS = 70

    def run_pre(self, session, spec_dir, shot_dir):
        pre = {}
        self.extra["pre"] = pre
        run = D.battle(session, dict(self.PRE_SPEC),
                       lambda ctx: {"action": "move", "move": self.NOOP_MOVES[ctx.run.turns % 4]}
                       if ctx.run.turns < self.PRE_TURNS else None,
                       spec_dir, f"{self.id}@{self.settings.label()}_pre", max_frames=60000, idle_limit=2400,
                       max_turns=self.PRE_TURNS + 1)
        pre.update(outcome=run.outcome, detail=run.detail, decisions=run.turns,
                   turns=max([e.get("turn", 0) for e in run.events if e.get("type") == "turn_start"] or [0]))

    def check(case, run):
        out = []
        pre = case.extra.get("pre") or {}
        if pre.get("outcome") != "ended":
            out.append(Finding("decisions_dropped", "fail",
                               f"the {case.PRE_TURNS}-turn battle did not end ({pre.get('outcome')}: {pre.get('detail')}; "
                               f"{pre.get('decisions')} decisions sent)"))
        if run.outcome != "ended" or not any(e.get("type") == "battle_end" for e in run.events):
            out.append(Finding("decisions_dropped", "fail",
                               f"the battle after {pre.get('decisions')} decisions did not end ({run.outcome}: {run.detail})"))
        return out


class FirstPressCase(FlowCase):
    """The first A press of a battle, made while the first message prints, must finish the
    message's page at once (RenderControlFlags_SetPressFinishesPage, Gen 5 battles); with 60 Hz
    logic it used to be dropped on the frame the character delay ran out. Runs at slow text
    speed unless the settings cell picks another one. Reads the active text printers from
    `inspect gen5` ("text": [id, chars printed, state, waiting for input])."""

    def __init__(self, settings, name, title, spec, move=None):
        spec = dict(spec)
        spec.setdefault("text_speed", "slow")
        plan = (lambda case, ctx: {"action": "move", "move": move}) if move else (lambda case, ctx: None)
        super().__init__(settings, name, title, spec, plan, FirstPressCase.check)

    def on_sample(self, run, frame, g, waiting, sess):
        if "first_press" in self.extra:
            return
        printing = [t for t in g.get("text") or [] if not t[3]]
        if not printing:
            self._seen = None
            return
        pid, chars = printing[0][0], printing[0][1]
        seen = getattr(self, "_seen", None)
        if seen is None or seen[0] != pid or chars < seen[2]:
            self._seen = (pid, frame, chars)  # the message's own print speed, before any press
            return
        if frame - seen[1] < 8:
            return
        base = (chars - seen[2]) / float(frame - seen[1])
        if base >= 0.5:  # fast text: a press cannot be told from the normal speed
            self.extra["first_press"] = {"frame": frame, "base_rate": round(base, 2), "skipped": "fast text"}
            return
        sess.cmd({"cmd": "press", "keys": ["A"], "frames": 2})
        sess.cmd({"cmd": "step", "frames": 10})
        g2 = sess.inspect("gen5")
        after = next((t for t in g2.get("text") or [] if t[0] == pid), None)
        rate = None if after is None else (after[1] - chars) / 12.0
        # taken: the rest of the page prints at full speed (about a character per frame) or the
        # page is already done and waits for the next press
        taken = after is None or bool(after[3]) or (rate is not None and rate >= 0.6)
        self.extra["first_press"] = {"frame": frame, "chars_before": chars, "base_rate": round(base, 3),
                                     "after": after, "rate_after": rate, "taken": taken}

    def check(case, run):
        out = []
        fp = case.extra.get("first_press")
        if fp is None:
            out.append(Finding("first_press_not_tested", "warn", "no message was seen printing"))
        elif fp.get("skipped"):
            out.append(Finding("first_press_not_tested", "info", f"not tested: {fp['skipped']} ({fp['base_rate']} chars/frame)"))
        elif not fp["taken"]:
            out.append(Finding("first_press_lost", "fail",
                               f"A pressed at char {fp['chars_before']} of the first message did not fast-forward it "
                               f"({fp['base_rate']} chars/frame before; printer 12 frames later: {fp['after']})",
                               frame=fp["frame"]))
        if not any(e.get("type") == "battle_end" for e in run.events):
            out.append(Finding("no_battle_end", "fail", "no battle_end event"))
        return out


def _ended(run, results=None):
    out = []
    if run.outcome != "ended":
        return out
    if results and run.result not in results:
        out.append(Finding("battle_result", "fail", f"battle ended with {run.result}, expected one of {results}"))
    return out


def flow_cases(settings):
    cases = []
    starter = _mon("SPECIES_INFERNAPE", 50, ["MOVE_EMBER", "MOVE_DRAGON_RAGE", "MOVE_SPLASH", "MOVE_U_TURN"],
                   ability="ABILITY_RUN_AWAY")

    def plan_run(case, ctx):
        return None

    def check_run(case, run):
        out = []
        if not any(e.get("type") == "battle_end" for e in run.events):
            out.append(Finding("no_battle_end", "fail", "no battle_end event"))
        return out

    cases.append(FlowCase(settings, "wild_run", "wild single battle, run away",
                          {"battle_type": "wild", "player": [starter], "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_TACKLE"])]},
                          plan_run, check_run))

    cases.append(LoseThenBattleCase(settings, "lose_then_battle",
                                    "lose a battle (Explosion), field restored, then the next battle starts",
                                    {"battle_type": "wild", "player": [starter],
                                     "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_TACKLE"])]},
                                    plan_run, _lose_then_battle_check))

    def plan_ko(case, ctx):
        return {"action": "move", "move": "MOVE_DRAGON_RAGE"}

    def check_trainer(case, run):
        out = []
        faints = [e for e in run.events if e.get("type") == "faint" and e.get("battler") == 1]
        sends = [e for e in run.events if e.get("type") in ("send_out", "switch") and e.get("battler") == 1]
        if len(faints) < 2:
            out.append(Finding("trainer_not_beaten", "fail", f"{len(faints)} foe faint(s), expected 2"))
        if len(sends) < 1:
            out.append(Finding("no_foe_switch_in", "fail", "the trainer never sent out the second mon"))
        lv = [((s or {}).get("battlers") or [{}])[0].get("level") for s in ()]  # noqa: F841 (levels come from state)
        if not case.extra.get("level_up"):
            out.append(Finding("no_level_up", "warn", "the player's level did not change during the battle"))
        return out

    cases.append(FlowCase(settings, "trainer_ko_levelup", "trainer battle: two KOs, foe switch-in, battle end, level-up",
                          {"battle_type": "trainer", "trainer_id": 1,
                           "player": [_mon("SPECIES_GARCHOMP", 5, ["MOVE_DRAGON_RAGE"])],
                           "opponent": [_mon("SPECIES_STARLY", 9, ["MOVE_GROWL"]), _mon("SPECIES_BIDOOF", 9, ["MOVE_GROWL"])]},
                          plan_ko, check_trainer))

    def plan_double(case, ctx):
        if ctx.run.turns >= 6:
            return {"action": "move", "move": "MOVE_ROCK_SLIDE"}
        return {"action": "move", "move": "MOVE_ROCK_SLIDE"}

    def check_double(case, run):
        out = []
        faints = {e.get("battler") for e in run.events if e.get("type") == "faint"}
        if run.outcome == "ended" and not {1, 3} <= faints:
            out.append(Finding("double_not_won", "warn", f"foe faints {sorted(faints)}"))
        return out

    cases.append(FlowCase(settings, "double_trainer", "double trainer battle (legacy path): no crash, battle ends",
                          {"battle_type": "trainer", "double": True, "trainer_id": 1,
                           "player": [_mon("SPECIES_GOLEM", 60, ["MOVE_ROCK_SLIDE"]), _mon("SPECIES_ONIX", 60, ["MOVE_ROCK_SLIDE"])],
                           "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"]), _mon("SPECIES_BIDOOF", 5, ["MOVE_GROWL"])]},
                          plan_double, check_double))

    cases.append(FirstPressCase(settings, "first_press_wild", "wild battle: the first A press finishes the printing message",
                                {"battle_type": "wild", "player": [starter],
                                 "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"])]}))
    cases.append(FirstPressCase(settings, "first_press_trainer", "trainer battle: the first A press finishes the printing message",
                                {"battle_type": "trainer", "trainer_id": 1, "player": [_mon("SPECIES_GARCHOMP", 50, ["MOVE_DRAGON_RAGE"])],
                                 "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"])]}, move="MOVE_DRAGON_RAGE"))

    cases.append(DecisionBudgetCase(settings, "decision_budget", "70+ decisions in one process: the next battle is still decided",
                                    {"battle_type": "wild", "player": [starter],
                                     "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"])]},
                                    lambda case, ctx: None, DecisionBudgetCase.check))

    def plan_rejected(case, ctx):
        # first an empty move slot (the menu rejects it with "<mon>'s - is disabled!"), then a real move
        if not case.extra.get("bad_sent"):
            case.extra["bad_sent"] = ctx.run.turns + 1
            return {"action": "move", "move_index": 3}
        return {"action": "move", "move": "MOVE_DRAGON_RAGE"}

    def check_rejected(case, run):
        out = []
        if not any(e.get("type") == "faint" and e.get("battler") == 1 for e in run.events) or run.outcome != "ended":
            out.append(Finding("rejected_decision_loops", "fail",
                               f"after a rejected decision the battle did not go on ({run.outcome}: {run.detail})"))
        return out

    # A queued decision the move menu rejects used to be injected again after the alert, forever.
    cases.append(FlowCase(settings, "rejected_decision", "a rejected (empty slot) decision is dropped; the next one is used",
                          {"battle_type": "wild", "player": [_mon("SPECIES_GARCHOMP", 50, ["MOVE_DRAGON_RAGE"])],
                           "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"])]},
                          plan_rejected, check_rejected))

    def plan_hp_toggle(case, ctx):
        # START at the doubles command menu toggles the player healthboxes' HP numbers
        # (Healthbox_ToggleHPDisplayMode); press it twice (numbers on, then off), then fight
        n = case.extra.get("start_presses", 0)
        if n < 2:
            case.extra["start_presses"] = n + 1
            return {"press": "START"}
        return {"action": "move", "move": "MOVE_ROCK_SLIDE"}

    def check_hp_toggle(case, run):
        out = check_double(case, run)
        if case.extra.get("start_presses", 0) < 2:
            out.append(Finding("hp_toggle_not_pressed", "fail", "START was not pressed at the command menu"))
        return out

    # The slash tile copy in Healthbox_ToggleHPDisplayMode truncated the OBJ VRAM pointer to u32
    # on the port: START at a doubles command menu segfaulted (found by battle_soak.py).
    cases.append(FlowCase(settings, "double_hp_toggle", "doubles: START toggles the HP numbers (no crash), battle ends",
                          {"battle_type": "trainer", "double": True, "trainer_id": 1,
                           "player": [_mon("SPECIES_GOLEM", 60, ["MOVE_ROCK_SLIDE"]), _mon("SPECIES_ONIX", 60, ["MOVE_ROCK_SLIDE"])],
                           "opponent": [_mon("SPECIES_STARLY", 5, ["MOVE_GROWL"]), _mon("SPECIES_BIDOOF", 5, ["MOVE_GROWL"])]},
                          plan_hp_toggle, check_hp_toggle))

    for ball in ("ITEM_POKE_BALL", "ITEM_GREAT_BALL", "ITEM_ULTRA_BALL", "ITEM_DUSK_BALL", "ITEM_QUICK_BALL", "ITEM_MASTER_BALL"):
        def plan_ball(case, ctx, ball=ball):
            return {"action": "item", "item": ball} if ctx.run.turns < 4 else None

        def check_ball(case, run, ball=ball):
            out = []
            # battle_end's result is not reliable ("end"): a catch ends the battle on the turn of a
            # ball with no faint and no run
            evs = [e for e in run.events if e.get("type") in ("item", "faint", "turn_start")]
            caught = case.extra.get("party_after") == 2 or (run.outcome == "ended" and bool(evs) and evs[-1].get("type") == "item")
            case.extra["caught"] = caught
            if run.outcome == "ended" and not caught:
                sev = "fail" if ball == "ITEM_MASTER_BALL" else "info"
                out.append(Finding("not_caught", sev, f"no catch after {ball} (events: "
                                   f"{[e.get('type') for e in evs][-5:]}, party after {case.extra.get('party_after')})"))
            if not case.extra.get("ball_obj_frames"):
                out.append(Finding("ball_not_visible", "fail", f"no ball sprite seen near the foe while throwing {ball}",
                                   frame=case.extra.get("throw_frame")))
            return out

        cases.append(FlowCase(settings, f"catch_{ball[5:].lower()}", f"catch with {ball}: ball shakes visible",
                              {"battle_type": "wild", "player": [starter], "restore_party": False,
                               "opponent": [_mon("SPECIES_BIDOOF", 2, ["MOVE_SPLASH"])],
                               "bag": [{"item": ball, "qty": 5}]},
                              plan_ball, check_ball))

    def plan_faint(case, ctx):
        sw = [e for e in ctx.run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0 and e.get("party_slot") == 1]
        return None if sw else {"action": "move", "move": "MOVE_SPLASH"}

    def check_faint(case, run):
        out = []
        if not [e for e in run.events if e.get("type") == "faint" and e.get("battler") == 0]:
            out.append(Finding("no_player_faint", "fail", "the player's first mon never fainted"))
        sw = [e for e in run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0 and e.get("party_slot") == 1]
        if not sw:
            out.append(Finding("no_forced_switch", "fail", "the replacement was never sent out"))
        else:
            fr = sw[0].get("_frame", 0)
            land = [g for f, g, w in run.samples if f > fr and ((next((b for b in g.get("battlers") or [] if b["b"] == 0), {}) or {}).get("send_out") or {}).get("landed")]
            if not land:
                out.append(Finding("replacement_not_landed", "fail", "the replacement's Gen 5 send-out never landed", frame=fr))
        return out

    cases.append(FlowCase(settings, "faint_switch", "player mon faints, forced switch to the next one",
                          {"battle_type": "wild",
                           "player": [_mon("SPECIES_MAGIKARP", 2, ["MOVE_SPLASH"]),
                                      _mon("SPECIES_BIBAREL", 50, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")],
                           "opponent": [_mon("SPECIES_MACHAMP", 60, ["MOVE_SEISMIC_TOSS"])]},
                          plan_faint, check_faint))

    for mv in ("MOVE_ROAR", "MOVE_WHIRLWIND"):
        def plan_roar(case, ctx, mv=mv):
            dragged = [e for e in ctx.run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0
                       and e.get("party_slot") not in (None, 0)]
            return {"action": "move", "move": "MOVE_DRAGON_RAGE" if dragged else "MOVE_SPLASH"}

        def check_roar(case, run, mv=mv):
            out = []
            dragged = [e for e in run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0
                       and e.get("party_slot") not in (None, 0)]
            if not dragged:
                out.append(Finding("no_dragged_switch", "fail", f"{mv} never dragged the player's next mon out"))
            return out

        cases.append(FlowCase(settings, f"forced_{mv[5:].lower()}", f"trainer foe uses {mv}: forced switch",
                              {"battle_type": "trainer", "trainer_id": 1,
                               "player": [_mon("SPECIES_GARCHOMP", 50, ["MOVE_SPLASH", "MOVE_DRAGON_RAGE"]),
                                          _mon("SPECIES_LUXRAY", 50, ["MOVE_SPLASH", "MOVE_DRAGON_RAGE"])],
                               "opponent": [_mon("SPECIES_STARLY", 5, [mv])]},
                              plan_roar, check_roar))

    for mv in ("MOVE_U_TURN", "MOVE_BATON_PASS"):
        def plan_pass(case, ctx, mv=mv):
            sw = [e for e in ctx.run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0 and e.get("party_slot") == 1]
            if sw:
                return None
            if mv == "MOVE_BATON_PASS" and ctx.run.turns == 0:
                return {"action": "move", "move": "MOVE_SWORDS_DANCE"}
            return {"action": "move", "move": mv}

        def check_pass(case, run, mv=mv):
            out = []
            sw = [e for e in run.events if e.get("type") in ("switch", "send_out") and e.get("battler") == 0 and e.get("party_slot") == 1]
            if not sw:
                out.append(Finding("no_pass_switch", "fail", f"{mv} never brought in the second mon"))
            return out

        cases.append(FlowCase(settings, f"switch_{mv[5:].lower()}", f"{mv} switches the player's mon",
                              {"battle_type": "wild",
                               "player": [_mon("SPECIES_INFERNAPE", 50, [mv, "MOVE_SWORDS_DANCE"], ability="ABILITY_RUN_AWAY"),
                                          _mon("SPECIES_STARAPTOR", 50, ["MOVE_SPLASH"], ability="ABILITY_RUN_AWAY")],
                               "opponent": [_mon(TEST_FOE, 100, ["MOVE_SPLASH"])]},
                              plan_pass, check_pass))
    return cases


SKIPPED_FLOWS = [
    ("flow_safari", "Safari Zone battle", "not reachable from start_battle; the Great Marsh needs a story save and the Safari game state"),
    ("flow_pal_park", "Pal Park catching show", "not reachable from start_battle (needs the post-game Pal Park state)"),
    ("flow_tag", "tag (multi) battle with a partner", "the battle spec has no partner trainer"),
]


# ---------------------------------------------------------------------------- tiers

SMOKE_MOVES = ["MOVE_TACKLE", "MOVE_EMBER", "MOVE_THUNDERBOLT", "MOVE_SURF", "MOVE_PSYCHIC", "MOVE_SHADOW_BALL",
               "MOVE_EARTHQUAKE", "MOVE_FLY", "MOVE_SWORDS_DANCE", "MOVE_RECOVER", "MOVE_SUBSTITUTE", "MOVE_RAIN_DANCE",
               "MOVE_HYPER_BEAM", "MOVE_SOLAR_BEAM", "MOVE_DOUBLE_TEAM", "MOVE_U_TURN"]
# Big back sprites over small foes (owner report 2026-12-05: Infernape hid a wild Swinub on the lake
# arena for whole idle-drift segments): (foe, player), on the water background
OCCLUSION_PAIRS = [("SPECIES_SWINUB", "SPECIES_INFERNAPE"), ("SPECIES_PICHU", "SPECIES_ONIX"),
                   ("SPECIES_BUDEW", "SPECIES_WAILORD"), ("SPECIES_ZUBAT", "SPECIES_LUGIA"),
                   ("SPECIES_SHELLOS", "SPECIES_GARCHOMP")]

SMOKE_SPECIES = [("SPECIES_ZUBAT", "SPECIES_INFERNAPE"), ("SPECIES_BIDOOF", "SPECIES_STARAPTOR"),
                 ("SPECIES_GYARADOS", "SPECIES_PIPLUP"), ("SPECIES_BRONZONG", "SPECIES_STEELIX"),
                 ("SPECIES_GASTLY", "SPECIES_WAILORD"), ("SPECIES_DIALGA", "SPECIES_DIGLETT")]


def stratified(moves, n, seed=5):
    """A representative subset: round-robin over (class, range) strata."""
    strata = {}
    for m in moves:
        d = move_data(m) or {}
        strata.setdefault((d.get("class"), d.get("range")), []).append(m)
    rng = random.Random(seed)
    for v in strata.values():
        rng.shuffle(v)
    out = []
    keys = sorted(strata, key=str)
    while len(out) < n and any(strata.values()):
        for k in keys:
            if strata[k] and len(out) < n:
                out.append(strata[k].pop())
    return out


def build(tier, settings_main, settings_alt, layers=None, move_limit=None, species_limit=None):
    """settings_main: the configuration every layer runs in; settings_alt: the second HUD for flows."""
    layers = layers or ["moves", "stats", "species", "flows"]
    cases = []
    if "moves" in layers:
        if tier == "smoke":
            mv = SMOKE_MOVES
        else:
            mv = testable_moves()
        if move_limit:
            mv = stratified(mv, move_limit)
        for key, batch in move_batches(mv):
            cases.append(MoveCase(settings_main, "p2f", batch, key))
        # foe -> player is one battle per move: the full tier runs a stratified third of the
        # moves (every class x range stratum), the all tier every move
        f2p = mv if tier in ("smoke", "all") or move_limit else stratified(mv, max(1, len(mv) // 3))
        for m in f2p:
            cases.append(MoveCase(settings_main, "f2p", [m]))
    if "stats" in layers:
        lower = LOWER if tier != "smoke" else LOWER[:2]
        rise = RAISE if tier != "smoke" else RAISE[1:2]
        for mv, stat, delta in lower:
            cases.append(StatCase(settings_main, "p2f", mv, stat, delta))
            if tier != "smoke":
                cases.append(StatCase(settings_main, "f2p", mv, stat, delta))
        for mv, stat, delta in rise:
            cases.append(StatCase(settings_main, "p2f", mv, stat, delta, uses=4 if abs(delta) == 1 else 3))
            if tier != "smoke":
                cases.append(StatCase(settings_main, "f2p", mv, stat, delta, uses=3))
        cases.append(IntimidateCase(settings_main, "player"))
        cases.append(IntimidateCase(settings_main, "foe"))
        if tier != "smoke":
            for item, stat in X_ITEMS:
                cases.append(ItemStatCase(settings_main, item, stat))
        for mv, kind in (STATUS if tier != "smoke" else STATUS[:2]):
            cases.append(StatusCase(settings_main, "p2f", mv, kind))
            if tier != "smoke":
                cases.append(StatusCase(settings_main, "f2p", mv, kind))
        for mv in (WEATHER if tier != "smoke" else WEATHER[:1]):
            cases.append(WeatherCase(settings_main, move=mv))
        if tier != "smoke":
            cases.append(WeatherCase(settings_main, field_weather=2))
    if "species" in layers:
        if tier == "smoke":
            pairs = [(a, b, 0, 0) for a, b in SMOKE_SPECIES]
        else:
            sp = testable_species()
            if species_limit:
                sp = sp[::max(1, len(sp) // species_limit)][:species_limit]
            rot = sp[len(sp) // 2:] + sp[:len(sp) // 2]
            pairs = [(a, b, 0, 0) for a, b in zip(sp, rot)]
            forms = FORMS
            for i, (s, f) in enumerate(forms):
                other = forms[(i + len(forms) // 2) % len(forms)]
                pairs.append((s, other[0], f, other[1]))
        for a, b, fa, fb in pairs:
            cases.append(SpeciesCase(settings_main, a, b, fa, fb))
        for a, b in OCCLUSION_PAIRS:
            cases.append(SpeciesCase(settings_main, a, b, background=1, prefix="occlusion"))
    if "flows" in layers:
        for st in (settings_main, settings_alt):
            fl = flow_cases(st)
            if tier == "smoke":
                fl = [c for c in fl if c.id in ("flow_wild_run", "flow_trainer_ko_levelup", "flow_catch_poke_ball",
                                                "flow_faint_switch", "flow_lose_then_battle", "flow_double_hp_toggle")]
            cases.extend(fl)
    return cases
