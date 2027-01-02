#!/usr/bin/env python3
"""Inventory gate for widescreen scene transitions and screen entry points.

The wide layout missed screens because most entries don't name a scene at
all. Three generic dispatchers quietly choose SIM_WIDE_SCENE_MENU for
anything they don't special-case, ApplicationManager_New doesn't switch
scenes, and BattleSystem_EnterSubMenu puts its nested tasks in MENU before
they start. Adding an application therefore looked complete while its wide
entry was never decided.

This check discovers, from source, every dispatcher that accepts an
ApplicationManagerTemplate, every template definition and launch (including
calls through local wrappers, tables that hold template pointers, and the
ApplicationManager_Exec sites that run the result), every
SIM_Wide scene, canvas-width or main-touch call, and every battle submenu
entry, exit and task start. wide_transitions.json classifies each one.
Known debt, partial conversions, dormant definitions and true exemptions
are separate statuses, and a site that appears, disappears, changes its
callbacks, changes a dispatcher's scene expression, or gains a wide entry
while still classified as debt all fail here until someone makes the
decision explicitly.

Static source can prove which scene a dispatcher selects and whether an
init/main path contains a PushScene. It can't prove what the compositor or
the screen ultimately draws, so no status in the manifest claims that a
screen renders correctly. We track the nested modes of battle Bag, battle
Party, field Party and Summary, plus assignments requesting move selection.
Other state machines inside an already-inventoried application or task,
field overlays that keep the
FIELD scene, and entries hidden behind void pointers or generated code
aren't separate sites here; the template, task or scene call that owns
them is. Run with --print-inventory after an intentional change to see
the exact IDs and facts the manifest needs, then classify the difference
by hand. The check deliberately doesn't rewrite the manifest itself.
"""

import glob
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
MANIFEST = os.path.join(HERE, "wide_transitions.json")
SECTIONS = (
    "dispatchers", "template_definitions", "template_launches",
    "template_references", "scene_calls", "battle_submenu_calls",
    "application_exec_calls", "nested_modes",
)
# A macro naming any of these would hide a site from the call extraction
# below, so the macro itself is an error rather than a silent blind spot.
KEY_NAMES = (
    "ApplicationManagerTemplate", "ApplicationManager_New",
    "ApplicationManager_Exec", "EnqueueApplication",
    "FieldSystem_StartChildProcess", "FieldTask_RunApplication",
    "BattleFrontier_RunSubApp", "SIM_Wide_SetScene", "SIM_Wide_PushScene",
    "SIM_Wide_PopScene", "SIM_Wide_SetWide2DWidth", "SIM_Wide_SetMainTouchEnabled",
    "SIM_Wide_SetBattleTouchNeeded", "BattleSystem_EnterSubMenu",
    "BattleSystem_ExitSubMenu", "BattleBagTask_Start", "BattlePartyTask_Start",
)
FIELD_TEMPLATES = {"gFieldSystemNewGameTemplate", "gFieldSystemContinueTemplate"}
SINGLE_TEMPLATES = {"gPokemonPartyAppTemplate", "gPokemonSummaryScreenApp"}
IMPLEMENTATION_CALLS = {
    ("ApplicationManager_New", "RunApplication"),
    ("ApplicationManager_New", "FieldSystem_StartChildProcess"),
    ("ApplicationManager_New", "BattleFrontier_RunSubApp"),
    ("ApplicationManager_New", "ov66_02230CEC"),
    ("FieldSystem_StartChildProcess", "RunChildApplication"),
}


COMMENT_OR_LITERAL = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", re.S)


def strip_comments_and_strings(source):
    """Blank comments and literals in place, keeping every offset and line."""
    return COMMENT_OR_LITERAL.sub(
        lambda m: "".join("\n" if c == "\n" else " " for c in m.group()), source)


def balanced(source, start, opening, closing):
    depth = 0
    for i in range(start, len(source)):
        if source[i] == opening:
            depth += 1
        elif source[i] == closing:
            depth -= 1
            if depth == 0:
                return i
    return None


def split_args(text):
    args, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            args.append(text[start:i].strip())
            start = i + 1
    tail = text[start:].strip()
    if tail or args:
        args.append(tail)
    return [a for a in args if a != ""]


def squash(text):
    return " ".join(text.split())


