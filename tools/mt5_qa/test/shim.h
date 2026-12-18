// Emulation of the MQL5 API used by the indicator, for testing it as C++ code.
// Time series, chart objects, clocks and terminal state are simulated and can be
// inspected and manipulated by the test harness.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <string>
#include <vector>

typedef long datetime;
typedef unsigned int color;
typedef unsigned char uchar;
typedef unsigned short ushort;
typedef unsigned int uint;
typedef unsigned long ulong;

[[noreturn]] inline void SHIM_FAIL(const char* msg) {
  fprintf(stderr, "SHIM FAILURE: %s\n", msg);
  exit(3);
}

// ---------------------------------------------------------------- string
class string {
 public:
  std::string s;
  string() {}
  string(const char* c) : s(c) {}
  string(const std::string& x) : s(x) {}
  string& operator+=(const string& o) { s += o.s; return *this; }
  string& operator+=(const char* o) { s += o; return *this; }
  friend string operator+(const string& a, const string& b) { return string(a.s + b.s); }
  friend string operator+(const string& a, const char* b) { return string(a.s + b); }
  friend string operator+(const char* a, const string& b) { return string(std::string(a) + b.s); }
  friend bool operator==(const string& a, const string& b) { return a.s == b.s; }
  friend bool operator!=(const string& a, const string& b) { return a.s != b.s; }
  friend bool operator==(const string& a, const char* b) { return a.s == b; }
  friend bool operator!=(const string& a, const char* b) { return a.s != b; }
};

inline int StringLen(const string& x) { return (int)x.s.size(); }
inline ushort StringGetCharacter(const string& x, int pos) {
  if (pos < 0 || pos >= (int)x.s.size()) return 0;
  return (ushort)(unsigned char)x.s[(size_t)pos];
}
inline string IntegerToString(long number, int str_len = 0, ushort fill = ' ') {
  std::string r = std::to_string(number);
  while ((int)r.size() < str_len) r = std::string(1, (char)fill) + r;
  return string(r);
}
inline string DoubleToString(double v, int digits = 8) {
  char b[64];
  snprintf(b, sizeof b, "%.*f", digits, v);
  return string(b);
}
inline string StringSubstr(const string& x, int start, int length = -1) {
  if (start < 0 || start >= (int)x.s.size()) return string("");
  if (length < 0) return string(x.s.substr((size_t)start));
  return string(x.s.substr((size_t)start, (size_t)length));
}
inline double MathMax(double a, double b) { return a > b ? a : b; }
inline double MathMin(double a, double b) { return a < b ? a : b; }
inline double MathRound(double v) { return std::round(v); }

