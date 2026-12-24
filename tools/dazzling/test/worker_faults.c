/* LD_PRELOAD fault injection for worker_task_test.py. WORKER_FAULT=condition
 * makes every SDL condition allocation fail, which keeps their mutexes and puts the card and cartridge
 * workers back on a locked poll; WORKER_FAULT=mutex fails the mutexes
 * themselves, which leaves the allocation-free spinlock; WORKER_FAULT=net_thread fails the
 * first NET thread creation, which a host start has to roll back cleanly. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*ConditionFn)(void);
typedef void *(*ThreadFn)(void *, const char *, void *, void *, void *);

void *SDL_CreateCondition(void)
{
    const char *fault = getenv("WORKER_FAULT");
    if (fault && strcmp(fault, "condition") == 0) return NULL;
    return ((ConditionFn)dlsym(RTLD_NEXT, "SDL_CreateCondition"))();
}

void *SDL_CreateMutex(void)
{
    const char *fault = getenv("WORKER_FAULT");
    if (fault && strcmp(fault, "mutex") == 0) return NULL;
    return ((ConditionFn)dlsym(RTLD_NEXT, "SDL_CreateMutex"))();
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
