#!/usr/bin/env python3
"""Build and run worker_task_test.c against a build's real worker objects.

Usage: python3 tools/dazzling/test/worker_task_test.py [build-dir]

The build directory supplies the compiled card and cartridge objects and the
generated headers, and SDL3 comes from CPATH/LIBRARY_PATH the same way the
build found it. The test runs the workers several times, because a lost
wakeup is a race and one pass wouldn't say much.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
BUILD = sys.argv[1] if len(sys.argv) > 1 else "build_linux_dev"
RUNS = 10

DEFINES = [
    "-D_FILE_OFFSET_BITS=64", "-DSDK_CW_FORCE_EXPORT_SUPPORT", "-DSDK_TS",
    "-DSDK_4M", "-DSDK_FINALROM", "-DNNS_FINALROM", "-DSDK_VERSION_MAJOR=4UL",
    "-DSDK_PORT", "-DSDK_X86", "-DSDK_CODE_X86", "-DSDK_BUILD_LINUX",
    "-DSDK_64BIT", "-D_NITRO", "-DPOKEPLATINUM_GENERATED_ENUM", "-D_GNU_SOURCE",
]
INCLUDES = [
    f"{BUILD}/subprojects/libntr/gen",
    "subprojects/libntr/include",
    "subprojects/libntr/libraries/card/include",
    f"{BUILD}/subprojects/libntr/gen/nitro/fx",
]
OBJECTS = [
    f"{BUILD}/subprojects/libntr/libraries/card/libcard.a.p/src_card_common.c.o",
    f"{BUILD}/subprojects/libntr/libraries/card/libcard.a.p/src_card_request.c.o",
    f"{BUILD}/subprojects/libntr/libraries/ctrdg/libctrdg.a.p/src_ctrdg_task.c.o",
]

def main():
    os.chdir(ROOT)
    missing = [o for o in OBJECTS if not os.path.exists(o)]
    if missing:
        print(f"build the game first; missing {missing}")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "worker_task_test")
        cmd = (["gcc", "-std=gnu11", "-w", "-g"] + DEFINES
               + [f"-I{i}" for i in INCLUDES]
               + [f"-I{p}" for p in os.environ.get("CPATH", "").split(":") if p]
               + ["tools/dazzling/test/worker_task_test.c"] + OBJECTS
               + [f"-L{p}" for p in os.environ.get("LIBRARY_PATH", "").split(":") if p]
               + ["-lSDL3", "-o", exe])
        subprocess.run(cmd, check=True)
        for run in range(RUNS):
            result = subprocess.run([exe], capture_output=True, text=True, timeout=120)
            print(result.stdout, end="")
            if result.returncode:
                print(f"run {run + 1} failed")
                return result.returncode
        print(f"worker_task_test: {RUNS} runs passed")
        for mode, extra in (("race-init", {}), ("second-end", {}),
                            ("distinct", {}), ("card-cancel", {}), ("cold-card", {}),
                            ("cold-ctrdg", {}),
                            ("teardown", {"WORKER_DELAY_TEARDOWN": "1"})):
            for _ in range(3):
                result = subprocess.run([exe, mode], capture_output=True, text=True,
                                        timeout=30, env=dict(os.environ, **extra))
                print(result.stdout, end="")
                if result.returncode:
                    return result.returncode
        faults = os.path.join(tmp, "worker_faults.so")
        subprocess.run(["gcc", "-shared", "-fPIC", "-w",
                        "tools/dazzling/test/worker_faults.c", "-ldl", "-o", faults],
                       check=True)
        # Wake-semaphore failure, over the first post, callback reposts,
        # restarts and cold concurrent first use. A poll without a lock
        # passes these too; ThreadSanitizer is what catches that, and the
        # hand-in records that run.
        for fault in ("wake",):
            env = dict(os.environ, LD_PRELOAD=faults, WORKER_FAULT=fault)
            for mode in ([], ["race-init"], ["second-end"], ["card-cancel"],
                         ["cold-card"], ["cold-ctrdg"]):
                result = subprocess.run([exe, *mode], capture_output=True,
                                        text=True, timeout=120, env=env)
                print(f"{fault} failure {' '.join(mode) or 'ordinary'}:",
                      result.stdout, end="")
                if result.returncode:
                    return result.returncode
        return run_net(tmp, faults)

def run_net(tmp, faults):
    """A client that fails, then a host, then the same client's retry."""
    import socket
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind(("0.0.0.0", 2009))
    except OSError:
        print("UDP 2009 is in use; the network test needs it free")
        return 1
    probe.close()
    exe = os.path.join(tmp, "net_worker_test")
    obj = f"{BUILD}/subprojects/libntr/libraries/sim/libsim.a.p/src_sim_net.cpp.o"
    cmd = (["g++", "-std=gnu++17", "-w", "-g"] + DEFINES
           + [f"-I{i}" for i in INCLUDES]
           + [f"-I{p}" for p in os.environ.get("CPATH", "").split(":") if p]
           + ["tools/dazzling/test/net_worker_test.cpp", obj]
           + [f"-L{p}" for p in os.environ.get("LIBRARY_PATH", "").split(":") if p]
           + ["-lSDL3", "-lenet", "-o", exe])
    subprocess.run(cmd, check=True)

    def spawn(*args):
        return subprocess.Popen([exe, *args], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True)
    def until_ready(proc):
        lines = []
        while True:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError(f"net test exited early: {lines}")
            lines.append(line)
            if line.strip() == "READY":
                return lines
    env = dict(os.environ, LD_PRELOAD=faults, WORKER_FAULT="net_thread")
    fault = subprocess.run([exe, "host-fault"], capture_output=True, text=True,
                           timeout=60, env=env)
    print(fault.stdout, end="")
    if fault.returncode:
        return fault.returncode
    client = spawn()
    try:
        out = until_ready(client)          # its first connect has failed
        host = spawn("host")
        try:
            host_out = until_ready(host)
            client.stdin.write("x"); client.stdin.flush()
            rest, _ = client.communicate(timeout=60)
            host.stdin.write("x"); host.stdin.flush()
            host_rest, _ = host.communicate(timeout=60)
        finally:
            if host.poll() is None:
                host.kill()
    finally:
        if client.poll() is None:
            client.kill()
    print("".join(out) + rest + "".join(host_out) + host_rest, end="")
    return 1 if client.returncode or host.returncode else 0

if __name__ == "__main__":
    sys.exit(main())
