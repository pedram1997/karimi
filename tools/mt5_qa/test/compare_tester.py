"""Compares the chart objects of the REAL MetaTrader 5 Strategy Tester with the Python reference.

The test EA (PKL_TestEA.mq5) runs the indicator in the MT5 Strategy Tester on the broker's real
ticks, writes the indicator's objects at every bar (and at every change inside a bar), and at the
end writes the broker candles of the test. This script feeds the same candles to the independent
reference (ref/pk_ref.py) and compares every snapshot.

    python -I compare_tester.py <results dir> <run tag, e.g. PKL_C> <work dir>

Time zone files come from the tz folder of these tools (Windows Python has none of its own).
"""
import bisect
import json
import os
import sys
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
_TZ = os.path.abspath(os.path.join(HERE, "..", "tz"))
if os.path.isdir(_TZ):
    zoneinfo.reset_tzpath([_TZ] + list(zoneinfo.TZPATH))
sys.path.insert(0, os.path.join(HERE, "..", "ref"))
import pk_ref  # noqa: E402

BASE, RULE = 7200, 0      # what the indicator uses in the tester: manual GMT+2 with US daylight saving


def srv(u):
    return u + BASE + (3600 if pk_ref.dst(RULE, u) else 0)


def unsrv(s):
    c = s - BASE - 3600
    if pk_ref.dst(RULE, c) and srv(c) == s:
        return c
    return s - BASE


def read_rows(p):
    rows = []
    for ln in open(p):
        t, h, l = ln.split()
        rows.append((int(t), float(h), float(l)))
    return rows


def main():
    res, tag, work = sys.argv[1], sys.argv[2], sys.argv[3]
    meta = dict(ln.strip().split("=", 1) for ln in open(os.path.join(res, tag + "_meta.txt")) if "=" in ln)
    period, digits, tick = int(meta["period"]), int(meta["digits"]), float(meta["tick"])
    chart = read_rows(os.path.join(res, tag + "_chart.txt"))
    case = os.path.join(work, tag)
    os.makedirs(case, exist_ok=True)
    with open(os.path.join(case, "chart.txt"), "w") as f:
        for t, h, l in chart:
            f.write("%d %d %r %r\n" % (t, unsrv(t), h, l))
    for tf in ("M15", "M30", "H1", "H4", "D1", "W1", "MN1"):
        with open(os.path.join(case, tf + ".txt"), "w") as f:
            for t, h, l in read_rows(os.path.join(res, tag + "_" + tf + ".txt")):
                f.write("%d %r %r\n" % (t, h, l))
    json.dump({"base": BASE, "rule": "US", "chart": str(period), "bars": len(chart)}, open(os.path.join(case, "meta.json"), "w"))
    times = [r[0] for r in chart]

    # snapshots: the last one of every bar is the state the bar ended with
    snaps, order, nblocks, intra = {}, [], 0, []
    cur = None
    for ln in open(os.path.join(res, tag + "_snap.txt")):
        ln = ln.rstrip("\n")
        if ln.startswith("S|"):
            p = ln.split("|")
            t0, first, bars, nb = int(p[1]), int(p[2]), int(p[3]), p[4] == "1"
            if t0 not in snaps:
                order.append(t0)
            cur = {"first": first, "bars": bars, "lines": [], "nb": nb, "now": int(p[7])}
            if not nb:
                intra.append(t0)
            snaps[t0] = cur
            nblocks += 1
        elif cur is not None and ln:
            cur["lines"].append(ln)

    inputs = {"InpBasis": int(meta["basis"]), "InpKeepDays": int(meta["keep"])}
    refs = {}
    ok = bad = barsdiff = 0
    shown = 0
    first_bad = None
    for t0 in order:
        s = snaps[t0]
        if s["first"] not in refs:
            r = pk_ref.Ref(case, inputs, period, digits, tick)
            k = bisect.bisect_left(times, s["first"])
            r.chart = r.chart[k:]
            r.tester = True
            refs[s["first"]] = (r, [c[0] for c in r.chart])
        r, rt = refs[s["first"]]
        i = bisect.bisect_left(rt, t0)
        if i >= len(rt) or rt[i] != t0:
            print("bar %d not in the candle file" % t0)
            bad += 1
            continue
        n = i + 1
        if n != s["bars"]:
            barsdiff += 1
        exp = r.state_at(n, t0, unsrv(t0)).splitlines()
        got = sorted(s["lines"])
        if got == sorted(exp):
            ok += 1
            continue
        bad += 1
        if first_bad is None:
            first_bad = t0
        if shown < 5:
            shown += 1
            only_mt5 = sorted(set(got) - set(exp))
            only_ref = sorted(set(exp) - set(got))
            print("MISMATCH bar %d (%s server), MT5 %d objects, reference %d" % (
                t0, pk_ref.datetime.fromtimestamp(t0, pk_ref.UTC).strftime("%Y-%m-%d %H:%M"), len(got), len(exp)))
            for x in only_mt5[:6]:
                print("   MT5 only: " + x)
            for x in only_ref[:6]:
                print("   ref only: " + x)
    total = ok + bad
    nonempty = sum(1 for t0 in order if snaps[t0]["lines"])
    print("%s: %d bars compared, %d equal, %d different, %d with objects, %d snapshots, %d changes inside a bar, "
          "%d bar-count differences" % (tag, total, ok, bad, nonempty, nblocks, len(intra), barsdiff))
    print("RESULT %s %s" % (tag, "PASS" if bad == 0 and total > 0 else "FAIL"))
    return 0 if bad == 0 and total > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