class Source:
    FUNCTION = re.compile(
        r"(?m)^[A-Za-z_][\w \t\*\n]*?\b([A-Za-z_]\w*)[ \t]*\(([^;{}]*)\)\s*\{")
    SIGNATURE = re.compile(
        r"(?m)^[A-Za-z_][\w \t\*]*?\b([A-Za-z_]\w*)[ \t]*"
        r"\(([^;{}]*\bApplicationManagerTemplate\s*\*[^;{}]*)\)\s*(;|\{)")

    def __init__(self, root, path):
        self.rel = os.path.relpath(path, root).replace(os.sep, "/")
        with open(path, encoding="utf-8", errors="replace") as f:
            self.text = strip_comments_and_strings(f.read())
        self._functions = None
        self.errors = []

    @property
    def functions(self):
        # Most of the tree names none of these sites, and the call and
        # definition scans only ask for functions where a name occurs.
        if self._functions is not None:
            return self._functions
        self._functions = []
        for m in self.FUNCTION.finditer(self.text):
            if m.group(1) in ("if", "while", "for", "switch", "return"):
                continue
            brace = self.text.index("{", m.start())
            end = balanced(self.text, brace, "{", "}")
            if end is not None:
                self._functions.append({
                    "name": m.group(1), "start": m.start(), "brace": brace,
                    "end": end, "args": m.group(2), "file": self.rel,
                })
        return self._functions

    def enclosing(self, pos):
        found = [f for f in self.functions if f["start"] <= pos <= f["end"]]
        return min(found, key=lambda f: f["end"] - f["start"]) if found else None

    def scope(self, pos):
        fn = self.enclosing(pos)
        return fn["name"] if fn else "<file>"

    def line(self, pos):
        return self.text.count("\n", 0, pos) + 1

    def calls(self, name):
        """Calls to name inside function bodies, with balanced arguments."""
        out = []
        if name not in self.text:
            return out
        for m in re.finditer(r"\b%s\s*\(" % re.escape(name), self.text):
            paren = self.text.index("(", m.start())
            end = balanced(self.text, paren, "(", ")")
            if end is None:
                continue
            args = split_args(self.text[paren + 1:end])
            fn = self.enclosing(m.start())
            if fn is None or m.start() < fn["brace"]:
                # A declaration or the definition itself. Anything else
                # here is a call in a function the parser didn't recognize,
                # which mustn't pass silently just because of formatting.
                declaration = fn is not None or any(
                    "*" in a or re.search(
                        r"\b(void|int|BOOL|FSOverlayID|enum|struct|u8|u16|u32)\b", a)
                    for a in args)
                if not declaration:
                    self.errors.append(
                        "%s:%d: %s call isn't inside a function the parser "
                        "recognizes; check the formatting or teach it the shape"
                        % (self.rel, self.line(m.start()), name))
                continue
            if any("ApplicationManagerTemplate" in a for a in args):
                continue  # a local redeclaration of the dispatcher
            out.append({"fn": fn, "args": args, "start": m.start(),
                        "end": end, "line": self.line(m.start())})
        return out


def counted(items):
    """Collapse repeated identical sites into one entry carrying a count.

    Two launches of the same template from one function are one decision,
    but the count still moves when a third state starts launching it.
    """
    by_id = {}
    counts = Counter()
    for item in items:
        by_id[item["id"]] = item
        counts[item["id"]] += 1
    return [dict(by_id[i], count=counts[i]) for i in sorted(by_id)]


