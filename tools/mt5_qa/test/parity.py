# Compares the MQL5 indicator (compiled as C++ against the MT5 emulation) with the independent
# Python reference, on real YM=F data, for many settings, brokers and chart timeframes.
# usage: python3 -I parity.py [filter]
import difflib, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(S, "ref"))
from pk_ref import Ref, fnv  # noqa: E402

HARNESS = os.environ.get("PK_HARNESS", os.path.join(HERE, "harness"))
CASES = os.path.join(S, "cases")
PER = {"M1": (1, 60), "M2": (2, 120), "M5": (5, 300), "M15": (15, 900), "M20": (20, 1200), "M30": (30, 1800),
       "H1": (16385, 3600), "D1": (16408, 86400), "W1": (32769, 604800)}

def harness(case, inputs, extra, mode_args):
    chart = json.load(open(f"{CASES}/{case}/meta.json"))["chart"]
    args = [HARNESS, f"{CASES}/{case}", "--period", str(PER[chart][0])]
    for k, v in inputs.items():
        args += ["--set", f"{k}={v}"]
    args += extra + mode_args
    p = subprocess.run(args, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

def make_ref(case, inputs, extra):
    chart = json.load(open(f"{CASES}/{case}/meta.json"))["chart"]
    kw = {}
    if "--digits" in extra:
        kw["digits"] = int(extra[extra.index("--digits") + 1])
    if "--tick" in extra:
        kw["tick"] = float(extra[extra.index("--tick") + 1])
    if "--bg" in extra:
        kw["bg"] = int(extra[extra.index("--bg") + 1], 0)
    typed = {}
    for k, v in inputs.items():
        typed[k] = v if k == "InpSession" else (float(v) if k == "InpSrvOffset" else int(v))
    r = Ref(f"{CASES}/{case}", typed, PER[chart][1], **kw)
    r.tester = "--tester" in extra
    return r

def opt(extra, name, default):
    return int(extra[extra.index(name) + 1]) if name in extra else default

def show_diff(a, b):
    d = list(difflib.unified_diff(a.splitlines(), b.splitlines(), "mql5", "reference", lineterm="", n=0))
    print("\n".join(d[:40]))

class _R(list):
    def append(self, r):
        super().append(r)
        print(("PASS " if r[2] else "FAIL ") + r[0] + " | " + r[1] + " | " + r[3], flush=True)
        if not r[2] and os.environ.get("PK_FAILFAST"):
            sys.exit(1)   # mutation tests: one failing check is enough
RESULTS = _R()

def check_full(name, case, inputs, extra=(), ns=(0,), expect_retries=0):
    extra = list(extra)
    skew = opt(extra, "--skew", 0)
    disc = opt(extra, "--disconnected", 0)
    for n in ns:
        rc, out, err = harness(case, inputs, extra, ["full", str(n)])
        if rc != 0:
            RESULTS.append((name, f"full n={n}", False, f"harness rc={rc} {err.strip()[:200]}"))
            continue
        lines = out.splitlines()
        nowSrv, nowUtc = map(int, lines[0].split()[1:3])
        info = lines[1].split()
        retries = int(info[3])
        objs = "".join(x + "\n" for x in lines[2:] if x[:2] in ("L|", "T|", "W|"))
        dig = [x for x in lines if x.startswith("DIGEST")][0].split()
        left = int([x for x in lines if x.startswith("LEFT")][0].split()[1])
        ref = make_ref(case, inputs, extra)
        nn = n if 0 < n <= len(ref.chart) else len(ref.chart)
        want = ref.state_at(nn, nowSrv, nowUtc, skew, disc == 0)
        bl = [x for x in lines if x.startswith("BASE")][0].split()
        okb = int(bl[1]) == ref.base and (bl[3] == "1") == ref.known
        ok = objs == want and dig[2] == "OK" and left == 0 and okb and \
            (expect_retries is None or retries == expect_retries)
        detail = f"objects={objs.count(chr(10))} retries={retries} base={bl[1]}"
        if not okb:
            detail += f" BASE MISMATCH (ref {ref.base} known={ref.known})"
        if objs != want:
            show_diff(objs, want)
            detail += " OBJECT MISMATCH"
        if dig[2] != "OK":
            detail += " BAD OBJECT PROPS"
        if left:
            detail += f" {left} objects left after deinit"
        RESULTS.append((name, f"full n={nn}", ok, detail))

def check_live(name, case, inputs, extra=(), start=None, end=None, every=150, seed=1):
    extra = list(extra) + ["--seed", str(seed)]
    skew = opt(extra, "--skew", 0)
    disc = opt(extra, "--disconnected", 0)
    ref = make_ref(case, inputs, extra)
    N = len(ref.chart)
    st = start if start is not None else max(2, N - 3000)
    en = end if end is not None else N
    rc, out, err = harness(case, inputs, extra, ["live", str(st), str(en), str(every)])
    steps = [ln.split() for ln in out.splitlines() if ln.startswith("S ")]
    done = [ln for ln in out.splitlines() if ln.startswith("DONE")]
    bad = 0
    first_bad = None
    bgc = (int(extra[extra.index("--bgchange") + 1]), int(extra[extra.index("--bgchange") + 2], 0)) \
        if "--bgchange" in extra else None
    for s in steps:
        step, n, typ, ret = int(s[1]), int(s[2]), s[3], int(s[4])
        nowSrv, nowUtc, dg = int(s[5]), int(s[6]), s[7]
        connected = disc == 0 or step >= disc
        if bgc and step >= bgc[0]:
            ref.bg = bgc[1]
        want = ref.state_at(n, nowSrv, nowUtc, skew, connected)
        if "%016x" % fnv(want) != dg:
            bad += 1
            if first_bad is None:
                first_bad = (step, n, nowSrv, want)
    detail = f"steps={len(steps)} {done[0] if done else 'NO DONE LINE'}"
    if rc != 0:
        detail += f" rc={rc} " + " ".join(ln for ln in out.splitlines() if not ln.startswith("S "))[:600] + err[:300]
    if bad:
        step, n, nowSrv, want = first_bad
        detail += f" REFERENCE MISMATCH at {bad} steps (first step {step} n {n})"
        rc2, out2, _ = harness(case, inputs, [e for e in extra], ["full", str(n), str(nowSrv - ref.chart[n - 1][0])])
        got = "".join(x + "\n" for x in out2.splitlines() if x[:2] in ("L|", "T|", "W|"))
        show_diff(got, want)
    RESULTS.append((name, f"live {st}-{en}", rc == 0 and bad == 0 and len(steps) > 0, detail))

def T(name, **kw):
    flt = sys.argv[1] if len(sys.argv) > 1 else ""
    return any(f in name for f in flt.split(","))

if __name__ == "__main__":
    t0 = time.time()
    D = {}  # default inputs
    B2 = {"InpBasis": 1}
    # ---- main brokers / charts, both candle bases
    for case in ["ny7_M1", "ny7_M5", "eu2_M1", "eu2_M5", "utc0_M1", "utc0_M5", "lon_M5", "gmt8_M1", "gmt8_M5",
                 "nyt_M1", "nyt_M5", "gmt3_M5"]:
        rule = {"eu2": 1, "lon": 1, "utc0": 2, "gmt8": 2, "gmt3": 2}.get(case.split("_")[0], 0)
        for bname, b in (("open", D), ("std", B2)):
            inp = dict(b, InpSrvDst=rule)
            nm = f"{case}/{bname}"
            if T(nm):
                check_full(nm, case, inp, ns=(0, 1000, 5000))
                check_live(nm, case, inp, every=200)
    # ---- other chart timeframes
    for case in ["ny7_M2", "ny7_M15", "ny7_M20", "ny7_M30", "eu2_M15", "gmt8_M15", "utc0_M30", "nyt_M20"]:
        rule = {"eu2": 1, "utc0": 2, "gmt8": 2}.get(case.split("_")[0], 0)
        for bname, b in (("open", D), ("std", B2)):
            nm = f"{case}/{bname}"
            if T(nm):
                check_full(nm, case, dict(b, InpSrvDst=rule), ns=(0, 700))
                check_live(nm, case, dict(b, InpSrvDst=rule), start=2, every=150)
    for case in ["ny7_H1", "ny7_D1", "ny7_W1"]:
        if T(case):
            check_full(case, case, D, ns=(0, 300))
            check_live(case, case, D, start=2, every=100)
    # ---- days to keep, settings
    for kd in (3, 10):
        for bname, b in (("open", D), ("std", B2)):
            nm = f"keep{kd}/{bname}"
            if T(nm):
                check_full(nm, "ny7_M5", dict(b, InpKeepDays=kd), ns=(0, 3000))
                check_live(nm, "ny7_M5", dict(b, InpKeepDays=kd), start=2, every=300)
    variants = {
        "nomid": {"InpShowMid": 0},
        "nolabels": {"InpShowLabels": 0},
        "price": {"InpShowPrice": 1, "InpLabelSize": 3, "InpLabelTz": 1, "InpMidStyle": 1, "InpMidTransp": 80},
        "midlabel_off": {"InpShowMidLabel": 0, "InpLabelOffset": 0, "InpLabelTz": 2},
        "utc_lbl_solid": {"InpLabelTz": 3, "InpMidStyle": 2, "InpLabelSize": 0, "InpLabelOffset": 200},
        "some_off": {"InpShowPW": 0, "InpShowP1": 0, "InpShow15": 0, "InpShowPY": 0, "InpWid4H": 9, "InpWidPD": 0},
        "others_off": {"InpShowPD": 0, "InpShow4H": 0, "InpShowS1": 0, "InpShow30": 0, "InpShowPM": 0, "InpShowP3M": 0},
        "colors": {"InpColPW": 255, "InpCol4H": 65280, "InpColS1": 0, "InpMidTransp": 0},
        "session2": {"InpSession": "0800-1130", "InpKeepDays": 2},
        "session3": {"InpSession": "0400-2400"},
        "session4": {"InpSession": "1000-1545", "InpKeepDays": 4},
        "badsession": {"InpSession": "0300-1600"},
        "badsession2": {"InpSession": "1600-0930"},
        "badsession3": {"InpSession": "9:30-16:0"},
    }
    for vn, vi in variants.items():
        for bname, b in (("open", D), ("std", B2)):
            nm = f"{vn}/{bname}"
            if T(nm):
                extra = ["--digits", "1", "--tick", "0.5"] if vn == "price" else []
                extra += ["--bg", "0xFFFFFF"] if vn == "colors" else []
                check_full(nm, "ny7_M5", dict(b, **vi), extra, ns=(0, 4000))
                check_live(nm, "ny7_M5", dict(b, **vi), extra, every=250)
    # ---- broker clock: manual settings, wrong DST rule, clock skew, no connection
    if T("manual_ok"):
        check_full("manual_ok", "ny7_M5", {"InpSrvMode": 1, "InpSrvOffset": 2.0}, ns=(0, 3000))
        check_live("manual_ok", "ny7_M5", {"InpSrvMode": 1, "InpSrvOffset": 2.0}, start=2, every=400)
    if T("manual_wrong"):
        check_full("manual_wrong", "ny7_M5", {"InpSrvMode": 1, "InpSrvOffset": 0.0}, ns=(0, 3000))
        check_live("manual_wrong", "ny7_M5", {"InpSrvMode": 1, "InpSrvOffset": 3.0}, start=2, every=400)
    if T("manual_utc0"):
        check_full("manual_utc0", "utc0_M5", {"InpSrvMode": 1, "InpSrvOffset": 0.0, "InpSrvDst": 2}, ns=(0, 3000))
    if T("wrongrule"):
        # broker uses European dates, setting says US: Auto still follows the broker clock now
        check_full("wrongrule", "eu2_M5", {"InpSrvDst": 0}, ns=(0, 3000, 4000, 4300))
        check_live("wrongrule", "eu2_M5", {"InpSrvDst": 0}, start=2, every=300)
    if T("skew"):
        check_full("skew", "ny7_M5", {}, ["--skew", "500"], ns=(0, 3000))
        check_live("skew", "ny7_M5", {}, ["--skew", "-700"], every=300)
    if T("disconnected"):
        check_full("disconnected", "utc0_M5", {"InpSrvDst": 2}, ["--disconnected", "5"], ns=(0,))
        check_live("disconnected", "utc0_M5", {"InpSrvDst": 2}, ["--disconnected", "40"], every=100)
        check_live("disconnected_ny7", "ny7_M5", {}, ["--disconnected", "40"], every=100)
    # ---- terminal behaviour: chaotic iBarShift, series not synchronized yet, background change
    if T("chaos"):
        check_full("chaos", "ny7_M5", B2, ["--chaos"], ns=(0, 3000))
        check_live("chaos", "ny7_M5", B2, ["--chaos"], every=300)
    if T("notsynced"):
        check_full("notsynced", "ny7_M5", B2, ["--notsynced", "25"], ns=(0,), expect_retries=None)
        check_live("notsynced", "ny7_M5", D, ["--notsynced", "7"], every=300)
    if T("bgchange"):
        check_live("bgchange", "ny7_M5", D, ["--bgchange", "50", "0xF0F0F0"], start=12000, every=0)
    # ---- Strategy Tester: TimeGMT equals the server time there, the manual offset is used
    if T("tester"):
        check_full("tester", "ny7_M5", {}, ["--tester", "--skew", "7200"], ns=(0, 3000))
        check_live("tester", "ny7_M5", {}, ["--tester", "--skew", "7200"], every=300)
        check_full("tester_utc0", "utc0_M5", {"InpSrvOffset": 0.0, "InpSrvDst": 2}, ["--tester", "--skew", "0"], ns=(0,))
    # ---- objects left by a template / chart reload: same settings -> replaced, other settings -> untouched
    if T("leftover"):
        rc, out, _ = harness("ny7_M5", {}, [], ["full", "0"])
        pre = [x for x in out.splitlines() if x.startswith("PREFIX")][0].split()[1]
        check_full("leftover_same", "ny7_M5", {}, ["--leftover", pre + "77777_H", "--leftover", pre + "WARN"], ns=(0,))
        rc, out, _ = harness("ny7_M5", {}, ["--leftover", "PKL1_5_H"], ["full", "0"])
        kept = "L|1|2|1.000000|1.000000|c=1|w=1|s=0|rr=1|rl=0|bk=0|sel=1|hid=0" in out
        rc2, out2, _ = harness("ny7_M5", {"InpKeepDays": 2}, [], ["full", "0"])
        pre2 = [x for x in out2.splitlines() if x.startswith("PREFIX")][0].split()[1]
        RESULTS.append(("leftover_other", "full", kept and pre2 != pre and "LEFT 1" in out,
                        f"other object kept={kept}, prefixes differ={pre2 != pre}"))
    # ---- symbol trading only 09:30-16:00 NY (stock / cash index CFD): no pre-market data
    for case in ("ny7_M5_rth", "ny7_M1_rth", "utc0_M5_rth"):
        for bname, b in (("open", D), ("std", B2)):
            nm = f"{case}/{bname}"
            if T(nm):
                inp = dict(b, InpSrvDst=2 if case.startswith("utc0") else 0, InpKeepDays=2)
                check_full(nm, case, inp, ns=(0, 1500))
                check_live(nm, case, inp, start=2, every=200)
    # ---- the week where US and European clocks differ (Oct 25 - Nov 1 2026), both bases, many days kept
    for case in ("eu2_M5", "lon_M5"):
        for bname, b in (("open", D), ("std", B2)):
            nm = f"dstgap/{case}/{bname}"
            if T(nm):
                check_full(nm, case, dict(b, InpSrvDst=1, InpKeepDays=10), ns=(3400, 3988, 4300, 4540, 4897))
                check_live(nm, case, dict(b, InpSrvDst=1, InpKeepDays=3), start=2600, end=5200, every=200)
    if T("dstgap/eu2_M15"):
        check_full("dstgap/eu2_M15/std", "eu2_M15", dict(B2, InpSrvDst=1, InpKeepDays=10), ns=(1150, 1332, 1516))
    # ---- minutes without ticks: closing bars of windows missing, history starting inside the session,
    #      no data for the 4 hours before a 09:00 open (4H grid)
    for case, rule in (("ny7_M5_gaps", 0), ("ny7_M5_rthgaps", 0), ("utc0_M1_gaps", 2)):
        for bname, b in (("open", D), ("std", B2)):
            nm = f"{case}/{bname}"
            if T(nm):
                inp = dict(b, InpSrvDst=rule)
                check_full(nm, case, inp, ns=(0, 3000))
                check_full(nm + "/keep10", case, dict(inp, InpKeepDays=10), ns=(150, 400, 900))
                check_live(nm, case, dict(inp, InpKeepDays=3), start=2, every=250)
                if case == "ny7_M5_gaps":
                    s9 = dict(inp, InpSession="0900-1600", InpKeepDays=10)
                    check_full(nm + "/0900", case, s9, ns=(0, 2000, 4000))
                    check_live(nm + "/0900", case, s9, start=2, every=300)
    # ---- higher timeframe candles that arrive late (history still downloading): retried until they are there
    if T("late"):
        late = ["--late", "16385", "-30", "4", "--late", "16408", "-5", "6", "--late", "15", "-200", "3", "--late", "32769", "-2", "5"]
        for bname, b in (("open", D), ("std", B2)):
            nm = f"late/{bname}"
            check_full(nm, "ny7_M5", b, late, ns=(0, 13000), expect_retries=None)
            rc, out, _ = harness("ny7_M5", b, late, ["full", "0"])
            rt = int([x for x in out.splitlines() if x.startswith("RET")][0].split()[3])
            RESULTS.append((nm, "retried", rc == 0 and rt >= 1, f"retries={rt}"))
        # the candle the shown level needs is late: session 1H (Dec 16 17:00) and pre-NY 1H (Dec 16 15:00)
        check_full("late/std/s1", "ny7_M5", B2, ["--late", "16385", "-27", "4"], ns=(13193,), expect_retries=None)
        check_full("late/std/pre1", "ny7_M5", B2, ["--late", "16385", "-29", "4"], ns=(13174,), expect_retries=None)
    # ---- missing higher timeframe candles: retried, then the last available candle is used
    if T("holes"):
        for bname, b in (("open", D), ("std", B2)):
            check_full(f"holes/{bname}", "ny7_M5_holes", b, ns=(0, 13000), expect_retries=None)
            check_live(f"holes/{bname}", "ny7_M5_holes", b, start=10000, every=500)

    ok = sum(1 for r in RESULTS if r[2])
    for r in RESULTS:
        if not r[2]:
            print("FAILED: " + r[0] + " | " + r[1] + " | " + r[3])
    print(f"TOTAL {ok}/{len(RESULTS)} passed in {time.time() - t0:.0f}s")
    sys.exit(0 if ok == len(RESULTS) else 1)
