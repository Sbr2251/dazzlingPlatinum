#ifndef PORT_HEADLESS_INSPECT_GEN5_H
#define PORT_HEADLESS_INSPECT_GEN5_H

#include <stddef.h>

// {"cmd":"inspect","what":"gen5"} (src/port/headless_inspect_gen5.c): writes the Gen 5 battle
// diagnostics object (battlers, HUD, camera, move animation) into buf and returns its length.
size_t HeadlessInspectGen5_Write(char *buf, size_t cap);
// {"cmd":"inspect","what":"gen5oam"}: the visible main-screen hardware OBJs
size_t HeadlessInspectGen5_WriteOam(char *buf, size_t cap);

#endif // PORT_HEADLESS_INSPECT_GEN5_H
