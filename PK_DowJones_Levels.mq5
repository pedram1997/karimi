//+------------------------------------------------------------------+
//|                                     pk_dowjones_Levels 15m-1Y    |
//|                                     Author: pk_dowjones          |
//+------------------------------------------------------------------+
//| MetaTrader 5 version of the TradingView indicator                |
//| "pk_dowjones_Levels 15m-1Y", with the same logic.                |
//|                                                                  |
//| High / low / mid levels around the New York session:             |
//|  - Previous year, previous 3 months, previous month, previous    |
//|    week and previous day                                         |
//|  - One 4H, one 1H, one 30m and one 15m candle at a time: first   |
//|    the candle right before the NY open, then the last completed  |
//|    candle inside the NY session (each newly closed candle        |
//|    deletes and replaces the previous one)                        |
//| All session math runs in New York time (US daylight saving       |
//| rules), so the weeks where US and European clocks change on      |
//| different dates are handled automatically.                       |
//| Works with any broker: the broker server time zone is read from  |
//| the broker clock (or can be set by hand).                        |
//| Times printed on the chart use the "Label time zone" input.      |
//| A level appears only after its candle has fully closed and never |
//| changes.                                                         |
//| Indicator only: it has no trading functions and never opens,     |
//| changes or closes orders or positions.                           |
//+------------------------------------------------------------------+
#property copyright   "pk_dowjones"
#property version     "1.00"
#property description "pk_dowjones_Levels 15m-1Y: New York session high / low / mid levels"
#property description "(previous year, 3 months, month, week, day and the 4H, 1H, 30m, 15m candles)."
#property description "Indicator only: no trading functions. Works with any broker."
#property indicator_chart_window
#property indicator_buffers 0
#property indicator_plots   0

//+------------------------------------------------------------------+
//| Constants                                                        |
//+------------------------------------------------------------------+
#define PK_HOUR       3600
#define PK_DAY        86400
#define PK_MAX_LINES  500
#define PK_MAX_DAYS   16
#define PK_MAX_SETS   1024
#define PK_NACC       8
#define PK_TEXT_MAX   63  // MetaTrader 5 keeps at most 63 characters of an object's text
#define PK_WARN_LINES 4

// Level kinds (same numbers as the TradingView version)
#define PK_KIND_PW    0   // previous week
#define PK_KIND_PD    1   // previous day
#define PK_KIND_PRE4  2   // 4H candle before the NY open
#define PK_KIND_PRE1  3   // 1H candle before the NY open
#define PK_KIND_S4    4   // last completed 4H candle inside the NY session
#define PK_KIND_S1    5   // last completed 1H candle inside the NY session
#define PK_KIND_PRE30 6   // 30m candle before the NY open
#define PK_KIND_S30   7   // last completed 30m candle inside the NY session
#define PK_KIND_PM    8   // previous month
#define PK_KIND_PRE15 9   // 15m candle before the NY open
#define PK_KIND_S15   10  // last completed 15m candle inside the NY session
#define PK_KIND_P3M   11  // previous 3 months
#define PK_KIND_PY    12  // previous year

// Time windows of the "From NY open" basis, in the order their levels are added
#define PK_A_P4       0
#define PK_A_P1       1
#define PK_A_S4       2
#define PK_A_S1       3
#define PK_A_P30      4
#define PK_A_S30      5
#define PK_A_P15      6
#define PK_A_S15      7

//+------------------------------------------------------------------+
//| Input choices                                                    |
//+------------------------------------------------------------------+
enum PK_LABEL_TZ
  {
   PK_TZ_BERLIN = 0, // Europe/Berlin
   PK_TZ_NY     = 1, // America/New_York
   PK_TZ_LONDON = 2, // Europe/London
   PK_TZ_UTC    = 3  // UTC
  };

enum PK_BASIS
  {
   PK_BASIS_OPEN = 0, // From NY open
   PK_BASIS_STD  = 1  // Standard chart candles
  };

enum PK_MID_STYLE
  {
   PK_MID_DOTTED = 0, // Dotted
   PK_MID_DASHED = 1, // Dashed
   PK_MID_SOLID  = 2  // Solid
  };

enum PK_LABEL_SIZE
  {
   PK_LBL_TINY   = 0, // Tiny
   PK_LBL_SMALL  = 1, // Small
   PK_LBL_NORMAL = 2, // Normal
   PK_LBL_LARGE  = 3  // Large
  };

enum PK_SERVER_MODE
  {
   PK_SRV_AUTO   = 0, // Auto-detect from the broker clock
   PK_SRV_MANUAL = 1  // Manual (GMT offset below)
  };

enum PK_SERVER_DST
  {
   PK_DST_US   = 0, // US dates (most brokers, New York close time)
   PK_DST_EU   = 1, // European dates
   PK_DST_NONE = 2  // No daylight saving
  };

//+------------------------------------------------------------------+
//| Inputs                                                           |
//+------------------------------------------------------------------+
input group "Session"
input string         InpSession      = "0930-1600";    // NY session (New York time, HHMM-HHMM)
input PK_LABEL_TZ    InpLabelTz      = PK_TZ_BERLIN;   // Label time zone

input group "1H / 4H Candle Basis"
input PK_BASIS       InpBasis        = PK_BASIS_OPEN;  // Basis

input group "Levels"
input bool           InpShowPW       = true;           // Previous Week
input color          InpColPW        = C'171,71,188';  // Previous Week color
input int            InpWidPW        = 2;              // Previous Week width (1-5)
input bool           InpShowPD       = true;           // Previous Day
input color          InpColPD        = C'251,140,0';   // Previous Day color
input int            InpWidPD        = 2;              // Previous Day width (1-5)
input bool           InpShow4H       = true;           // 4H Candle
input color          InpCol4H        = C'41,98,255';   // 4H Candle color
input int            InpWid4H        = 2;              // 4H Candle width (1-5)
input bool           InpShowP1       = true;           // Pre-NY 1H
input color          InpColP1        = C'255,255,255'; // Pre-NY 1H color
input int            InpWidP1        = 2;              // Pre-NY 1H width (1-5)
input bool           InpShowS1       = true;           // Session 1H
input color          InpColS1        = C'255,255,255'; // Session 1H color
input int            InpWidS1        = 1;              // Session 1H width (1-5)

input group "Mid Lines"
input bool           InpShowMid      = true;           // Show mid lines
input int            InpMidTransp    = 50;             // Mid transparency (%) (0 = solid, 100 = invisible)
input PK_MID_STYLE   InpMidStyle     = PK_MID_DOTTED;  // Mid line style

input group "Labels"
input bool           InpShowLabels   = true;           // Show labels
input PK_LABEL_SIZE  InpLabelSize    = PK_LBL_SMALL;   // Label size
input bool           InpShowPrice    = false;          // Show price
input bool           InpShowMidLabel = true;           // Show mid labels
input int            InpLabelOffset  = 5;              // Offset from last bar (bars, 0-200)

input group "Display"
input int            InpKeepDays     = 1;              // Days to keep (1-10)

input group "30m Candle"
input bool           InpShow30       = true;           // Show 30m candle
input color          InpCol30        = C'103,58,183';  // 30m candle color
input int            InpWid30        = 1;              // 30m candle width (1-5)

input group "Previous Month"
input bool           InpShowPM       = true;           // Show previous month
input color          InpColPM        = C'233,30,99';   // Previous month color
input int            InpWidPM        = 2;              // Previous month width (1-5)

input group "15m Candle"
input bool           InpShow15       = true;           // Show 15m candle
input color          InpCol15        = C'253,216,53';  // 15m candle color
input int            InpWid15        = 1;              // 15m candle width (1-5)

input group "Previous 3 Months"
input bool           InpShowP3M      = true;           // Show previous 3 months
input color          InpColP3M       = C'0,188,212';   // Previous 3 months color
input int            InpWidP3M       = 2;              // Previous 3 months width (1-5)

input group "Previous Year"
input bool           InpShowPY       = true;           // Show previous year
input color          InpColPY        = C'76,175,80';   // Previous year color
input int            InpWidPY        = 2;              // Previous year width (1-5)

input group "Broker Server Time"
input PK_SERVER_MODE InpSrvMode      = PK_SRV_AUTO;    // Broker server time
input PK_SERVER_DST  InpSrvDst       = PK_DST_US;      // Broker daylight saving dates
input double         InpSrvOffset    = 2.0;            // Manual / Strategy Tester GMT offset without daylight saving (hours)