// ---------------------------------------------------------------- enums
enum ENUM_TIMEFRAMES {
  PERIOD_CURRENT = 0, PERIOD_M1 = 1, PERIOD_M2 = 2, PERIOD_M3 = 3, PERIOD_M4 = 4, PERIOD_M5 = 5,
  PERIOD_M6 = 6, PERIOD_M10 = 10, PERIOD_M12 = 12, PERIOD_M15 = 15, PERIOD_M20 = 20, PERIOD_M30 = 30,
  PERIOD_H1 = 16385, PERIOD_H2 = 16386, PERIOD_H3 = 16387, PERIOD_H4 = 16388, PERIOD_H6 = 16390,
  PERIOD_H8 = 16392, PERIOD_H12 = 16396, PERIOD_D1 = 16408, PERIOD_W1 = 32769, PERIOD_MN1 = 49153
};
enum ENUM_LINE_STYLE { STYLE_SOLID = 0, STYLE_DASH = 1, STYLE_DOT = 2, STYLE_DASHDOT = 3, STYLE_DASHDOTDOT = 4 };
enum ENUM_OBJECT { OBJ_TREND = 2, OBJ_TEXT = 101, OBJ_LABEL = 102 };
enum ENUM_OBJECT_PROPERTY_INTEGER {
  OBJPROP_COLOR, OBJPROP_STYLE, OBJPROP_WIDTH, OBJPROP_BACK, OBJPROP_SELECTED, OBJPROP_SELECTABLE,
  OBJPROP_HIDDEN, OBJPROP_RAY_LEFT, OBJPROP_RAY_RIGHT, OBJPROP_TIME, OBJPROP_FONTSIZE, OBJPROP_ANCHOR,
  OBJPROP_CORNER, OBJPROP_XDISTANCE, OBJPROP_YDISTANCE, OBJPROP__COUNT
};
enum ENUM_OBJECT_PROPERTY_STRING { OBJPROP_TEXT, OBJPROP_FONT };
enum ENUM_ANCHOR_POINT {
  ANCHOR_LEFT_UPPER = 0, ANCHOR_LEFT = 1, ANCHOR_LEFT_LOWER = 2, ANCHOR_LOWER = 3, ANCHOR_RIGHT_LOWER = 4,
  ANCHOR_RIGHT = 5, ANCHOR_RIGHT_UPPER = 6, ANCHOR_UPPER = 7, ANCHOR_CENTER = 8
};
enum ENUM_BASE_CORNER { CORNER_LEFT_UPPER = 0, CORNER_LEFT_LOWER = 1, CORNER_RIGHT_LOWER = 2, CORNER_RIGHT_UPPER = 3 };
enum ENUM_CHART_PROPERTY_INTEGER { CHART_COLOR_BACKGROUND = 21 };
enum ENUM_SERIES_INFO_INTEGER { SERIES_SYNCHRONIZED = 4 };
enum ENUM_TERMINAL_INFO_INTEGER { TERMINAL_CONNECTED = 6, TERMINAL_SCREEN_DPI = 12 };
enum ENUM_CUSTOMIND_PROPERTY_STRING { INDICATOR_SHORTNAME = 0 };
enum ENUM_SYMBOL_INFO_DOUBLE { SYMBOL_TRADE_TICK_SIZE = 1 };
const int INIT_SUCCEEDED = 0;
const int CHARTEVENT_CHART_CHANGE = 9;
const color clrBlack = 0x000000;
const color clrGray = 0x808080;
const color clrWhite = 0xFFFFFF;

// ---------------------------------------------------------------- simulation state
struct ShimBar { long t; double h; double l; };
struct ShimSeries { ENUM_TIMEFRAMES tf; std::vector<ShimBar> bars; };

struct ShimObj {
  ENUM_OBJECT type;
  long t[2];
  double p[2];
  long ip[OBJPROP__COUNT];
  std::string text, font;
};

struct ShimState {
  std::map<int, ShimSeries> series;  // key = timeframe
  long nowSrv = 0;                   // simulated broker server time
  long nowUtc = 0;                   // simulated true UTC
  long gmtSkew = 0;                  // error of the computer clock (seconds)
  bool connected = true;
  int notSyncedCalls = 0;            // SeriesInfoInteger(SERIES_SYNCHRONIZED) answers 0 this many times
  bool chaosShift = false;           // iBarShift returns a random nearby index
  bool junkForming = true;           // forming higher timeframe candles return junk high / low
  uint64_t rng = 88172645463325252ull;
  color bg = clrBlack;
  ENUM_TIMEFRAMES period = PERIOD_M1;
  int digits = 2;
  double tickSize = 1.0;
  std::map<std::string, ShimObj> objs;
  long ops = 0;                      // object create / delete / change count
  long creates = 0, deletes = 0;
  int symPeriodCalls = 0;
  int redraws = 0;
  bool timerOn = false;
  uint64_t micro = 123457;
  long iTimeCalls = 0;
};
inline ShimState& SHIM() { static ShimState st; return st; }
inline uint64_t SHIM_Rand() {
  uint64_t& x = SHIM().rng;
  x ^= x << 13; x ^= x >> 7; x ^= x << 17;
  return x;
}

