#!/usr/bin/env python3
"""Bag_TryAddItems is all or nothing, including when the second item is the one that fails."""
import argparse, json, os, shlex, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bag.h"
#include "item.h"
#include "bag_context.h"
void MI_CpuCopy8(const void *s, void *d, u32 n) { memcpy(d,s,n); }
void MIi_CpuClear16(u16 v, void *d, u32 n) { memset(d,v,n); }
BagContext *BagContext_New(u8 h) { (void)h; return NULL; }
void BagContext_InitPocket(BagContext *c, BagItem *i, u8 t, u8 x) { (void)c;(void)i;(void)t;(void)x; }
void *Heap_Alloc(u32 h, u32 n) { (void)h; return malloc(n); }
void Heap_Free(void *p) { free(p); }
void *SaveData_SaveTable(SaveData *s, int i) { (void)s; (void)i; return NULL; }
s32 Item_LoadParam(u16 item, enum ItemDataParam p, enum HeapID h) {
    (void)p; (void)h; return item >= 400 ? POCKET_KEY_ITEMS : POCKET_ITEMS;
}
static Bag bag, before;
int main(void) {
    u16 items[2] = {10, 400}, one[2] = {1, 1};
    Bag_Init(&bag);
    if (!Bag_TryAddItems(&bag, items, one, 2, HEAP_ID_SYSTEM)) return 2;
    if (Bag_GetItemQuantity(&bag, 10, HEAP_ID_SYSTEM) != 1 || Bag_GetItemQuantity(&bag, 400, HEAP_ID_SYSTEM) != 1) return 3;
    // Fill the key pocket around the owned item, then ask for a general item and a new key item.
    for (int i = 0; i < KEY_ITEM_POCKET_SIZE; i++) if (!bag.keyItems[i].item) { bag.keyItems[i].item = 401 + i; bag.keyItems[i].quantity = 1; }
    before = bag;
    u16 second[2] = {11, 499};
    if (Bag_CanFitItems(&bag, second, one, 2, HEAP_ID_SYSTEM)) return 4;
    if (Bag_TryAddItems(&bag, second, one, 2, HEAP_ID_SYSTEM)) return 5;
    if (memcmp(&bag, &before, sizeof(bag))) return 6;  // the first item did not land either
    u16 first[2] = {499, 11};
    if (Bag_TryAddItems(&bag, first, one, 2, HEAP_ID_SYSTEM) || memcmp(&bag, &before, sizeof(bag))) return 7;
    // A stack at its cap fails the pair; one below it adds up across both entries.
    bag.items[0].quantity = 999; before = bag;
    u16 cap[2] = {12, 10};
    if (Bag_TryAddItems(&bag, cap, one, 2, HEAP_ID_SYSTEM) || memcmp(&bag, &before, sizeof(bag))) return 8;
    bag.items[0].quantity = 997;
    u16 same[2] = {10, 10};
    if (!Bag_TryAddItems(&bag, same, one, 2, HEAP_ID_SYSTEM) || Bag_GetItemQuantity(&bag, 10, HEAP_ID_SYSTEM) != 999) return 9;
    u16 bad[2] = {13, 0};
    before = bag;
    if (Bag_TryAddItems(&bag, bad, one, 2, HEAP_ID_SYSTEM) || memcmp(&bag, &before, sizeof(bag))) return 10;
    printf("bag atomic ok\n"); return 0;
}
'''
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--build", default="build_linux_dev"); a = ap.parse_args()
    commands = json.load(open(os.path.join(ROOT, a.build, "compile_commands.json")))
    e = next(c for c in commands if c["file"] == "../src/bag.c"); cmd, out, i = shlex.split(e["command"]), [], 0
    while i < len(cmd):
        if cmd[i] in ("-MQ", "-MF", "-include-pch", "-o"): i += 2; continue
        if cmd[i] in ("-MD", "-c", "../src/bag.c") or cmd[i].startswith("-fdiagnostics"): i += 1; continue
        out.append(cmd[i]); i += 1
    with tempfile.TemporaryDirectory() as w:
        open(os.path.join(w, "h.c"), "w").write(HARNESS)
        out += ["-include", "../include/pch/global_pch.h", "../src/bag.c", os.path.join(w, "h.c"), "-o", os.path.join(w, "h")]
        r = subprocess.run(out, cwd=os.path.join(ROOT, a.build), text=True, capture_output=True)
        assert r.returncode == 0, r.stderr[-3000:]
        r = subprocess.run([os.path.join(w, "h")], text=True, capture_output=True)
        assert (r.returncode, r.stdout.strip()) == (0, "bag atomic ok"), (r.returncode, r.stdout, r.stderr)
    print("test_bag_atomic: ok")
if __name__ == "__main__": main()