//+------------------------------------------------------------------+
//| Types                                                            |
//+------------------------------------------------------------------+
// Accumulates the high / low of one time window ("From NY open" basis).
struct PKAcc
  {
   bool              act;     // a window is open
   long              t0;      // window start (UTC)
   long              t1;      // window end (UTC)
   int               key;     // NY day of the window (yyyymmdd)
   double            hi;
   double            lo;
   bool              ok;      // false if the window started on the first processed bar
  };

// One level: high, low and mid lines with their labels.
struct PKSet
  {
   int               kind;
   int               dayKey;
   long              id;      // number used in the object names
   long              start;   // candle start (UTC), printed in the labels
   long              x1;      // line start (server time)
   long              x2;      // line end (server time)
   double            hi;
   double            lo;
   int               nLines;
   bool              alive;   // still one of the levels
   bool              drawn;   // its chart objects exist
   long              lblX;    // label position (server time)
  };

// All levels of one NY trading day.
struct PKDay
  {
   int               key;     // NY date (yyyymmdd)
   long              endT;    // NY close of that date (server time)
   int               nLines;
   bool              settled; // labels have reached the line end
  };

//+------------------------------------------------------------------+
//| Global state                                                     |
//+------------------------------------------------------------------+
// Settings derived from the inputs
bool   g_modeOpen    = true;
int    g_openH       = 9;
int    g_openM       = 30;
int    g_closeH      = 16;
int    g_closeM      = 0;
bool   g_sessValid   = true;
int    g_tfSec       = 60;
bool   g_tfPdPwOk    = true;
bool   g_intradayOk  = true;
bool   g_tf15Ok      = true;
int    g_keepDays    = 1;
int    g_midTransp   = 50;
int    g_labelOffset = 5;
long   g_srvBase     = 7200;   // broker GMT offset without daylight saving (seconds)
bool   g_srvKnown    = false;  // the offset has been read from the broker clock (or set by hand)
bool   g_srvSaved    = false;  // g_srvSavedVal is in the terminal global variable
long   g_srvSavedVal = 0;
color  g_bg          = clrBlack;
string g_prefix      = "PKL_";

// Level storage
PKAcc  g_acc[PK_NACC];
PKSet  g_sets[PK_MAX_SETS];
int    g_nSets       = 0;
PKDay  g_days[PK_MAX_DAYS];
int    g_nDays       = 0;
long   g_nextId      = 1;

// State carried from bar to bar
bool   g_first       = true;   // the next bar is the first processed bar
bool   g_curFirst    = false;  // the current bar is the first processed bar
bool   g_havePrev    = false;
long   g_prevT       = 0;      // open time of the previous processed bar (server)
long   g_prevSrvDay  = 0;
bool   g_haveSess    = false;
int    g_lastSessKey = 0;
bool   g_havePre     = false;
int    g_preSeenKey  = 0;
bool   g_noPreData   = false;
long   g_htfStart[4];          // standard candles: current 4H / 1H / 30m / 15m candle start (server)
long   g_firstBarT   = 0;      // first bar of the chart (server)
bool   g_retry       = false;  // higher timeframe data was not complete yet
int    g_retryCount  = 0;

// Context of the current bar (set when the bar opens, used when it closes)
long   g_curUtc      = 0;
int    g_dayKey      = 0;
long   g_openUtc     = 0;
long   g_closeUtc    = 0;
bool   g_doIntra     = false;
bool   g_wHas[PK_NACC];
long   g_wS[PK_NACC];
long   g_wE[PK_NACC];
bool   g_dn[PK_NACC];
double g_dh[PK_NACC];
double g_dl[PK_NACC];
long   g_ds[PK_NACC];

// Chart state
long   g_lastOpenT   = 0;
long   g_lastTarget  = 0;
bool   g_waiting     = false;
int    g_waitTicks   = 0;
string g_lastWarn    = "";

//+------------------------------------------------------------------+
//| Small helpers                                                    |
//+------------------------------------------------------------------+
long PK_MinL(const long a, const long b) { return a < b ? a : b; }
long PK_MaxL(const long a, const long b) { return a > b ? a : b; }
int  PK_ClampI(const int v, const int lo, const int hi) { return v < lo ? lo : (v > hi ? hi : v); }

long PK_FloorDiv(const long a, const long b)
  {
   long q = a / b;
   if((a % b) != 0 && ((a < 0) != (b < 0)))
      q--;
   return q;
  }

long PK_Mod(const long a, const long b) { return a - PK_FloorDiv(a, b) * b; }

//+------------------------------------------------------------------+
//| Calendar (days since 1970-01-01)                                 |
//+------------------------------------------------------------------+
long PK_DaysFromCivil(const int y, const int m, const int d)
  {
   int yy  = (m <= 2) ? y - 1 : y;
   int era = (yy >= 0 ? yy : yy - 399) / 400;
   int yoe = yy - era * 400;
   int mp  = (m + 9) % 12;
   int doy = (153 * mp + 2) / 5 + d - 1;
   int doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
   return (long)era * 146097 + (long)doe - 719468;
  }

void PK_CivilFromDays(const long z, int &y, int &m, int &d)
  {
   long zz  = z + 719468;
   long era = (zz >= 0 ? zz : zz - 146096) / 146097;
   long doe = zz - era * 146097;
   long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
   long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
   long mp  = (5 * doy + 2) / 153;
   d = (int)(doy - (153 * mp + 2) / 5 + 1);
   m = (int)(mp < 10 ? mp + 3 : mp - 9);
   y = (int)(yoe + era * 400 + (m <= 2 ? 1 : 0));
  }

// 0 = Sunday ... 6 = Saturday
int PK_Weekday(const long days) { return (int)PK_Mod(days + 4, 7); }

int PK_DayKeyOf(const long days)
  {
   int y = 0, m = 0, d = 0;
   PK_CivilFromDays(days, y, m, d);
   return y * 10000 + m * 100 + d;
  }

int PK_YearOf(const long t)
  {
   int y = 0, m = 0, d = 0;
   PK_CivilFromDays(PK_FloorDiv(t, PK_DAY), y, m, d);
   return y;
  }

long PK_NthSunday(const int y, const int m, const int n)
  {
   long first = PK_DaysFromCivil(y, m, 1);
   return first + (7 - PK_Weekday(first)) % 7 + (long)(n - 1) * 7;
  }

long PK_LastSunday(const int y, const int m)
  {
   long last = (m == 12) ? PK_DaysFromCivil(y + 1, 1, 1) - 1 : PK_DaysFromCivil(y, m + 1, 1) - 1;
   return last - PK_Weekday(last);
  }

//+------------------------------------------------------------------+
//| Time zones                                                       |
//+------------------------------------------------------------------+
// US daylight saving, 02:00 local: since 2007 from the 2nd Sunday of March to the 1st Sunday of
// November; before 2007 from the 1st Sunday of April to the last Sunday of October.
bool PK_UsDst(const long utc)
  {
   int  y  = PK_YearOf(utc);
   long sd = (y >= 2007) ? PK_NthSunday(y, 3, 2) : PK_NthSunday(y, 4, 1);
   long ed = (y >= 2007) ? PK_NthSunday(y, 11, 1) : PK_LastSunday(y, 10);
   return utc >= sd * PK_DAY + 7 * PK_HOUR && utc < ed * PK_DAY + 6 * PK_HOUR;
  }

// European daylight saving: last Sunday of March 01:00 UTC to last Sunday of October 01:00 UTC.
bool PK_EuDst(const long utc)
  {
   int  y = PK_YearOf(utc);
   long s = PK_LastSunday(y, 3) * PK_DAY + PK_HOUR;
   long e = PK_LastSunday(y, 10) * PK_DAY + PK_HOUR;
   return utc >= s && utc < e;
  }

bool PK_SrvDst(const long utc)
  {
   if(InpSrvDst == PK_DST_US)
      return PK_UsDst(utc);
   if(InpSrvDst == PK_DST_EU)
      return PK_EuDst(utc);
   return false;
  }

long PK_NyFromUtc(const long utc) { return utc + (PK_UsDst(utc) ? -4 : -5) * PK_HOUR; }

long PK_UtcFromNy(const long ny)
  {
   long u = ny + 4 * PK_HOUR;
   if(PK_NyFromUtc(u) == ny)
      return u;
   return ny + 5 * PK_HOUR;
  }

long PK_ServerFromUtc(const long utc) { return utc + g_srvBase + (PK_SrvDst(utc) ? PK_HOUR : 0); }