const string _Symbol = "US30";
#define _Period (SHIM().period)
#define _Digits (SHIM().digits)

inline long SHIM_TfSeconds(ENUM_TIMEFRAMES tf) {
  if (tf == PERIOD_CURRENT) tf = SHIM().period;
  int v = (int)tf;
  if (v < 16385) return 60L * v;
  if (v < 32769) return 3600L * (v - 16384);
  if (tf == PERIOD_W1) return 7 * 86400L;
  return 30 * 86400L;  // MN1 (MQL5 PeriodSeconds value)
}
inline int PeriodSeconds(ENUM_TIMEFRAMES tf = PERIOD_CURRENT) { return (int)SHIM_TfSeconds(tf); }

// End of a higher timeframe candle (exclusive).
inline long SHIM_CandleEnd(ENUM_TIMEFRAMES tf, long open) {
  if (tf == PERIOD_MN1) {
    long z = open / 86400 + 719468;  // days -> civil
    long era = (z >= 0 ? z : z - 146096) / 146097;
    long doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    long mp = (5 * doy + 2) / 153;
    long m = mp < 10 ? mp + 3 : mp - 9;
    long y = yoe + era * 400 + (m <= 2 ? 1 : 0);
    long ny = m == 12 ? y + 1 : y, nm = m == 12 ? 1 : m + 1;
    long yy = nm <= 2 ? ny - 1 : ny;
    long e2 = (yy >= 0 ? yy : yy - 399) / 400;
    long yoe2 = yy - e2 * 400;
    long doy2 = (153 * ((nm + 9) % 12) + 2) / 5;
    long doe2 = yoe2 * 365 + yoe2 / 4 - yoe2 / 100 + doy2;
    return (e2 * 146097 + doe2 - 719468) * 86400;
  }
  return open + SHIM_TfSeconds(tf);
}

// Number of candles visible at the simulated time (open time <= now).
inline int SHIM_Visible(const ShimSeries& s) {
  long now = SHIM().nowSrv;
  auto it = std::upper_bound(s.bars.begin(), s.bars.end(), now, [](long v, const ShimBar& b) { return v < b.t; });
  return (int)(it - s.bars.begin());
}
inline const ShimSeries* SHIM_Get(ENUM_TIMEFRAMES tf) {
  if (tf == PERIOD_CURRENT) tf = SHIM().period;
  auto it = SHIM().series.find((int)tf);
  return it == SHIM().series.end() ? nullptr : &it->second;
}

