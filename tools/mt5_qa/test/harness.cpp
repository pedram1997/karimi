// Test harness: runs the converted MQL5 indicator against simulated MetaTrader 5 data.
//   harness <datadir> [options] full <n>
//   harness <datadir> [options] live <startN> <endN> <checkEvery>
//   harness <datadir> [options] tz            (reads "fn arg..." lines from stdin)
#include "shim.h"
#include <sys/wait.h>
#include <unistd.h>
#include <fstream>
#include <iostream>
#include <sstream>

#include "pk_levels_gen.h"

struct ChartBar { long t, u; double h, l; };
static std::vector<ChartBar> g_chart;
static std::vector<datetime> a_time;
static std::vector<double> a_open, a_high, a_low, a_close;
static std::vector<long> a_tv, a_vol;
static std::vector<int> a_spread;

static void loadSeries(const std::string& dir, const char* file, ENUM_TIMEFRAMES tf) {
  std::ifstream f(dir + "/" + file);
  if (!f) return;
  ShimSeries s;
  s.tf = tf;
  long t; double h, l;
  while (f >> t >> h >> l) s.bars.push_back({t, h, l});
  SHIM().series[(int)tf] = s;
}

static void loadChart(const std::string& dir) {
  std::ifstream f(dir + "/chart.txt");
  if (!f) SHIM_FAIL("no chart.txt");
  ChartBar b;
  while (f >> b.t >> b.u >> b.h >> b.l) g_chart.push_back(b);
}

static uint64_t fnv(const std::string& s) {
  uint64_t h = 1469598103934665603ull;
  for (unsigned char c : s) { h ^= c; h *= 1099511628211ull; }
  return h;
}

static std::string dumpObjs(bool& bad) {
  std::vector<std::string> lines;
  bad = false;
  for (auto& kv : SHIM().objs) {
    const ShimObj& o = kv.second;
    char b[1024];
    if (kv.first.compare(0, 3, "PKL") != 0) bad = true;
    if (o.ip[OBJPROP_COLOR] < 0) bad = true;
    if (o.type == OBJ_TREND)
      snprintf(b, sizeof b, "L|%ld|%ld|%.6f|%.6f|c=%ld|w=%ld|s=%ld|rr=%ld|rl=%ld|bk=%ld|sel=%ld|hid=%ld", o.t[0], o.t[1],
               o.p[0], o.p[1], o.ip[OBJPROP_COLOR], o.ip[OBJPROP_WIDTH], o.ip[OBJPROP_STYLE], o.ip[OBJPROP_RAY_RIGHT],
               o.ip[OBJPROP_RAY_LEFT], o.ip[OBJPROP_BACK], o.ip[OBJPROP_SELECTABLE], o.ip[OBJPROP_HIDDEN]);
    else if (o.type == OBJ_TEXT)
      snprintf(b, sizeof b, "T|%ld|%.6f|%s|c=%ld|fs=%ld|a=%ld|f=%s|bk=%ld|sel=%ld|hid=%ld", o.t[0], o.p[0], o.text.c_str(),
               o.ip[OBJPROP_COLOR], o.ip[OBJPROP_FONTSIZE], o.ip[OBJPROP_ANCHOR], o.font.c_str(), o.ip[OBJPROP_BACK],
               o.ip[OBJPROP_SELECTABLE], o.ip[OBJPROP_HIDDEN]);
    else
      snprintf(b, sizeof b, "W|%s|c=%ld|fs=%ld|corner=%ld|a=%ld|x=%ld|y=%ld|f=%s|sel=%ld|hid=%ld", o.text.c_str(),
               o.ip[OBJPROP_COLOR], o.ip[OBJPROP_FONTSIZE], o.ip[OBJPROP_CORNER], o.ip[OBJPROP_ANCHOR],
               o.ip[OBJPROP_XDISTANCE], o.ip[OBJPROP_YDISTANCE], o.font.c_str(), o.ip[OBJPROP_SELECTABLE],
               o.ip[OBJPROP_HIDDEN]);
    lines.push_back(b);
  }
  std::sort(lines.begin(), lines.end());
  std::string r;
  for (auto& x : lines) { r += x; r += "\n"; }
  return r;
}