def discover(root):
    errors = []
    paths = []
    for pat in ("src/**/*.c", "src/**/*.cpp", "src/**/*.h", "include/**/*.h"):
        paths += glob.glob(os.path.join(root, pat), recursive=True)
    sources = [Source(root, p) for p in sorted(set(paths))]

    for src in sources:
        if src.rel != "src/port/sim_wide.c" and re.search(
                r"\bSIM_Layout_(?:SetScene|SetWide2DWidth|SetMainTouchEnabled|SetBattleTouchNeeded)\b", src.text):
            errors.append("%s: changes layout around the "
                          "SIM_Wide facade; the inventory reads the facade" % src.rel)
        for name in KEY_NAMES[1:]:
            for m in re.finditer(r"\b%s\b(?!\s*\()" % name, src.text) \
                    if name in src.text else ():
                errors.append(
                    "%s:%d: %s is named without calling it, which usually "
                    "means a function pointer; the inventory can't follow "
                    "that, so call it directly or teach the parser the table"
                    % (src.rel, src.line(m.start()), name))
        for m in re.finditer(r"(?m)^[ \t]*#define\s+(\w+)(.*)$", src.text):
            if any(n in m.group(2) for n in KEY_NAMES):
                errors.append(
                    "%s:%d: macro %s names a transition site; the inventory "
                    "reads calls, so spell the call out or teach the parser "
                    "the macro" % (src.rel, src.line(m.start()), m.group(1)))

    # Dispatchers come from signatures, not from a list in this file, so a
    # new wrapper that accepts a template is itself an unclassified site.
    dispatchers = {}
    for src in sources:
        if "ApplicationManagerTemplate" not in src.text:
            continue
        for m in src.SIGNATURE.finditer(src.text):
            name, args = m.group(1), split_args(m.group(2))
            index = next(i for i, a in enumerate(args)
                         if re.search(r"\bApplicationManagerTemplate\s*\*", a))
            entry = dispatchers.setdefault(name, {
                "id": name, "template_arg": index, "defined_in": []})
            if entry["template_arg"] != index:
                errors.append("%s: %s takes its template at argument %d here "
                              "and %d elsewhere" % (src.rel, name, index,
                                                    entry["template_arg"]))
            if m.group(3) == "{" and src.rel not in entry["defined_in"]:
                entry["defined_in"].append(src.rel)
    for name, entry in dispatchers.items():
        entry["defined_in"] = sorted(entry["defined_in"])
        if len(entry["defined_in"]) > 1:
            errors.append("%s is defined in %s; same-named dispatchers make "
                          "call sites ambiguous" % (name, entry["defined_in"]))

    # Template definitions. A local template's identity includes the
    # function that owns it, because the decompilation reuses v0 and
    # appTemplate everywhere and even shadows gBagApplicationTemplate.
    definitions, by_key, by_name = [], {}, defaultdict(list)
    for src in sources:
        if "ApplicationManagerTemplate" not in src.text:
            continue
        for m in re.finditer(r"\bApplicationManagerTemplate\s+(\w+)\s*([=;,\[])?",
                             src.text):
            if m.group(2) == "[" or m.group(2) == ",":
                errors.append("%s:%d: template %s isn't a plain brace "
                              "definition; teach the parser its shape before "
                              "trusting the inventory"
                              % (src.rel, src.line(m.start()), m.group(1)))
                continue
            if m.group(2) != "=":
                continue  # extern, forward declaration, or a struct field
            brace = m.end()
            while brace < len(src.text) and src.text[brace] in " \t\n":
                brace += 1
            if brace >= len(src.text) or src.text[brace] != "{":
                errors.append("%s:%d: template %s is copied from another "
                              "value; define its callbacks or teach the "
                              "parser the copy" % (src.rel, src.line(m.start()),
                                                   m.group(1)))
                continue
            end = balanced(src.text, brace, "{", "}")
            body = src.text[brace + 1:end]
            fields = dict(re.findall(r"\.(init|main|exit|overlayID)\s*=\s*([^,]+),?", body))
            if not fields:
                values = split_args(body)
                if len(values) != 4:
                    errors.append("%s:%d: template %s has %d fields, not four"
                                  % (src.rel, src.line(m.start()), m.group(1),
                                     len(values)))
                    continue
                fields = dict(zip(("init", "main", "exit", "overlayID"), values))
            fields = {k: squash(v) for k, v in fields.items()}
            scope = src.scope(m.start())
            item = {"id": "%s::%s::%s" % (src.rel, scope, m.group(1)),
                    "init": fields.get("init"), "main": fields.get("main"),
                    "exit": fields.get("exit"),
                    "overlay": fields.get("overlayID")}
            if item["id"] in by_key:
                errors.append("%s: two templates share this identity; rename "
                              "one" % item["id"])
            definitions.append(item)
            by_key[item["id"]] = item
            by_name[m.group(1)].append((src.rel, scope, item))

    def resolve(src, fn, name):
        candidates = by_name.get(name, [])
        local = [i for f, s, i in candidates
                 if f == src.rel and fn and s == fn["name"]]
        if local:
            return local[0]
        file_scope = [i for f, s, i in candidates if s == "<file>"]
        same_file = [i for f, s, i in candidates
                     if f == src.rel and s == "<file>"]
        if len(same_file) == 1:
            return same_file[0]
        return file_scope[0] if len(file_scope) == 1 else None

    def launch_entry(dispatcher, fn_name, target):
        if (dispatcher, fn_name) in IMPLEMENTATION_CALLS:
            return "dispatcher-implementation"
        if dispatcher not in ("EnqueueApplication", "FieldSystem_StartChildProcess",
                              "FieldTask_RunApplication", "BattleFrontier_RunSubApp",
                              "ApplicationManager_New", "ov66_02230CEC"):
            return "unknown-dispatcher"
        if dispatcher in ("ApplicationManager_New", "ov66_02230CEC"):
            return "inherited"
        if target is None:
            return "indirect"
        name = target["id"].rsplit("::", 1)[1]
        file_scope = "::<file>::" in target["id"]
        if dispatcher == "EnqueueApplication":
            return "FIELD" if file_scope and name in FIELD_TEMPLATES else "MENU"
        if file_scope and name == "gBattleApplicationTemplate":
            return "BATTLE"
        if dispatcher != "BattleFrontier_RunSubApp" and file_scope \
                and name in SINGLE_TEMPLATES:
            return "MENU_SINGLE"
        return "MENU"

    launches, launch_spans = [], defaultdict(list)
    for src in sources:
        for name, dispatcher in sorted(dispatchers.items()):
            for call in src.calls(name):
                index = dispatcher["template_arg"]
                if index >= len(call["args"]):
                    errors.append("%s:%d: %s call has no template argument"
                                  % (src.rel, call["line"], name))
                    continue
                expr = squash(call["args"][index])
                target, target_id = None, None
                direct = re.fullmatch(r"&\s*([A-Za-z_]\w*)", expr)
                if direct:
                    target = resolve(src, call["fn"], direct.group(1))
                    if target is None:
                        errors.append(
                            "%s:%d: %s launches &%s, which isn't a template "
                            "definition the inventory can resolve"
                            % (src.rel, call["line"], name, direct.group(1)))
                    else:
                        target_id = target["id"]
                launches.append({
                    "id": "%s::%s::%s(%s)" % (src.rel, call["fn"]["name"], name,
                                              target_id or expr),
                    "entry": launch_entry(name, call["fn"]["name"], target),
                    "_target": target_id,
                })
                launch_spans[src.rel].append((call["start"], call["end"]))

    # Any other &template is how a table or a scene comparison names a
    # screen, and a new table entry has to fail even though the launch
    # that consumes the table didn't change textually.
    references = []
    file_scope_names = {n for n, c in by_name.items()
                        if any(s == "<file>" for _, s, _ in c)}
    reference_re = re.compile(r"&\s*(%s)\b" % "|".join(
        re.escape(n) for n in sorted(file_scope_names, key=len, reverse=True))) \
        if file_scope_names else None
    for src in sources:
        if reference_re is None:
            break
        def_starts = [m.span() for m in
                      re.finditer(r"\bApplicationManagerTemplate\s+\w+\s*=", src.text)] \
            if "ApplicationManagerTemplate" in src.text else []
        for m in reference_re.finditer(src.text):
            if any(a <= m.start() <= b for a, b in launch_spans[src.rel]):
                continue
            if any(a <= m.start() <= b for a, b in def_starts):
                continue
            target = resolve(src, src.enclosing(m.start()), m.group(1))
            if target is None or "::<file>::" not in target["id"]:
                continue  # a local shadow, already covered by its launch
            references.append({
                "id": "%s::%s::&%s" % (src.rel, src.scope(m.start()), target["id"]),
                "_target": target["id"]})

    scene_calls = []
    for src in sources:
        for name in ("SIM_Wide_SetScene", "SIM_Wide_PushScene", "SIM_Wide_PopScene",
                     "SIM_Wide_SetWide2DWidth", "SIM_Wide_SetMainTouchEnabled",
                     "SIM_Wide_SetBattleTouchNeeded"):
            for call in src.calls(name):
                arg = squash(call["args"][0]) if call["args"] else ""
                if name == "SIM_Wide_PushScene":
                    kind = "push"
                elif name == "SIM_Wide_PopScene":
                    kind = "pop"
                elif name == "SIM_Wide_SetWide2DWidth":
                    kind = "canvas"
                elif name == "SIM_Wide_SetMainTouchEnabled":
                    kind = "main-touch"
                elif name == "SIM_Wide_SetBattleTouchNeeded":
                    kind = "battle-panel"
                elif re.search(r"\bSIM_WIDE_SCENE_MENU\b", arg):
                    kind = "menu-set"
                else:
                    kind = "set"
                scene_calls.append({
                    "id": "%s::%s::%s(%s)" % (src.rel, call["fn"]["name"], name, arg),
                    "kind": kind})

    battle_calls, exec_calls = [], []
    for src in sources:
        for name in ("BattleSystem_EnterSubMenu", "BattleSystem_ExitSubMenu",
                     "BattleBagTask_Start", "BattlePartyTask_Start"):
            for call in src.calls(name):
                battle_calls.append({"id": "%s::%s::%s"
                                     % (src.rel, call["fn"]["name"], name)})
        for call in src.calls("ApplicationManager_Exec"):
            exec_calls.append({"id": "%s::%s::ApplicationManager_Exec"
                               % (src.rel, call["fn"]["name"])})

    # Push evidence for a template: its init or main callback, or a
    # same-file helper either calls directly. Rowan's intro pushes from
    # InitGraphics in its main callback's first state. Stopping at one
    # level keeps a nested screen in another file (evolution, say) from
    # making its host look converted, and a push found here only forces
    # reclassification: whether it covers every mode is the reviewer's
    # call between explicit and partial.
    functions = {}
    for src in sources:
        if "SIM_Wide_PushScene" not in src.text:
            continue  # push evidence and its helpers live in one file
        for fn in src.functions:
            functions.setdefault(fn["name"], []).append((src, fn))

    def pushes_in(src, fn):
        body = src.text[fn["brace"]:fn["end"]]
        return "SIM_Wide_PushScene" in body

    push_evidence = {}
    for item in definitions:
        callbacks = [re.sub(r"^\(OverlayFunc\)\s*", "", item[k] or "")
                     for k in ("init", "main")]
        found = []
        for src, fn in [f for c in callbacks for f in functions.get(c, [])]:
            if pushes_in(src, fn):
                found.append("%s::%s" % (src.rel, fn["name"]))
                continue
            body = src.text[fn["brace"]:fn["end"]]
            for helper in sorted(set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", body))):
                for hsrc, hfn in functions.get(helper, []):
                    if hsrc.rel == src.rel and pushes_in(hsrc, hfn):
                        found.append("%s::%s via %s" % (src.rel, fn["name"], helper))
        if found:
            push_evidence[item["id"]] = sorted(set(found))

    # A picker can be a mode of an existing app, not a new application.
    # Inventory the families involved in choosing a move, plus the places
    # that request move selection without starting a new template.
    modes = []
    member = re.compile(r'^(?:BATTLE_BAG_SCREEN|BATTLE_PARTY_(?:MODE|SCREEN)|'
                        r'PARTY_MENU_MODE|SUMMARY_(?:MODE|PAGE))_\w+$')
    for src in sources:
        if not any(key in src.text for key in ('BATTLE_PARTY_', 'BATTLE_BAG_SCREEN_',
                                               'PARTY_MENU_MODE_', 'SUMMARY_MODE_', 'SUMMARY_PAGE_')):
            continue
        for enum in re.finditer(r'\benum\s*\w*\s*\{([^{}]*)\}', src.text):
            for entry in split_args(enum.group(1)):
                name = entry.partition('=')[0].strip()
                if member.fullmatch(name) and name not in ('SUMMARY_PAGE_NONE', 'SUMMARY_PAGE_MAX'):
                    modes.append({'id': f'{src.rel}::{name}'})
        for m in re.finditer(r'(?<![!<>=])=\s*(BATTLE_PARTY_MODE_LEARN_MOVE|SUMMARY_MODE_SELECT_MOVE)\b', src.text):
            modes.append({'id': f'{src.rel}::{src.scope(m.start())}::{m.group(1)}'})

    inventory = {
        'nested_modes': counted(modes),
        "dispatchers": [dict(dispatchers[n], count=1) for n in sorted(dispatchers)],
        "template_definitions": [dict(d, count=1)
                                 for d in sorted(definitions, key=lambda d: d["id"])],
        "template_launches": counted(launches),
        "template_references": counted(references),
        "scene_calls": counted(scene_calls),
        "battle_submenu_calls": counted(battle_calls),
        "application_exec_calls": counted(exec_calls),
    }
    for src in sources:
        errors += src.errors
    return inventory, push_evidence, sorted(set(errors))


def public(item):
    return {k: v for k, v in item.items() if not k.startswith("_")}


def check(root, manifest_path=MANIFEST):
    inventory, push_evidence, errors = discover(root)
    try:
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        return inventory, ["%s: %s" % (manifest_path, e)]
    if manifest.get("schema") != 1:
        errors.append("wide_transitions.json: schema isn't 1")
    statuses = set(manifest.get("statuses") or {})
    classified = {}
    for section in SECTIONS:
        found = {i["id"]: i for i in inventory[section]}
        listed = {}
        for item in manifest.get(section) or []:
            if item.get("id") in listed:
                errors.append("%s: %s is classified twice" % (section, item.get("id")))
            listed[item.get("id")] = item
            if item.get("status") not in statuses:
                errors.append("%s: %s has unknown status %r"
                              % (section, item.get("id"), item.get("status")))
        classified[section] = listed
        for site in sorted(set(found) - set(listed)):
            errors.append(
                "%s: unclassified %s %s; decide its wide entry in "
                "wide_transitions.json (known debt is a valid answer, "
                "silence isn't)" % (section, site,
                                    json.dumps(public(found[site]), sort_keys=True)))
        for site in sorted(set(listed) - set(found)):
            errors.append("%s: %s is classified but no longer in the source; "
                          "remove it or fix the parser" % (section, site))
        for site in sorted(set(found) & set(listed)):
            facts = public(found[site])
            for key, value in facts.items():
                if key != "id" and listed[site].get(key) != value:
                    errors.append("%s: %s now has %s=%r, and the manifest says "
                                  "%r; reclassify the change"
                                  % (section, site, key, value, listed[site].get(key)))
            extra = set(listed[site]) - set(facts) - {"status", "note"}
            if extra:
                errors.append("%s: %s carries fields %s the inventory doesn't "
                              "produce" % (section, site, sorted(extra)))

    definitions = classified["template_definitions"]
    reached = set()
    for section in ("template_launches", "template_references"):
        reached |= {i["_target"] for i in inventory[section] if i.get("_target")}
    for site, item in sorted(definitions.items()):
        if site not in {i["id"] for i in inventory["template_definitions"]}:
            continue
        status, evidence = item.get("status"), push_evidence.get(site)
        if status == "explicit-wide-entry" and not evidence:
            errors.append("template_definitions: %s claims an explicit wide "
                          "entry, but its init/main callbacks and their direct "
                          "same-file helpers contain no PushScene" % site)
        if status in ("known-debt", "exempt-coordinator", "exempt-non-ui",
                      "dispatcher-scene") and evidence:
            errors.append("template_definitions: %s is %s, but %s pushes a "
                          "scene; reclassify it" % (site, status, evidence))
        if status == "partial-wide-entry" and not evidence:
            errors.append("template_definitions: %s claims a partial wide "
                          "entry with no PushScene in its init/main path" % site)
        if status == "dormant-unlaunched" and site in reached:
            errors.append("template_definitions: %s was dormant and something "
                          "now launches or tables it; classify its wide entry "
                          "before it ships" % site)
        if status != "dormant-unlaunched" and site not in reached:
            errors.append("template_definitions: %s isn't launched, tabled or "
                          "compared anywhere; it's dormant or the parser "
                          "missed its entry" % site)

    # A launch inherits its screen's decision, so a debt screen can't be
    # made to look handled by classifying only the call site kindly.
    for item in inventory["template_launches"]:
        listed = classified["template_launches"].get(item["id"])
        if not listed:
            continue
        if item["entry"] == "dispatcher-implementation":
            want = "dispatcher-implementation"
        elif item.get("_target") is None:
            want = "indirect"
        else:
            target = definitions.get(item["_target"], {}).get("status")
            want = {"known-debt": "known-debt",
                    "partial-wide-entry": "known-debt",
                    "explicit-wide-entry": "explicit-wide-entry",
                    "dispatcher-scene": "dispatcher-scene",
                    "exempt-coordinator": "exempt-coordinator",
                    "exempt-non-ui": "exempt-non-ui"}.get(target)
        if want and listed.get("status") != want:
            errors.append("template_launches: %s is %s, but its screen makes "
                          "it %s" % (item["id"], listed.get("status"), want))
    return inventory, errors


def summary(inventory, manifest_path=MANIFEST):
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    parts = []
    for section in SECTIONS:
        sites = sum(i["count"] for i in inventory[section])
        by_status = Counter()
        counts = {i["id"]: i["count"] for i in inventory[section]}
        for item in manifest.get(section) or []:
            by_status[item["status"]] += counts.get(item["id"], 0)
        parts.append("%s %d (%s)" % (
            section, sites,
            ", ".join("%s %d" % kv for kv in sorted(by_status.items()))))
    return "; ".join(parts)


FIXTURE = """
typedef struct ApplicationManagerTemplate { int init; } ApplicationManagerTemplate;
void EnqueueApplication(int overlay, const ApplicationManagerTemplate *t);
void ApplicationManager_New(const ApplicationManagerTemplate *t, void *a, int h);
static int Wide_Init(void *a, int *s) { SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE); return 1; }
static int Legacy_Init(void *a, int *s) { return 1; }
static int Dormant_Init(void *a, int *s) { return 1; }
const ApplicationManagerTemplate gWideTemplate = { Wide_Init, Wide_Main, Wide_Exit, 0 };
const ApplicationManagerTemplate gLegacyTemplate = { Legacy_Init, Legacy_Main, Legacy_Exit, 0 };
const ApplicationManagerTemplate gDormantTemplate = { Dormant_Init, Dormant_Main, Dormant_Exit, 0 };
void OpenScreens(void)
{
    EnqueueApplication(0, &gWideTemplate);
    ApplicationManager_New(&gLegacyTemplate, 0, 0);
    SIM_Wide_SetScene(SIM_WIDE_SCENE_MENU);
    BattleSystem_EnterSubMenu(0);
    ApplicationManager_Exec(0);
}
"""


def negative_tests():
    """Each mutation is a way a screen used to slip in without a decision."""
    failures = []
    with tempfile.TemporaryDirectory(prefix="dz-wide-") as work:
        root = os.path.join(work, "root")
        os.makedirs(os.path.join(root, "src"))
        source = os.path.join(root, "src", "screens.c")
        manifest_path = os.path.join(work, "manifest.json")

        def write_source(text):
            with open(source, "w", encoding="utf-8") as f:
                f.write(text)

        write_source(FIXTURE)
        inventory, _, errors = discover(root)
        assert not errors, errors
        status = {"dispatchers": "generic-menu-default",
                  "template_launches": "known-debt",
                  "template_references": "table-entry",
                  "scene_calls": "known-debt",
                  "battle_submenu_calls": "known-debt",
                  "nested_modes": "known-debt",
                  "application_exec_calls": "inventoried"}
        manifest = {"schema": 1, "statuses": {
            s: s for s in set(status.values()) | {
                "explicit-wide-entry", "dormant-unlaunched", "known-debt"}}}
        for section in SECTIONS:
            manifest[section] = []
            for item in inventory[section]:
                item = public(item)
                if section == "template_definitions":
                    item["status"] = ("explicit-wide-entry" if "gWide" in item["id"]
                                      else "dormant-unlaunched" if "gDormant" in item["id"]
                                      else "known-debt")
                elif section == "template_launches":
                    item["status"] = ("explicit-wide-entry" if "gWide" in item["id"]
                                      else "known-debt")
                else:
                    item["status"] = status[section]
                manifest[section].append(item)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        _, errors = check(root, manifest_path)
        assert not errors, errors

        mutations = [
            ("a new template", FIXTURE + """
static int New_Init(void *a, int *s) { return 1; }
const ApplicationManagerTemplate gNewTemplate = { New_Init, New_Main, New_Exit, 0 };
""", "unclassified"),
            ("a new launch of a known screen",
             FIXTURE + "\nvoid Sneak(void) { EnqueueApplication(0, &gLegacyTemplate); }\n",
             "template_launches: unclassified"),
            ("a second launch in the same function",
             FIXTURE.replace("    BattleSystem_EnterSubMenu(0);",
                             "    EnqueueApplication(0, &gWideTemplate);\n"
                             "    BattleSystem_EnterSubMenu(0);"),
             "count=2"),
            ("a new wrapper dispatcher", FIXTURE + """
void RunMyApp(const ApplicationManagerTemplate *t) { ApplicationManager_New(t, 0, 0); }
""", "dispatchers: unclassified"),
            ("a new legacy menu switch",
             FIXTURE + "\nvoid Sneak(void) { SIM_Wide_SetScene(SIM_WIDE_SCENE_MENU); }\n",
             "scene_calls: unclassified"),
            ("a changed dispatcher scene expression",
             FIXTURE.replace("SIM_Wide_SetScene(SIM_WIDE_SCENE_MENU);",
                             "SIM_Wide_SetScene(x ? SIM_WIDE_SCENE_BATTLE : SIM_WIDE_SCENE_MENU);"),
             "scene_calls: unclassified"),
            ("a new battle submenu caller",
             FIXTURE + "\nvoid Sneak(void) { BattleSystem_EnterSubMenu(0); }\n",
             "battle_submenu_calls: unclassified"),
            ("a new table entry",
             FIXTURE + "\nstatic const void *sTable[] = { &gLegacyTemplate };\n",
             "template_references: unclassified"),
            ("launching a dormant screen",
             FIXTURE + "\nvoid Sneak(void) { EnqueueApplication(0, &gDormantTemplate); }\n",
             "was dormant"),
            ("a debt screen gaining a push without reclassification",
             FIXTURE.replace("static int Legacy_Init(void *a, int *s) { return 1; }",
                             "static int Legacy_Init(void *a, int *s) "
                             "{ SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE); return 1; }"),
             "reclassify it"),
            ("changed callbacks",
             FIXTURE.replace("Legacy_Main", "Other_Main"), "main='Other_Main'"),
            ("a macro hiding a launch",
             FIXTURE + "\n#define OPEN(t) EnqueueApplication(0, t)\n",
             "macro OPEN"),
            ("removing a classified screen",
             FIXTURE.replace("    ApplicationManager_Exec(0);\n", ""),
             "no longer in the source"),
            ("a function pointer to a dispatcher",
             FIXTURE + "\nstatic void *sFn = EnqueueApplication;\n",
             "function pointer"),
            ("a call in an unrecognized function shape",
             FIXTURE + "\nMAKE_FN(Sneak) { EnqueueApplication(0, &gLegacyTemplate); }\n",
             "isn't inside a function"),
            ("a new screen within BattleParty",
             FIXTURE + "\nenum BattlePartyScreen { BATTLE_PARTY_SCREEN_TUTOR };\n",
             "nested_modes: unclassified"),
            ("a new way to request a fifth move",
             FIXTURE + "\nvoid Teach(void) { summary->mode = SUMMARY_MODE_SELECT_MOVE; }\n",
             "nested_modes: unclassified"),
            ("a nested canvas reset",
             FIXTURE + "\nvoid Submode(void) { SIM_Wide_SetWide2DWidth(0); }\n",
             "scene_calls: unclassified"),
            ("an unreviewed touch handoff",
             FIXTURE + "\nvoid Submode(void) { SIM_Wide_SetMainTouchEnabled(0); }\n",
             "scene_calls: unclassified"),
            ("bypassing the wide facade",
             FIXTURE + "\nvoid Sneak(void) { SIM_Layout_SetScene(3); }\n",
             "around the"),
            ("an unresolvable template",
             FIXTURE + "\nvoid Sneak(void) { EnqueueApplication(0, &gGhostTemplate); }\n",
             "isn't a template definition"),
        ]
        for label, text, needle in mutations:
            write_source(text)
            _, errors = check(root, manifest_path)
            if not any(needle in e for e in errors):
                failures.append("negative test %r didn't fail with %r: %s"
                                % (label, needle, errors))
        write_source(FIXTURE)
    return failures


def check_move_picker(root):
    # The legacy call sites still exist. Counting them alone won't catch
    # removal of the wide branch, an inverted test, or fallthrough to MENU.
    path = os.path.join(root, 'src', 'battle', 'battle_display.c')
    src = Source(root, path)
    tasks = [f for f in src.functions if f['name'] == 'Task_ForgetMove']
    if len(tasks) != 1:
        return ['Expected one Task_ForgetMove definition']
    fn = tasks[0]
    body = re.sub(r'\s+', '', src.text[fn['brace']:fn['end']])
    guard = 'case0:if(SIM_Wide_IsWideLayout()){'
    start = body.find(guard)
    end = balanced(body, start + len(guard) - 1, '{', '}') if start >= 0 else None
    if end is None:
        return ['Task_ForgetMove must branch on the wide layout before classic setup']
    wide = body[start:end]
    if ('BattleLearnMoveWide_Start(' not in wide or not wide.endswith('break;')
            or 'BattleSystem_EnterSubMenu(' in wide or 'BattlePartyTask_Start(' in wide
            or 'BattleSystem_EnterSubMenu(' not in body[end:]
            or 'BattlePartyTask_Start(' not in body[end:]):
        return ['Keep both the native wide picker and a separate classic fallback']
    return []


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--print-inventory" in argv:
        inventory, evidence, errors = discover(ROOT)
        print(json.dumps({s: [public(i) for i in inventory[s]] for s in SECTIONS}
                         | {"_push_evidence": evidence}, indent=1, sort_keys=True))
        for e in errors:
            print("wide_transitions: " + e, file=sys.stderr)
        return 1 if errors else 0
    inventory, errors = check(ROOT)
    errors += check_move_picker(ROOT)
    errors += negative_tests()
    for e in errors:
        print("wide_transitions: " + e)
    if not errors:
        print("wide_transitions: " + summary(inventory))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
