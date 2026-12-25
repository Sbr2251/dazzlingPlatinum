#!/usr/bin/env python3
"""Row-effect producer test: the actual move writers and manager lifecycle.

The test extracts the shipped function bodies for Extrasensory, Acid
Armor, ScreenScrollManager and the custom battle scroll, then compiles
them with the real simulator row module and small task/buffer stubs. It
pins destination rows 0 and 191 (no HBlank row shift and no row 192),
stop/retarget/replacement/skipped presentations, the safe register
write used when row effects are off, and the clipped coordinates that
reach legacy window registers while renderer spans stay unclipped.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def extract(path, marker):
    text = open(os.path.join(ROOT, path), encoding="utf-8").read()
    start = text.index(marker)
    brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError(f"unterminated {marker}")


PRELUDE = r"""
#include <simulator/sim_row_effects.h>
#include <nitro/types.h>
#include <stdio.h>
#include <string.h>

typedef int BOOL;
typedef int fx32;
#define TRUE 1
#define FALSE 0
#define HW_LCD_HEIGHT 192
#define MON_SPRITE_FRAME_HEIGHT 80
#define BG_OFFSET_X_MASK 0xFFFF
#define BG_OFFSET_Y_MASK 0xFFFF
#define BG_OFFSET_Y_SHIFT 16
#define FX32_SHIFT 12
#define DEG_TO_IDX(degrees) (((degrees) * 0xFFFF) / 360)
#define FX32_CONST(x) ((fx32)((x) * 4096))
#define EXTRASENSORY_SCROLL_ANGLE_INCREMENT (DEG_TO_IDX(180) / MON_SPRITE_FRAME_HEIGHT)
#define EXTRASENSORY_SCROLL_Y_RANGE_OFFSET (-8)
#define EXTRASENSORY_SCROLL_JITTER_FACTOR FX32_CONST(1)
#define EXTRASENSORY_SCROLL_DAMPENING_VALUE 10
#define SCREEN_SCROLL_MANAGER_BUFFER_SIZE 192
#define SCREEN_SCROLL_MANAGER_SCALING_FACTOR 100
#define SCREEN_SCROLL_MANAGER_MAX_SCROLL 19200
#define BUFFER_MANAGER_DMA_TYPE_32BIT 1
#define GF_ASSERT(x) ((void)0)
#define DC_FlushRange(p, n) ((void)0)
#define GX_IsHBlank() 1
#define DS_SCREEN_MAIN 0
#define DS_SCREEN_SUB 1

REGType16v s_reg_G2_BG0HOFS, s_reg_G2_BG1HOFS, s_reg_G2_BG2HOFS, s_reg_G2_BG3HOFS;
REGType16v s_reg_G2_BG0VOFS, s_reg_G2_BG1VOFS, s_reg_G2_BG2VOFS, s_reg_G2_BG3VOFS;
REGType16v s_reg_G2S_DB_BG0HOFS, s_reg_G2S_DB_BG1HOFS, s_reg_G2S_DB_BG2HOFS, s_reg_G2S_DB_BG3HOFS;
REGType16v s_reg_G2S_DB_BG0VOFS, s_reg_G2S_DB_BG1VOFS, s_reg_G2S_DB_BG2VOFS, s_reg_G2S_DB_BG3VOFS;
static int sRowEffects = 1;
int SIM_Config_RowEffects(void) { return sRowEffects; }

static int sFailures;
#define CHECK(cond, ...) do { if (!(cond)) { sFailures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); putchar('\n'); } } while (0)

static fx32 FX_Mul(fx32 a, fx32 b) { return (fx32)(((long long)a * b) >> FX32_SHIFT); }
static fx32 FX_SinIdx(u16 angle) { (void)angle; return 4096; }
static u32 BattleAnimUtil_MakeBgOffsetValue(u16 x, u16 y) { return ((u32)y << 16) | x; }
static void MI_CpuFill32(void *p, u32 v, unsigned n) { u32 *q=p; for(unsigned i=0;i<n/4;i++) q[i]=v; }