long PK_UtcFromServer(const long srv)
  {
   if(InpSrvDst != PK_DST_NONE)
     {
      long u = srv - g_srvBase - PK_HOUR;
      if(PK_SrvDst(u))
         return u;
     }
   return srv - g_srvBase;
  }

long PK_LabelLocal(const long utc)
  {
   if(InpLabelTz == PK_TZ_NY)
      return PK_NyFromUtc(utc);
   if(InpLabelTz == PK_TZ_LONDON)
      return utc + (PK_EuDst(utc) ? PK_HOUR : 0);
   if(InpLabelTz == PK_TZ_UTC)
      return utc;
   return utc + (PK_EuDst(utc) ? 2 : 1) * PK_HOUR;
  }

string PK_HHMM(const long utc)
  {
   long s = PK_Mod(PK_LabelLocal(utc), PK_DAY);
   string r = IntegerToString(s / PK_HOUR, 2, '0');
   r += ":";
   r += IntegerToString((s % PK_HOUR) / 60, 2, '0');
   return r;
  }

// FNV-1a hash of a text (object names and the saved broker offset).
uint PK_Hash(const string txt)
  {
   uint h = (uint)2166136261;
   int  n = StringLen(txt);
   for(int i = 0; i < n; i++)
     {
      h ^= (uint)StringGetCharacter(txt, i);
      h *= 16777619;
     }
   return h;
  }

string PK_GmtText(const long off)
  {
   long a = off < 0 ? -off : off;
   string s = "GMT";
   s += (off < 0 ? "-" : "+");
   s += IntegerToString(a / PK_HOUR);
   if(a % PK_HOUR != 0)
      s += ":" + IntegerToString((a % PK_HOUR) / 60, 2, '0');
   return s;
  }

// Broker offset from UTC right now, read from the broker clock (nearest 30 minutes, so a
// computer clock that is a few minutes off does not matter).
bool PK_MeasuredOffset(long &off)
  {
   if(TerminalInfoInteger(TERMINAL_CONNECTED) == 0)
      return false;
   long gmt = (long)TimeGMT();
   long srv = (long)TimeTradeServer();
   if(gmt <= 0 || srv <= 0)
      return false;
   off = PK_FloorDiv(srv - gmt + 900, 1800) * 1800;
   return true;
  }

double PK_ManualHours()
  {
   double h = InpSrvOffset;
   if(h < -12.0)
      h = -12.0;
   if(h > 14.0)
      h = 14.0;
   return h;
  }

// The Strategy Tester has no real broker clock (TimeGMT equals the server time there).
bool PK_InTester() { return MQLInfoInteger(MQL_TESTER) != 0; }

// Terminal global variable that keeps the broker offset last read away from a clock-switch
// weekend, so a restart on such a weekend still knows it (one per trade server and DST rule).
string PK_BaseKey()
  {
   string k = "PKL_SRVBASE_" + IntegerToString((int)InpSrvDst) + "_";
   k += IntegerToString((long)PK_Hash(AccountInfoString(ACCOUNT_SERVER)));
   return k;
  }

// Broker GMT offset without daylight saving (seconds). False while it cannot be read yet.
bool PK_ReadServerBase(long &base)
  {
   if(InpSrvMode == PK_SRV_MANUAL || PK_InTester())
     {
      base = (long)MathRound(PK_ManualHours() * 4.0) * 900;
      return true;
     }
   long off = 0;
   if(!PK_MeasuredOffset(off))
      return false;
   long gmt = (long)TimeGMT();
   base = off - (PK_SrvDst(gmt) ? PK_HOUR : 0);
   // Brokers move their clock at different moments of the switch weekend (market closed,
   // Friday 21:00 UTC to the end of Sunday). The reading may then still, or already, show the
   // other side of the switch: keep the offset read before the weekend.
   bool before  = PK_SrvDst(gmt + 2 * PK_DAY) != PK_SrvDst(gmt);
   bool after   = PK_SrvDst(gmt - 2 * PK_DAY) != PK_SrvDst(gmt);
   int  wd      = PK_Weekday(PK_FloorDiv(gmt, PK_DAY));
   bool weekend = wd == 6 || wd == 0 || (wd == 5 && PK_Mod(gmt, PK_DAY) >= 21 * PK_HOUR);
   if(!weekend || (!before && !after))
     {
      if(!g_srvSaved || g_srvSavedVal != base)
        {
         GlobalVariableSet(PK_BaseKey(), (double)base);
         g_srvSaved    = true;
         g_srvSavedVal = base;
        }
      return true;
     }
   long   known = g_srvBase;
   bool   have  = g_srvKnown;
   double saved = 0.0;
   if(!have && GlobalVariableGet(PK_BaseKey(), saved))
     {
      known = (long)MathRound(saved);
      have  = true;
     }
   long alt = off - (PK_SrvDst(before ? gmt + 2 * PK_DAY : gmt - 2 * PK_DAY) ? PK_HOUR : 0);
   if(have && alt == known)
      base = alt;
   return true;
  }

//+------------------------------------------------------------------+
//| Level settings                                                   |
//+------------------------------------------------------------------+
color PK_Color(const int kind)
  {
   switch(kind)
     {
      case PK_KIND_PW:
         return InpColPW;
      case PK_KIND_PD:
         return InpColPD;
      case PK_KIND_PRE4:
      case PK_KIND_S4:
         return InpCol4H;
      case PK_KIND_PRE1:
         return InpColP1;
      case PK_KIND_PRE30:
      case PK_KIND_S30:
         return InpCol30;
      case PK_KIND_PM:
         return InpColPM;
      case PK_KIND_PRE15:
      case PK_KIND_S15:
         return InpCol15;
      case PK_KIND_P3M:
         return InpColP3M;
      case PK_KIND_PY:
         return InpColPY;
     }
   return InpColS1;
  }

int PK_Width(const int kind)
  {
   int w = InpWidS1;
   switch(kind)
     {
      case PK_KIND_PW:
         w = InpWidPW;
         break;
      case PK_KIND_PD:
         w = InpWidPD;
         break;
      case PK_KIND_PRE4:
      case PK_KIND_S4:
         w = InpWid4H;
         break;
      case PK_KIND_PRE1:
         w = InpWidP1;
         break;
      case PK_KIND_PRE30:
      case PK_KIND_S30:
         w = InpWid30;
         break;
      case PK_KIND_PM:
         w = InpWidPM;
         break;
      case PK_KIND_PRE15:
      case PK_KIND_S15:
         w = InpWid15;
         break;
      case PK_KIND_P3M:
         w = InpWidP3M;
         break;
      case PK_KIND_PY:
         w = InpWidPY;
         break;
     }
   return PK_ClampI(w, 1, 5);
  }

// Candle family: 4 = 4H, 1 = 1H, 30 = 30m, 15 = 15m, 0 = previous day / week / month / 3 months / year.
int PK_Family(const int kind)
  {
   switch(kind)
     {
      case PK_KIND_PRE4:
      case PK_KIND_S4:
         return 4;
      case PK_KIND_PRE1:
      case PK_KIND_S1:
         return 1;
      case PK_KIND_PRE30:
      case PK_KIND_S30:
         return 30;
      case PK_KIND_PRE15:
      case PK_KIND_S15:
         return 15;
     }
   return 0;
  }

// Label text without the High / Low / Mid word. start = candle start (shown for 4H, 1H, 30m, 15m candles).
string PK_BaseText(const int kind, const long start)
  {
   switch(kind)
     {
      case PK_KIND_PW:
         return "PW";
      case PK_KIND_PD:
         return "PD";
      case PK_KIND_PM:
         return "PM";
      case PK_KIND_P3M:
         return "P3M";
      case PK_KIND_PY:
         return "PY";
      case PK_KIND_PRE4:
      case PK_KIND_S4:
         return "4H " + PK_HHMM(start);
      case PK_KIND_PRE1:
         return "Pre-NY 1H";
      case PK_KIND_PRE30:
      case PK_KIND_S30:
         return "30m " + PK_HHMM(start);
      case PK_KIND_PRE15:
      case PK_KIND_S15:
         return "15m " + PK_HHMM(start);
     }
   return "1H " + PK_HHMM(start);
  }

bool PK_ShortName(const int kind)
  {
   return kind == PK_KIND_PW || kind == PK_KIND_PD || kind == PK_KIND_PM || kind == PK_KIND_P3M || kind == PK_KIND_PY;
  }

string PK_WithPrice(const string txt, const double price)
  {
   if(!InpShowPrice)
      return txt;
   // Rounded to the tick size, like format.mintick in the TradingView version.
   double p  = price;
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(ts > 0.0)
      p = MathRound(price / ts) * ts;
   return txt + " " + DoubleToString(p, _Digits);
  }

