#!/usr/bin/env python3
"""Row-effects state test: publishing, freezing, ownership and packing.

Compiles the real simulator module (sim_row_effects.c) against stub
registers and checks the contract every renderer relies on. Known scroll
registers copy a complete table with both 9-bit halves decoded, rows 0,
1, 95, 190 and 191 land where they belong, the engines stay independent,
unknown addresses change nothing, a frozen snapshot does not move when
the game publishes again, an older owner cannot clear a replacement, and
window spans keep empty, full and past-the-edge endpoints distinct in
the packed form the shaders fetch. The pictures that prove the three
renderers draw these rows come from the capture runs; this test pins the
state they share.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))

C_SOURCE = r"""
#include <simulator/sim_row_effects.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Stub registers and config, matching simvariables.h / sim_config.h. */
#include <nitro/types.h>
REGType16v s_reg_G2_BG0HOFS, s_reg_G2_BG1HOFS, s_reg_G2_BG2HOFS, s_reg_G2_BG3HOFS;
REGType16v s_reg_G2_BG0VOFS, s_reg_G2_BG1VOFS, s_reg_G2_BG2VOFS, s_reg_G2_BG3VOFS;
REGType16v s_reg_G2S_DB_BG0HOFS, s_reg_G2S_DB_BG1HOFS, s_reg_G2S_DB_BG2HOFS, s_reg_G2S_DB_BG3HOFS;
REGType16v s_reg_G2S_DB_BG0VOFS, s_reg_G2S_DB_BG1VOFS, s_reg_G2S_DB_BG2VOFS, s_reg_G2S_DB_BG3VOFS;
static int sRowEffects;
int SIM_Config_RowEffects(void) { return sRowEffects; }

static int sFailures;
#define CHECK(cond, ...) do { if (!(cond)) { sFailures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); putchar('\n'); } } while (0)

static uint32_t PackXY(int x, int y)
{
    return ((uint32_t)(uint16_t)y << 16) | (uint16_t)x;
}