// Arrays as the terminal passes them: the last bar is forming, its high / low are junk
// (the indicator must never use them).
static void setVisible(int n, long delta) {
  a_time.assign((size_t)n, 0);
  a_high.assign((size_t)n, 0.0);
  a_low.assign((size_t)n, 0.0);
  a_open.assign((size_t)n, 0.0);
  a_close.assign((size_t)n, 0.0);
  a_tv.assign((size_t)n, 0);
  a_vol.assign((size_t)n, 0);
  a_spread.assign((size_t)n, 0);
  for (int i = 0; i < n; i++) {
    a_time[(size_t)i] = g_chart[(size_t)i].t;
    a_high[(size_t)i] = g_chart[(size_t)i].h;
    a_low[(size_t)i] = g_chart[(size_t)i].l;
  }
  a_high[(size_t)n - 1] = 99999999.0 - (double)(SHIM_Rand() % 1000);
  a_low[(size_t)n - 1] = 1.0 + (double)(SHIM_Rand() % 1000);
  SHIM().nowSrv = g_chart[(size_t)n - 1].t + delta;
  SHIM().nowUtc = g_chart[(size_t)n - 1].u + delta;
}

static int calc(int n, int prev) {
  return OnCalculate(n, prev, a_time.data(), a_open.data(), a_high.data(), a_low.data(), a_close.data(), a_tv.data(),
                     a_vol.data(), a_spread.data());
}

// Higher timeframe candles that arrive late (history still downloading): hidden until the
// timer has run k times.
struct LateBar { int tf; long idx; int k; bool hidden; ShimBar bar; };
static std::vector<LateBar> g_late;
static int g_timerCalls = 0;
static void timerTick() {
  OnTimer();
  g_timerCalls++;
  for (auto& L : g_late) {
    if (!L.hidden || g_timerCalls < L.k) continue;
    std::vector<ShimBar>& v = SHIM().series[L.tf].bars;
    size_t at = 0;
    while (at < v.size() && v[at].t < L.bar.t) at++;
    v.insert(v.begin() + (long)at, L.bar);
    L.hidden = false;
  }
}

static int g_retries = 0;
// Calls OnCalculate like the terminal: a return of 0 means the next call gets prev_calculated = 0.
// While the indicator waits, the 3 second timer runs (it may refresh the chart).
static int calcLoop(int n, int prev) {
  int ret = calc(n, prev);
  int guard = 0;
  while (ret == 0) {
    g_retries++;
    if (++guard > 60) SHIM_FAIL("indicator never finished");
    timerTick();
    ret = calc(n, 0);
  }
  return ret;
}

static long tfSec() { return SHIM_TfSeconds(SHIM().period); }

static long randDelta() {
  long p = tfSec();
  return (long)(SHIM_Rand() % (uint64_t)p);
}

