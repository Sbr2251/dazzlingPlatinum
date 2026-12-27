#!/usr/bin/env python3
"""Wide-layout start menu save checks. No game build needed.

The save script opens three BG3 windows that were each flush with a classic
edge: the summary on the left, the message box across the bottom, and the
Yes/No menu on the right. In the wide layout the field's 2D normally stays
classic and the compositor centres it, which put all three in the middle of
the 16:9 view. FieldMessage_BeginWideSave now runs the save script alone on
the native-wide canvas.

These checks read the geometry out of the headers and templates rather than
restating it, then hold the invariants the layout depends on: the wide
windows keep their classic distance from the edge they were anchored to, the
wider message box doesn't reach the map-name dropdown's characters, the
canvas is handed back as it was found (the Distortion World's sky already
opted the field in and scrolled BG3), and nothing but the start menu's save
ever opens the context, so ordinary field dialogue stays classic.
"""
import ast
import glob
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def function_body(source, name):
    m = re.search(r"^[\w \*]*\b%s\([^)]*\)\s*\{" % re.escape(name), source, re.M)
    if not m:
        raise AssertionError("no definition of %s" % name)
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(source[i], 0)
        i += 1
    return source[m.end():i - 1]


def strip_comments(source):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)


def defines(*rels):
    """Integer #defines from C headers, evaluated with C division."""
    raw = {}
    for rel in rels:
        for name, expr in re.findall(r"^#define\s+(\w+)\s+([\w()+\-*/ ]+?)\s*(?://.*)?$",
                                     read(rel), re.M):
            raw.setdefault(name, expr.strip())
    cache = {}

    def value(name):
        if name not in cache:
            cache[name] = ev(ast.parse(raw[name], mode="eval").body)
        return cache[name]

    def ev(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return value(node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b,
                    ast.Div: int(a / b)}[type(node.op)]
        raise AssertionError("unsupported define expression: %s" % ast.dump(node))

    return value


def main():
    errs = []

    def check(cond, msg):
        if not cond:
            errs.append("wide_save: " + msg)

    d = defines("include/port/sim_wide.h", "include/render_window.h",
                "include/constants/field_base_tiles.h",
                "include/overlay005/save_info_window.h")
    classic_cols = d("SIM_WIDE_CLASSIC_2D_TILE_COLS")
    wide_cols = d("SIM_WIDE_2D_TILE_COLS")
    extra = d("SIM_WIDE_2D_EXTRA_TILE_COLS")

    # The shared anchors, and the screens that established them.
    check(d("SIM_WIDE_2D_WIDTH") == 342 and d("SIM_WIDE_2D_CENTER_OFFSET_PX") == 43,
          "the wide canvas anchors no longer match the 342px screens")
    check((classic_cols, wide_cols, extra) == (32, 43, 11),
          "tile columns are %d classic / %d wide / %d extra" % (classic_cols, wide_cols, extra))
    check("Bg_SetOffset(system->fieldSystem->bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_X, -43)"
          in read("src/overlay009/ov9_02249960.c"),
          "the Distortion World no longer centres BG3 by the centre offset; recheck the save restore")

    # Frame extents the geometry below relies on: a message frame reaches two
    # columns left and three right of its interior, a standard frame one each way.
    render = strip_comments(read("src/render_window.c"))
    frame = function_body(render, "DrawMessageBoxFrame")
    check("x - 2" in frame and "x + width + 2" in frame,
          "DrawMessageBoxFrame's horizontal extent changed")
    erase = function_body(render, "Window_EraseStandardFrame")
    check("Window_GetXPos(window) - 1" in erase and "Window_GetWidth(window) + 2" in erase,
          "the standard frame's horizontal extent changed")
    # The saving dial and scroll arrow follow the window, so widening is enough.
    check("x + width + 2" in function_body(render, "DrawWaitDial"),
          "the saving dial no longer derives its column from the window width")
    check("x + width + 2" in function_body(strip_comments(read("src/render_text.c")),
                                           "TextPrinter_DrawScrollArrow"),
          "the scroll arrow no longer derives its column from the window width")

    # Classic geometry, as the templates and window calls state it.
    scrcmd = read("src/scrcmd.c")
    tmpl = re.search(r"sYesNoWindowTemplate = \{(.*?)\};", scrcmd, re.S).group(1)
    field = lambda name: int(re.search(r"\.%s = (0x[0-9A-Fa-f]+|\d+)" % name, tmpl).group(1), 0)
    yesno_left, yesno_w, yesno_h, yesno_base = (field("tilemapLeft"), field("width"),
                                                field("height"), field("baseTile"))
    save_info = strip_comments(read("src/overlay005/save_info_window.c"))
    m = re.search(r"Window_Add\(saveInfoWin->bgConfig,[^,]+,[^,]+,\s*(\d+),\s*(\d+),", save_info)
    summary_left = int(m.group(1))
    message = read("src/field_message.c")
    m = re.search(r"Window_Add\(bgConfig, window, BG_LAYER_MAIN_3,\s*(\d+),\s*(\d+), width,", message)
    msg_left = int(m.group(1))
    msg_w, msg_h = d("MESSAGE_WINDOW_TILE_W"), d("MESSAGE_WINDOW_TILE_H")

    def edges(grow):
        """(summary, message, yesno) frame column spans, last column inclusive."""
        return ((summary_left - 1, summary_left + d("SAVE_INFO_WINDOW_WIDTH")),
                (msg_left - 2, msg_left + msg_w + grow + 2),
                (yesno_left + grow - 1, yesno_left + grow + yesno_w))

    classic, wide = edges(0), edges(extra)
    # Each window was flush with the edge it anchored to, and still is: the
    # summary and message start at column 0, the message and Yes/No end at
    # the canvas's last column (6 pixels of it, in the wide layout).
    for label, cols, spans in (("classic", classic_cols, classic), ("wide", wide_cols, wide)):
        summary, msg, yesno = spans
        check(summary[0] == 0, "%s summary frame starts at column %d" % (label, summary[0]))
        check(msg == (0, cols - 1), "%s message frame spans %s, not the full %d columns"
              % (label, msg, cols))
        check(yesno[1] == cols - 1, "%s Yes/No frame ends at column %d of %d"
              % (label, yesno[1], cols))
        check(yesno[0] > summary[1],
              "%s Yes/No frame %s overlaps the summary %s" % (label, yesno, summary))

    # BG3 characters: the three save windows don't overlap each other, and the
    # wider message box borrows only part of the signpost's allocation.
    ranges = {
        "summary": (d("SAVE_INFO_MESSAGE_BASE_TILE"),
                    d("SAVE_INFO_MESSAGE_BASE_TILE") + d("SAVE_INFO_WINDOW_WIDTH") * d("SAVE_INFO_WINDOW_HEIGHT")),
        "yesno": (yesno_base, yesno_base + yesno_w * yesno_h),
        "message": (d("BASE_TILE_MESSAGE_WINDOW"),
                    d("BASE_TILE_MESSAGE_WINDOW") + (msg_w + extra) * msg_h),
    }
    ordered = sorted(ranges.items(), key=lambda kv: kv[1])
    for (an, a), (bn, b) in zip(ordered, ordered[1:]):
        check(a[1] <= b[0], "BG3 characters for %s %s overlap %s %s" % (an, a, bn, b))
    check(d("BASE_TILE_MESSAGE_WINDOW") + msg_w * msg_h == d("BASE_TILE_SIGNPOST"),
          "the classic message allocation no longer ends where the signpost's begins")
    check(ranges["message"][1] <= d("BASE_TILE_MAP_TRANSITION_DROPDOWN"),
          "the wide message box reaches tile %d, into the map-name dropdown at %d"
          % (ranges["message"][1], d("BASE_TILE_MAP_TRANSITION_DROPDOWN")))
    check("FieldMessage_LoadAndDrawSignpost" in function_body(
        strip_comments(read("src/overlay005/signpost.c")), "Signpost_Draw"),
        "Signpost_Draw no longer reloads its graphics, so the wide message box can't borrow them")

    # The context itself: wide only, and it restores what it found.
    body = strip_comments(message)
    begin = function_body(body, "FieldMessage_BeginWideSave")
    end = function_body(body, "FieldMessage_EndWideSave")
    check("!SIM_Wide_IsWideLayout()" in begin, "BeginWideSave isn't gated on the wide layout")
    check("bg->screenSize != BG_SCREEN_SIZE_512x256" in begin and "bg->bufferSize < 0x1000" in begin,
          "save may write outside a classic BG3 after a live layout change")
    check("SIM_Wide_GetWide2DWidth()" in begin and "Bg_GetXOffset" in begin,
          "BeginWideSave doesn't save the current canvas and BG3 scroll")
    check("previousBg3XOffset" in end and "previousWide2DWidth" in end,
          "EndWideSave doesn't restore the canvas and BG3 scroll it found")
    check("SIM_WIDE_2D_EXTRA_TILE_COLS" in message and "sWideSave.active ?" in message,
          "the message window doesn't grow only inside the wide save")

    # Only the start menu's save opens it, around both of its scripts, and the
    # Yes/No column moves only inside it.
    callers = []
    for path in glob.glob(os.path.join(ROOT, "src/**/*.c"), recursive=True):
        if "FieldMessage_BeginWideSave(" in strip_comments(open(path, encoding="utf-8").read()):
            callers.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
    check(sorted(callers) == ["src/field_message.c", "src/start_menu.c"],
          "the wide save context is opened from %s" % callers)
    start = strip_comments(read("src/start_menu.c"))
    save = function_body(start, "StartMenu_Save")
    check(save.index("FieldMessage_BeginWideSave") < save.index("ScriptManager_Start")
          and save.count("ScriptManager_Start") == 2,
          "StartMenu_Save doesn't begin the wide save before both save scripts")
    check("FieldMessage_EndWideSave" in function_body(start, "StartMenu_SaveWait"),
          "StartMenu_SaveWait doesn't restore the field's 2D")
    yesno = function_body(strip_comments(scrcmd), "ScrCmd_ShowYesNoMenu")
    check("FieldMessage_IsWideSaveActive()" in yesno and "SIM_WIDE_2D_EXTRA_TILE_COLS" in yesno,
          "the script Yes/No menu doesn't anchor right only inside the wide save")

    for err in errs:
        print(err)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