int PK_FontSize()
  {
   switch(InpLabelSize)
     {
      case PK_LBL_TINY:
         return 7;
      case PK_LBL_SMALL:
         return 8;
      case PK_LBL_NORMAL:
         return 10;
      case PK_LBL_LARGE:
         return 12;
     }
   return 8;
  }

ENUM_LINE_STYLE PK_MidStyle()
  {
   if(InpMidStyle == PK_MID_DASHED)
      return STYLE_DASH;
   if(InpMidStyle == PK_MID_SOLID)
      return STYLE_SOLID;
   return STYLE_DOT;
  }

// The mid transparency, painted over the chart background.
color PK_Blend(const color c, const color bg, const int t)
  {
   int ci = (int)c;
   int bi = (int)bg;
   int r  = ((ci & 0xFF) * (100 - t) + (bi & 0xFF) * t + 50) / 100;
   int gr = (((ci >> 8) & 0xFF) * (100 - t) + ((bi >> 8) & 0xFF) * t + 50) / 100;
   int b  = (((ci >> 16) & 0xFF) * (100 - t) + ((bi >> 16) & 0xFF) * t + 50) / 100;
   return (color)(r | (gr << 8) | (b << 16));
  }

int PK_Num(const string s, const int pos, const int len, const int def)
  {
   if(StringLen(s) < pos + len)
      return def;
   int v = 0;
   for(int i = pos; i < pos + len; i++)
     {
      int c = (int)StringGetCharacter(s, i);
      if(c < '0' || c > '9')
         return def;
      v = v * 10 + (c - '0');
     }
   return v;
  }

//+------------------------------------------------------------------+
//| Higher timeframe candles                                         |
//+------------------------------------------------------------------+
// Last candle of a timeframe whose open time is at or before tSrv.
bool PK_BarAt(const ENUM_TIMEFRAMES tf, const long tSrv, double &h, double &l, long &openSrv)
  {
   int bars = iBars(_Symbol, tf);
   if(bars <= 0)
      return false;
   int shift = iBarShift(_Symbol, tf, (datetime)tSrv, false);
   if(shift < 0)
      return false;
   if(shift > bars - 1)
      shift = bars - 1;
   while(shift > 0 && (long)iTime(_Symbol, tf, shift - 1) <= tSrv)
      shift--;
   while(shift < bars - 1 && (long)iTime(_Symbol, tf, shift) > tSrv)
      shift++;
   long o = (long)iTime(_Symbol, tf, shift);
   if(o <= 0 || o > tSrv)
      return false;
   double hh = iHigh(_Symbol, tf, shift);
   double ll = iLow(_Symbol, tf, shift);
   if(hh == 0.0 && ll == 0.0)
      return false;
   h = hh;
   l = ll;
   openSrv = o;
   return true;
  }

// A chart bar between the end of the found candle and 'limit' means the candle holding that bar
// is missing from the higher timeframe data: it is not loaded yet, so try again a bit later.
bool PK_Missing(const long foundEnd, const long limit)
  {
   if(g_retryCount >= 20 || !g_havePrev)
      return false;
   if(g_prevT >= foundEnd && g_prevT < limit)
     {
      g_retry = true;
      return true;
     }
   return false;
  }

// Previous daily candle before the daily candle that starts at dayStart (a Sunday candle is ignored).
bool PK_PrevDayHL(const long dayStart, double &h, double &l)
  {
   long t = dayStart - 1;
   for(int i = 0; i < 7; i++)
     {
      long o = 0;
      if(!PK_BarAt(PERIOD_D1, t, h, l, o))
         return false;
      if(PK_Weekday(PK_FloorDiv(o, PK_DAY)) == 0)
        {
         t = o - 1;
         continue;
        }
      if(g_havePrev && g_retryCount < 20)
        {
         long pd = g_prevT - PK_Mod(g_prevT, PK_DAY);
         if(PK_Weekday(PK_FloorDiv(pd, PK_DAY)) != 0 && pd > o && pd < dayStart)
           {
            g_retry = true;
            return false;
           }
        }
      return true;
     }
   return false;
  }

// Previous weekly candle before the weekly candle that starts at weekStart.
bool PK_PrevWeekHL(const long weekStart, double &h, double &l)
  {
   long o = 0;
   if(!PK_BarAt(PERIOD_W1, weekStart - 1, h, l, o))
      return false;
   long pd = g_prevT - PK_Mod(g_prevT, PK_DAY);
   long pw = pd - (long)PK_Weekday(PK_FloorDiv(pd, PK_DAY)) * PK_DAY;
   if(g_havePrev && g_retryCount < 20 && pw > o && pw < weekStart)
     {
      g_retry = true;
      return false;
     }
   return true;
  }

// Monthly candle of one month (it must open exactly on the 1st of that month).
bool PK_MonthHL(const int y, const int m, double &h, double &l)
  {
   long o  = PK_DaysFromCivil(y, m, 1) * PK_DAY;
   long oo = 0;
   if(PK_BarAt(PERIOD_MN1, o, h, l, oo) && oo == o)
      return true;
   long e = (m == 12) ? PK_DaysFromCivil(y + 1, 1, 1) * PK_DAY : PK_DaysFromCivil(y, m + 1, 1) * PK_DAY;
   if(g_havePrev && g_retryCount < 20 && g_prevT >= o && g_prevT < e)
      g_retry = true;
   return false;
  }

// High / low of n months from y-m. A missing month would give a wrong range: then nothing is drawn.
bool PK_MonthsHL(int y, int m, const int n, double &h, double &l)
  {
   double hh = 0.0, ll = 0.0;
   for(int i = 0; i < n; i++)
     {
      double mh = 0.0, ml = 0.0;
      if(!PK_MonthHL(y, m, mh, ml))
         return false;
      if(i == 0 || mh > hh)
         hh = mh;
      if(i == 0 || ml < ll)
         ll = ml;
      m++;
      if(m > 12)
        {
         m = 1;
         y++;
        }
     }
   h = hh;
   l = ll;
   return true;
  }

ENUM_TIMEFRAMES PK_FamTf(const int f)
  {
   if(f == 0)
      return PERIOD_H4;
   if(f == 1)
      return PERIOD_H1;
   if(f == 2)
      return PERIOD_M30;
   return PERIOD_M15;
  }

long PK_FamDur(const int f)
  {
   if(f == 0)
      return 4 * PK_HOUR;
   if(f == 1)
      return PK_HOUR;
   if(f == 2)
      return 1800;
   return 900;
  }

// Last fully closed 4H / 1H / 30m / 15m candle before the candle that holds tSrv.
bool PK_PrevCandle(const int f, const long tSrv, long &oUtc, long &cUtc, double &h, double &l)
  {
   long dur = PK_FamDur(f);
   long cs  = tSrv - PK_Mod(tSrv, dur);
   long o   = 0;
   if(!PK_BarAt(PK_FamTf(f), cs - 1, h, l, o))
      return false;
   if(PK_Missing(o + dur, cs))
      return false;
   oUtc = PK_UtcFromServer(o);
   cUtc = oUtc + dur;
   return true;
  }

//+------------------------------------------------------------------+
//| Level storage                                                    |
//+------------------------------------------------------------------+
int PK_FindDay(const int key)
  {
   for(int i = g_nDays - 1; i >= 0; i--)
      if(g_days[i].key == key)
         return i;
   return -1;
  }

void PK_DeleteDay(const int di)
  {
   int key = g_days[di].key;
   for(int i = 0; i < g_nSets; i++)
      if(g_sets[i].alive && g_sets[i].dayKey == key)
         g_sets[i].alive = false;
   for(int j = di; j < g_nDays - 1; j++)
      g_days[j] = g_days[j + 1];
   g_nDays--;
  }

// Day of a NY date, created if it is a new (newest) day. -1 for an older day that has no level.
int PK_GetDay(const int key, const long endSrv)
  {
   int res = PK_FindDay(key);
   bool newest = (g_nDays == 0) || key > g_days[g_nDays - 1].key;
   if(res < 0 && newest)
     {
      if(g_nDays >= PK_MAX_DAYS)
         PK_DeleteDay(0);
      g_days[g_nDays].key     = key;
      g_days[g_nDays].endT    = endSrv;
      g_days[g_nDays].nLines  = 0;
      g_days[g_nDays].settled = false;
      g_nDays++;
      while(g_nDays > g_keepDays)
         PK_DeleteDay(0);
      res = PK_FindDay(key);
     }
   return res;
  }

