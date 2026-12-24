#!/usr/bin/env python3
"""Unit tests for the simulator's 3D command handling.

The tests compile the real command processor, command handler, global
state, draw call and texture cache from subprojects/libntr together
with sim_g3_harness.cpp, which stubs only the render backend and the
hardware registers. Compile flags come from a configured build's
compile_commands.json, because the simulator needs the include paths
and defines Meson worked out; no built game binary is required.

Usage:
  python3 tools/dazzling/test/test_sim_g3.py [--build DIR] [--keep]

Every case runs at -O0 and -O2 under AddressSanitizer and
UndefinedBehaviorSanitizer, so an out-of-bounds stack write or a read
past the end of a display list fails the run instead of quietly
producing a plausible answer.
"""

import argparse
import json
import os
import shlex
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SIM_SRC = os.path.join(ROOT, "subprojects", "libntr", "libraries", "sim", "src")
SOURCES = [
    os.path.join(HERE, "sim_g3_harness.cpp"),
    os.path.join(SIM_SRC, "sim_g3_CommandProcessor.cpp"),
    os.path.join(SIM_SRC, "sim_g3_CommandHandler.cpp"),
    os.path.join(SIM_SRC, "sim_g3_GlobalState.cpp"),
    os.path.join(SIM_SRC, "sim_g3_DrawCall.cpp"),
    os.path.join(SIM_SRC, "sim_g3_Utilities.cpp"),
    os.path.join(SIM_SRC, "sim_g3_Texture.cpp"),
    os.path.join(SIM_SRC, "sim_g3_TextureCache.cpp"),
]
C_SOURCES = [os.path.join(SIM_SRC, "sim_crc32.c")]

SANITIZERS = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]


def find_build(explicit):
    candidates = [explicit] if explicit else [
        # An ASan build first: on a machine whose compiler ships no
        # sanitizer runtime of its own, that build's flags name one.
        "build_linux_asan", "build_macos_asan", "build_linux_dev",
        "build_macos", "build_linux_release", "build_macos_release",
        "build_linux",
    ]
    for name in candidates:
        if not name:
            continue
        path = name if os.path.isabs(name) else os.path.join(ROOT, name)
        if os.path.isfile(os.path.join(path, "compile_commands.json")):
            return path
    raise SystemExit("test_sim_g3: no configured build with compile_commands.json; "
                     "configure one or pass --build")


def compile_flags(build):
    """Include paths and defines Meson chose for the simulator."""
    with open(os.path.join(build, "compile_commands.json")) as f:
        entries = json.load(f)
    for entry in entries:
        if entry["file"].endswith("sim_g3_CommandHandler.cpp"):
            tokens = entry.get("arguments") or shlex.split(entry["command"])
            break
    else:
        raise SystemExit("test_sim_g3: sim_g3_CommandHandler.cpp is not in "
                         + build + "/compile_commands.json")
    # Keep what describes the target, drop what describes this one
    # object: output, dependency files, optimisation and assertions
    # the sanitizers replace.
    keep, skip_next = [], False
    for token in tokens[1:]:
        if skip_next:
            skip_next = False
            continue
        if token in ("-o", "-MF", "-MQ", "-MT"):
            skip_next = True
            continue
        if token in ("-c", "-MD", "-MMD", "-MP", "-w", "-g") or token.startswith("-O"):
            continue
        if token.startswith(("-fsanitize", "-fno-sanitize")):
            continue  # the harness picks its own sanitizers per variant
        if token.endswith(".cpp") or token.startswith("-fdiagnostics"):
            continue
        keep.append(token)
    return tokens[0], keep


def build_harness(build, out, optimisation, extra=(), sanitizers=None):
    compiler, flags = compile_flags(build)
    if sanitizers is None:
        sanitizers = SANITIZERS
    objects = []
    for source in C_SOURCES:
        obj = out + "." + os.path.basename(source) + ".o"
        c_flags = [f for f in flags if f.startswith(("-I", "-D", "--gcc-install-dir"))]
        cmd = ([compiler.replace("clang++", "clang").replace("g++", "gcc")]
               + c_flags + ["-c", source, "-o", obj, optimisation] + sanitizers)
        run(cmd, build)
        objects.append(obj)
    cmd = ([compiler] + flags + [optimisation, "-g", "-w"] + sanitizers
           + list(extra) + SOURCES + objects + ["-o", out])
    run(cmd, build)
    return out