int main(int argc, char** argv) {
  if (argc < 3) { fprintf(stderr, "usage\n"); return 2; }
  std::string dir = argv[1];
  int i = 2;
  int disconnectedSteps = 0;
  long bgChangeStep = -1;
  color bgNew = 0;
  for (; i < argc; i++) {
    std::string a = argv[i];
    if (a == "--period") SHIM().period = (ENUM_TIMEFRAMES)atoi(argv[++i]);
    else if (a == "--digits") SHIM().digits = atoi(argv[++i]);
    else if (a == "--tick") SHIM().tickSize = atof(argv[++i]);
    else if (a == "--skew") SHIM().gmtSkew = atol(argv[++i]);
    else if (a == "--bg") SHIM().bg = (color)strtoul(argv[++i], nullptr, 0);
    else if (a == "--seed") SHIM().rng = 88172645463325252ull ^ (uint64_t)atol(argv[++i]) * 2654435761ull;
    else if (a == "--chaos") SHIM().chaosShift = true;
    else if (a == "--tester") SHIM_Tester() = true;
    else if (a == "--leftover") {  // objects restored by a template / chart reload before the indicator starts
      std::string nm = argv[++i];
      SHIM_Create(string(nm.c_str()), OBJ_TREND, 1, 1.0, 2, 1.0);
      SHIM().objs[nm].ip[OBJPROP_COLOR] = 1;
    }
    else if (a == "--late") {  // --late TF INDEX K: candle INDEX (negative = from the end) of TF arrives after K timer calls
      int tf = atoi(argv[++i]);
      long idx = atol(argv[++i]);
      int k = atoi(argv[++i]);
      g_late.push_back({tf, idx, k, true, {0, 0.0, 0.0}});
    }
    else if (a == "--nojunk") SHIM().junkForming = false;
    else if (a == "--notsynced") SHIM().notSyncedCalls = atoi(argv[++i]);
    else if (a == "--disconnected") disconnectedSteps = atoi(argv[++i]);
    else if (a == "--bgchange") { bgChangeStep = atol(argv[++i]); bgNew = (color)strtoul(argv[++i], nullptr, 0); }
    else if (a == "--set") {
      std::string kv = argv[++i];
      size_t e = kv.find('=');
      if (e == std::string::npos || !PK_SetInput(kv.substr(0, e), kv.substr(e + 1))) SHIM_FAIL(("bad input " + kv).c_str());
    } else break;
  }
  std::string mode = i < argc ? argv[i++] : "";
  if (mode == "tz") {
    // fn arg... per line; prints results
    std::string line;
    while (std::getline(std::cin, line)) {
      std::istringstream ss(line);
      std::string fn; ss >> fn;
      long a = 0, b2 = 0, c = 0; ss >> a >> b2 >> c;
      if (fn == "ny") printf("%ld\n", PK_NyFromUtc(a));
      else if (fn == "utcny") printf("%ld\n", PK_UtcFromNy(a));
      else if (fn == "usdst") printf("%d\n", PK_UsDst(a) ? 1 : 0);
      else if (fn == "eudst") printf("%d\n", PK_EuDst(a) ? 1 : 0);
      else if (fn == "lbl") printf("%s\n", PK_HHMM(a).s.c_str());
      else if (fn == "civil") { int y, m, d; PK_CivilFromDays(a, y, m, d); printf("%d %d %d %d %ld\n", y, m, d, PK_Weekday(a), PK_DaysFromCivil(y, m, d)); }
      else if (fn == "srv") { g_srvBase = b2; printf("%ld\n", PK_ServerFromUtc(a)); }
      else if (fn == "unsrv") { g_srvBase = b2; printf("%ld\n", PK_UtcFromServer(a)); }
      else if (fn == "tday") {  // server day start a, base b2, closeSec c -> trading day number
        g_srvBase = b2;
        printf("%ld\n", PK_FloorDiv(PK_NyFromUtc(PK_UtcFromServer(a)) - c + PK_DAY, PK_DAY));
      } else if (fn == "base") {  // nowUtc a, server-now b2, known-base c, saved d (-999999 = none)
        long d = -999999; ss >> d;
        SHIM().nowUtc = a; SHIM().nowSrv = b2; SHIM().connected = true;
        g_srvKnown = c != -999999; if (g_srvKnown) g_srvBase = c;
        SHIM_Globals().clear(); g_srvSaved = false;
        if (d != -999999) SHIM_Globals()[PK_BaseKey().s] = (double)d;
        long base = 0;
        bool ok = PK_ReadServerBase(base);
        double sv = -999999.0; bool has = GlobalVariableGet(PK_BaseKey(), sv);
        printf("%d %ld %ld\n", ok ? 1 : 0, base, has ? (long)sv : -999999L);
      } else { fprintf(stderr, "unknown fn %s\n", fn.c_str()); return 2; }
      fflush(stdout);
    }
    return 0;
  }

  loadChart(dir);
  loadSeries(dir, "M15.txt", PERIOD_M15);
  loadSeries(dir, "M30.txt", PERIOD_M30);
  loadSeries(dir, "H1.txt", PERIOD_H1);
  loadSeries(dir, "H4.txt", PERIOD_H4);
  loadSeries(dir, "D1.txt", PERIOD_D1);
  loadSeries(dir, "W1.txt", PERIOD_W1);
  loadSeries(dir, "MN1.txt", PERIOD_MN1);
  {
    ShimSeries cs;
    cs.tf = SHIM().period;
    for (auto& b : g_chart) cs.bars.push_back({b.t, b.h, b.l});
    SHIM().series[(int)SHIM().period] = cs;  // the chart's own timeframe
  }
  for (auto& L : g_late) {
    std::vector<ShimBar>& v = SHIM().series[L.tf].bars;
    long at = L.idx < 0 ? (long)v.size() + L.idx : L.idx;
    if (at < 0 || at >= (long)v.size()) SHIM_FAIL("bad --late index");
    L.bar = v[(size_t)at];
    v.erase(v.begin() + at);
  }
  bool bad = false;

  if (mode == "full") {
    int n = atoi(argv[i++]);
    if (n <= 0 || n > (int)g_chart.size()) n = (int)g_chart.size();
    setVisible(n, i < argc ? atol(argv[i++]) : randDelta());
    if (disconnectedSteps > 0) SHIM().connected = false;
    if (OnInit() != INIT_SUCCEEDED) SHIM_FAIL("init");
    int ret = calcLoop(n, 0);
    std::string d = dumpObjs(bad);
    printf("NOW %ld %ld\nRET %d RETRIES %d SYMPERIOD %d\nPREFIX %s\nBASE %ld KNOWN %d\n", SHIM().nowSrv, SHIM().nowUtc, ret,
           g_retries, SHIM().symPeriodCalls, g_prefix.s.c_str(), g_srvBase, g_srvKnown ? 1 : 0);
    printf("%sDIGEST %016llx %s\n", d.c_str(), (unsigned long long)fnv(d), bad ? "BAD" : "OK");
    OnDeinit(0);
    printf("LEFT %zu\n", SHIM().objs.size());
    return 0;
  }

  if (mode == "live") {
    int n = atoi(argv[i++]);
    int endN = atoi(argv[i++]);
    int every = atoi(argv[i++]);
    if (endN > (int)g_chart.size()) endN = (int)g_chart.size();
    long delta = randDelta();
    setVisible(n, delta);
    if (disconnectedSteps > 0) SHIM().connected = false;
    if (OnInit() != INIT_SUCCEEDED) SHIM_FAIL("init");
    int ret = calcLoop(n, 0);
    int step = 0, checks = 0, fails = 0, tickFails = 0;
    std::string d = dumpObjs(bad);
    printf("S %d %d init %d %ld %ld %016llx\n", step, n, ret, SHIM().nowSrv, SHIM().nowUtc, (unsigned long long)fnv(d));
    while (n < endN) {
      step++;
      if (disconnectedSteps > 0 && step == disconnectedSteps) SHIM().connected = true;
      if (bgChangeStep == step) {
        SHIM().bg = bgNew;
        OnChartEvent(CHARTEVENT_CHART_CHANGE, 0, 0.0, string(""));
      }
      uint64_t r = SHIM_Rand() % 100;
      const char* type;
      long opsBefore = SHIM().ops;
      if (r < 20 && delta + 1 < tfSec()) {
        // a tick inside the same bar: nothing may change
        type = "tick";
        delta += 1 + (long)(SHIM_Rand() % (uint64_t)(tfSec() - delta - 1));
        a_high[(size_t)n - 1] = 99999999.0 - (double)(SHIM_Rand() % 1000);
        SHIM().nowSrv = g_chart[(size_t)n - 1].t + delta;
        SHIM().nowUtc = g_chart[(size_t)n - 1].u + delta;
        ret = calcLoop(n, ret);
        if (SHIM().ops != opsBefore && disconnectedSteps == 0) { tickFails++; printf("TICKFAIL step %d\n", step); }
      } else if (r < 25) {
        type = "timer";
        int sp = SHIM().symPeriodCalls;
        timerTick();
        if (SHIM().symPeriodCalls != sp) ret = calcLoop(n, 0);  // the terminal recalculates after a refresh
        if (SHIM().ops != opsBefore && disconnectedSteps == 0) { tickFails++; printf("TIMERFAIL step %d\n", step); }
      } else {
        int k = 1;
        if (r >= 95) k = 2 + (int)(SHIM_Rand() % 4);  // several bars at once (terminal busy / reconnect)
        type = k > 1 ? "burst" : "bar";
        n = std::min(endN, n + k);
        delta = randDelta();
        setVisible(n, delta);
        ret = calcLoop(n, ret);
      }
      d = dumpObjs(bad);
      if (bad) { printf("BADOBJ step %d\n", step); fails++; }
      uint64_t dg = fnv(d);
      printf("S %d %d %s %d %ld %ld %016llx\n", step, n, type, ret, SHIM().nowSrv, SHIM().nowUtc, (unsigned long long)dg);
      if ((every > 0 && step % every == 0) || n >= endN) {
        // compare with a fresh full calculation at the same moment (as after a chart refresh)
        checks++;
        fflush(stdout);
        pid_t pid = fork();
        if (pid == 0) {
          OnDeinit(0);
          if (!SHIM().objs.empty()) { printf("DEINIT LEFT %zu\n", SHIM().objs.size()); _exit(1); }
          if (OnInit() != INIT_SUCCEEDED) _exit(1);
          calcLoop(n, 0);
          bool b2 = false;
          std::string d2 = dumpObjs(b2);
          if (d2 != d || b2) {
            printf("MISMATCH step %d n %d\n--live--\n%s--full--\n%s", step, n, d.c_str(), d2.c_str());
            fflush(stdout);
            _exit(1);
          }
          _exit(0);
        }
        int status = 0;
        waitpid(pid, &status, 0);
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) fails++;
      }
    }
    OnDeinit(0);
    printf("DONE steps %d checks %d fails %d tickfails %d left %zu retries %d symperiod %d timer %d\n", step, checks,
           fails, tickFails, SHIM().objs.size(), g_retries, SHIM().symPeriodCalls, SHIM().timerOn ? 1 : 0);
    return (fails || tickFails || !SHIM().objs.empty()) ? 1 : 0;
  }
  fprintf(stderr, "unknown mode\n");
  return 2;
}