int PK_TotalLines()
  {
   int n = 0;
   for(int i = 0; i < g_nDays; i++)
      n += g_days[i].nLines;
   return n;
  }

// Removes every level of one candle family from a day.
void PK_ClearFamily(const int di, const int fam)
  {
   int key = g_days[di].key;
   for(int i = g_nSets - 1; i >= 0; i--)
      if(g_sets[i].alive && g_sets[i].dayKey == key && PK_Family(g_sets[i].kind) == fam)
        {
         g_days[di].nLines -= g_sets[i].nLines;
         g_sets[i].alive = false;
        }
  }

void PK_Compact()
  {
   int n = 0;
   for(int i = 0; i < g_nSets; i++)
      if(g_sets[i].alive || g_sets[i].drawn)
        {
         if(n != i)
            g_sets[n] = g_sets[i];
         n++;
        }
   g_nSets = n;
  }

// Adds one high / low / mid level, drawn from startUtc to the NY close of its day.
void PK_AddSet(int di, const int kind, const long startUtc, const double h, const double l)
  {
   if(di < 0)
      return;
   int key = g_days[di].key;
   int fam = PK_Family(kind);
   // Only one candle per family is shown at a time: a newly closed one replaces the previous one.
   if(fam != 0)
      PK_ClearFamily(di, fam);
   int need = InpShowMid ? 3 : 2;
   // Same 500 line limit as the TradingView version: the oldest days go first.
   while(g_nDays > 1 && g_days[0].key != key && PK_TotalLines() + need > PK_MAX_LINES)
      PK_DeleteDay(0);
   di = PK_FindDay(key);
   if(di < 0)
      return;
   if(g_nSets >= PK_MAX_SETS)
      PK_Compact();
   if(g_nSets >= PK_MAX_SETS)
      return;
   long x2 = g_days[di].endT;
   long x1 = PK_MinL(PK_MaxL(PK_ServerFromUtc(startUtc), g_firstBarT), x2);
   int  i  = g_nSets;
   g_sets[i].kind   = kind;
   g_sets[i].dayKey = key;
   g_sets[i].id     = g_nextId;
   g_sets[i].start  = startUtc;
   g_sets[i].x1     = x1;
   g_sets[i].x2     = x2;
   g_sets[i].hi     = h;
   g_sets[i].lo     = l;
   g_sets[i].nLines = need;
   g_sets[i].alive  = true;
   g_sets[i].drawn  = false;
   g_sets[i].lblX   = x2;
   g_nextId++;
   g_nSets++;
   g_days[di].nLines += need;
  }

//+------------------------------------------------------------------+
//| Bar processing                                                   |
//+------------------------------------------------------------------+
void PK_CoreReset(const long firstBarT)
  {
   g_nSets       = 0;
   g_nDays       = 0;
   g_first       = true;
   g_curFirst    = false;
   g_havePrev    = false;
   g_prevT       = 0;
   g_prevSrvDay  = 0;
   g_haveSess    = false;
   g_lastSessKey = 0;
   g_havePre     = false;
   g_preSeenKey  = 0;
   g_noPreData   = false;
   g_retry       = false;
   g_firstBarT   = firstBarT;
   for(int a = 0; a < PK_NACC; a++)
     {
      g_acc[a].act = false;
      g_acc[a].t0  = 0;
      g_acc[a].t1  = 0;
      g_acc[a].key = 0;
      g_acc[a].hi  = 0.0;
      g_acc[a].lo  = 0.0;
      g_acc[a].ok  = false;
      g_wHas[a]    = false;
      g_dn[a]      = false;
     }
   for(int f = 0; f < 4; f++)
      g_htfStart[f] = -1;
  }

void PK_SetWin(const int a, const bool has, const long s, const long e)
  {
   g_wHas[a] = has;
   g_wS[a]   = s;
   g_wE[a]   = e;
  }

// Session windows counted from the NY open. Only full windows that end at or before the NY close.
void PK_SetSessWin(const int a, const bool inSess, const long dur, const long utc, const long openT, const long closeT)
  {
   g_wHas[a] = false;
   if(!inSess)
      return;
   long st = openT + ((utc - openT) / dur) * dur;
   if(st + dur <= closeT)
      PK_SetWin(a, true, st, st + dur);
  }

int PK_AccKind(const int a)
  {
   switch(a)
     {
      case PK_A_P4:
         return PK_KIND_PRE4;
      case PK_A_P1:
         return PK_KIND_PRE1;
      case PK_A_S4:
         return PK_KIND_S4;
      case PK_A_S1:
         return PK_KIND_S1;
      case PK_A_P30:
         return PK_KIND_PRE30;
      case PK_A_S30:
         return PK_KIND_S30;
      case PK_A_P15:
         return PK_KIND_PRE15;
     }
   return PK_KIND_S15;
  }

bool PK_AccShow(const int a)
  {
   switch(a)
     {
      case PK_A_P4:
      case PK_A_S4:
         return InpShow4H;
      case PK_A_P1:
         return InpShowP1;
      case PK_A_S1:
         return InpShowS1;
      case PK_A_P30:
      case PK_A_S30:
         return InpShow30;
     }
   return InpShow15 && g_tf15Ok;
  }

void PK_AddDoneSets()
  {
   for(int a = 0; a < PK_NACC; a++)
      if(g_dn[a] && PK_AccShow(a))
         PK_AddSet(PK_GetDay(g_dayKey, PK_ServerFromUtc(g_closeUtc)), PK_AccKind(a), g_ds[a], g_dh[a], g_dl[a]);
  }

