/* Direct tests for the SDK 4 card and cartridge task workers.
 *
 * Normal port saves bypass the card worker, so a scenario can't prove these
 * paths. This program links the real worker objects from a build, gives them
 * thread stubs, and enqueues work itself: a first job racing the first wait,
 * repeated jobs, completion callbacks that post the next job, cartridge
 * shutdown and re-initialization (including from the end callback), and an
 * idle stretch that has to contain no OS_SleepThread polls at all.
 * worker_task_test.py builds and runs it. */

#include <nitro.h>
#include <SDL3/SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "card_common.h"

static int failures, checks;
static void Check(int ok, const char *what, long long got, long long want)
{
    ++checks;
    if (!ok) { ++failures; printf("FAIL %s: got %lld, want %lld\n", what, got, want); }
}
static void Eq(const char *what, long long got, long long want) { Check(got == want, what, got, want); }

/* ---- thread and platform stubs ---- */

u8 s_HW_MAIN_MEM[0x2000000];
u8 s_HW_MAIN_MEM_SYSTEM[HW_MAIN_MEM_SYSTEM_SIZE];
static SDL_AtomicInt sleep_polls;
static _Thread_local OSThread *current_thread;

OSThread *WIN_OS_GetCurrentThread(void) { return current_thread; }
BOOL OS_IsThreadAvailable(void) { return TRUE; }
OSIntrMode OS_DisableInterrupts(void) { return 0; }
OSIntrMode OS_RestoreInterrupts(OSIntrMode state) { (void)state; return 0; }
void OS_SleepThread(OSThreadQueue *queue)
{
    (void)queue;
    SDL_AddAtomicInt(&sleep_polls, 1);
    SDL_Delay(1);
}
void OS_WakeupThread(OSThreadQueue *queue) { (void)queue; }
void OS_WakeupThreadDirect(OSThread *thread) { (void)thread; }
BOOL OS_SetThreadPriority(OSThread *thread, u32 priority) { (void)thread; (void)priority; return TRUE; }
void OS_ExitThread(void) {}
void OS_Terminate(void) { printf("FAIL OS_Terminate called\n"); exit(1); }
BOOL OS_LockCard(u16 id) { (void)id; return TRUE; }
BOOL OS_UnlockCard(u16 id) { (void)id; return TRUE; }
void DC_FlushRange(const void *p, u32 n) { (void)p; (void)n; }
void DC_InvalidateRange(void *p, u32 n) { (void)p; (void)n; }
void DC_WaitWriteBufferEmpty(void) {}
void MI_CpuCopy8(const void *src, void *dst, u32 n) { memcpy(dst, src, n); }
void MI_CpuFill8(void *dst, u8 value, u32 n) { memset(dst, value, n); }
void SIM_G3_NotifyTexVramWrite(const void *dest, size_t size) { (void)dest; (void)size; }
BOOL CARD_TryWaitBackupAsync(void) { return CARDi_TryWaitAsync(); }
BOOL CARD_WaitBackupAsync(void) { return CARDi_WaitAsync(); }
void PXI_SetFifoRecvCallback(int tag, PXIFifoCallback callback) { (void)tag; (void)callback; }

typedef struct { OSThread *thread; void (*func)(void *); void *arg; } ThreadStart;
static int RunThread(void *data)
{
    ThreadStart *start = data;
    current_thread = start->thread;
    start->func(start->arg);
    free(start);
    return 0;
}
void OS_CreateThreadDebug(OSThread *thread, void (*func)(void *), void *arg,
                          void *stack, u32 stackSize, u32 prio, const char *name,
                          const char *filename, u32 line)
{
    (void)stack; (void)stackSize; (void)prio; (void)filename; (void)line;
    ThreadStart *start = malloc(sizeof(*start));
    start->thread = thread; start->func = func; start->arg = arg;
    if (!SDL_CreateThread(RunThread, name, start)) { printf("FAIL thread create\n"); exit(1); }
}

/* ---- shared waiting ---- */

static SDL_Semaphore *done;
static void Wait(const char *what)
{
    Check(SDL_WaitSemaphoreTimeout(done, 5000), what, 0, 1);
}

/* ---- card worker ---- */

static SDL_AtomicInt card_runs, card_sum, card_chain_left;
static void CardTask(CARDiCommon *p)
{
    SDL_AddAtomicInt(&card_runs, 1);
    SDL_AddAtomicInt(&card_sum, (int)p->src);
    CARDi_EndTask(p, TRUE);   /* every real task core ends this way */
}
static void CardDone(void *arg) { (void)arg; SDL_SignalSemaphore(done); }
static void PostCard(int value, MIDmaCallback callback)
{
    CARDi_WaitTask(&cardi_common, callback, NULL);
    cardi_common.src = (u32)value;
    cardi_common.dst = 0;
    cardi_common.len = 1;
    CARDi_SetTask(CardTask);
}
static void CardChainDone(void *arg)
{
    (void)arg;
    if (SDL_AddAtomicInt(&card_chain_left, -1) > 1)
        PostCard(1, CardChainDone);   /* reentrant post from the callback */
    else
        SDL_SignalSemaphore(done);
}