typedef struct { void *buffers[2]; u8 writeBuffer; u8 mode; } BufferManager;
typedef struct SysTask SysTask;
struct SysTask { int dummy; };
static SysTask sTask;
static SysTask *SysTask_Start(void (*fn)(SysTask *, void *), void *p, u32 prio)
{ (void)fn; (void)p; (void)prio; return &sTask; }
static void SysTask_Done(SysTask *t) { (void)t; }
static void *BufferManager_GetWriteBuffer(const BufferManager *m) { return m->buffers[m->writeBuffer]; }
static const void *BufferManager_GetReadBuffer(const BufferManager *m) { return m->buffers[m->writeBuffer ^ 1]; }
static void BufferManager_StopDMA(void) {}
static int sDmaCount;
static void BufferManager_StartDMA(const void *s, void *d, int n, int t)
{ (void)s; (void)d; (void)n; (void)t; sDmaCount++; }
static void ScreenScrollManager_CreateSineTable(s16 *d, u32 n, u16 a, fx32 amp)
{ (void)a; (void)amp; for(u32 i=0;i<n;i++) d[i]=(s16)i; }

typedef struct ScreenScrollManager {
    u32 buffer1[192]; u32 buffer2[192]; BufferManager *bufferManager;
    SysTask *scrollTask; BOOL unused; s16 sineTable[192]; u8 start; u8 end;
    u64 offsetRegisterAddr; u32 initValue; s16 scrollPos; s16 scrollSpeed; u32 rowOwner;
} ScreenScrollManager;
void ScreenScrollManager_ClearPublishedRows(ScreenScrollManager *m);
static void ScreenScrollManager_StopDMA(void);
static void ScreenScrollManager_StartDMA(const ScreenScrollManager *m);

typedef struct { BufferManager *bufferManager; uPtr offsetReg; u32 rowOwner; } CustomBgScrollContext;
typedef struct { int x; int y; } PosLerpContext;
static BOOL PosLerpContext_Update(PosLerpContext *p) { (void)p; return TRUE; }
typedef struct {
    void *bgScroll; PosLerpContext pos; int scrollStartY; int scrollEndY;
    int attackerX; int attackerY;
} AcidArmorContext;
typedef struct {
    CustomBgScrollContext *bgScroll; int y; int centerY; int baseAngle;
    fx32 baseAmplitude; int dir; int amplitudeStep; u32 initValue;
} ExtrasensoryContext;
static u32 sMoveBuffer[194];
static void *BgScrollContext_GetWriteBuffer(const void *p) { (void)p; return sMoveBuffer; }
static void *CustomBgScrollContext_GetWriteBuffer(const CustomBgScrollContext *p) { (void)p; return sMoveBuffer; }

/* Legacy window register recorders. */
static int sWin[4];
static void G2_SetWnd0Position(int a,int b,int c,int d){sWin[0]=a;sWin[1]=b;sWin[2]=c;sWin[3]=d;}
static void G2_SetWnd1Position(int a,int b,int c,int d){sWin[0]=a;sWin[1]=b;sWin[2]=c;sWin[3]=d;}
static void G2S_SetWnd0Position(int a,int b,int c,int d){sWin[0]=a;sWin[1]=b;sWin[2]=c;sWin[3]=d;}
static void G2S_SetWnd1Position(int a,int b,int c,int d){sWin[0]=a;sWin[1]=b;sWin[2]=c;sWin[3]=d;}
enum DSScreen { DS_SCREEN_MAIN_ENUM = 0, DS_SCREEN_SUB_ENUM = 1 };
typedef struct { short unk_00[2][192]; short unk_300[2][192]; int unk_600; } UnkStruct_02010FC0;
typedef struct {
    UnkStruct_02010FC0 *unk_00; int unk_04; enum DSScreen screen;
    u32 rowOwner; BOOL rowWindow;
} UnkStruct_02010588;
static int sQueued;
static SysTask *SysTask_ExecuteAfterVBlank(void (*fn)(SysTask *, void *), void *p, u32 prio)
{ (void)fn; (void)p; (void)prio; sQueued++; return &sTask; }
"""

MAIN = r"""
static void InitManager(ScreenScrollManager *m, BufferManager *b)
{
    memset(m, 0, sizeof(*m)); memset(b, 0, sizeof(*b));
    b->buffers[0]=m->buffer1; b->buffers[1]=m->buffer2; m->bufferManager=b;
    m->rowOwner=SIM_RowEffects_NewOwner();
}