// Everything that is known when a bar opens: it only uses candles that are already closed.
void PK_BarOpen(const long tSrv)
  {
   g_curFirst = g_first;
   long utc = PK_UtcFromServer(tSrv);
   g_curUtc = utc;
   long openSec  = (long)g_openH * PK_HOUR + (long)g_openM * 60;
   long closeSec = (long)g_closeH * PK_HOUR + (long)g_closeM * 60;

   //--- previous week / day / month / 3 months / year, on the first bar of each trading day
   long srvDay  = PK_FloorDiv(tSrv, PK_DAY);
   bool newTDay = g_curFirst || !g_havePrev || srvDay != g_prevSrvDay;
   if(g_tfPdPwOk && newTDay)
     {
      // Trading day = the NY date of the first NY close after the start of the broker day.
      long dayStart = srvDay * PK_DAY;
      long tdDays   = PK_FloorDiv(PK_NyFromUtc(PK_UtcFromServer(dayStart)) - closeSec + PK_DAY, PK_DAY);
      int  tdWd     = PK_Weekday(tdDays);
      if(tdWd >= 1 && tdWd <= 5)
        {
         int  tdKey     = PK_DayKeyOf(tdDays);
         long tdEnd     = PK_ServerFromUtc(PK_UtcFromNy(tdDays * PK_DAY + closeSec));
         long weekStart = dayStart - (long)PK_Weekday(srvDay) * PK_DAY;
         int  y = 0, m = 0, d = 0;
         PK_CivilFromDays(srvDay, y, m, d);
         double h = 0.0, l = 0.0;
         if(InpShowPW || InpShowPD)
           {
            int di = PK_GetDay(tdKey, tdEnd);
            if(InpShowPW && PK_PrevWeekHL(weekStart, h, l))
               PK_AddSet(di, PK_KIND_PW, PK_UtcFromServer(weekStart), h, l);
            if(InpShowPD && di >= 0 && PK_PrevDayHL(dayStart, h, l))
               PK_AddSet(PK_FindDay(tdKey), PK_KIND_PD, PK_UtcFromServer(dayStart), h, l);
           }
         if(InpShowPM)
           {
            int di = PK_GetDay(tdKey, tdEnd);
            int py = (m == 1) ? y - 1 : y;
            int pm = (m == 1) ? 12 : m - 1;
            if(PK_MonthsHL(py, pm, 1, h, l))
               PK_AddSet(di, PK_KIND_PM, PK_UtcFromServer(PK_DaysFromCivil(y, m, 1) * PK_DAY), h, l);
           }
         if(InpShowP3M)
           {
            int di = PK_GetDay(tdKey, tdEnd);
            int qm = ((m - 1) / 3) * 3 + 1;
            int sy = (qm == 1) ? y - 1 : y;
            int sm = (qm == 1) ? 10 : qm - 3;
            if(PK_MonthsHL(sy, sm, 3, h, l))
               PK_AddSet(di, PK_KIND_P3M, PK_UtcFromServer(PK_DaysFromCivil(y, qm, 1) * PK_DAY), h, l);
           }
         if(InpShowPY)
           {
            int di = PK_GetDay(tdKey, tdEnd);
            if(PK_MonthsHL(y - 1, 1, 12, h, l))
               PK_AddSet(di, PK_KIND_PY, PK_UtcFromServer(PK_DaysFromCivil(y, 1, 1) * PK_DAY), h, l);
           }
        }
     }

   //--- NY clock of the bar
   long ny        = PK_NyFromUtc(utc);
   long nyDays    = PK_FloorDiv(ny, PK_DAY);
   int  nyDow     = PK_Weekday(nyDays);
   bool isWeekday = nyDow >= 1 && nyDow <= 5;
   g_dayKey   = PK_DayKeyOf(nyDays);
   g_openUtc  = PK_UtcFromNy(nyDays * PK_DAY + openSec);
   g_closeUtc = PK_UtcFromNy(nyDays * PK_DAY + closeSec);
   g_doIntra  = g_intradayOk && isWeekday;
   long openT  = g_openUtc;
   long closeT = g_closeUtc;

   bool inPre4  = isWeekday && utc >= openT - 4 * PK_HOUR && utc < openT;
   bool inPre1  = isWeekday && utc >= openT - PK_HOUR && utc < openT;
   bool inPre30 = isWeekday && utc >= openT - 1800 && utc < openT;
   bool inPre15 = isWeekday && utc >= openT - 900 && utc < openT;
   bool inSess  = isWeekday && utc >= openT && utc < closeT;

   // First bar at or after the NY open of the day.
   bool firstSessBar = inSess && (!g_haveSess || g_lastSessKey != g_dayKey);
   if(inSess)
     {
      g_lastSessKey = g_dayKey;
      g_haveSess    = true;
     }

   //--- basis 1: time windows counted from the NY open
   PK_SetWin(PK_A_P4, inPre4, openT - 4 * PK_HOUR, openT);
   PK_SetWin(PK_A_P1, inPre1, openT - PK_HOUR, openT);
   PK_SetWin(PK_A_P30, inPre30, openT - 1800, openT);
   PK_SetWin(PK_A_P15, inPre15, openT - 900, openT);
   PK_SetSessWin(PK_A_S4, inSess, 4 * PK_HOUR, utc, openT, closeT);
   PK_SetSessWin(PK_A_S1, inSess, PK_HOUR, utc, openT, closeT);
   PK_SetSessWin(PK_A_S30, inSess, 1800, utc, openT, closeT);
   PK_SetSessWin(PK_A_S15, inSess, 900, utc, openT, closeT);

   // A window whose closing bar is missing is finished by the first later bar of the same NY day.
   for(int a = 0; a < PK_NACC; a++)
     {
      g_dn[a] = false;
      if(g_acc[a].act && utc >= g_acc[a].t1)
        {
         if(g_acc[a].ok && g_acc[a].key == g_dayKey)
           {
            g_dn[a] = true;
            g_dh[a] = g_acc[a].hi;
            g_dl[a] = g_acc[a].lo;
            g_ds[a] = g_acc[a].t0;
           }
         g_acc[a].act = false;
        }
     }
   if(g_modeOpen && g_doIntra)
      PK_AddDoneSets();

   //--- basis 2: the standard 4H / 1H / 30m / 15m chart candles of the broker
   bool chg[4];
   for(int f = 0; f < 4; f++)
     {
      long dur = PK_FamDur(f);
      long cs  = tSrv - PK_Mod(tSrv, dur);
      chg[f] = !g_curFirst && cs != g_htfStart[f];
      g_htfStart[f] = cs;
     }
   if(!g_modeOpen && g_doIntra)
     {
      long   o = 0, c = 0;
      double h = 0.0, l = 0.0;
      long   endSrv = PK_ServerFromUtc(closeT);
      if(firstSessBar)
        {
         // Pre-NY: the last candle fully closed at the open (it must close inside the pre-market).
         if(InpShow4H && PK_PrevCandle(0, tSrv, o, c, h, l) && c <= openT && c > openT - 4 * PK_HOUR)
            PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_PRE4, o, h, l);
         if(InpShowP1 && PK_PrevCandle(1, tSrv, o, c, h, l) && c <= openT && c > openT - PK_HOUR)
            PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_PRE1, o, h, l);
         if(InpShow30 && PK_PrevCandle(2, tSrv, o, c, h, l) && c <= openT && c > openT - 1800)
            PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_PRE30, o, h, l);
         if(InpShow15 && g_tf15Ok && PK_PrevCandle(3, tSrv, o, c, h, l) && c <= openT && c > openT - 900)
            PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_PRE15, o, h, l);
        }
      // Session: every candle that closed after the open and at or before the close.
      if(chg[0] && InpShow4H && PK_PrevCandle(0, tSrv, o, c, h, l) && c > openT && c <= closeT)
         PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_S4, o, h, l);
      if(chg[1] && InpShowS1 && PK_PrevCandle(1, tSrv, o, c, h, l) && c > openT && c <= closeT)
         PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_S1, o, h, l);
      if(chg[2] && InpShow30 && PK_PrevCandle(2, tSrv, o, c, h, l) && c > openT && c <= closeT)
         PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_S30, o, h, l);
      if(chg[3] && InpShow15 && g_tf15Ok && PK_PrevCandle(3, tSrv, o, c, h, l) && c > openT && c <= closeT)
         PK_AddSet(PK_GetDay(g_dayKey, endSrv), PK_KIND_S15, o, h, l);
     }

   //--- pre-market data check (for the warning)
   if(inPre4)
     {
      g_preSeenKey = g_dayKey;
      g_havePre    = true;
     }
   if(firstSessBar && !g_curFirst)
      g_noPreData = !g_havePre || g_preSeenKey != g_dayKey;

   g_prevSrvDay = srvDay;
   g_prevT      = tSrv;
   g_havePrev   = true;
   g_first      = false;
  }

// Everything that needs the final high / low of the bar: runs once the bar has closed.
void PK_BarClose(const double barHigh, const double barLow)
  {
   long barCloseUtc = g_curUtc + g_tfSec;
   for(int a = 0; a < PK_NACC; a++)
     {
      g_dn[a] = false;
      if(!g_wHas[a])
         continue;
      if(!g_acc[a].act || g_acc[a].t0 != g_wS[a])
        {
         g_acc[a].act = true;
         g_acc[a].t0  = g_wS[a];
         g_acc[a].t1  = g_wE[a];
         g_acc[a].key = g_dayKey;
         g_acc[a].hi  = barHigh;
         g_acc[a].lo  = barLow;
         // A window that starts on the first processed bar may be cut off by the history start.
         g_acc[a].ok  = !g_curFirst;
        }
      else
        {
         g_acc[a].hi = MathMax(g_acc[a].hi, barHigh);
         g_acc[a].lo = MathMin(g_acc[a].lo, barLow);
        }
      if(barCloseUtc >= g_acc[a].t1)
        {
         if(g_acc[a].ok)
           {
            g_dn[a] = true;
            g_dh[a] = g_acc[a].hi;
            g_dl[a] = g_acc[a].lo;
            g_ds[a] = g_acc[a].t0;
           }
         g_acc[a].act = false;
        }
     }
   if(g_modeOpen && g_doIntra)
      PK_AddDoneSets();
  }

//+------------------------------------------------------------------+
//| Chart objects                                                    |
//+------------------------------------------------------------------+
string PK_Name(const long id, const string sfx) { return g_prefix + IntegerToString(id) + sfx; }

void PK_Line(const string name, const long x1, const long x2, const double p, const color c, const int w,
             const ENUM_LINE_STYLE st)
  {
   if(!ObjectCreate(0, name, OBJ_TREND, 0, (datetime)x1, p, (datetime)x2, p))
      return;
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, w);
   ObjectSetInteger(0, name, OBJPROP_STYLE, st);
   ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, name, OBJPROP_RAY_LEFT, false);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
  }

// Text label, anchored at its lower-left corner so the text sits just above the line.
void PK_Text(const string name, const long x, const double p, const string txt, const color c)
  {
   if(!ObjectCreate(0, name, OBJ_TEXT, 0, (datetime)x, p))
      return;
   ObjectSetString(0, name, OBJPROP_TEXT, txt);
   ObjectSetString(0, name, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, PK_FontSize());
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
  }