inline int iBars(const string&, ENUM_TIMEFRAMES tf) {
  const ShimSeries* s = SHIM_Get(tf);
  return s ? SHIM_Visible(*s) : 0;
}
// index from the newest visible candle (0 = newest)
inline const ShimBar* SHIM_At(ENUM_TIMEFRAMES tf, int shift, bool& forming) {
  const ShimSeries* s = SHIM_Get(tf);
  forming = false;
  if (!s) return nullptr;
  int n = SHIM_Visible(*s);
  if (shift < 0 || shift >= n) return nullptr;
  const ShimBar& b = s->bars[(size_t)(n - 1 - shift)];
  forming = SHIM_CandleEnd(s->tf, b.t) > SHIM().nowSrv;
  return &b;
}
inline datetime iTime(const string&, ENUM_TIMEFRAMES tf, int shift) {
  bool f;
  SHIM().iTimeCalls++;
  const ShimBar* b = SHIM_At(tf, shift, f);
  return b ? b->t : 0;
}
inline double iHigh(const string&, ENUM_TIMEFRAMES tf, int shift) {
  bool f;
  const ShimBar* b = SHIM_At(tf, shift, f);
  if (!b) return 0.0;
  return (f && SHIM().junkForming) ? 99999999.0 : b->h;
}
inline double iLow(const string&, ENUM_TIMEFRAMES tf, int shift) {
  bool f;
  const ShimBar* b = SHIM_At(tf, shift, f);
  if (!b) return 0.0;
  return (f && SHIM().junkForming) ? 1.0 : b->l;
}
// Index of the last candle whose open time is at or before t (-1 if none).
inline int iBarShift(const string&, ENUM_TIMEFRAMES tf, datetime t, bool exact = false) {
  const ShimSeries* s = SHIM_Get(tf);
  if (!s) return -1;
  int n = SHIM_Visible(*s);
  if (n == 0) return -1;
  auto it = std::upper_bound(s->bars.begin(), s->bars.begin() + n, t, [](long v, const ShimBar& b) { return v < b.t; });
  int idx = (int)(it - s->bars.begin()) - 1;  // ascending index
  if (idx < 0) return -1;
  if (exact && s->bars[(size_t)idx].t != t) return -1;
  int shift = n - 1 - idx;
  if (SHIM().chaosShift) {
    int d = (int)(SHIM_Rand() % 7) - 3;
    shift = std::max(0, std::min(n - 1, shift + d));
  }
  return shift;
}
inline long SeriesInfoInteger(const string&, ENUM_TIMEFRAMES, ENUM_SERIES_INFO_INTEGER) {
  if (SHIM().notSyncedCalls > 0) { SHIM().notSyncedCalls--; return 0; }
  return 1;
}
template <typename T> inline bool ArraySetAsSeries(const T*, bool flag) {
  if (flag) SHIM_FAIL("series indexing not expected");
  return true;
}

// ---------------------------------------------------------------- terminal, clocks, chart
inline int TerminalInfoInteger(ENUM_TERMINAL_INFO_INTEGER p) {
  if (p == TERMINAL_SCREEN_DPI) return 96;
  return SHIM().connected ? 1 : 0;
}
inline datetime TimeGMT() { return SHIM().nowUtc + SHIM().gmtSkew; }
inline datetime TimeTradeServer() { return SHIM().nowSrv; }
inline double SymbolInfoDouble(const string&, ENUM_SYMBOL_INFO_DOUBLE) { return SHIM().tickSize; }
inline long ChartGetInteger(long, ENUM_CHART_PROPERTY_INTEGER, int = 0) { return (long)SHIM().bg; }
inline void ChartRedraw(long = 0) { SHIM().redraws++; }
inline bool ChartSetSymbolPeriod(long, const string&, ENUM_TIMEFRAMES) { SHIM().symPeriodCalls++; return true; }
inline bool EventSetTimer(int) { SHIM().timerOn = true; return true; }
inline void EventKillTimer() { SHIM().timerOn = false; }
inline ulong GetMicrosecondCount() { SHIM().micro += 7919; return (ulong)SHIM().micro; }
inline bool IndicatorSetString(ENUM_CUSTOMIND_PROPERTY_STRING, const string&) { return true; }