int main(void)
{
    /* Extrasensory: dir flips to -1, sine is 1.0, step/10 gives y, so
       destination y must hold initX + y +/- jitter itself. */
    ExtrasensoryContext extra;
    memset(&extra, 0, sizeof(extra));
    extra.dir=1; extra.amplitudeStep=10; extra.initValue=BattleAnimUtil_MakeBgOffsetValue(100, 50);
    for(int i=0;i<194;i++) sMoveBuffer[i]=0xDEADBEEFu;
    extra.y=0; /* range [0,88) */
    ExtrasensoryContext_UpdateScroll(&extra);
    CHECK(sMoveBuffer[0]==BattleAnimUtil_MakeBgOffsetValue(101,50),
          "extrasensory row 0 %08x", sMoveBuffer[0]);
    CHECK(sMoveBuffer[191]==0xDEADBEEFu, "extrasensory row 0 wrapped to 191");
    for(int i=0;i<194;i++) sMoveBuffer[i]=0xDEADBEEFu;
    extra.y=120; extra.dir=1; /* range [112,192) */
    ExtrasensoryContext_UpdateScroll(&extra);
    CHECK(sMoveBuffer[191]==BattleAnimUtil_MakeBgOffsetValue(100+191-1,50),
          "extrasensory row 191 %08x", sMoveBuffer[191]);
    CHECK(sMoveBuffer[111]==0xDEADBEEFu && sMoveBuffer[192]==0xDEADBEEFu,
          "extrasensory escaped its range");

    /* Acid Armor: clear gives (100,50), pos.y=100, so row y of a full
       table holds yOff 50-(191-y). An inclusive 192 from setup must not
       touch the word past the buffer. */
    AcidArmorContext acid;
    memset(&acid, 0, sizeof(acid));
    acid.pos.y=100; acid.attackerX=-100; acid.attackerY=-50;
    acid.scrollStartY=0; acid.scrollEndY=192; sMoveBuffer[192]=0xDEADBEEFu;
    AcidArmorContext_UpdateBgScroll(&acid);
    CHECK(sMoveBuffer[0]==BattleAnimUtil_MakeBgOffsetValue(100,(u16)(50-191)),
          "acid row 0 %08x", sMoveBuffer[0]);
    CHECK(sMoveBuffer[191]==BattleAnimUtil_MakeBgOffsetValue(100,50),
          "acid row 191 %08x", sMoveBuffer[191]);
    CHECK(sMoveBuffer[192]==0xDEADBEEFu, "acid wrote row 192");

    /* Manager lifecycle through its real Scroll/Stop/StartDMA bodies. */
    SIM_RowEffects_Reset();
    ScreenScrollManager mgr, other; BufferManager bm, bo;
    InitManager(&mgr,&bm); InitManager(&other,&bo);
    ScreenScrollManager_ScrollX(&mgr,0,192,1,4096,100,(u64)(uPtr)&s_reg_G2_BG1HOFS,9,0);
    CHECK(mgr.end==191, "manager kept inclusive end %u", mgr.end);
    ScreenScrollManager_StartDMA(&mgr);
    /* Skipped presentation: stopping before a freeze publishes nothing. */
    ScreenScrollManager_Stop(&mgr);
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid==0,
          "stop without delete left valid %x", SIM_RowEffects_Snapshot(0)->valid);
    /* Retarget the same manager; the old background stays gone. */
    ScreenScrollManager_ScrollX(&mgr,0,191,1,4096,100,(u64)(uPtr)&s_reg_G2_BG3HOFS,11,0);
    ScreenScrollManager_StartDMA(&mgr);
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid==SIM_ROW_VALID_SCROLL(3),
          "retarget valid %x", SIM_RowEffects_Snapshot(0)->valid);
    /* A replacement owns BG3 now; the old manager stopping keeps it. */
    ScreenScrollManager_ScrollY(&other,0,191,1,4096,100,(u64)(uPtr)&s_reg_G2_BG3HOFS,13,0);
    ScreenScrollManager_StartDMA(&other);
    ScreenScrollManager_Stop(&mgr);
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid==SIM_ROW_VALID_SCROLL(3) &&
          SIM_RowEffects_Snapshot(0)->scroll[3][0]==13,
          "old stop cleared replacement valid %x row %u",
          SIM_RowEffects_Snapshot(0)->valid, SIM_RowEffects_Snapshot(0)->scroll[3][0]);
    ScreenScrollManager_Stop(&other);

    /* Effects off: known registers get two 16-bit halves, never the
       four-byte DMA copy; unknown DMA still falls through. Both APIs. */
    sRowEffects=0; SIM_RowEffects_Reset(); sDmaCount=0;
    ScreenScrollManager_ScrollX(&mgr,0,191,1,4096,100,(u64)(uPtr)&s_reg_G2_BG2HOFS,
                                BattleAnimUtil_MakeBgOffsetValue(0x1234,0x5678),0);
    ScreenScrollManager_StartDMA(&mgr);
    CHECK(sDmaCount==0, "manager DMAed a known register with effects off");
    CHECK(s_reg_G2_BG2HOFS==0x1234 && s_reg_G2_BG2VOFS==0x5678,
          "manager off registers %04x %04x", s_reg_G2_BG2HOFS, s_reg_G2_BG2VOFS);
    int unknown=0;
    mgr.offsetRegisterAddr=(u64)(uPtr)&unknown;
    ScreenScrollManager_StartDMA(&mgr);
    CHECK(sDmaCount==1, "manager swallowed unknown DMA");
    ScreenScrollManager_Stop(&mgr);

    CustomBgScrollContext custom; BufferManager bc; u32 cb1[192], cb2[192];
    memset(&bc,0,sizeof(bc)); bc.buffers[0]=cb1; bc.buffers[1]=cb2;
    for(int i=0;i<192;i++){cb1[i]=BattleAnimUtil_MakeBgOffsetValue(0x2345,0x6789);cb2[i]=cb1[i];}
    custom.bufferManager=&bc; custom.rowOwner=SIM_RowEffects_NewOwner();
    custom.offsetReg=(uPtr)&s_reg_G2_BG2HOFS;
    CustomBgScrollContext_DoDMAImpl(&custom);
    CHECK(sDmaCount==1, "custom DMAed a known register with effects off");
    CHECK(s_reg_G2_BG2HOFS==0x2345 && s_reg_G2_BG2VOFS==0x6789,
          "custom off registers %04x %04x", s_reg_G2_BG2HOFS, s_reg_G2_BG2VOFS);
    custom.offsetReg=(uPtr)&unknown;
    CustomBgScrollContext_DoDMAImpl(&custom);
    CHECK(sDmaCount==2, "custom swallowed unknown DMA");
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->valid==0, "off published rows");

    /* Legacy window registers only ever see representable x, on both
       engines and windows, while the helper keeps empty rows empty. */
    inline_0201035C_sub(-66,0,408,192,0,DS_SCREEN_MAIN);
    CHECK(sWin[0]==0 && sWin[2]==255, "main win0 legacy %d %d",sWin[0],sWin[2]);
    inline_0201035C_sub(-85,0,427,192,1,DS_SCREEN_SUB);
    CHECK(sWin[0]==0 && sWin[2]==255, "sub win1 legacy %d %d",sWin[0],sWin[2]);
    inline_0201035C_sub(0,0,0,192,0,DS_SCREEN_MAIN);
    CHECK(sWin[0]==0 && sWin[2]==0, "empty legacy row %d %d",sWin[0],sWin[2]);
    inline_0201035C_sub(71,0,271,192,0,DS_SCREEN_MAIN);
    CHECK(sWin[0]==71 && sWin[2]==255, "partial legacy %d %d",sWin[0],sWin[2]);

    /* A circle fade copies and publishes where it stands, so a forced
       finish has no queued raw pointer to outlive. Cancel, restart on
       the same window, and the old owner cannot clear the new circle. */
    sRowEffects=1; SIM_RowEffects_Reset(); sQueued=0;
    UnkStruct_02010FC0 table; UnkStruct_02010588 fade;
    memset(&table,0,sizeof(table)); memset(&fade,0,sizeof(fade));
    fade.unk_00=&table; fade.unk_04=1; fade.rowWindow=TRUE;
    fade.rowOwner=SIM_RowEffects_NewOwner();
    for(int y=0;y<192;y++){table.unk_300[0][y]=-66; table.unk_300[1][y]=408;}
    StageCircleRows(&fade);
    CHECK(sQueued==0, "circle queued a raw-pointer copy task");
    SIM_RowEffects_Freeze();
    CHECK(SIM_RowEffects_Snapshot(0)->window[0][0][0]==-66 &&
          SIM_RowEffects_Snapshot(0)->window[0][191][1]==408,
          "renderer span was clipped");
    u32 oldOwner=fade.rowOwner;
    ClearCircleRows(&fade); /* FinishScreenFade cleanup */
    fade.rowOwner=SIM_RowEffects_NewOwner();
    for(int y=0;y<192;y++){table.unk_300[0][y]=10; table.unk_300[1][y]=20;}
    StageCircleRows(&fade);
    fade.rowOwner=oldOwner; ClearCircleRows(&fade);
    SIM_RowEffects_Freeze();
    CHECK((SIM_RowEffects_Snapshot(0)->valid & SIM_ROW_VALID_WINDOW(0)) &&
          SIM_RowEffects_Snapshot(0)->window[0][0][0]==10,
          "old fade cleared its restart");
    fade.rowWindow=FALSE; StageCircleRows(&fade);
    CHECK(sQueued==1, "legacy shaped fade lost its copy task");

    if (sFailures) { printf("row producers: %d failure(s)\n", sFailures); return 1; }
    printf("row producers: ok\n");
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
        print("row producers: no C compiler found")
        return 1
    bodies = []
    fade = open(os.path.join(ROOT, "src/screen_fade_funcs.c"), encoding="utf-8").read()
    if "LegacyWindowX" in fade:
        bodies.append(extract("src/screen_fade_funcs.c", "static int LegacyWindowX"))
    bodies += [
        extract("src/screen_fade_funcs.c", "static inline void inline_0201035C_sub"),
        extract("src/screen_scroll_manager.c", "static void ScreenScrollManager_UpdateScrollX(SysTask *task, void *param)\n{"),
        extract("src/screen_scroll_manager.c", "static void ScreenScrollManager_UpdateScrollY(SysTask *task, void *param)\n{"),
    ]
    # ScrollX/Y carry ARM and port signatures; take the port one.
    mgr = open(os.path.join(ROOT, "src/screen_scroll_manager.c"), encoding="utf-8").read()
    for name in ("ScrollX", "ScrollY"):
        marker = f"void ScreenScrollManager_{name}(ScreenScrollManager *screenScrollMgr, u8 start, u8 end, u16 angleIncrement, fx32 amplitude, s16 speed, u64 bg"
        start = mgr.index(marker)
        bodies.append(extract("src/screen_scroll_manager.c", mgr[start:start + len(marker)]).replace("\n#endif\n{", "\n{"))
    bodies += [
        extract("src/screen_scroll_manager.c", "void ScreenScrollManager_Stop("),
        extract("src/screen_scroll_manager.c", "void ScreenScrollManager_StopDMA(void)\n{"),
        extract("src/screen_scroll_manager.c", "void ScreenScrollManager_StartDMA(const ScreenScrollManager *screenScrollManager)\n{"),
        extract("src/screen_scroll_manager.c", "void ScreenScrollManager_ClearPublishedRows"),
        extract("src/battle_anim/battle_anim_helpers.c", "static void CustomBgScrollContext_DoDMAImpl"),
        extract("src/battle_anim/script_funcs_2.c", "static void AcidArmorContext_ClearBuffer"),
        extract("src/battle_anim/script_funcs_2.c", "static BOOL AcidArmorContext_UpdateBgScroll"),
        extract("src/battle_anim/script_funcs_2.c", "static void ExtrasensoryContext_UpdateScroll"),
        extract("src/screen_fade_funcs.c", "static UnkStruct_02010FC0 *sub_02010604(UnkStruct_02010588 *param0, int param1)\n{"),
        extract("src/screen_fade_funcs.c", "static void PublishCircleRows"),
        extract("src/screen_fade_funcs.c", "static void ClearCircleRows"),
        extract("src/screen_fade_funcs.c", "static void CopyStagedWindowRows"),
        extract("src/screen_fade_funcs.c", "static void sub_02010624(SysTask *param0, void *param1)\n{"),
        extract("src/screen_fade_funcs.c", "static void StageCircleRows"),
    ]
    source = PRELUDE + "\n\n".join(bodies) + MAIN
    with tempfile.TemporaryDirectory() as tmp:
        c_path = os.path.join(tmp, "test_row_producers.c")
        exe = os.path.join(tmp, "test_row_producers")
        open(c_path, "w", encoding="utf-8").write(source)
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