int main(void)
{
    sRowEffects = 1;
    SIM_RowEffects_Reset();
    uint32_t ownerA = SIM_RowEffects_NewOwner();
    uint32_t ownerB = SIM_RowEffects_NewOwner();
    CHECK(ownerA != 0 && ownerB != 0 && ownerA != ownerB, "owners %u %u", ownerA, ownerB);

    /* Distinct edge and middle rows, signed offsets, plus bits the
       9-bit register halves must drop. */
    uint32_t rows[192], subRows[192];
    for (int y = 0; y < 192; y++) {
        rows[y] = PackXY(y - 96, 191 - y);
        subRows[y] = PackXY(-y, y);
    }
    rows[0] = PackXY(-64, -40) | 0x02000200u;
    rows[1] = PackXY(511, -1);
    rows[95] = PackXY(-256, 255);
    rows[190] = PackXY(341, 190);
    rows[191] = PackXY(-1, -191);
    CHECK(SIM_RowEffects_PublishScroll(ownerA, &s_reg_G2_BG3HOFS, rows), "main BG3 refused");
    CHECK(SIM_RowEffects_PublishScroll(ownerA, &s_reg_G2S_DB_BG1HOFS, subRows), "sub BG1 refused");
    int unknown;
    CHECK(!SIM_RowEffects_PublishScroll(ownerA, &unknown, rows), "unknown address accepted");
    CHECK(!SIM_RowEffects_PublishScroll(ownerA, &s_reg_G2_BG3HOFS, NULL), "null table accepted");

    /* The game mutates its write buffer right away; the copy must not move. */
    rows[95] = 0;
    SIM_RowEffects_Freeze();
    const SIM_RowState *main_ = SIM_RowEffects_Snapshot(0);
    const SIM_RowState *sub = SIM_RowEffects_Snapshot(1);
    CHECK(main_->valid == SIM_ROW_VALID_SCROLL(3), "main valid %x", main_->valid);
    CHECK(sub->valid == SIM_ROW_VALID_SCROLL(1), "sub valid %x", sub->valid);
    CHECK(main_->scroll[3][0] == ((uint32_t)((-40) & 0x1FF) << 16 | ((-64) & 0x1FF)),
          "row 0 %08x", main_->scroll[3][0]);
    CHECK((main_->scroll[3][1] & 0x1FF) == 511 && (main_->scroll[3][1] >> 16) == 511, "row 1");
    CHECK((main_->scroll[3][95] & 0x1FF) == 256 && (main_->scroll[3][95] >> 16) == 255,
          "row 95 followed the game buffer: %08x", main_->scroll[3][95]);
    CHECK((main_->scroll[3][190] & 0x1FF) == 341, "row 190 x past 255");
    CHECK((main_->scroll[3][191] & 0x1FF) == 511 && (main_->scroll[3][191] >> 16) == ((-191) & 0x1FF),
          "row 191");
    CHECK((sub->scroll[1][191] & 0x1FF) == ((-191) & 0x1FF), "engines are not independent");

    /* A later publish waits for the next freeze, so every pass of one
       presentation (capture re-render included) sees the same rows. */
    uint32_t later[192];
    for (int y = 0; y < 192; y++) later[y] = PackXY(7, 7);
    CHECK(SIM_RowEffects_PublishScroll(ownerB, &s_reg_G2_BG3HOFS, later), "replacement refused");
    CHECK(main_->scroll[3][95] != PackXY(7, 7), "snapshot moved before the next freeze");
    /* The replaced owner tears down late and must not clear ownerB. */
    SIM_RowEffects_ClearScroll(ownerA, &s_reg_G2_BG3HOFS);
    SIM_RowEffects_Freeze();
    main_ = SIM_RowEffects_Snapshot(0);
    CHECK((main_->valid & SIM_ROW_VALID_SCROLL(3)) && main_->scroll[3][0] == ((7u << 16) | 7u),
          "late teardown cleared the replacement");
    SIM_RowEffects_ClearScroll(ownerB, &s_reg_G2_BG3HOFS);
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid == 0, "clear left rows behind");
    CHECK(SIM_RowEffects_Snapshot(1)->valid == SIM_ROW_VALID_SCROLL(1), "clear crossed engines");

    /* Windows: empty, full classic, full native-wide and unclipped spans
       with endpoints past both edges stay distinct. */
    int16_t spans[192][2];
    for (int y = 0; y < 192; y++) { spans[y][0] = 0; spans[y][1] = 0; }
    spans[0][0] = 0; spans[0][1] = 256;
    spans[1][0] = 0; spans[1][1] = 342;
    spans[95][0] = -85; spans[95][1] = 427;   /* r=256 around x=171 */
    spans[190][0] = 255; spans[190][1] = 256;
    spans[191][0] = 341; spans[191][1] = 342;
    CHECK(SIM_RowEffects_PublishWindow(ownerA, 0, 0, &spans[0][0]), "window refused");
    CHECK(!SIM_RowEffects_PublishWindow(ownerA, 0, 2, &spans[0][0]), "window 2 accepted");
    CHECK(!SIM_RowEffects_PublishWindow(ownerA, 2, 0, &spans[0][0]), "engine 2 accepted");
    SIM_RowEffects_Freeze();
    main_ = SIM_RowEffects_Snapshot(0);
    CHECK(main_->window[0][2][0] == 0 && main_->window[0][2][1] == 0, "empty row changed");
    CHECK(main_->window[0][0][1] == 256 && main_->window[0][1][1] == 342, "full spans");
    CHECK(main_->window[0][95][0] == -85 && main_->window[0][95][1] == 427, "span was clipped");
    CHECK(main_->window[0][191][0] == 341 && main_->window[0][191][1] == 342, "last wide column");

    /* Packed form: header, scroll, then one word per window row. */
    uint32_t packed[SIM_ROW_PACKED_WORDS];
    SIM_RowEffects_Pack(main_, packed);
    CHECK(packed[0] == main_->valid, "packed header");
    int16_t left = (int16_t)(packed[4 + 4 * 192 + 95] & 0xFFFF);
    int16_t right = (int16_t)(packed[4 + 4 * 192 + 95] >> 16);
    CHECK(left == -85 && right == 427, "packed window row %d %d", left, right);
    CHECK(packed[4 + 4 * 192 + 2] == 0, "packed empty row is not (0,0)");

    /* The legacy override publishes no rows. A known register still
       gets the first row as two 16-bit halves (the safe form of the
       old one-entry DMA), and unknown addresses stay untouched. */
    sRowEffects = 0;
    SIM_RowEffects_Reset();
    later[0] = PackXY(0x1234, 0x5678);
    CHECK(!SIM_RowEffects_Enabled(), "config off still enabled");
    CHECK(SIM_RowEffects_PublishScroll(ownerA, &s_reg_G2_BG0HOFS, later), "off refused a known register");
    CHECK(s_reg_G2_BG0HOFS == 0x1234 && s_reg_G2_BG0VOFS == 0x5678,
          "off registers %04x %04x", s_reg_G2_BG0HOFS, s_reg_G2_BG0VOFS);
    CHECK(!SIM_RowEffects_PublishScroll(ownerA, &unknown, later), "off accepted unknown DMA");
    CHECK(!SIM_RowEffects_PublishWindow(ownerA, 0, 0, &spans[0][0]), "off accepted window");
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid == 0 && SIM_RowEffects_Snapshot(1)->valid == 0,
          "off is not the no-effect path");

    if (sFailures) {
        printf("row effects: %d failure(s)\n", sFailures);
        return 1;
    }
    printf("row effects: ok\n");
    return 0;
}
"""

DEFINES = [
    "SDK_CW_FORCE_EXPORT_SUPPORT", "SDK_TS", "SDK_4M", "SDK_FINALROM",
    "NNS_FINALROM", "SDK_VERSION_MAJOR=4UL", "SDK_PORT", "SDK_X86",
    "SDK_CODE_X86", "SDK_BUILD_LINUX", "SDK_64BIT", "_NITRO",
]


def main():
    cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        print("row effects: no C compiler found")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        c_path = os.path.join(tmp, "test_row_effects.c")
        exe = os.path.join(tmp, "test_row_effects")
        open(c_path, "w", encoding="utf-8").write(C_SOURCE)
        cmd = [cc, "-w", "-I", os.path.join(ROOT, "subprojects/libntr/gen"),
               "-I", os.path.join(ROOT, "subprojects/libntr/include")]
        cmd += ["-D" + d for d in DEFINES]
        cmd += [c_path, os.path.join(ROOT, "subprojects/libntr/libraries/sim/src/sim_row_effects.c"),
                "-o", exe]
        build = subprocess.run(cmd, capture_output=True, text=True)
        if build.returncode != 0:
            print(build.stdout, build.stderr)
            return 1
        env = dict(os.environ)
        env.pop("SIM_ROW_EFFECTS", None)
        run = subprocess.run([exe], capture_output=True, text=True, env=env)
        sys.stdout.write(run.stdout)
        sys.stderr.write(run.stderr)
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
