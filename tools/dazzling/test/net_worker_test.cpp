// Lazy network-worker tests, run as two processes by worker_task_test.py.
// The client first tries to connect with nothing listening, which has to
// leave it disconnected with no NET thread; the runner then starts the host
// and the same client process retries. That order covers the failed
// handshake's destroyed host, the retry, and single thread ownership in a
// way a host-first test couldn't.

#include <nitro.h>
#include <simulator/sim.h>
#include <simulator/sim_net.h>
#include <simulator/wmsp_indicate.h>
#include <SDL3/SDL.h>
#include <dirent.h>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" {
static SIM_config_type config;
SIM_config_type *SIM_GetConfigPtr() { return &config; }
void OS_GetOwnerInfo(OSOwnerInfo *info) { memset(info, 0, sizeof(*info)); }
void WMSP_Indicate(SIM_WMSP_Indicate_t *) {}
void WMSP_IndicateSendBeacon() {}
void SIM_handleAssertionFailure(const char *file, unsigned line, const char *exp) {
  printf("FAIL assert %s:%u %s\n", file, line, exp);
}
void SIM_handleAssertionFailureMsg(const char *file, unsigned line, const char *, ...) {
  printf("FAIL assert %s:%u\n", file, line);
}
}

static int failures;
static void Check(bool ok, const char *what) {
  if (!ok) { ++failures; printf("FAIL %s\n", what); }
}
static int NetThreads() {
  int n = 0;
  if (DIR *dir = opendir("/proc/self/task")) {
    while (dirent *e = readdir(dir)) {
      std::string path = std::string("/proc/self/task/") + e->d_name + "/comm";
      if (FILE *f = fopen(path.c_str(), "r")) {
        char comm[64] = {};
        if (fgets(comm, sizeof(comm), f) && std::string(comm) == "NET\n") ++n;
        fclose(f);
      }
    }
    closedir(dir);
  }
  return n;
}
static void Ready() { printf("READY\n"); fflush(stdout); }

int main(int argc, char **argv) {
  SIM_Net_Init();
  Check(NetThreads() == 0, "boot creates no NET thread");
  if (argc > 1 && std::string(argv[1]) == "host-fault") {
    Check(!SIM_Net_StartHost(), "host rolls back when the thread can't start");
    Check(SIM_Net_GetCurrentState() == SIM_NET_STATE_DISCONNECTED, "rollback stays disconnected");
    Check(NetThreads() == 0, "rollback leaves no NET thread");
    Check(SIM_Net_StartHost(), "host retry after thread failure");
    Check(NetThreads() == 1, "retry creates the NET thread");
  } else if (argc > 1 && std::string(argv[1]) == "host") {
    Check(SIM_Net_StartHost(), "host starts");
    Check(NetThreads() == 1, "host creates exactly one NET thread");
    Check(!SIM_Net_StartHost(), "second host refused");
    Check(NetThreads() == 1, "still one NET thread");
    Ready();
    getchar();   // the runner lets the client connect first
    for (int i = 0; i < 100 && SIM_Net_GetPlayerCount() < 2; ++i) SDL_Delay(50);
    printf("host players %d\n", SIM_Net_GetPlayerCount());
    Check(SIM_Net_GetPlayerCount() >= 2, "host worker serviced the client");
  } else {
    char ip[] = "127.0.0.1";
    Check(!SIM_Net_StartClient(ip), "client with nothing listening fails");
    Check(SIM_Net_GetCurrentState() == SIM_NET_STATE_DISCONNECTED, "failure stays disconnected");
    Check(NetThreads() == 0, "failed handshake creates no NET thread");
    Ready();
    getchar();   // the runner starts the host now
    Check(SIM_Net_StartClient(ip), "client retry connects");
    Check(SIM_Net_GetCurrentState() == SIM_NET_STATE_CLIENT, "client state");
    Check(NetThreads() == 1, "client creates exactly one NET thread");
    Check(!SIM_Net_StartClient(ip), "second client refused");
    Check(!SIM_Net_StartHost(), "host after client refused");
    Check(NetThreads() == 1, "still one NET thread");
    SDL_Delay(500);   // let the worker take the player list
    printf("client players %d id %d\n", SIM_Net_GetPlayerCount(), SIM_Net_GetCurrentPlayerID());
  }
  printf("net_worker_test %s: %d failures\n", argc > 1 ? argv[1] : "client", failures);
  fflush(stdout);
  return failures ? 1 : 0;
}