void PK_DrawSet(const int s, const long lx)
  {
   int    kind = g_sets[s].kind;
   long   id   = g_sets[s].id;
   color  c    = PK_Color(kind);
   color  cm   = PK_Blend(c, g_bg, g_midTransp);
   int    w    = PK_Width(kind);
   double h    = g_sets[s].hi;
   double l    = g_sets[s].lo;
   double m    = (h + l) / 2.0;
   long   x1   = g_sets[s].x1;
   long   x2   = g_sets[s].x2;
   PK_Line(PK_Name(id, "_H"), x1, x2, h, c, w, STYLE_SOLID);
   PK_Line(PK_Name(id, "_L"), x1, x2, l, c, w, STYLE_SOLID);
   if(InpShowMid)
      PK_Line(PK_Name(id, "_M"), x1, x2, m, cm, 1, PK_MidStyle());
   if(InpShowLabels)
     {
      string base = PK_BaseText(kind, g_sets[s].start);
      bool   sh   = PK_ShortName(kind);
      string tH   = sh ? base + "H" : base + " High";
      string tL   = sh ? base + "L" : base + " Low";
      string tM   = base + " Mid";
      PK_Text(PK_Name(id, "_TH"), lx, h, PK_WithPrice(tH, h), c);
      PK_Text(PK_Name(id, "_TL"), lx, l, PK_WithPrice(tL, l), c);
      if(InpShowMid && InpShowMidLabel)
         PK_Text(PK_Name(id, "_TM"), lx, m, PK_WithPrice(tM, m), cm);
     }
  }

void PK_Undraw(const long id)
  {
   ObjectDelete(0, PK_Name(id, "_H"));
   ObjectDelete(0, PK_Name(id, "_L"));
   ObjectDelete(0, PK_Name(id, "_M"));
   ObjectDelete(0, PK_Name(id, "_TH"));
   ObjectDelete(0, PK_Name(id, "_TL"));
   ObjectDelete(0, PK_Name(id, "_TM"));
  }

void PK_MoveLabel(const string name, const long x)
  {
   if(ObjectFind(0, name) >= 0)
      ObjectSetInteger(0, name, OBJPROP_TIME, 0, x);
  }

void PK_MoveLabels(const int s, const long lx)
  {
   long id = g_sets[s].id;
   PK_MoveLabel(PK_Name(id, "_TH"), lx);
   PK_MoveLabel(PK_Name(id, "_TL"), lx);
   PK_MoveLabel(PK_Name(id, "_TM"), lx);
  }

void PK_UndrawAll()
  {
   ObjectsDeleteAll(0, g_prefix);
   for(int i = 0; i < g_nSets; i++)
      g_sets[i].drawn = false;
   g_lastWarn = "";
  }

// Brings the chart objects in line with the stored levels. Today's labels follow the last bar
// (target) until the NY close; older labels sit at the line end. Returns true if anything changed.
bool PK_Sync(const long target)
  {
   bool changed = false;
   if(InpShowLabels)
      for(int i = g_nDays - 1; i >= 0; i--)
        {
         if(g_days[i].settled)
            break;
         if(target >= g_days[i].endT)
            g_days[i].settled = true;
        }
   int n = 0;
   for(int s = 0; s < g_nSets; s++)
     {
      if(!g_sets[s].alive)
        {
         if(g_sets[s].drawn)
           {
            PK_Undraw(g_sets[s].id);
            changed = true;
           }
         continue;
        }
      long lx = g_sets[s].x2;
      int  di = PK_FindDay(g_sets[s].dayKey);
      if(InpShowLabels && di >= 0 && !g_days[di].settled)
         lx = PK_MinL(target, g_days[di].endT);
      if(!g_sets[s].drawn)
        {
         PK_DrawSet(s, lx);
         g_sets[s].drawn = true;
         g_sets[s].lblX  = lx;
         changed = true;
        }
      else
         if(lx != g_sets[s].lblX)
           {
            PK_MoveLabels(s, lx);
            g_sets[s].lblX = lx;
            changed = true;
           }
      if(n != s)
         g_sets[n] = g_sets[s];
      n++;
     }
   g_nSets = n;
   return changed;
  }

//+------------------------------------------------------------------+
//| Warnings (small text, top right)                                 |
//+------------------------------------------------------------------+
string PK_ServerWarning()
  {
   if(PK_InTester())
      return "";
   if(InpSrvMode == PK_SRV_AUTO)
     {
      if(!g_srvKnown)
         return "pk_dowjones_Levels: waiting for the broker connection to read the server time.";
      return "";
     }
   long off = 0;
   if(!PK_MeasuredOffset(off))
      return "";
   long now   = (long)TimeGMT();
   long model = PK_ServerFromUtc(now) - now;
   long diff  = off - model;
   if(diff < 0)
      diff = -diff;
   if(diff <= 900)
      return "";
   string s = "pk_dowjones_Levels: broker server time is ";
   s += PK_GmtText(off);
   s += ", the setting gives ";
   s += PK_GmtText(model);
   s += ". Use Auto or fix 'Broker server time'.";
   return s;
  }

// A warning longer than one chart text (63 characters) is shown on several lines, split at spaces.
// End (exclusive) of the line that starts at pos.
int PK_LineEnd(const string msg, const int pos)
  {
   int len = StringLen(msg);
   if(len - pos <= PK_TEXT_MAX)
      return len;
   int end = pos + PK_TEXT_MAX;
   while(end > pos && StringGetCharacter(msg, end) != ' ')
      end--;
   return end > pos ? end : pos + PK_TEXT_MAX;
  }

bool PK_UpdateWarning()
  {
   string msg = "";
   if(!g_tfPdPwOk)
      msg = "pk_dowjones_Levels: use an intraday chart.";
   else
     {
      string sw = PK_ServerWarning();
      if(sw != "")
         msg = sw;
      else
         if(!g_sessValid)
            msg = "pk_dowjones_Levels: invalid NY session (start 04:00 or later, end after start).";
         else
            if(!g_intradayOk)
               msg = "pk_dowjones_Levels: session levels need a 1-30 min chart. Showing previous day / week only.";
            else
               if(g_noPreData && (InpShow4H || InpShowP1 || InpShow30 || InpShow15))
                  msg = "pk_dowjones_Levels: no pre-market data on this symbol. Pre-NY levels unavailable.";
     }
   if(msg == g_lastWarn)
      return false;
   g_lastWarn = msg;
   // Line spacing in pixels, larger on high-DPI screens where the font is drawn larger.
   int gap = (int)MathRound(14.0 * (double)TerminalInfoInteger(TERMINAL_SCREEN_DPI) / 96.0);
   if(gap < 14)
      gap = 14;
   int len = StringLen(msg);
   int pos = 0;
   for(int i = 0; i < PK_WARN_LINES; i++)
     {
      string name = g_prefix + "WARN";
      if(i > 0)
         name += IntegerToString(i);
      if(pos >= len)
        {
         ObjectDelete(0, name);
         continue;
        }
      int end = PK_LineEnd(msg, pos);
      if(ObjectFind(0, name) < 0 && ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0))
        {
         ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_RIGHT_UPPER);
         ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_RIGHT_UPPER);
         ObjectSetInteger(0, name, OBJPROP_XDISTANCE, 8);
         ObjectSetInteger(0, name, OBJPROP_YDISTANCE, 8 + gap * i);
         ObjectSetInteger(0, name, OBJPROP_COLOR, clrGray);
         ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
         ObjectSetString(0, name, OBJPROP_FONT, "Arial");
         ObjectSetInteger(0, name, OBJPROP_BACK, false);
         ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
        }
      ObjectSetString(0, name, OBJPROP_TEXT, StringSubstr(msg, pos, end - pos));
      pos = end;
      while(pos < len && StringGetCharacter(msg, pos) == ' ')
         pos++;
     }
   return true;
  }

//+------------------------------------------------------------------+
//| Data readiness                                                   |
//+------------------------------------------------------------------+
bool PK_SeriesReady(const ENUM_TIMEFRAMES tf)
  {
   if(iBars(_Symbol, tf) <= 0)
      return false;
   if((long)iTime(_Symbol, tf, 0) <= 0)
      return false;
   return SeriesInfoInteger(_Symbol, tf, SERIES_SYNCHRONIZED) != 0 || g_waitTicks >= 10;
  }

bool PK_DataReady()
  {
   if(!PK_SeriesReady(PERIOD_D1) || !PK_SeriesReady(PERIOD_W1) || !PK_SeriesReady(PERIOD_MN1))
      return false;
   if(!g_modeOpen && g_intradayOk)
     {
      if(!PK_SeriesReady(PERIOD_H4) || !PK_SeriesReady(PERIOD_H1) || !PK_SeriesReady(PERIOD_M30))
         return false;
      if(g_tf15Ok && !PK_SeriesReady(PERIOD_M15))
         return false;
     }
   return true;
  }

