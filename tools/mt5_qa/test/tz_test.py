# Checks the indicator's own calendar and time zone math (MQL5 code, compiled as C++) against the
# IANA time zone database (Python zoneinfo), from 1990 to 2060, densely around every DST switch.
import os, random, subprocess, sys
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ref"))
from pk_ref import Ref, dst  # noqa: E402
NY, LON, BER, UTC = ZoneInfo("America/New_York"), ZoneInfo("Europe/London"), ZoneInfo("Europe/Berlin"), timezone.utc
H = 3600
EU_FROM = 820454400  # 1996: current European rule (US rules are checked from 1990)
rnd = random.Random(7)

def run(lines, sets=()):
    args = [os.environ.get("PK_HARNESS", os.path.join(HERE, "harness")), "/nonexistent"]
    for s in sets:
        args += ["--set", s]
    p = subprocess.run(args + ["tz"], input="\n".join(lines) + "\n", capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("harness failed: " + p.stderr)
    return p.stdout.splitlines()

def local_epoch(u, z):
    d = datetime.fromtimestamp(u, UTC).astimezone(z)
    return int(datetime(d.year, d.month, d.day, d.hour, d.minute, d.second, tzinfo=UTC).timestamp())

# sample times: random + around every switch (US and EU) of every year
T = [rnd.randrange(631152000, 2840140800) for _ in range(20000)]
for y in range(1990, 2061):
    for z in (NY, LON):
        u = int(datetime(y, 1, 1, tzinfo=UTC).timestamp())
        prev = bool(datetime.fromtimestamp(u, UTC).astimezone(z).dst())
        while u < int(datetime(y + 1, 1, 1, tzinfo=UTC).timestamp()):
            cur = bool(datetime.fromtimestamp(u, UTC).astimezone(z).dst())
            if cur != prev:
                for dd in range(-2 * H, 2 * H + 1, 900):
                    T.append(u + dd)
                for dd in (-1, 0, 1):
                    T.append(u - H + dd); T.append(u + dd)
            prev = cur
            u += H
fails = 0
def check(name, got, want, arg):
    global fails
    if got != want:
        fails += 1
        if fails < 20:
            print("FAIL", name, arg, "got", got, "want", want)

# NY local time, DST flags
out = run([f"ny {u}" for u in T] + [f"usdst {u}" for u in T] + [f"eudst {u}" for u in T])
n = len(T)
for i, u in enumerate(T):
    check("ny", int(out[i]), local_epoch(u, NY), u)
    check("usdst", int(out[n + i]), int(bool(datetime.fromtimestamp(u, UTC).astimezone(NY).dst())), u)
    if u >= EU_FROM:
        check("eudst", int(out[2 * n + i]), int(bool(datetime.fromtimestamp(u, UTC).astimezone(LON).dst())), u)
print("ny / usdst / eudst checked:", 3 * n)

# NY local -> UTC (incl. the skipped and repeated hours)
L = [local_epoch(u, NY) for u in T[:8000]] + [rnd.randrange(631152000, 2840140800) for _ in range(4000)]
out = run([f"utcny {x}" for x in L])
for i, x in enumerate(L):
    d = datetime.fromtimestamp(x, UTC)
    want = int(datetime(d.year, d.month, d.day, d.hour, d.minute, d.second, tzinfo=NY).timestamp())
    check("utcny", int(out[i]), want, x)
print("utcny checked:", len(L))

# label clock in each label time zone
for k, z in enumerate((BER, NY, LON, UTC)):
    out = run([f"lbl {u}" for u in T[:6000]], [f"InpLabelTz={k}"])
    for i, u in enumerate(T[:6000]):
        if k in (1, 3) or u >= EU_FROM:
            check(f"lbl{k}", out[i], datetime.fromtimestamp(u, UTC).astimezone(z).strftime("%H:%M"), u)
print("labels checked:", 4 * 6000)

# calendar
D = list(range(-800, 40000, 1)) + [rnd.randrange(-100000, 200000) for _ in range(5000)]
out = run([f"civil {d}" for d in D])
for i, d in enumerate(D):
    dt = datetime(1970, 1, 1) + timedelta(days=d)
    want = f"{dt.year} {dt.month} {dt.day} {(dt.weekday() + 1) % 7} {d}"
    check("civil", out[i], want, d)
print("calendar checked:", len(D))

# broker clock model and the trading day of a broker day, for many brokers
for rule in (0, 1, 2):
    for base in (-18000, -14400, 0, 3600, 7200, 10800, 19800, 28800, 36000, 43200):
        ref = Ref.__new__(Ref)
        ref.rule, ref.base = rule, base
        sample = [u for u in T[:4000] if rule != 1 or u >= EU_FROM][:3000]
        out = run([f"srv {u} {base}" for u in sample], [f"InpSrvDst={rule}"])
        for i, u in enumerate(sample):
            check(f"srv r{rule} b{base}", int(out[i]), u + base + (H if dst(rule, u) else 0), u)
        srvs = [u + base + (H if dst(rule, u) else 0) for u in sample]
        out = run([f"unsrv {s} {base}" for s in srvs], [f"InpSrvDst={rule}"])
        for i, s in enumerate(srvs):
            got = int(out[i])
            check(f"unsrv-roundtrip r{rule} b{base}", got + base + (H if dst(rule, got) else 0), s, s)
        days = [(u // 86400) * 86400 for u in sample[:1500]]
        for close in (16 * H, 11 * H + 1800, 20 * H, 24 * H):
            out = run([f"tday {d} {base} {close}" for d in days], [f"InpSrvDst={rule}"])
            for i, d in enumerate(days):
                u = d - base
                if rule != 2 and dst(rule, d - base - H) and d - base - H + base + H == d:
                    u = d - base - H
                nyl = datetime.fromtimestamp(u, UTC).astimezone(NY)
                td = nyl.date() if nyl.hour * H + nyl.minute * 60 + nyl.second < close else nyl.date() + timedelta(days=1)
                want = (td - datetime(1970, 1, 1).date()).days
                check(f"tday r{rule} b{base} c{close}", int(out[i]), want, d)
print("broker clock / trading day checked")

# Auto offset reading (incl. computer clock error and the DST switch weekends)
NONE = -999999
STATES = [(NONE, NONE)] + [(NONE, d) for d in (0, H, -H)] + [(d, NONE) for d in (0, H, -H)] + [(0, H), (H, 0)]

def weekend_win(rule, g):
    t = datetime.fromtimestamp(g, timezone.utc)
    wk = t.weekday() in (5, 6) or (t.weekday() == 4 and t.hour >= 21)
    return wk and (dst(rule, g + 2 * 86400) != dst(rule, g) or dst(rule, g - 2 * 86400) != dst(rule, g))

def ref_read(rule, srv, u, skew, known, saved):
    r = Ref.__new__(Ref)
    r.inp = {"InpSrvMode": 0}
    r.rule, r.manual_base, r.tester = rule, 7200, False
    r.known = known != NONE
    r.base = known if r.known else 7200
    r.stored = None if saved == NONE else saved
    r._daycache = {}
    r.read_base(srv, u, skew, True)
    return f"1 {r.base} {NONE if r.stored is None else r.stored}"

for rule in (0, 1):
    for base in (0, 7200, 10800, -18000):
        lines, wants, meta = [], [], []
        TT = [u for u in T[:6000] if rule != 1 or u >= EU_FROM][:4000]
        for u in TT:
            for kind in ("official", "other"):
                d = dst(rule, u)
                if kind == "other":
                    # broker clock already / still on the other side of the switch (weekend only)
                    if not weekend_win(rule, u):
                        continue
                    d = not d
                srv = u + base + (H if d else 0)
                for skew in (0, 600, -840):
                    for kd, sd in STATES:
                        known = NONE if kd == NONE else base + kd
                        saved = NONE if sd == NONE else base + sd
                        lines.append(f"base {u + skew} {srv} {known} {saved}")
                        wants.append(ref_read(rule, srv, u, skew, known, saved))
                        meta.append((u, kind, skew, kd, sd))
        out = run(lines, [f"InpSrvDst={rule}"])
        for i in range(len(lines)):
            check(f"base r{rule} b{base}", out[i], wants[i], lines[i])
        # the true base is found: always with the official switch time and nothing known; on a
        # switch weekend also with an early / late broker switch when the offset was known before
        miss = cnt = 0
        for i, (u, kind, skew, kd, sd) in enumerate(meta):
            g = u + skew
            amb = weekend_win(rule, g)
            same = dst(rule, g) == dst(rule, u)   # a wrong computer clock may cross the switch moment
            if (kind == "official" and (not amb or (kd in (NONE, 0) and sd in (NONE, 0) and (same or kd == 0 or (kd == NONE and sd == 0))))) or \
               (kind == "other" and amb and (kd == 0 or (kd == NONE and sd == 0))):
                cnt += 1
                if out[i].split()[1] != str(base):
                    miss += 1
        check(f"true base r{rule} b{base} ({cnt} cases)", miss, 0, base)
print("auto offset checked")
print("TZ TEST", "PASS" if fails == 0 else f"FAIL ({fails})")
sys.exit(1 if fails else 0)
