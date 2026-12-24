/* LD_PRELOAD fault injection for worker_task_test.py. WORKER_FAULT=wake,
 * once the harness arms it, fails the wake condition the card and cartridge
 * workers ask for, which puts them on a locked poll;
 * WORKER_FAULT=net_thread fails the first NET thread creation, which a
 * host start has to roll back cleanly. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*ConditionFn)(void);
typedef void *(*ThreadFn)(void *, const char *, void *, void *, void *);

void *SDL_CreateCondition(void)
{
    const char *fault = getenv("WORKER_FAULT");
    if (fault && strcmp(fault, "wake") == 0)
        return NULL;
    return ((ConditionFn)dlsym(RTLD_NEXT, "SDL_CreateCondition"))();
}

void *SDL_CreateThreadRuntime(void *fn, const char *name, void *data,
                              void *begin, void *end)
{
    const char *fault = getenv("WORKER_FAULT");
    static int failed;
    if (fault && strcmp(fault, "net_thread") == 0 && name &&
        strcmp(name, "NET") == 0 && !failed) {
        failed = 1;
        return NULL;
    }
    return ((ThreadFn)dlsym(RTLD_NEXT, "SDL_CreateThreadRuntime"))(fn, name, data, begin, end);
}