// Reads the broker offset; returns true if it changed (all levels must then be rebuilt).
bool PK_RefreshServerBase()
  {
   long base = g_srvBase;
   if(!PK_ReadServerBase(base))
      return false;
   bool moved = base != g_srvBase;
   g_srvBase  = base;
   g_srvKnown = true;
   return moved;
  }

//+------------------------------------------------------------------+
//| Object names                                                     |
//+------------------------------------------------------------------+
string PK_B(const bool v) { return v ? "1" : "0"; }
string PK_I(const long v) { return IntegerToString(v) + ","; }

// All chart objects start with a prefix made from the settings: objects that come back with a
// template or a chart reload are found and replaced, and two copies of the indicator with
// different settings do not touch each other's objects.
string PK_MakePrefix()
  {
   string k = InpSession + "|";
   k += PK_I(InpLabelTz) + PK_I(InpBasis);
   k += PK_B(InpShowPW) + PK_I(InpColPW) + PK_I(InpWidPW);
   k += PK_B(InpShowPD) + PK_I(InpColPD) + PK_I(InpWidPD);
   k += PK_B(InpShow4H) + PK_I(InpCol4H) + PK_I(InpWid4H);
   k += PK_B(InpShowP1) + PK_I(InpColP1) + PK_I(InpWidP1);
   k += PK_B(InpShowS1) + PK_I(InpColS1) + PK_I(InpWidS1);
   k += PK_B(InpShowMid) + PK_I(InpMidTransp) + PK_I(InpMidStyle);
   k += PK_B(InpShowLabels) + PK_I(InpLabelSize) + PK_B(InpShowPrice) + PK_B(InpShowMidLabel) + PK_I(InpLabelOffset);
   k += PK_I(InpKeepDays);
   k += PK_B(InpShow30) + PK_I(InpCol30) + PK_I(InpWid30);
   k += PK_B(InpShowPM) + PK_I(InpColPM) + PK_I(InpWidPM);
   k += PK_B(InpShow15) + PK_I(InpCol15) + PK_I(InpWid15);
   k += PK_B(InpShowP3M) + PK_I(InpColP3M) + PK_I(InpWidP3M);
   k += PK_B(InpShowPY) + PK_I(InpColPY) + PK_I(InpWidPY);
   k += PK_I(InpSrvMode) + PK_I(InpSrvDst) + DoubleToString(InpSrvOffset, 2);
   return "PKL" + IntegerToString((long)PK_Hash(k)) + "_";
  }

//+------------------------------------------------------------------+
//| Indicator events                                                 |
//+------------------------------------------------------------------+
int OnInit()
  {
   g_modeOpen = InpBasis == PK_BASIS_OPEN;
   // Session input format is "HHMM-HHMM".
   g_openH  = PK_Num(InpSession, 0, 2, 9);
   g_openM  = PK_Num(InpSession, 2, 2, 30);
   g_closeH = PK_Num(InpSession, 5, 2, 16);
   g_closeM = PK_Num(InpSession, 7, 2, 0);
   int openMins  = g_openH * 60 + g_openM;
   int closeMins = g_closeH * 60 + g_closeM;
   g_sessValid   = closeMins > openMins && openMins >= 240 && closeMins <= 24 * 60 && g_openM < 60 && g_closeM < 60;

   // Previous day / week work on intraday and daily charts. Session levels need a 1-30 minute chart.
   g_tfSec      = PeriodSeconds();
   g_tfPdPwOk   = g_tfSec > 0 && g_tfSec <= PK_DAY;
   g_intradayOk = g_tfSec > 0 && g_tfSec <= 1800 && g_sessValid;
   g_tf15Ok     = g_intradayOk && g_tfSec <= 900;

   g_keepDays    = PK_ClampI(InpKeepDays, 1, 10);
   g_midTransp   = PK_ClampI(InpMidTransp, 0, 100);
   g_labelOffset = PK_ClampI(InpLabelOffset, 0, 200);

   g_srvBase  = (long)MathRound(PK_ManualHours() * 4.0) * 900;
   g_srvKnown = false;
   g_srvSaved = false;
   PK_RefreshServerBase();

   g_bg     = (color)ChartGetInteger(0, CHART_COLOR_BACKGROUND);
   g_prefix = PK_MakePrefix();
   ObjectsDeleteAll(0, g_prefix);

   g_nSets      = 0;
   g_nDays      = 0;
   g_lastOpenT  = 0;
   g_lastTarget = 0;
   g_waiting    = false;
   g_waitTicks  = 0;
   g_retryCount = 0;
   g_lastWarn   = "";

   IndicatorSetString(INDICATOR_SHORTNAME, "pk_dowjones_Levels 15m-1Y");
   EventSetTimer(3);
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, g_prefix);
   ChartRedraw(0);
  }

int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
  {
   if(rates_total < 2)
      return(0);
   ArraySetAsSeries(time, false);
   ArraySetAsSeries(high, false);
   ArraySetAsSeries(low, false);
   if(!g_tfPdPwOk)
     {
      if(PK_UpdateWarning())
         ChartRedraw(0);
      return(rates_total);
     }
   if(PK_RefreshServerBase())
      g_lastOpenT = 0;
   if(!PK_DataReady())
     {
      g_waiting = true;
      return(0);
     }

   int  last = rates_total - 1;
   bool full = prev_calculated <= 0 || g_lastOpenT <= 0 || (long)time[0] != g_firstBarT;
   int  k0   = -1;
   if(!full)
     {
      k0 = last;
      while(k0 >= 0 && (long)time[k0] > g_lastOpenT)
         k0--;
      if(k0 < 0 || (long)time[k0] != g_lastOpenT)
         full = true;
     }

   bool newBar = false;
   if(full)
     {
      // Rebuild from enough history for the kept days. The last bar is still forming:
      // only what is known at its open is used.
      PK_UndrawAll();
      PK_CoreReset((long)time[0]);
      long startT = (long)time[last] - (long)(g_keepDays * 7 / 5 + 10) * PK_DAY;
      int  lo = 0, hi = last;
      while(lo < hi)
        {
         int mid = (lo + hi) / 2;
         if((long)time[mid] < startT)
            lo = mid + 1;
         else
            hi = mid;
        }
      for(int k = lo; k < last; k++)
        {
         PK_BarOpen((long)time[k]);
         PK_BarClose(high[k], low[k]);
        }
      PK_BarOpen((long)time[last]);
      newBar = true;
     }
   else
      if(k0 < last)
        {
         // The bar that was forming has closed; process it and any newer closed bars.
         PK_BarClose(high[k0], low[k0]);
         for(int k = k0 + 1; k < last; k++)
           {
            PK_BarOpen((long)time[k]);
            PK_BarClose(high[k], low[k]);
           }
         PK_BarOpen((long)time[last]);
         newBar = true;
        }
   g_lastOpenT = (long)time[last];

   if(g_retry)
     {
      // Higher timeframe data is still loading: rebuild a bit later.
      g_retry     = false;
      g_retryCount++;
      g_lastOpenT = 0;
      g_waiting   = true;
      return(0);
     }
   if(full)
      g_retryCount = 0;

   bool changed = false;
   if(newBar)
     {
      long target = (long)time[last] + (long)g_labelOffset * g_tfSec;
      g_lastTarget = target;
      changed = PK_Sync(target);
     }
   if(PK_UpdateWarning())
      changed = true;
   if(changed)
      ChartRedraw(0);
   return(rates_total);
  }

void OnTimer()
  {
   if(!g_tfPdPwOk)
      return;
   if(PK_RefreshServerBase())
     {
      g_lastOpenT = 0;
      g_waiting   = true;
     }
   if(g_waiting)
     {
      g_waitTicks++;
      if(PK_DataReady())
        {
         g_waiting = false;
         ChartSetSymbolPeriod(0, _Symbol, _Period);
        }
     }
   if(PK_UpdateWarning())
      ChartRedraw(0);
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id != CHARTEVENT_CHART_CHANGE)
      return;
   color bg = (color)ChartGetInteger(0, CHART_COLOR_BACKGROUND);
   if(bg == g_bg)
      return;
   // New chart background: repaint the mid lines with the new blend.
   g_bg = bg;
   PK_UndrawAll();
   PK_Sync(g_lastTarget);
   PK_UpdateWarning();
   ChartRedraw(0);
  }
//+------------------------------------------------------------------+
// END pk_dowjones_Levels