def run(cmd, cwd=None, env=None, what=None):
    proc = subprocess.run(cmd, cwd=cwd, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        sys.stderr.write("test_sim_g3: %s failed\n%s\n%s\n"
                         % (what or " ".join(cmd[:3]), proc.stdout, proc.stderr))
        raise SystemExit(1)
    return proc


def harness(exe, *args, env=None):
    full = {k: v for k, v in os.environ.items()
            if k not in ("SIM_G3_FAST_DL", "SIM_CORRECTED_LIGHTING",
                         "SIM_G3_TEST_CAPTURE", "SIM_G3_TEST_CONFIG_LIGHTING",
                         "SIM_G3_STATS")}
    full.update(env or {})
    # A test that leaks a display list should fail, and so should one
    # that frees a caller-owned list twice.
    full.setdefault("ASAN_OPTIONS", "detect_leaks=1:abort_on_error=1")
    full.setdefault("UBSAN_OPTIONS", "print_stacktrace=1:halt_on_error=1")
    return run([exe] + list(args), env=full,
               what=" ".join([os.path.basename(exe)] + list(args)
                             + ["%s=%s" % kv for kv in (env or {}).items()]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build")
    parser.add_argument("--keep", action="store_true",
                        help="keep the compiled harnesses and say where they are")
    parser.add_argument("--only", default="",
                        help="comma-separated cases to run")
    args = parser.parse_args()
    build = find_build(args.build)
    work = tempfile.mkdtemp(prefix="sim-g3-test-")
    only = set(args.only.split(",")) if args.only else None
    failures = []

    def case(name):
        return only is None or name in only

    for optimisation in ("-O0", "-O2"):
        exe = build_harness(build, os.path.join(work, "harness" + optimisation),
                            optimisation)
        print("built %s" % optimisation)
        if case("stack"):
            print(harness(exe, "stack").stdout.strip())
        if case("boxtest"):
            print(harness(exe, "boxtest").stdout.strip())
    if case("decoder"):
        # The differential test proper: one build, the same streams,
        # the direct decoder against the ordinary dispatcher. Capture
        # on and off are separate runs because a field frame arms it
        # for the whole frame.
        for optimisation in ("-O0", "-O2"):
            exe = os.path.join(work, "harness" + optimisation)
            for capture in ("0", "1"):
                dumps = {}
                for fast in ("0", "1"):
                    env = {"SIM_G3_FAST_DL": fast, "SIM_G3_TEST_CAPTURE": capture,
                           "SIM_G3_STATS": "1"}
                    out = harness(exe, "dump", env=env).stdout
                    lines = out.splitlines()
                    stats = [l for l in lines if l.startswith("STATS ")]
                    dumps[fast] = ("\n".join(l for l in lines
                                              if not l.startswith("STATS ")), stats)
                if dumps["0"][0] != dumps["1"][0]:
                    a, b = dumps["0"][0].splitlines(), dumps["1"][0].splitlines()
                    for i, (x, y) in enumerate(zip(a, b)):
                        if x != y:
                            failures.append(
                                "decoder %s capture=%s: line %d differs\n  reference %s\n  direct    %s"
                                % (optimisation, capture, i, x, y))
                            break
                    else:
                        failures.append("decoder %s capture=%s: dump lengths %d and %d"
                                        % (optimisation, capture, len(a), len(b)))
                else:
                    verts = dumps["1"][0].count("\n  v ")
                    print("decoder %s capture=%s: identical, %d vertices, %s / %s"
                          % (optimisation, capture, verts,
                             dumps["0"][1][0], dumps["1"][1][0]))
                    fast_ops = int(dumps["1"][1][0].split("fastListOps=")[1].split()[0])
                    ref_ops = int(dumps["0"][1][0].split("listOps=")[1].split()[0])
                    fast_total = int(dumps["1"][1][0].split("listOps=")[1].split()[0])
                    if fast_ops == 0 or ref_ops != fast_total:
                        failures.append("decoder %s capture=%s: op counts %s / %s"
                                        % (optimisation, capture, dumps["0"][1], dumps["1"][1]))
            print(harness(exe, "listbounds", env={"SIM_G3_STATS": "1"}).stdout.strip())
            print(harness(exe, "listbounds",
                          env={"SIM_G3_STATS": "1", "SIM_G3_FAST_DL": "0"}).stdout.strip())
    if case("opcodes"):
        # Sizes come from the header, never from the tables under test.
        header = open(os.path.join(ROOT, "subprojects", "libntr", "include",
                                   "nitro", "gx", "g3.h")).read()
        ops = dict(re.findall(r"#define (G3OP_[A-Za-z0-9_]+)\s+(0x[0-9A-Fa-f]+)\n", header))
        counts = dict(re.findall(r"#define (G3OP_[A-Za-z0-9_]+)_NPARAMS\s+(\d+)", header))
        lines = []
        for name, value in sorted(ops.items(), key=lambda kv: int(kv[1], 16)):
            # The dummy command is the one opcode with no word count in
            # the header; it carries no parameters.
            lines.append("%s %d %s" % (name, int(value, 16), counts.get(name, "0")))
        opcode_file = os.path.join(work, "opcodes.txt")
        with open(opcode_file, "w") as f:
            f.write("\n".join(lines) + "\n")
        print("opcodes from g3.h: %d commands" % len(lines))
        for optimisation in ("-O0", "-O2"):
            exe = os.path.join(work, "harness" + optimisation)
            for fast in ("0", "1"):
                print(harness(exe, "opcodes", opcode_file,
                              env={"SIM_G3_FAST_DL": fast}).stdout.strip(),
                      "fast=" + fast)
    if case("lighting"):
        for optimisation in ("-O0", "-O2"):
            exe = os.path.join(work, "harness" + optimisation)
            for env in ({"SIM_CORRECTED_LIGHTING": "0"},
                        {"SIM_CORRECTED_LIGHTING": "1"},
                        {"SIM_G3_TEST_CONFIG_LIGHTING": "1"},
                        {}):
                print(harness(exe, "lighting", env=env).stdout.strip())
            # The decoders have to agree in each lighting mode too, not
            # only in the default one.
            for lighting in ("0", "1"):
                dumps = []
                for fast in ("0", "1"):
                    out = harness(exe, "dump", env={
                        "SIM_G3_FAST_DL": fast, "SIM_G3_STATS": "1",
                        "SIM_CORRECTED_LIGHTING": lighting}).stdout
                    dumps.append("\n".join(l for l in out.splitlines()
                                           if not l.startswith("STATS ")))
                if dumps[0] != dumps[1]:
                    failures.append("lighting %s: decoders disagree in mode %s"
                                    % (optimisation, lighting))
                else:
                    print("lighting %s mode=%s: decoders identical" % (optimisation, lighting))
    if case("boxtest") or case("stack") or case("decoder") or case("opcodes"):
        # MemorySanitizer where the compiler has one: this is the check
        # that would have caught the old box clipper reading vertices
        # it never wrote.
        compiler, flags = compile_flags(build)
        probe = os.path.join(work, "msan-probe.cpp")
        with open(probe, "w") as f:
            f.write("int main() { return 0; }\n")
        resource = [f for f in flags if f.startswith(("-resource-dir", "--gcc-install-dir"))]
        ok = subprocess.run([compiler] + resource + ["-fsanitize=memory", probe,
                                                      "-o", probe + ".out"],
                            capture_output=True).returncode == 0
        if ok:
            exe = build_harness(build, os.path.join(work, "harness-msan"), "-O2",
                                sanitizers=["-fsanitize=memory",
                                            "-fno-sanitize-recover=all",
                                            "-fsanitize-memory-track-origins=2"])
            print("built MemorySanitizer")
            if case("stack"):
                print(harness(exe, "stack").stdout.strip())
            if case("boxtest"):
                print(harness(exe, "boxtest").stdout.strip())
            if case("opcodes"):
                for fast in ("0", "1"):
                    print(harness(exe, "opcodes", os.path.join(work, "opcodes.txt"),
                                  env={"SIM_G3_FAST_DL": fast}).stdout.strip(),
                          "msan fast=" + fast)
            if case("decoder"):
                harness(exe, "dump", env={"SIM_G3_TEST_CAPTURE": "1"})
                harness(exe, "dump", env={"SIM_G3_FAST_DL": "0"})
                print(harness(exe, "listbounds").stdout.strip())
        else:
            print("MemorySanitizer unavailable with this compiler; skipped")
    if args.keep:
        print("harnesses in " + work)
    if failures:
        for failure in failures:
            print("FAIL " + failure)
        return 1
    print("test_sim_g3: all cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
