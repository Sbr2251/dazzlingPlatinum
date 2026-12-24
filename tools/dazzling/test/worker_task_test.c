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

static SDL_AtomicInt failures, checks;   /* callbacks check from the worker */
static void Check(int ok, const char *what, long long got, long long want)
{
    SDL_AddAtomicInt(&checks, 1);
    if (!ok) { SDL_AddAtomicInt(&failures, 1);
               printf("FAIL %s: got %lld, want %lld\n", what, got, want); }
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
static OSThread *created_threads[16];
static SDL_AtomicInt created_count, unstarted_wakes, reuse_in_teardown, exit_calls, tearing_down;
void OS_WakeupThreadDirect(OSThread *thread)
{
    for (int i = 0; i < SDL_GetAtomicInt(&created_count); ++i)
        if (created_threads[i] == thread) return;
    SDL_AddAtomicInt(&unstarted_wakes, 1);   /* the real wake spins on this */
}
BOOL OS_SetThreadPriority(OSThread *thread, u32 priority) { (void)thread; (void)priority; return TRUE; }
void OS_ExitThread(void)
{
    SDL_AddAtomicInt(&exit_calls, 1);
    if (getenv("WORKER_DELAY_TEARDOWN")) {
        SDL_SetAtomicInt(&tearing_down, 1);
        SDL_Delay(300);   /* the OS list removal the real exit still owes */
    }
}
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
    if (getenv("WORKER_DELAY_TEARDOWN")) SDL_Delay(100);
    SDL_SetAtomicInt(&tearing_down, 0);   /* trampoline writes land last */
    free(start);
    return 0;
}
void OS_CreateThreadDebug(OSThread *thread, void (*func)(void *), void *arg,
                          void *stack, u32 stackSize, u32 prio, const char *name,
                          const char *filename, u32 line)
{
    (void)stack; (void)stackSize; (void)prio; (void)filename; (void)line;
    if (SDL_GetAtomicInt(&tearing_down)) SDL_AddAtomicInt(&reuse_in_teardown, 1);
    { int seen = 0;
      for (int i = 0; i < SDL_GetAtomicInt(&created_count); ++i)
          seen |= created_threads[i] == thread;
      if (!seen) created_threads[SDL_AddAtomicInt(&created_count, 1)] = thread; }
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

static CTRDGiTaskWork ctrdg_work_b;
static SDL_Semaphore *gate, *init_done_sem;
static u32 EndSecondDone(CTRDGTaskInfo *info) { (void)info; SDL_SignalSemaphore(done); return 0; }
static u32 EndReendDone(CTRDGTaskInfo *info)
{
    (void)info;
    CTRDGi_InitTaskThread(&ctrdg_work);
    CTRDGi_EndTaskThread(EndSecondDone);   /* a fresh end, not the old one */
    return 0;
}
static u32 EndRaceDone(CTRDGTaskInfo *info)
{
    (void)info;
    SDL_SignalSemaphore(gate);       /* release the competing initializer */
    SDL_Delay(150);                  /* it is now waiting on the old worker */
    CTRDGi_InitTaskThread(&ctrdg_work);
    PostCtrdg(7, CtrdgDone);
    return 0;
}
static int ExternalInit(void *arg)
{
    (void)arg;
    SDL_WaitSemaphore(gate);
    CTRDGi_InitTaskThread(&ctrdg_work_b);
    SDL_SignalSemaphore(init_done_sem);
    return 0;
}
static u32 EndReinitB(CTRDGTaskInfo *info)
{
    (void)info;
    CTRDGi_InitTaskThread(&ctrdg_work_b);
    PostCtrdg(9, CtrdgDone);
    return 0;
}
static SDL_Semaphore *card_started, *card_gate;
static SDL_AtomicInt cancel_taken, cancel_runs;
static void CardCancelTask(CARDiCommon *p)
{
    SDL_AddAtomicInt(&cancel_runs, 1);
    SDL_SignalSemaphore(card_started);
    SDL_WaitSemaphore(card_gate);
    /* The backup cores take a cancellation exactly this way. */
    if ((CARDi_FlagClear(CARD_STAT_CANCEL) & CARD_STAT_CANCEL) != 0)
        SDL_AddAtomicInt(&cancel_taken, 1);
    CARDi_EndTask(p, TRUE);
}
static void CardCancelDone(void *arg)
{
    (void)arg;
    PostCard(3, CardDone);   /* repost from the cancelled completion */
}
static SDL_Semaphore *start_gate;
static int ColdCardInit(void *arg)
{
    (void)arg;
    SDL_WaitSemaphore(start_gate);
    (void)CARDi_FlagSet(CARD_STAT_INIT);
    CARDi_InitCommon();
    return 0;
}
static int ColdCardQuery(void *arg)
{
    (void)arg;
    SDL_WaitSemaphore(start_gate);
    for (int i = 0; i < 20000; ++i) (void)CARD_IsAvailable();
    return 0;
}
static int ColdCtrdgInit(void *arg)
{
    (void)arg;
    SDL_WaitSemaphore(start_gate);
    CTRDGi_InitTaskThread(&ctrdg_work);
    return 0;
}
static int ColdCtrdgQuery(void *arg)
{
    (void)arg;
    SDL_WaitSemaphore(start_gate);
    for (int i = 0; i < 20000; ++i) (void)CTRDGi_IsTaskAvailable();
    return 0;
}
static void ArmWakeFault(void)
{
    /* The harness's own semaphores exist by now, so the fault shim can
     * fail every semaphore the workers ask for. */
    if (getenv("WORKER_FAULT")) setenv("WORKER_FAULT_ARMED", "1", 1);
}
static int ModeMain(const char *mode)
{
    done = SDL_CreateSemaphore(0);
    gate = SDL_CreateSemaphore(0);
    init_done_sem = SDL_CreateSemaphore(0);
    start_gate = SDL_CreateSemaphore(0);
    card_started = SDL_CreateSemaphore(0);
    card_gate = SDL_CreateSemaphore(0);
    ArmWakeFault();
    if (!strcmp(mode, "cold-card") || !strcmp(mode, "cold-ctrdg")) {
        int card = mode[5] == 'c' && mode[6] == 'a';
        SDL_Thread *a = SDL_CreateThread(card ? ColdCardInit : ColdCtrdgInit,
                                         "cold-init", NULL);
        SDL_Thread *b = SDL_CreateThread(card ? ColdCardQuery : ColdCtrdgQuery,
                                         "cold-query", NULL);
        SDL_SignalSemaphore(start_gate);
        SDL_SignalSemaphore(start_gate);   /* both arrive cold, together */
        SDL_WaitThread(a, NULL);
        SDL_WaitThread(b, NULL);
        if (card) {
            SDL_SetAtomicInt(&card_chain_left, 20);
            PostCard(1, CardChainDone);    /* first post, callback reposts */
            Wait("cold card chain");
            Eq("cold card jobs", SDL_GetAtomicInt(&card_runs), 20);
        } else {
            SDL_SetAtomicInt(&ctrdg_chain_left, 20);
            PostCtrdg(1, CtrdgChainDone);
            Wait("cold cartridge chain");
            CTRDGi_EndTaskThread(EndDone);
            Wait("cold cartridge end");
            CTRDGi_InitTaskThread(&ctrdg_work_b);   /* restart, other block */
            PostCtrdg(2, CtrdgDone);
            Wait("job after cold restart");
        }
        printf("worker_task_test %s: %d checks, %d failures\n", mode, SDL_GetAtomicInt(&checks), SDL_GetAtomicInt(&failures));
        return SDL_GetAtomicInt(&failures) ? 1 : 0;
    }
    if (!strcmp(mode, "card-cancel")) {
        (void)CARDi_FlagSet(CARD_STAT_INIT);
        CARDi_InitCommon();
        for (int i = 0; i < 50; ++i) {
            CARDi_WaitTask(&cardi_common, CardCancelDone, NULL);
            cardi_common.src = 1;
            CARDi_SetTask(CardCancelTask);
            SDL_WaitSemaphore(card_started);
            (void)CARDi_FlagSet(CARD_STAT_CANCEL);   /* cancel mid-task */
            SDL_SignalSemaphore(card_gate);
            Wait("cancelled completion reposted");
        }
        Eq("every cancellation taken once", SDL_GetAtomicInt(&cancel_taken), 50);
        Eq("no task ran twice", SDL_GetAtomicInt(&cancel_runs), 50);
        Eq("every repost ran", SDL_GetAtomicInt(&card_runs), 50);
        Eq("card idle", CARDi_TryWaitAsync(), 1);
        printf("worker_task_test %s: %d checks, %d failures\n", mode, SDL_GetAtomicInt(&checks), SDL_GetAtomicInt(&failures));
        return SDL_GetAtomicInt(&failures) ? 1 : 0;
    }
    CTRDGi_InitTaskThread(&ctrdg_work);
    PostCtrdg(1, CtrdgDone);
    Wait("mode first job");
    if (!strcmp(mode, "race-init")) {
        SDL_Thread *t = SDL_CreateThread(ExternalInit, "initializer", NULL);
        CTRDGi_EndTaskThread(EndRaceDone);
        Wait("job posted by the end callback");
        Check(SDL_WaitSemaphoreTimeout(init_done_sem, 1500),
              "competing initializer returned", 0, 1);
        SDL_WaitThread(t, NULL);
    } else if (!strcmp(mode, "second-end")) {
        CTRDGi_EndTaskThread(EndReendDone);
        Check(SDL_WaitSemaphoreTimeout(done, 1500), "second end callback fired", 0, 1);
        Eq("unavailable after second end", CTRDGi_IsTaskAvailable(), 0);
        CTRDGi_InitTaskThread(&ctrdg_work);
        PostCtrdg(2, CtrdgDone);
        Wait("job after second end");
    } else if (!strcmp(mode, "distinct")) {
        CTRDGi_EndTaskThread(EndReinitB);
        Wait("job on the distinct block");
        Eq("no wake of a never-started thread", SDL_GetAtomicInt(&unstarted_wakes), 0);
        CTRDGi_EndTaskThread(EndDone);
        Wait("distinct block end");
        CTRDGi_InitTaskThread(&ctrdg_work);
        PostCtrdg(2, CtrdgDone);
        Wait("job back on the first block");
    } else if (!strcmp(mode, "teardown")) {
        CTRDGi_EndTaskThread(EndDone);
        CTRDGi_InitTaskThread(&ctrdg_work);   /* races the old teardown */
        PostCtrdg(2, CtrdgDone);
        Wait("job after delayed teardown");
        Eq("thread storage never reused in teardown", SDL_GetAtomicInt(&reuse_in_teardown), 0);
        Eq("worker never exits", SDL_GetAtomicInt(&exit_calls), 0);
    } else {
        printf("unknown mode %s\n", mode);
        return 2;
    }
    printf("worker_task_test %s: %d checks, %d failures\n", mode, SDL_GetAtomicInt(&checks), SDL_GetAtomicInt(&failures));
    return SDL_GetAtomicInt(&failures) ? 1 : 0;
}

int main(int argc, char **argv)
{
    if (argc > 1) return ModeMain(argv[1]);
    done = SDL_CreateSemaphore(0);
    Check(done != NULL, "semaphore", 0, 1);
    ArmWakeFault();

    /* Card: initialization keeps its availability meaning, and the first job
     * races the worker's first wait. */
    (void)CARDi_FlagSet(CARD_STAT_INIT);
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
    printf("worker_task_test: %d checks, %d failures\n", SDL_GetAtomicInt(&checks), SDL_GetAtomicInt(&failures));
    return SDL_GetAtomicInt(&failures) ? 1 : 0;
}