/* ---- cartridge worker ---- */

static CTRDGiTaskWork ctrdg_work;
static SDL_AtomicInt ctrdg_runs, ctrdg_sum, ctrdg_chain_left;
static u32 CtrdgTask(CTRDGTaskInfo *info)
{
    SDL_AddAtomicInt(&ctrdg_runs, 1);
    SDL_AddAtomicInt(&ctrdg_sum, info->sec_num);
    return info->sec_num * 2;
}
static u32 CtrdgDone(CTRDGTaskInfo *info)
{
    Eq("cartridge result reaches the callback", info->result, info->sec_num * 2);
    SDL_SignalSemaphore(done);
    return 0;
}
static void PostCtrdg(int value, CTRDG_TASK_FUNC callback)
{
    CTRDGTaskInfo info;
    memset(&info, 0, sizeof(info));
    info.sec_num = (u16)value;
    CTRDGi_SetTask(&info, CtrdgTask, callback);
}
static u32 CtrdgChainDone(CTRDGTaskInfo *info)
{
    (void)info;
    if (SDL_AddAtomicInt(&ctrdg_chain_left, -1) > 1)
        PostCtrdg(1, CtrdgChainDone);
    else
        SDL_SignalSemaphore(done);
    return 0;
}
static u32 EndDone(CTRDGTaskInfo *info) { (void)info; SDL_SignalSemaphore(done); return 0; }
static u32 EndReinitDone(CTRDGTaskInfo *info)
{
    (void)info;
    CTRDGi_InitTaskThread(&ctrdg_work);   /* reinit from the end callback */
    PostCtrdg(7, CtrdgDone);
    return 0;
}

int main(void)
{
    done = SDL_CreateSemaphore(0);
    Check(done != NULL, "semaphore", 0, 1);

    /* Card: initialization keeps its availability meaning, and the first job
     * races the worker's first wait. */
    cardi_common.flag = CARD_STAT_INIT;
    CARDi_InitCommon();
    Eq("card available", CARD_IsAvailable(), 1);
    PostCard(5, CardDone);
    Wait("card first job");
    Eq("card first job ran once", SDL_GetAtomicInt(&card_runs), 1);
    for (int i = 0; i < 200; ++i) { PostCard(1, CardDone); Wait("card repeated job"); }
    SDL_SetAtomicInt(&card_chain_left, 50);
    PostCard(1, CardChainDone);
    Wait("card callback chain");
    Eq("card jobs", SDL_GetAtomicInt(&card_runs), 251);
    Eq("card task data arrived intact", SDL_GetAtomicInt(&card_sum), 255);
    Eq("card idle again", CARDi_TryWaitAsync(), 1);
    /* A synchronous path ends its own task on this thread. */
    CARDi_WaitTask(&cardi_common, NULL, NULL);
    CARDi_EndTask(&cardi_common, TRUE);
    Eq("card sync end", CARDi_TryWaitAsync(), 1);

    /* Cartridge, the same shapes plus shutdown and re-initialization. */
    CTRDGi_InitTaskThread(&ctrdg_work);
    Eq("cartridge available", CTRDGi_IsTaskAvailable(), 1);
    PostCtrdg(3, CtrdgDone);
    Wait("cartridge first job");
    for (int i = 0; i < 200; ++i) { PostCtrdg(1, CtrdgDone); Wait("cartridge repeated job"); }
    SDL_SetAtomicInt(&ctrdg_chain_left, 50);
    PostCtrdg(1, CtrdgChainDone);
    Wait("cartridge callback chain");
    Eq("cartridge jobs", SDL_GetAtomicInt(&ctrdg_runs), 251);

    CTRDGi_EndTaskThread(EndDone);
    Wait("cartridge end");
    Eq("cartridge unavailable after end", CTRDGi_IsTaskAvailable(), 0);
    CTRDGi_InitTaskThread(&ctrdg_work);   /* may have to wait the old worker out */
    Eq("cartridge available after reinit", CTRDGi_IsTaskAvailable(), 1);
    PostCtrdg(4, CtrdgDone);
    Wait("cartridge job after reinit");

    CTRDGi_EndTaskThread(EndReinitDone);
    Wait("cartridge job posted from the end callback");
    Eq("cartridge still available", CTRDGi_IsTaskAvailable(), 1);
    PostCtrdg(2, CtrdgDone);
    Wait("cartridge job after callback reinit");
    Eq("cartridge jobs in all", SDL_GetAtomicInt(&ctrdg_runs), 254);

    /* Both workers are parked, not polling. */
    const int polls = SDL_GetAtomicInt(&sleep_polls);
    SDL_Delay(300);
    if (getenv("WORKER_FAULT")) {
        /* The poll fallback still ran every job above; it's meant to poll. */
        Check(polls > 0, "condition failure kept the poll fallback", polls, 1);
    } else {
        Eq("no idle OS_SleepThread polls", SDL_GetAtomicInt(&sleep_polls), polls);
        Eq("no polls ever happened", polls, 0);
    }

    CTRDGi_EndTaskThread(EndDone);
    Wait("cartridge final end");
    printf("worker_task_test: %d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
