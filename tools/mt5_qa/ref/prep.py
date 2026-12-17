# Builds test cases from the real YM=F data: chart bars and higher timeframe candles in the
# server time of a simulated broker, the way MetaTrader 5 builds them (all timeframes from the
# finest data, H4 / D1 aligned to server midnight, W1 from Sunday, MN1 from the 1st).
# usage: python3 -I prep.py <datadir> <outdir>
import json, os, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

DATA, OUT = sys.argv[1], sys.argv[2]
NY = ZoneInfo("America/New_York")
LON = ZoneInfo("Europe/London")

def load(name, step):
    r = json.load(open(f"{DATA}/{name}.json"))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    out = {}
    for t, h, l in zip(r["timestamp"], q["high"], q["low"]):
        if h is None or l is None or (step and t % step != 0):
            continue
        out[t] = (float(h), float(l))
    return out

m1 = {}
for i in range(4):
    m1.update(load(f"m1_{i}", 60))
m5 = load("m5", 300)
d1raw = load("d1", 0)
M1 = sorted(m1.items())
M5 = sorted(m5.items())

def dst(rule, utc):
    if rule == "NONE":
        return False
    z = NY if rule == "US" else LON
    return bool(datetime.fromtimestamp(utc, timezone.utc).astimezone(z).dst())

def to_srv(cfg, utc):
    return utc + cfg["base"] + (3600 if dst(cfg["rule"], utc) else 0)

def civil(days):
    d = datetime.fromtimestamp(days * 86400, timezone.utc)
    return d.year, d.month, d.day

def month_start(t):
    y, m, _ = civil(t // 86400)
    return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp())

def agg(bars, key):
    out = {}
    for t, h, l in bars:
        k = key(t)
        if k in out:
            oh, ol = out[k]
            out[k] = (max(oh, h), min(ol, l))
        else:
            out[k] = (h, l)
    return sorted((k, v[0], v[1]) for k, v in out.items())