// ---------------------------------------------------------------- objects
inline bool SHIM_Create(const string& name, ENUM_OBJECT type, long t1, double p1, long t2, double p2) {
  ShimState& st = SHIM();
  if (st.objs.count(name.s)) SHIM_FAIL(("object created twice: " + name.s).c_str());
  ShimObj o{};
  o.type = type;
  o.t[0] = t1; o.t[1] = t2; o.p[0] = p1; o.p[1] = p2;
  for (int i = 0; i < OBJPROP__COUNT; i++) o.ip[i] = 0;
  o.ip[OBJPROP_COLOR] = -1;  // must be set by the indicator
  o.ip[OBJPROP_WIDTH] = 1;
  o.ip[OBJPROP_RAY_RIGHT] = (type == OBJ_TREND) ? 1 : 0;  // MT5 default: trend lines have a right ray
  o.ip[OBJPROP_SELECTABLE] = 1;
  o.ip[OBJPROP_FONTSIZE] = 10;
  st.objs[name.s] = o;
  st.ops++; st.creates++;
  return true;
}
inline bool ObjectCreate(long, const string& name, ENUM_OBJECT type, int, datetime t1, double p1) {
  return SHIM_Create(name, type, t1, p1, 0, 0.0);
}
inline bool ObjectCreate(long, const string& name, ENUM_OBJECT type, int, datetime t1, double p1, datetime t2, double p2) {
  return SHIM_Create(name, type, t1, p1, t2, p2);
}
inline bool ObjectSetInteger(long, const string& name, ENUM_OBJECT_PROPERTY_INTEGER prop, long v) {
  auto it = SHIM().objs.find(name.s);
  if (it == SHIM().objs.end()) return false;
  if (prop == OBJPROP_TIME) it->second.t[0] = v; else it->second.ip[prop] = v;
  SHIM().ops++;
  return true;
}
inline bool ObjectSetInteger(long, const string& name, ENUM_OBJECT_PROPERTY_INTEGER prop, int mod, long v) {
  auto it = SHIM().objs.find(name.s);
  if (it == SHIM().objs.end()) return false;
  if (prop == OBJPROP_TIME) {
    if (mod < 0 || mod > 1) SHIM_FAIL("bad time modifier");
    it->second.t[mod] = v;
  } else {
    it->second.ip[prop] = v;
  }
  SHIM().ops++;
  return true;
}
inline bool ObjectSetString(long, const string& name, ENUM_OBJECT_PROPERTY_STRING prop, const string& v) {
  auto it = SHIM().objs.find(name.s);
  if (it == SHIM().objs.end()) return false;
  // Like MetaTrader 5 (seen in its Strategy Tester): an object keeps at most 63 characters of text.
  if (prop == OBJPROP_TEXT) it->second.text = v.s.substr(0, 63); else it->second.font = v.s;
  SHIM().ops++;
  return true;
}
inline bool ObjectDelete(long, const string& name) {
  if (SHIM().objs.erase(name.s) == 0) return false;
  SHIM().ops++; SHIM().deletes++;
  return true;
}
inline int ObjectFind(long, const string& name) { return SHIM().objs.count(name.s) ? 0 : -1; }
inline int ObjectsDeleteAll(long, const string& prefix, int = -1, int = -1) {
  int n = 0;
  for (auto it = SHIM().objs.begin(); it != SHIM().objs.end();) {
    if (it->first.compare(0, prefix.s.size(), prefix.s) == 0) { it = SHIM().objs.erase(it); n++; }
    else ++it;
  }
  if (n) { SHIM().ops++; SHIM().deletes += n; }
  return n;
}

// C'r,g,b' color literal (MQL5 colors are 0x00BBGGRR)
#define PK_C(r, g, b) ((color)((r) | ((g) << 8) | ((b) << 16)))

enum ENUM_MQL_INFO_INTEGER { MQL_TESTER = 6 };
inline bool& SHIM_Tester() { static bool t = false; return t; }
inline int MQLInfoInteger(ENUM_MQL_INFO_INTEGER) { return SHIM_Tester() ? 1 : 0; }

// terminal global variables / account info (used for the saved broker offset)
enum ENUM_ACCOUNT_INFO_STRING { ACCOUNT_SERVER = 3 };
inline std::string& SHIM_Server() { static std::string v = "Demo-Server"; return v; }
inline string AccountInfoString(ENUM_ACCOUNT_INFO_STRING) { return string(SHIM_Server()); }
inline std::map<std::string, double>& SHIM_Globals() { static std::map<std::string, double> m; return m; }
inline long& SHIM_GlobalSets() { static long n = 0; return n; }
inline datetime GlobalVariableSet(const string& n, double v) { SHIM_Globals()[n.s] = v; SHIM_GlobalSets()++; return SHIM().nowSrv; }
inline bool GlobalVariableGet(const string& n, double& v) {
  std::map<std::string, double>::iterator it = SHIM_Globals().find(n.s);
  if (it == SHIM_Globals().end()) return false;
  v = it->second; return true; }
