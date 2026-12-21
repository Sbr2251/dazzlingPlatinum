// Run in UCRT64 after the Windows SDK patches have been applied:
// g++ -std=c++17 -Isubprojects/libntr/libraries/sim/src tools/windows/test_keyboard.cpp -lSDL3 -o build_win64_release/test_keyboard.exe
// build_win64_release/test_keyboard.exe
#define SDL_MAIN_HANDLED
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#include "sim_keyboard_pad.hpp"
#include <cassert>
#include <cstdio>

static KeyboardPad pad;
static struct {
    int aKey = SDLK_Z, bKey = SDLK_X, selectKey = SDLK_RSHIFT, startKey = SDLK_RETURN;
    int rightKey = SDLK_RIGHT, leftKey = SDLK_LEFT, upKey = SDLK_UP, downKey = SDLK_DOWN;
    int rKey = SDLK_E, lKey = SDLK_Q, xKey = SDLK_C, yKey = SDLK_V;
} settings;

static void sendKey(SDL_Keycode key, bool down, bool repeat = false) {
    SDL_Event e{};
    e.type = down ? SDL_EVENT_KEY_DOWN : SDL_EVENT_KEY_UP;
    e.key.key = key;
    e.key.down = down;
    e.key.repeat = repeat;
    assert(SDL_PushEvent(&e));
}

static void tap(SDL_Keycode key) {
    sendKey(key, true);
    sendKey(key, false);
}

static void drain() {
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type == SDL_EVENT_KEY_DOWN || e.type == SDL_EVENT_KEY_UP)
            pad.event(settings, e.key.key, e.key.down, e.key.repeat);
    }
    pad.nextFrame();
}

static void expect(uint16_t mask) {
    drain();
    assert(pad.read() == mask);
    assert(pad.read() == mask); // repeated reads must not consume taps
}

int main() {
    SDL_SetMainReady();
    assert(SDL_Init(SDL_INIT_EVENTS));
    const SDL_Keycode keys[] = {SDLK_Z, SDLK_X, SDLK_RSHIFT, SDLK_RETURN,
        SDLK_RIGHT, SDLK_LEFT, SDLK_UP, SDLK_DOWN, SDLK_E, SDLK_Q, SDLK_C, SDLK_V};
    for (unsigned i = 0; i < 12; ++i) {
        tap(keys[i]);
        expect(1u << i);
        expect(0);
    }

    // Multiple zero-hold taps in a single event drain.
    for (int i = 0; i < 100; ++i) tap(SDLK_Z);
    for (int i = 0; i < 100; ++i) {
        expect(1);
        expect(0);
    }
    tap(SDLK_RETURN);
    drain(); // extra render with no game sample
    expect(8);
    tap(SDLK_RETURN);
    expect(0);
    expect(8);
    expect(0);

    sendKey(SDLK_LEFT, true);
    expect(32);
    sendKey(SDLK_LEFT, true, true);
    tap(SDLK_Z);
    expect(33);
    expect(32);
    sendKey(SDLK_LEFT, false);
    expect(0);
    sendKey(SDLK_LEFT, true, true);
    expect(0);
    const SDL_Keycode keypad[] = {SDLK_KP_6, SDLK_KP_4, SDLK_KP_8, SDLK_KP_2};
    for (unsigned i = 0; i < 4; ++i) {
        tap(keypad[i]);
        expect(16u << i);
        expect(0);
    }
    sendKey(SDLK_LEFT, true);
    sendKey(SDLK_KP_4, true);
    expect(32);
    sendKey(SDLK_KP_4, false);
    expect(32);
    sendKey(SDLK_LEFT, false);
    expect(0);
    settings.aKey = SDLK_KP_6;
    tap(SDLK_KP_6);
    expect(1);
    expect(0);
    settings.aKey = SDLK_K;
    tap(SDLK_Z);
    expect(0);
    tap(SDLK_K);
    expect(1);
    expect(0);
    SDL_Quit();
    std::puts("Keyboard pad tests passed: 12 mappings, 100 taps, adjacent taps, holds, repeats, chords, keypad arrows and remapping");
}