def write(path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(" ".join(str(x) if isinstance(x, int) else repr(float(x)) for x in r) + "\n")

def is_rth(u):
    d = datetime.fromtimestamp(u, timezone.utc).astimezone(NY)
    return d.weekday() < 5 and 570 <= d.hour * 60 + d.minute < 960

def build(cfg, chart, name, holes=None, rth=False, drop=None):
    """chart: M1 M2 M5 M15 M20 M30 H1 D1 W1. rth: only 09:30-16:00 NY bars (stock / cash index CFD).
    drop(utc): minutes without any tick (the bar is missing on every timeframe)"""
    keep = lambda t: (not rth or is_rth(t)) and (drop is None or not drop(t))
    srv1 = [(to_srv(cfg, t), h, l, t) for t, (h, l) in M1 if keep(t)]
    srv5 = [(to_srv(cfg, t), h, l, t) for t, (h, l) in M5 if keep(t)]
    fine_src = srv1 if chart in ("M1", "M2") else srv5
    first_fine = fine_src[0][0]
    # intraday base: chart data where available, 5 minute data before it
    base = [(t, h, l) for t, h, l, _ in srv5 if t < first_fine] + [(t, h, l) for t, h, l, _ in fine_src]
    base.sort()
    tfs = {"M15": 900, "M30": 1800, "H1": 3600, "H4": 14400}
    htf = {k: agg(base, lambda t, s=s: t - t % s) for k, s in tfs.items()}
    # D1: from the intraday data for fully covered server days, the exchange daily bars before
    first_full_day = (base[0][0] // 86400 + 1) * 86400
    d_intra = agg([b for b in base if b[0] >= first_full_day], lambda t: t - t % 86400)
    d_old = []
    for t, (h, l) in sorted(d1raw.items()):
        nyd = datetime.fromtimestamp(t, timezone.utc).astimezone(NY).date()
        st = int(datetime(nyd.year, nyd.month, nyd.day, tzinfo=timezone.utc).timestamp())
        if st < first_full_day:
            d_old.append((st, h, l))
    D1 = sorted(d_old + d_intra)
    W1 = agg(D1, lambda t: t - ((t // 86400 + 4) % 7) * 86400 - t % 86400)
    MN1 = agg(D1, month_start)
    htf.update({"D1": D1, "W1": W1, "MN1": MN1})
    if holes:
        for tf, idx in holes:
            del htf[tf][idx]
    # chart bars (server time, true UTC)
    if chart in ("M1", "M5"):
        rows = [(t, u, h, l) for t, h, l, u in fine_src]
    elif chart in ("M2", "M15", "M20", "M30", "H1"):
        step = {"M2": 120, "M15": 900, "M20": 1200, "M30": 1800, "H1": 3600}[chart]
        a = {}
        for t, h, l, u in fine_src:
            k = t - t % step
            if k in a:
                a[k] = (max(a[k][0], h), min(a[k][1], l), a[k][2])
            else:
                a[k] = (h, l, u - (t - k))
        rows = sorted((k, v[2], v[0], v[1]) for k, v in a.items())
    else:
        src = htf["D1"] if chart == "D1" else htf["W1"]
        rows = []
        for t, h, l in src:
            # true UTC of a server time (search the two candidates)
            u = t - cfg["base"]
            if to_srv(cfg, u - 3600) == t:
                u -= 3600
            rows.append((t, u, h, l))
    d = f"{OUT}/{name}"
    os.makedirs(d, exist_ok=True)
    write(f"{d}/chart.txt", rows)
    for k, v in htf.items():
        write(f"{d}/{k}.txt", v)
    json.dump({"base": cfg["base"], "rule": cfg["rule"], "chart": chart, "bars": len(rows)}, open(f"{d}/meta.json", "w"))
    return len(rows)

CFGS = {
    "ny7": {"base": 7200, "rule": "US"},     # GMT+2 / +3 with US dates (New York close brokers)
    "eu2": {"base": 7200, "rule": "EU"},     # GMT+2 / +3 with European dates
    "utc0": {"base": 0, "rule": "NONE"},     # GMT+0, no daylight saving
    "lon": {"base": 0, "rule": "EU"},        # London time
    "gmt8": {"base": 28800, "rule": "NONE"}, # server midnight inside the NY session
    "nyt": {"base": -18000, "rule": "US"},   # New York time
    "gmt3": {"base": 10800, "rule": "NONE"}, # fixed GMT+3
}
def ny_min(u):
    d = datetime.fromtimestamp(u, timezone.utc).astimezone(NY)
    return d.date(), d.weekday(), d.hour * 60 + d.minute

def gap_rule(rth):
    """Missing minutes: the history starts inside the session (10:40 NY on the first weekday), the
    closing bar of windows is missing on some days (15:55, 10:25), no ticks for the 4 hours before a
    09:00 open on two days, and for one hour inside the session on one day."""
    days = sorted({ny_min(t)[0] for t, _ in M5 if ny_min(t)[1] < 5})
    first = days[0]
    idx = {d: i for i, d in enumerate(days)}
    def drop(u):
        d, wd, m = ny_min(u)
        if d < first or (d == first and m < 640):
            return True
        i = idx.get(d, -1)
        if i < 0:
            return False
        if 955 <= m < 960 and i % (2 if rth else 3) == 1:
            return True
        if 625 <= m < 630 and i % 4 == 2:
            return True
        if not rth and 300 <= m < 540 and i in (5, 12):
            return True
        return 660 <= m < 720 and i == 7
    return drop

if __name__ == "__main__" and sys.argv[3:] == ["gaps"]:
    print("ny7_M5_gaps", build(CFGS["ny7"], "M5", "ny7_M5_gaps", drop=gap_rule(False)))
    print("ny7_M5_rthgaps", build(CFGS["ny7"], "M5", "ny7_M5_rthgaps", rth=True, drop=gap_rule(True)))
    print("utc0_M1_gaps", build(CFGS["utc0"], "M1", "utc0_M1_gaps", drop=gap_rule(False)))
    sys.exit(0)

if __name__ == "__main__":
    print("m1", len(M1), "m5", len(M5), "d1", len(d1raw))
    plan = [(c, ch) for c in CFGS for ch in ("M1", "M5")]
    plan += [("ny7", ch) for ch in ("M2", "M15", "M20", "M30", "H1", "D1", "W1")]
    plan += [("eu2", "M15"), ("gmt8", "M15"), ("utc0", "M30"), ("nyt", "M20")]
    for c, ch in plan:
        n = build(CFGS[c], ch, f"{c}_{ch}")
        print(f"{c}_{ch}", n)
    for c, ch in (("ny7", "M5"), ("ny7", "M1"), ("utc0", "M5")):
        print(f"{c}_{ch}_rth", build(CFGS[c], ch, f"{c}_{ch}_rth", rth=True))
    # missing higher timeframe candles (data still loading / broken history)
    print("ny7_M5_holes", build(CFGS["ny7"], "M5", "ny7_M5_holes", holes=[("H1", -30), ("D1", -5), ("M15", -200), ("W1", -2)]))
