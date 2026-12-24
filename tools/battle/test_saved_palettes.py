#!/usr/bin/env python3
"""The intro must only bring back palettes that were loaded at the snapshot.

PaletteData's allocation and load come out of palette.c verbatim, and the
restore comes out of battle_display.c, so this covers the real mask rather
than a model of it. The heap stub poisons its memory first, which is what
made the hero neon green on one build and black on another.
"""
import argparse, os, shlex, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract
HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef int BOOL;
#define PALETTE_SIZE 16
#define PALETTE_SIZE_BYTES 32
#define PLTTBUF_EX_BEGIN 4
enum PaletteBufferID { PLTTBUF_MAIN_BG=0, PLTTBUF_SUB_BG, PLTTBUF_MAIN_OBJ, PLTTBUF_SUB_OBJ };
enum HeapID { HEAP_BATTLE };
typedef struct PaletteFadeControl { int unused; } PaletteFadeControl;
typedef struct PaletteBuffer { u16 *unfaded,*faded; u32 size; u16 loadedMask; PaletteFadeControl selected; } PaletteBuffer;
typedef struct PaletteData { PaletteBuffer buffers[14]; } PaletteData;
typedef struct BattleSystem { u16 savedBgPalettes[112],savedObjPalettes[112],savedBgPaletteMask,savedObjPaletteMask; } BattleSystem;
static void *Heap_Alloc(int heap, unsigned size) { (void)heap; void *p=malloc(size); memset(p,0xA5,size); return p; }
static void MI_CpuClear8(void *p, unsigned n) { memset(p,0,n); }
static void MI_CpuCopy16(const void *s, void *d, unsigned n) { memcpy(d,s,n); }
static u16 *BattleSystem_GetSavedBgPalettes(BattleSystem *b){return b->savedBgPalettes;}
static u16 *BattleSystem_GetSavedObjPalettes(BattleSystem *b){return b->savedObjPalettes;}
static u16 BattleSystem_GetSavedBgPaletteMask(BattleSystem *b){return b->savedBgPaletteMask;}
static u16 BattleSystem_GetSavedObjPaletteMask(BattleSystem *b){return b->savedObjPaletteMask;}
__FUNCTIONS__
static int failures;
static void Check(int ok,const char *w){if(!ok){printf("FAIL %s\n",w);failures++;}}
int main(void){
 PaletteData p; memset(&p,0,sizeof(p));
 PaletteData_AllocBuffer(&p,PLTTBUF_MAIN_BG,PALETTE_SIZE_BYTES*16,0);
 PaletteData_AllocBuffer(&p,PLTTBUF_MAIN_OBJ,PALETTE_SIZE_BYTES*14,0);
 int clean=1; for(int i=0;i<224;i++) clean &= !p.buffers[2].unfaded[i] && !p.buffers[2].faded[i];
 Check(clean,"a fresh buffer holds no heap leftovers");
 u16 colours[256]; for(int i=0;i<256;i++) colours[i]=i+1;
 /* A totem: healthboxes, terrain and the player's ball, then the snapshot. */
 PaletteData_LoadBuffer(&p,colours,PLTTBUF_MAIN_OBJ,0,PALETTE_SIZE_BYTES*4);
 PaletteData_LoadBuffer(&p,colours,PLTTBUF_MAIN_BG,0,PALETTE_SIZE_BYTES*7);
 BattleSystem b; memset(&b,0,sizeof(b));
 memcpy(b.savedBgPalettes,p.buffers[0].unfaded,224); memcpy(b.savedObjPalettes,p.buffers[2].unfaded,224);
 b.savedBgPaletteMask=PaletteData_GetLoadedMask(&p,PLTTBUF_MAIN_BG)&0x7F;
 b.savedObjPaletteMask=PaletteData_GetLoadedMask(&p,PLTTBUF_MAIN_OBJ)&0x7F;
 Check(b.savedObjPaletteMask==0xF && b.savedBgPaletteMask==0x7F,"the mask names the loaded slots");
 for(int i=0;i<224;i++) p.buffers[2].unfaded[i]=0x1234;
 /* The hero loads afterwards, into slot 4. */
 u16 hero[16]; for(int i=0;i<16;i++) hero[i]=0x7000+i;
 PaletteData_LoadBuffer(&p,hero,PLTTBUF_MAIN_OBJ,4*16,PALETTE_SIZE_BYTES);
 BattleDisplay_RestoreSavedPalettes(&b,&p);
 int heroOk=1,savedOk=1; for(int i=0;i<16;i++) heroOk &= p.buffers[2].unfaded[64+i]==hero[i];
 for(int i=0;i<64;i++) savedOk &= p.buffers[2].unfaded[i]==colours[i];
 Check(heroOk,"the restore leaves the hero alone");
 Check(savedOk,"the restore brings back every loaded slot");
 Check(p.buffers[2].unfaded[5*16]==0x1234,"an unloaded slot keeps the intro fill");
 /* Partial and multi-slot loads mark every slot they touch. */
 PaletteData_LoadBuffer(&p,colours,PLTTBUF_MAIN_OBJ,15,PALETTE_SIZE_BYTES);
 Check((PaletteData_GetLoadedMask(&p,PLTTBUF_MAIN_OBJ)&3)==3,"a load across a boundary marks both slots");
 printf(failures?"%d failure(s)\n":"saved palettes: ok\n",failures); return failures!=0;
}
'''
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--cc",default=os.environ.get("CC","clang"));ap.add_argument("--no-sanitize",action="store_true");a=ap.parse_args()
 pal=os.path.join(ROOT,"src/palette.c")
 f="\n\n".join([extract(pal,"void PaletteData_InitBuffer("),extract(pal,"void PaletteData_AllocBuffer("),
  extract(pal,"void PaletteData_LoadBuffer("),extract(pal,"u16 PaletteData_GetLoadedMask("),
  extract(pal,"u16 *PaletteData_GetUnfadedBuffer("),
  extract(os.path.join(ROOT,"src/battle/battle_display.c"),"static void BattleDisplay_RestoreSavedPalettes(")])
 with tempfile.TemporaryDirectory() as w:
  src,exe=os.path.join(w,"p.c"),os.path.join(w,"p");open(src,"w").write(HARNESS.replace("__FUNCTIONS__",f))
  cmd=shlex.split(a.cc)+["-std=c99","-g","-O1","-Wall","-Wextra"]+([] if a.no_sanitize else ["-fsanitize=address,undefined"])+[src,"-o",exe]
  r=subprocess.run(cmd,capture_output=True,text=True)
  if r.returncode: sys.stderr.write(r.stdout+r.stderr);return r.returncode
  r=subprocess.run([exe],capture_output=True,text=True,env=dict(os.environ,ASAN_OPTIONS="detect_leaks=0"));sys.stdout.write(r.stdout);sys.stderr.write(r.stderr);return r.returncode
if __name__=="__main__": sys.exit(main())
