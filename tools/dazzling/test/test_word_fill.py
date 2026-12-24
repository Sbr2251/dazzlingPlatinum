#!/usr/bin/env python3
"""Word-fill regression test: MI_CpuFill32 and the port MI_CpuFillFast
repeat the whole 32-bit word, not its low byte.

Compiles the real subprojects/libntr/libraries/mi/src/mi_memory.c with
the SDK_PORT defines and a counting texture-write notifier, then checks
sentinel-bounded fills for a distinct word, a packed negative scroll
offset pair, zero, all ones, a repeated byte and the OAM hide value,
including partial lengths, zero length, and exactly one notification
per call. ScreenScrollManager stop/swap must both go through the word
fill; that part reads the source, because the manager needs the whole
task system to link.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))

C_SOURCE = r"""
#include <nitro/types.h>
#include <nitro/mi/memory.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void SIM_handleAssertionFailureMsg(const char *filename, unsigned int lineno, const char *fmt, ...)
{
    (void)filename; (void)lineno; (void)fmt;
    printf("unexpected SDK assertion\n");
    exit(2);
}
static int sNotifyCount;
static const void *sNotifyDest;
static size_t sNotifySize;
void SIM_G3_NotifyTexVramWrite(const void *dest, size_t size)
{
    sNotifyCount++;
    sNotifyDest = dest;
    sNotifySize = size;
}

static int sFailures;
#define CHECK(cond, ...) do { if (!(cond)) { sFailures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); putchar('\n'); } } while (0)

#define SENTINEL 0xA5A5A5A5u

static void CheckFill(const char *name, int fast, u32 data, u32 size)
{
    u32 buf[16];
    unsigned char expect[sizeof(buf)];
    for (int i = 0; i < 16; i++) buf[i] = SENTINEL;
    memcpy(expect, buf, sizeof(buf));
    /* The first word stays a sentinel; the fill covers size bytes after it. */
    for (u32 i = 0; i < size; i++) {
        expect[4 + i] = ((unsigned char *)&data)[i & 3];
    }
    sNotifyCount = 0;
    sNotifyDest = NULL;
    sNotifySize = 999;
    if (fast) {
        MI_CpuFillFast(&buf[1], data, size);
    } else {
        MIi_CpuClear32(data, &buf[1], size);
    }
    CHECK(memcmp(buf, expect, sizeof(buf)) == 0,
          "%s data=%08x size=%u wrote %08x %08x %08x", name, data, size, buf[1], buf[2], buf[3]);
    CHECK(buf[0] == SENTINEL, "%s data=%08x size=%u clobbered the leading sentinel", name, data, size);
    CHECK(sNotifyCount == 1 && sNotifyDest == &buf[1] && sNotifySize == size,
          "%s data=%08x size=%u sent %d notifications (size %u)", name, data, size,
          sNotifyCount, (unsigned)sNotifySize);
}

int main(void)
{
    static const u32 patterns[] = {
        0x12345678u,
        /* BattleAnimUtil_MakeBgOffsetValue(-64, -40): negative halves. */
        ((u32)(u16)-40 << 16) | (u16)-64,
        0u,
        0xFFFFFFFFu,
        0x7F7F7F7Fu,
        192u, /* InitVRAM hides OAM entries with Y = 192 and zero elsewhere. */
        0x00010002u,
    };
    for (int fast = 0; fast < 2; fast++) {
        const char *name = fast ? "MI_CpuFillFast" : "MIi_CpuClear32";
        for (unsigned p = 0; p < sizeof(patterns) / sizeof(patterns[0]); p++) {
            CheckFill(name, fast, patterns[p], 32);
            CheckFill(name, fast, patterns[p], 4);
            CheckFill(name, fast, patterns[p], 0);
            /* Partial lengths never write past size. */
            CheckFill(name, fast, patterns[p], 1);
            CheckFill(name, fast, patterns[p], 6);
            CheckFill(name, fast, patterns[p], 7);
        }
    }
    /* The public wrappers agree with the implementation they wrap. */
    u32 a[4], b[4];
    MI_CpuFill32(a, 0xFFD8FFC0u, sizeof(a));
    MI_CpuFillFast(b, 0xFFD8FFC0u, sizeof(b));
    CHECK(memcmp(a, b, sizeof(a)) == 0 && a[3] == 0xFFD8FFC0u,
          "MI_CpuFill32/MI_CpuFillFast disagree: %08x vs %08x", a[3], b[3]);
    /* A full 192-row scroll buffer, the shape the move effects fill. */
    u32 rows[192];
    MI_CpuFill32(rows, 0xFFD8FFC0u, sizeof(rows));
    for (int i = 0; i < 192; i++) {
        CHECK(rows[i] == 0xFFD8FFC0u, "row %d = %08x", i, rows[i]);
    }
    if (sFailures) {
        printf("word fill: %d failure(s)\n", sFailures);
        return 1;
    }
    printf("word fill: ok\n");
    return 0;
}
"""

DEFINES = [
    "SDK_CW_FORCE_EXPORT_SUPPORT", "SDK_TS", "SDK_4M", "SDK_FINALROM",
    "NNS_FINALROM", "SDK_VERSION_MAJOR=4UL", "SDK_PORT", "SDK_X86",
    "SDK_CODE_X86", "SDK_BUILD_LINUX", "SDK_64BIT", "_NITRO",
]


def check_scroll_manager_source():
    path = os.path.join(ROOT, "src", "screen_scroll_manager.c")
    src = open(path, encoding="utf-8").read()
    problems = []
    if "memset(writeBuffer, screenScrollMgr->initValue" in src:
        problems.append("ScreenScrollManager_Stop still fills the packed initial value with memset")
    for func in ("ScreenScrollManager_Stop", "ScreenScrollManager_SwapBuffers"):
        start = src.index("void %s(" % func)
        body = src[start:src.index("\n}\n", start)]
        if "MI_CpuFill32(writeBuffer, screenScrollMgr->initValue" not in body:
            problems.append("%s does not refill through MI_CpuFill32" % func)
    return problems


def main():
    problems = check_scroll_manager_source()
    for problem in problems:
        print("FAIL", problem)
    cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        print("word fill: no C compiler found")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        c_path = os.path.join(tmp, "test_word_fill.c")
        exe = os.path.join(tmp, "test_word_fill")
        open(c_path, "w", encoding="utf-8").write(C_SOURCE)
        cmd = [cc, "-w", "-I", os.path.join(ROOT, "subprojects/libntr/gen"),
               "-I", os.path.join(ROOT, "subprojects/libntr/include")]
        cmd += ["-D" + d for d in DEFINES]
        cmd += [c_path, os.path.join(ROOT, "subprojects/libntr/libraries/mi/src/mi_memory.c"),
                "-o", exe]
        build = subprocess.run(cmd, capture_output=True, text=True)
        if build.returncode != 0:
            print(build.stdout, build.stderr)
            return 1
        run = subprocess.run([exe], capture_output=True, text=True)
        sys.stdout.write(run.stdout)
        sys.stderr.write(run.stderr)
        return 1 if problems or run.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
