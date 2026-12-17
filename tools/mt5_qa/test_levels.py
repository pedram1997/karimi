# Calculation validation: every level the reference creates over the whole history is checked
# against a direct computation from the raw Yahoo data (UTC), with simple independent code:
#   - "From NY open" windows: max / min of the chart bars inside the window, window bounds checked
#   - standard candles: max / min of the raw data inside the broker candle, alignment checked
#   - PD / PW / PM / P3M / PY: max / min of the raw data (or exchange daily bars) of that period
# Also checks that every complete NY session produced all of its windows.
import json, os, sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(S, "ref"))
import pk_ref  # noqa: E402
from pk_ref import Ref  # noqa: E402
NY, LON, UTC = ZoneInfo("America/New_York"), ZoneInfo("Europe/London"), timezone.utc
H, DAY = 3600, 86400
DATA = os.path.join(S, "data")

def raw(name, step):
    r = json.load(open(f"{DATA}/{name}.json"))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return {t: (h, l) for t, h, l in zip(r["timestamp"], q["high"], q["low"]) if h is not None and (not step or t % step == 0)}

M1 = {}
for i in range(4):
    M1.update(raw(f"m1_{i}", 60))
M5 = raw("m5", 300)
DLY = {}
for t, v in raw("d1", 0).items():
    DLY[datetime.fromtimestamp(t, UTC).astimezone(NY).date()] = v

def rng(src, a, b):
    vals = [v for t, v in src.items() if a <= t < b]
    if not vals:
        return None
    return max(v[0] for v in vals), min(v[1] for v in vals)

fails = 0
def bad(msg):
    global fails
    fails += 1
    if fails <= 25:
        print("FAIL", msg)

DUR = {pk_ref.PRE4: 4 * H, pk_ref.S4: 4 * H, pk_ref.PRE1: H, pk_ref.S1: H, pk_ref.PRE30: 1800, pk_ref.S30: 1800,
       pk_ref.PRE15: 900, pk_ref.S15: 900}

