# Mutation test: small deliberate bugs in the MQL5 code must be caught by the tests.
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(HERE)
B = os.path.join(S, "build_mut")
os.makedirs(B, exist_ok=True)
shutil.copy(os.path.join(HERE, "harness.cpp"), B)
shutil.copy(os.path.join(HERE, "shim.h"), B)
src = open(os.path.join(S, "src", "pk_levels.mq5")).read()
MUTS = [
    ("      if(barCloseUtc >= g_acc[a].t1)", "      if(barCloseUtc > g_acc[a].t1)", "window closes one bar late"),
    ("      if(PK_Weekday(PK_FloorDiv(o, PK_DAY)) == 0)", "      if(PK_Weekday(PK_FloorDiv(o, PK_DAY)) == 7)", "Sunday candle not skipped"),
    ("   if(!PK_BarAt(PK_FamTf(f), cs - 1, h, l, o))", "   if(!PK_BarAt(PK_FamTf(f), cs, h, l, o))", "uses the forming candle"),
    ("   if(st + dur <= closeT)", "   if(st + dur < closeT)", "last session window dropped"),
    ("PK_PrevCandle(0, tSrv, o, c, h, l) && c <= openT && c > openT - 4 * PK_HOUR)",
     "PK_PrevCandle(0, tSrv, o, c, h, l) && c <= openT && c >= openT - 4 * PK_HOUR)", "pre-NY 4H bound"),
    ("      while(g_nDays > g_keepDays)", "      while(g_nDays > g_keepDays + 1)", "keeps one day too many"),
    ("         lx = PK_MinL(target, g_days[di].endT);", "         lx = target;", "labels past the line end"),
    ("PK_UtcFromServer(dayStart)) - closeSec + PK_DAY, PK_DAY);", "PK_UtcFromServer(dayStart)) - closeSec, PK_DAY);", "trading day off by one"),
    ("         for(int k = k0 + 1; k < last; k++)", "         for(int k = k0 + 2; k < last; k++)", "skips a bar in bursts"),
    ("         g_acc[a].ok  = !g_curFirst;", "         g_acc[a].ok  = true;", "cut-off first window used"),
    ("   long u = ny + 4 * PK_HOUR;", "   long u = ny + 5 * PK_HOUR;", "NY to UTC wrong in summer"),
    ("            int qm = ((m - 1) / 3) * 3 + 1;", "            int qm = (m / 3) * 3 + 1;", "wrong quarter"),
    ("         if(g_acc[a].ok && g_acc[a].key == g_dayKey)", "         if(g_acc[a].ok)", "fallback crosses days"),
    ("      long target = (long)time[last] + (long)g_labelOffset * g_tfSec;", "      long target = (long)time[last] + (long)g_labelOffset * 60;", "label offset in minutes"),
    ("   long cs  = tSrv - PK_Mod(tSrv, dur);\n   long o   = 0;", "   long cs  = tSrv - PK_Mod(tSrv + 3600, dur);\n   long o   = 0;", "4H grid shifted"),
    ("   return utc + (PK_EuDst(utc) ? 2 : 1) * PK_HOUR;", "   return utc + 1 * PK_HOUR;", "Berlin label ignores DST"),
    ("      if(g_prevT >= foundEnd && g_prevT < limit)", "      if(false)", "missing candle not retried"),
    ("   if(firstSessBar && !g_curFirst)\n      g_noPreData", "   if(firstSessBar)\n      g_noPreData", "pre-data check on first bar"),
    ("   bool full = prev_calculated <= 0 || g_lastOpenT <= 0 || (long)time[0] != g_firstBarT;",
     "   bool full = prev_calculated <= 0 || g_lastOpenT <= 0;", "history change not rebuilt"),
    ("   return PK_ClampI(w, 1, 5);", "   return w;", "width not clamped"),
]
subset = sys.argv[1] if len(sys.argv) > 1 else "ny7_M5/open,ny7_M5/std,keep3/open,ny7_M1/std,holes,price/open,utc0_M5/open"
killed = 0
for old, new, desc in MUTS:
    if src.count(old) != 1:
        print("SKIP (pattern)", desc, src.count(old)); continue
    open(os.path.join(B, "m.mq5"), "w").write(src.replace(old, new))
    subprocess.run([sys.executable, os.path.join(HERE, "conv.py"), os.path.join(B, "m.mq5"), os.path.join(B, "pk_levels_gen.h")],
                   capture_output=True)
    c = subprocess.run(["g++", "-std=c++17", "-O2", "-Wno-unused-parameter", "-o", os.path.join(B, "harness"),
                        os.path.join(B, "harness.cpp")], capture_output=True, text=True)
    if c.returncode != 0:
        print("COMPILE ERROR", desc, c.stderr[:300]); continue
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "parity.py"), subset], capture_output=True, text=True,
                       env=dict(os.environ, PK_HARNESS=os.path.join(B, "harness")))
    fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL ")]
    ok = r.returncode != 0
    killed += ok
    print(("KILLED  " if ok else "SURVIVED") + f" {desc}: {len(fails)} failing checks", flush=True)
print(f"MUTATION SCORE {killed}/{len(MUTS)}")