def validate(case, basis, period, fine):
    meta = json.load(open(f"{S}/cases/{case}/meta.json"))
    base, rule = meta["base"], {"US": 0, "EU": 1, "NONE": 2}[meta["rule"]]
    inp = {"InpBasis": basis, "InpKeepDays": 10, "InpSrvMode": 1, "InpSrvOffset": base / 3600.0, "InpSrvDst": rule}
    ref = Ref(f"{S}/cases/{case}", inp, period)
    ref.log = []
    n = len(ref.chart)
    ref.state_at(n, ref.chart[-1][0], ref.chart[-1][1])
    srv = lambda u: u + base + (H if pk_ref.dst(rule, u) else 0)
    def unsrv(s):
        c = s - base - H
        return c if rule != 2 and pk_ref.dst(rule, c) and srv(c) == s else s - base
    chart = {u: (h, l) for t, u, h, l in ref.chart}
    fine_src = M1 if fine == "m1" else M5
    first_fine = min(fine_src)
    checked = defaultdict(int)
    sess_windows = defaultdict(set)
    for kind, dayKey, start, h, l, at in ref.log:
        if kind in DUR:
            dur = DUR[kind]
            d = datetime(dayKey // 10000, dayKey // 100 % 100, dayKey % 100)
            op = int(datetime(d.year, d.month, d.day, 9, 30, tzinfo=NY).timestamp())
            cl = int(datetime(d.year, d.month, d.day, 16, 0, tzinfo=NY).timestamp())
            pre = kind in (pk_ref.PRE4, pk_ref.PRE1, pk_ref.PRE30, pk_ref.PRE15)
            if basis == 0:
                # window bounds: Pre-NY windows end at the open, session windows from the open, inside the session
                if pre and start + dur != op:
                    bad(f"{case} pre window {kind} {start} does not end at the open {op}")
                if not pre and ((start - op) % dur != 0 or start < op or start + dur > cl):
                    bad(f"{case} session window {kind} {start} misplaced")
                want = rng(chart, start, start + dur)
                if not pre:
                    sess_windows[(dayKey, dur)].add(start)
            else:
                # broker candle: aligned to the broker clock, closes in the right place
                if srv(start) % dur != 0:
                    bad(f"{case} candle {kind} {start} not aligned to server time")
                if pre and not (op - dur < start + dur <= op):
                    bad(f"{case} pre candle {kind} closes at {start + dur}, open {op}")
                if not pre and not (op < start + dur <= cl):
                    bad(f"{case} session candle {kind} closes at {start + dur} outside the session")
                if start < first_fine:
                    continue
                want = rng(fine_src if start >= min(fine_src) else M5, start, start + dur)
            if want is None or abs(want[0] - h) > 1e-9 or abs(want[1] - l) > 1e-9:
                bad(f"{case} b{basis} kind {kind} day {dayKey} start {start}: got {h}/{l} want {want}")
            checked[kind] += 1
        else:
            s0 = srv(start)
            dstart = (at // DAY) * DAY
            if kind == pk_ref.PD:
                # previous non-Sunday broker day
                p = dstart - DAY
                while datetime.fromtimestamp(p, UTC).weekday() == 6:
                    p -= DAY
                if p < (min(M5) + base + 2 * DAY):
                    continue
                want = rng(fine_src if p >= first_fine + DAY else M5, unsrv(p), unsrv(p + DAY))
                if want is None:   # no trading that day (holiday): the day before
                    continue
            elif kind == pk_ref.PW:
                wk = dstart - ((datetime.fromtimestamp(dstart, UTC).weekday() + 1) % 7) * DAY
                if s0 != wk:
                    bad(f"{case} PW line start {s0} != week start {wk}")
                if wk - 7 * DAY < min(M5) + base + 2 * DAY:
                    continue
                src = fine_src if wk - 7 * DAY >= first_fine + DAY else M5
                want = rng(src, unsrv(wk - 7 * DAY), unsrv(wk))
                if src is M1 and unsrv(wk - 7 * DAY) < first_fine:
                    continue
            else:
                y, m = datetime.fromtimestamp(dstart, UTC).year, datetime.fromtimestamp(dstart, UTC).month
                months = {pk_ref.PM: 1, pk_ref.P3M: 3, pk_ref.PY: 12}[kind]
                if kind == pk_ref.PM:
                    sy, sm = (y - 1, 12) if m == 1 else (y, m - 1)
                elif kind == pk_ref.P3M:
                    qm = ((m - 1) // 3) * 3 + 1
                    sy, sm = (y - 1, 10) if qm == 1 else (y, qm - 3)
                else:
                    sy, sm = y - 1, 1
                ey, em = sy + (sm - 1 + months) // 12, (sm - 1 + months) % 12 + 1
                a = datetime(sy, sm, 1).date()
                b = datetime(ey, em, 1).date()
                if b > datetime(2026, 10, 8).date():
                    # months with intraday data: server-month aggregate of daily bars + intraday days
                    vals = [v for dd, v in DLY.items() if a <= dd < b and dd < datetime(2026, 10, 9).date()]
                    lo_s = int(datetime(2026, 10, 9, tzinfo=UTC).timestamp())
                    e_s = int(datetime(b.year, b.month, b.day, tzinfo=UTC).timestamp())
                    st_s = max(lo_s, int(datetime(a.year, a.month, a.day, tzinfo=UTC).timestamp()))
                    first_day = (srv(min(M5)) // DAY + 1) * DAY
                    if first_day != lo_s:
                        continue   # this broker's first full day differs: covered by parity instead
                    r = rng(M5, unsrv(st_s), unsrv(e_s)) if e_s > st_s else None
                    if r:
                        vals.append(r)
                else:
                    vals = [v for dd, v in DLY.items() if a <= dd < b]
                want = (max(v[0] for v in vals), min(v[1] for v in vals)) if vals else None
            if want is None or abs(want[0] - h) > 1e-9 or abs(want[1] - l) > 1e-9:
                bad(f"{case} b{basis} kind {kind} day {dayKey}: got {h}/{l} want {want}")
            checked[kind] += 1
    # every complete session produced all of its windows (From NY open basis)
    if basis == 0:
        for (dayKey, dur), starts in sess_windows.items():
            d = datetime(dayKey // 10000, dayKey // 100 % 100, dayKey % 100)
            op = int(datetime(d.year, d.month, d.day, 9, 30, tzinfo=NY).timestamp())
            cl = int(datetime(d.year, d.month, d.day, 16, 0, tzinfo=NY).timestamp())
            full = all(any(op + k * 60 <= u < op + k * 60 + 60 for u in chart) for k in range(0, (cl - op) // 60, 30))
            expect = {op + k * dur for k in range((cl - op) // dur)}
            if full and starts != expect:
                bad(f"{case} day {dayKey} dur {dur}: windows {len(starts)} of {len(expect)}")
            checked["sessions"] += 1
    names = {0: "PW", 1: "PD", 2: "PRE4", 3: "PRE1", 4: "S4", 5: "S1", 6: "PRE30", 7: "S30", 8: "PM", 9: "PRE15",
             10: "S15", 11: "P3M", 12: "PY", "sessions": "full-session-checks"}
    print(case, "basis", basis, " ".join(f"{names[k]}={v}" for k, v in sorted(checked.items(), key=lambda x: str(x[0]))))

for case, period, fine in (("ny7_M1", 60, "m1"), ("ny7_M5", 300, "m5"), ("eu2_M5", 300, "m5"), ("utc0_M5", 300, "m5"),
                           ("gmt8_M5", 300, "m5"), ("nyt_M1", 60, "m1"), ("lon_M5", 300, "m5")):
    for basis in (0, 1):
        validate(case, basis, period, fine)
print("LEVEL VALIDATION", "PASS" if fails == 0 else f"FAIL ({fails})")
sys.exit(1 if fails else 0)
