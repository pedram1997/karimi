# Independent Python reference of the TradingView indicator "pk_dowjones_Levels 15m-1Y",
# re-implemented from the Pine Script (not from the MQL5 code), with the documented
# MetaTrader 5 adaptations:
#   - higher timeframe candles are the broker's (server time: H4 / D1 from server midnight,
#     W1 from Sunday, MN1 from the 1st); "previous candle" = the candle before the current one
#   - trading day = NY date of the first NY close after the start of the broker day
#     (new trading day = new broker day), Sunday daily candles are skipped for PD
#   - lines and labels are placed in server time; labels at min(last bar + offset, line end)
#   - broker clock: server = UTC + base + DST(rule); base read from the broker clock (Auto)
# Time zones use zoneinfo (IANA database), independent of the MQL5 date math.
import bisect, json, math, os, textwrap
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo

NY, LON, BER, UTC = ZoneInfo("America/New_York"), ZoneInfo("Europe/London"), ZoneInfo("Europe/Berlin"), timezone.utc
H = 3600
DAY = 86400

def hexcol(h):  # Pine #RRGGBB -> MetaTrader color 0x00BBGGRR
    r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    return r | (g << 8) | (b << 16)

DEFAULTS = {
    "InpSession": "0930-1600", "InpLabelTz": 0, "InpBasis": 0,
    "InpShowPW": 1, "InpColPW": hexcol("#AB47BC"), "InpWidPW": 2,
    "InpShowPD": 1, "InpColPD": hexcol("#FB8C00"), "InpWidPD": 2,
    "InpShow4H": 1, "InpCol4H": hexcol("#2962FF"), "InpWid4H": 2,
    "InpShowP1": 1, "InpColP1": hexcol("#FFFFFF"), "InpWidP1": 2,
    "InpShowS1": 1, "InpColS1": hexcol("#FFFFFF"), "InpWidS1": 1,
    "InpShowMid": 1, "InpMidTransp": 50, "InpMidStyle": 0,
    "InpShowLabels": 1, "InpLabelSize": 1, "InpShowPrice": 0, "InpShowMidLabel": 1, "InpLabelOffset": 5,
    "InpKeepDays": 1,
    "InpShow30": 1, "InpCol30": hexcol("#673AB7"), "InpWid30": 1,
    "InpShowPM": 1, "InpColPM": hexcol("#E91E63"), "InpWidPM": 2,
    "InpShow15": 1, "InpCol15": hexcol("#FDD835"), "InpWid15": 1,
    "InpShowP3M": 1, "InpColP3M": hexcol("#00BCD4"), "InpWidP3M": 2,
    "InpShowPY": 1, "InpColPY": hexcol("#4CAF50"), "InpWidPY": 2,
    "InpSrvMode": 0, "InpSrvDst": 0, "InpSrvOffset": 2.0,
}
PW, PD, PRE4, PRE1, S4, S1, PRE30, S30, PM, PRE15, S15, P3M, PY = range(13)

def dst(rule, u):
    if rule == 2:
        return False
    z = NY if rule == 0 else LON
    return bool(datetime.fromtimestamp(u, UTC).astimezone(z).dst())

def fnv(s):
    h = 1469598103934665603
    for c in s.encode():
        h ^= c
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h

class Acc:
    __slots__ = ("t0", "t1", "key", "hi", "lo", "ok")
    def __init__(self):
        self.t0 = None; self.t1 = 0; self.key = 0; self.hi = 0.0; self.lo = 0.0; self.ok = False
    def clone(self):
        a = Acc(); a.t0, a.t1, a.key, a.hi, a.lo, a.ok = self.t0, self.t1, self.key, self.hi, self.lo, self.ok
        return a

class Day:
    __slots__ = ("key", "endT", "sets", "nLines")
    def __init__(self, key, endT):
        self.key, self.endT, self.sets, self.nLines = key, endT, [], 0
    def clone(self):
        d = Day(self.key, self.endT); d.sets = list(self.sets); d.nLines = self.nLines
        return d

class State:
    def __init__(self):
        self.store = []
        self.accs = [Acc() for _ in range(8)]
        self.lastSessKey = None
        self.noPreData = False
        self.preSeenKey = None
        self.prevT = None          # previous bar (server time)
        self.prevCs = [None] * 4   # previous bar's 4H / 1H / 30m / 15m candle start
        self.nbars = 0
    def clone(self):
        s = State.__new__(State)
        s.store = [d.clone() for d in self.store]
        s.accs = [a.clone() for a in self.accs]
        s.lastSessKey, s.noPreData, s.preSeenKey = self.lastSessKey, self.noPreData, self.preSeenKey
        s.prevT, s.prevCs, s.nbars = self.prevT, list(self.prevCs), self.nbars
        return s

class Ref:
    def __init__(self, case, inputs, period, digits=2, tick=1.0, bg=0):
        self.case = case
        meta = json.load(open(f"{case}/meta.json"))
        self.true_base, self.true_rule = meta["base"], {"US": 0, "EU": 1, "NONE": 2}[meta["rule"]]
        self.inp = dict(DEFAULTS); self.inp.update(inputs)
        self.period, self.digits, self.tick, self.bg = period, digits, tick, bg
        self.chart = []
        for ln in open(f"{case}/chart.txt"):
            t, u, h, l = ln.split()
            self.chart.append((int(t), int(u), float(h), float(l)))
        self.htf = {}
        for tf in ("M15", "M30", "H1", "H4", "D1", "W1", "MN1"):
            p = f"{case}/{tf}.txt"
            rows = []
            if os.path.exists(p):
                for ln in open(p):
                    t, h, l = ln.split()
                    rows.append((int(t), float(h), float(l)))
            self.htf[tf] = rows
        self.htf_t = {k: [r[0] for r in v] for k, v in self.htf.items()}
        self.mn = {r[0]: r for r in self.htf["MN1"]}
        I = self.inp
        s = I["InpSession"]
        def num(pos, ln, d):
            x = s[pos:pos + ln]
            return int(x) if len(x) == ln and x.isdigit() else d
        self.oH, self.oM, self.cH, self.cM = num(0, 2, 9), num(2, 2, 30), num(5, 2, 16), num(7, 2, 0)
        om, cm = self.oH * 60 + self.oM, self.cH * 60 + self.cM
        self.sessValid = cm > om and om >= 240 and cm <= 1440 and self.oM < 60 and self.cM < 60
        self.tfSec = period
        self.tfPdPwOk = 0 < period <= DAY
        self.intradayOk = 0 < period <= 1800 and self.sessValid
        self.tf15Ok = self.intradayOk and period <= 900
        self.modeOpen = I["InpBasis"] == 0
        self.keep = min(max(I["InpKeepDays"], 1), 10)
        self.transp = min(max(I["InpMidTransp"], 0), 100)
        self.offset = min(max(I["InpLabelOffset"], 0), 200)
        self.rule = I["InpSrvDst"]
        self.manual_base = int(round(min(max(I["InpSrvOffset"], -12.0), 14.0) * 4)) * 900
        self.base = self.manual_base
        self.known = False
        self.stored = None   # terminal global variable with the last unambiguous offset
        self._daycache = {}
        self.log = None
        self.cur_t = 0
        self.tester = False

    # ---------------- broker clock model used by the indicator
    def srv(self, u):
        return u + self.base + (H if dst(self.rule, u) else 0)
    def unsrv(self, s):
        if self.rule != 2:
            c = s - self.base - H
            if dst(self.rule, c) and self.srv(c) == s:
                return c
        return s - self.base

    def read_base(self, nowSrv, nowUtc, skew, connected):
        """Auto: offset read from the broker clock. Returns True if the model changed."""
        if self.inp["InpSrvMode"] == 1 or self.tester:
            b = self.manual_base
            known = True
        else:
            if not connected:
                return False
            gmt = nowUtc + skew
            off = ((nowSrv - gmt + 900) // 1800) * 1800
            b = off - (H if dst(self.rule, gmt) else 0)
            before = dst(self.rule, gmt + 2 * DAY) != dst(self.rule, gmt)
            after = dst(self.rule, gmt - 2 * DAY) != dst(self.rule, gmt)
            g = datetime.fromtimestamp(gmt, UTC)
            weekend = g.weekday() in (5, 6) or (g.weekday() == 4 and g.hour >= 21)
            if not weekend or not (before or after):
                self.stored = b
            else:
                have, kb = self.known, self.base
                if not have and self.stored is not None:
                    have, kb = True, self.stored
                alt = off - (H if dst(self.rule, gmt + 2 * DAY if before else gmt - 2 * DAY) else 0)
                if have and alt == kb:
                    b = alt
            known = True
        moved = b != self.base
        self.base, self.known = b, known
        if moved:
            self._daycache = {}
        return moved

    # ---------------- NY calendar
    def nyday(self, d):
        """open / close (UTC) of NY date d"""
        r = self._daycache.get(d)
        if r is None:
            o = int(datetime(d.year, d.month, d.day, self.oH, self.oM, tzinfo=NY).timestamp())
            c = int(datetime(d.year, d.month, d.day, self.cH, self.cM, tzinfo=NY).timestamp()) if self.cH < 24 else \
                int(datetime.combine(d + timedelta(days=1), datetime.min.time(), tzinfo=NY).timestamp())
            r = (o, c)
            self._daycache[d] = r
        return r

    # ---------------- higher timeframe lookups (broker candles)
    def last_before(self, tf, t):
        """last candle with open < t"""
        i = bisect.bisect_left(self.htf_t[tf], t) - 1
        return self.htf[tf][i] if i >= 0 else None

    def prev_day(self, dayOpen):
        i = bisect.bisect_left(self.htf_t["D1"], dayOpen) - 1
        while i >= 0:
            t, h, l = self.htf["D1"][i]
            if datetime.fromtimestamp(t, UTC).weekday() != 6:   # skip a Sunday candle
                return h, l
            i -= 1
        return None

    def months(self, y, m, n):
        hh = ll = None
        for _ in range(n):
            t = int(datetime(y, m, 1, tzinfo=UTC).timestamp())
            r = self.mn.get(t)
            if r is None:
                return None
            hh = r[1] if hh is None else max(hh, r[1])
            ll = r[2] if ll is None else min(ll, r[2])
            m += 1
            if m > 12:
                m, y = 1, y + 1
        return hh, ll

    # ---------------- Pine helpers
    def family(self, k):
        return {PRE4: 4, S4: 4, PRE1: 1, S1: 1, PRE30: 30, S30: 30, PRE15: 15, S15: 15}.get(k, 0)

    def get_day(self, st, key, endT):
        res = None
        for d in reversed(st.store):
            if d.key == key:
                res = d
                break
        newest = not st.store or key > st.store[-1].key
        if res is None and newest:
            res = Day(key, endT)
            st.store.append(res)
            while len(st.store) > self.keep:
                st.store.pop(0)
        return res

    def add_set(self, st, d, kind, x1raw, startUtc, h, l):
        if d is None or h is None or l is None:
            return
        fam = self.family(kind)
        if fam:
            keep = [s for s in d.sets if self.family(s[0]) != fam]
            d.nLines -= sum(s[6] for s in d.sets if self.family(s[0]) == fam)
            d.sets = keep
        need = 3 if self.inp["InpShowMid"] else 2
        while len(st.store) > 1 and st.store[0].key != d.key and sum(x.nLines for x in st.store) + need > 500:
            st.store.pop(0)
        x2 = d.endT
        x1 = min(max(x1raw, self.firstBarT), x2)
        d.sets.append((kind, startUtc, x1, x2, h, l, need))
        d.nLines += need
        if self.log is not None:
            self.log.append((kind, d.key, startUtc, h, l, self.cur_t))

    @staticmethod
    def feed(acc, u, uclose, ws, we, wkey, high, low, first, confirmed):
        done = None
        if acc.t0 is not None and u >= acc.t1:
            if acc.ok and acc.key == wkey:
                done = (acc.hi, acc.lo, acc.t0)
            acc.t0 = None
        if ws is not None:
            if acc.t0 is None or acc.t0 != ws:
                acc.t0, acc.t1, acc.key, acc.hi, acc.lo = ws, we, wkey, high, low
                acc.ok = not first
            else:
                acc.hi = max(acc.hi, high)
                acc.lo = min(acc.lo, low)
            if confirmed and uclose >= acc.t1:
                if acc.ok:
                    done = (acc.hi, acc.lo, acc.t0)
                acc.t0 = None
        return done

    # ---------------- one bar, as the Pine script runs it
    def bar(self, st, t, high, low, confirmed):
        I = self.inp
        first = st.nbars == 0
        self.cur_t = t
        u = self.unsrv(t)
        # trading day: new broker day
        sday = t // DAY
        newTDay = first or st.prevT // DAY != sday
        if self.tfPdPwOk and newTDay:
            dstart = sday * DAY
            nyl = datetime.fromtimestamp(self.unsrv(dstart), UTC).astimezone(NY)
            td = nyl.date() if (nyl.hour * 60 + nyl.minute) < (self.cH * 60 + self.cM) else nyl.date() + timedelta(days=1)
            if td.weekday() < 5:
                tdKey = td.year * 10000 + td.month * 100 + td.day
                tdEnd = self.srv(self.nyday(td)[1])
                y, m, _ = (lambda x: (x.year, x.month, x.day))(datetime.fromtimestamp(dstart, UTC))
                weekOpen = dstart - ((datetime.fromtimestamp(dstart, UTC).weekday() + 1) % 7) * DAY
                if I["InpShowPW"] or I["InpShowPD"]:
                    d = self.get_day(st, tdKey, tdEnd)
                    if I["InpShowPW"]:
                        r = self.last_before("W1", weekOpen)
                        if r:
                            self.add_set(st, d, PW, weekOpen, self.unsrv(weekOpen), r[1], r[2])
                    if I["InpShowPD"]:
                        r = self.prev_day(dstart)
                        if r:
                            self.add_set(st, d, PD, dstart, self.unsrv(dstart), r[0], r[1])
                if I["InpShowPM"]:
                    d = self.get_day(st, tdKey, tdEnd)
                    r = self.months(y - 1 if m == 1 else y, 12 if m == 1 else m - 1, 1)
                    mo = int(datetime(y, m, 1, tzinfo=UTC).timestamp())
                    if r:
                        self.add_set(st, d, PM, mo, self.unsrv(mo), r[0], r[1])
                if I["InpShowP3M"]:
                    d = self.get_day(st, tdKey, tdEnd)
                    qm = ((m - 1) // 3) * 3 + 1
                    r = self.months(y - 1 if qm == 1 else y, 10 if qm == 1 else qm - 3, 3)
                    qo = int(datetime(y, qm, 1, tzinfo=UTC).timestamp())
                    if r:
                        self.add_set(st, d, P3M, qo, self.unsrv(qo), r[0], r[1])
                if I["InpShowPY"]:
                    d = self.get_day(st, tdKey, tdEnd)
                    r = self.months(y - 1, 1, 12)
                    yo = int(datetime(y, 1, 1, tzinfo=UTC).timestamp())
                    if r:
                        self.add_set(st, d, PY, yo, self.unsrv(yo), r[0], r[1])
        # NY clock
        nyl = datetime.fromtimestamp(u, UTC).astimezone(NY)
        nd = nyl.date()
        wkday = nd.weekday() < 5
        dayKey = nd.year * 10000 + nd.month * 100 + nd.day
        openT, closeT = self.nyday(nd)
        endSrv = self.srv(closeT)
        doIntra = self.intradayOk and wkday
        inPre4 = wkday and openT - 4 * H <= u < openT
        inPre1 = wkday and openT - H <= u < openT
        inPre30 = wkday and openT - 1800 <= u < openT
        inPre15 = wkday and openT - 900 <= u < openT
        inSess = wkday and openT <= u < closeT
        firstSess = inSess and (st.lastSessKey is None or st.lastSessKey != dayKey)
        if inSess:
            st.lastSessKey = dayKey
        def sw(dur):
            if not inSess:
                return None
            s0 = openT + ((u - openT) // dur) * dur
            return s0 if s0 + dur <= closeT else None
        s1, s4, s30, s15 = sw(H), sw(4 * H), sw(1800), sw(900)
        uc = u + self.tfSec
        A = st.accs
        F = self.feed
        res = [
            F(A[0], u, uc, openT - 4 * H if inPre4 else None, openT, dayKey, high, low, first, confirmed),
            F(A[1], u, uc, openT - H if inPre1 else None, openT, dayKey, high, low, first, confirmed),
            F(A[2], u, uc, s4, (s4 or 0) + 4 * H, dayKey, high, low, first, confirmed),
            F(A[3], u, uc, s1, (s1 or 0) + H, dayKey, high, low, first, confirmed),
            F(A[4], u, uc, openT - 1800 if inPre30 else None, openT, dayKey, high, low, first, confirmed),
            F(A[5], u, uc, s30, (s30 or 0) + 1800, dayKey, high, low, first, confirmed),
            F(A[6], u, uc, openT - 900 if inPre15 else None, openT, dayKey, high, low, first, confirmed),
            F(A[7], u, uc, s15, (s15 or 0) + 900, dayKey, high, low, first, confirmed),
        ]
        if self.modeOpen and doIntra:
            kinds = [PRE4, PRE1, S4, S1, PRE30, S30, PRE15, S15]
            shows = [I["InpShow4H"], I["InpShowP1"], I["InpShow4H"], I["InpShowS1"], I["InpShow30"], I["InpShow30"],
                     I["InpShow15"] and self.tf15Ok, I["InpShow15"] and self.tf15Ok]
            for r, k, sh in zip(res, kinds, shows):
                if r and sh:
                    self.add_set(st, self.get_day(st, dayKey, endSrv), k, self.srv(r[2]), r[2], r[0], r[1])
        # standard broker candles
        durs = [4 * H, H, 1800, 900]
        names = ["H4", "H1", "M30", "M15"]
        prev, new = [], []
        for f in range(4):
            cs = t - t % durs[f]
            new.append((not first) and cs != st.prevCs[f])
            st.prevCs[f] = cs
            r = self.last_before(names[f], cs)
            if r:
                ou = self.unsrv(r[0])
                prev.append((r[1], r[2], ou, ou + durs[f], r[0]))
            else:
                prev.append(None)
        if not self.modeOpen and doIntra:
            shows = [I["InpShow4H"], I["InpShowP1"], I["InpShow30"], I["InpShow15"] and self.tf15Ok]
            showS = [I["InpShow4H"], I["InpShowS1"], I["InpShow30"], I["InpShow15"] and self.tf15Ok]
            pk = [PRE4, PRE1, PRE30, PRE15]
            sk = [S4, S1, S30, S15]
            if firstSess:
                for f in range(4):
                    p = prev[f]
                    if shows[f] and p and openT - durs[f] < p[3] <= openT:
                        self.add_set(st, self.get_day(st, dayKey, endSrv), pk[f], self.srv(p[2]), p[2], p[0], p[1])
            for f in range(4):
                p = prev[f]
                if new[f] and showS[f] and p and openT < p[3] <= closeT:
                    self.add_set(st, self.get_day(st, dayKey, endSrv), sk[f], self.srv(p[2]), p[2], p[0], p[1])
        if inPre4:
            st.preSeenKey = dayKey
        if firstSess and not first:
            st.noPreData = st.preSeenKey is None or st.preSeenKey != dayKey
        st.prevT = t
        st.nbars += 1

    # ---------------- chart objects expected for a state
    def hhmm(self, u):
        z = [BER, NY, LON, UTC][self.inp["InpLabelTz"]]
        return datetime.fromtimestamp(u, UTC).astimezone(z).strftime("%H:%M")

    def texts(self, k, start):
        short = {PW: "PW", PD: "PD", PM: "PM", P3M: "P3M", PY: "PY"}
        if k in short:
            b = short[k]
            return b + "H", b + "L", b + " Mid"
        b = {PRE4: "4H ", S4: "4H ", PRE30: "30m ", S30: "30m ", PRE15: "15m ", S15: "15m ", S1: "1H "}.get(k)
        b = "Pre-NY 1H" if k == PRE1 else b + self.hhmm(start)
        return b + " High", b + " Low", b + " Mid"

    def color(self, k):
        I = self.inp
        return {PW: I["InpColPW"], PD: I["InpColPD"], PRE4: I["InpCol4H"], S4: I["InpCol4H"], PRE1: I["InpColP1"],
                PRE30: I["InpCol30"], S30: I["InpCol30"], PM: I["InpColPM"], PRE15: I["InpCol15"], S15: I["InpCol15"],
                P3M: I["InpColP3M"], PY: I["InpColPY"]}.get(k, I["InpColS1"])

    def width(self, k):
        I = self.inp
        w = {PW: I["InpWidPW"], PD: I["InpWidPD"], PRE4: I["InpWid4H"], S4: I["InpWid4H"], PRE1: I["InpWidP1"],
             PRE30: I["InpWid30"], S30: I["InpWid30"], PM: I["InpWidPM"], PRE15: I["InpWid15"], S15: I["InpWid15"],
             P3M: I["InpWidP3M"], PY: I["InpWidPY"]}.get(k, I["InpWidS1"])
        return min(max(w, 1), 5)

    def blend(self, c, bg, t):
        out = 0
        for sh in (0, 8, 16):
            out |= ((((c >> sh) & 255) * (100 - t) + ((bg >> sh) & 255) * t + 50) // 100) << sh
        return out

    def price_txt(self, txt, p):
        if not self.inp["InpShowPrice"]:
            return txt
        if self.tick > 0:
            p = math.floor(p / self.tick + 0.5) * self.tick
        return txt + " " + ("%.*f" % (self.digits, p))

    @staticmethod
    def gmt(off):
        a = abs(off)
        s = "GMT" + ("-" if off < 0 else "+") + str(a // H)
        if a % H:
            s += ":%02d" % ((a % H) // 60)
        return s

    def warning(self, st, nowSrv, nowUtc, skew, connected):
        I = self.inp
        if not self.tfPdPwOk:
            return "pk_dowjones_Levels: use an intraday chart."
        if self.tester:
            pass
        elif I["InpSrvMode"] == 0:
            if not self.known:
                return "pk_dowjones_Levels: waiting for the broker connection to read the server time."
        elif connected:
            gmt = nowUtc + skew
            off = ((nowSrv - gmt + 900) // 1800) * 1800
            model = self.manual_base + (H if dst(self.rule, gmt) else 0)
            if abs(off - model) > 900:
                return ("pk_dowjones_Levels: broker server time is " + self.gmt(off) + ", the setting gives " +
                        self.gmt(model) + ". Use Auto or fix 'Broker server time'.")
        if not self.sessValid:
            return "pk_dowjones_Levels: invalid NY session (start 04:00 or later, end after start)."
        if not self.intradayOk:
            return "pk_dowjones_Levels: session levels need a 1-30 min chart. Showing previous day / week only."
        if st.noPreData and (I["InpShow4H"] or I["InpShowP1"] or I["InpShow30"] or I["InpShow15"]):
            return "pk_dowjones_Levels: no pre-market data on this symbol. Pre-NY levels unavailable."
        return ""

    def objects(self, st, lastT, warn):
        I = self.inp
        out = []
        target = lastT + self.offset * self.tfSec
        fs = {0: 7, 1: 8, 2: 10, 3: 12}.get(I["InpLabelSize"], 8)
        mstyle = {1: 1, 2: 0}.get(I["InpMidStyle"], 2)
        for d in st.store:
            for (k, start, x1, x2, h, l, need) in d.sets:
                c = self.color(k)
                cm = self.blend(c, self.bg, self.transp)
                w = self.width(k)
                m = (h + l) / 2.0
                ln = "L|%d|%d|%.6f|%.6f|c=%d|w=%d|s=%d|rr=0|rl=0|bk=0|sel=0|hid=1"
                out.append(ln % (x1, x2, h, h, c, w, 0))
                out.append(ln % (x1, x2, l, l, c, w, 0))
                if I["InpShowMid"]:
                    out.append(ln % (x1, x2, m, m, cm, 1, mstyle))
                if I["InpShowLabels"]:
                    lx = min(target, d.endT)
                    tH, tL, tM = self.texts(k, start)
                    tx = "T|%d|%.6f|%s|c=%d|fs=%d|a=2|f=Arial|bk=0|sel=0|hid=1"
                    out.append(tx % (lx, h, self.price_txt(tH, h), c, fs))
                    out.append(tx % (lx, l, self.price_txt(tL, l), c, fs))
                    if I["InpShowMid"] and I["InpShowMidLabel"]:
                        out.append(tx % (lx, m, self.price_txt(tM, m), cm, fs))
        if warn:
            # MetaTrader 5 keeps at most 63 characters of an object's text: one label per line
            for i, part in enumerate(textwrap.wrap(warn, 63, break_on_hyphens=False)):
                out.append("W|%s|c=8421504|fs=8|corner=3|a=6|x=8|y=%d|f=Arial|sel=0|hid=1" % (part, 8 + 14 * i))
        out.sort()
        return "".join(x + "\n" for x in out)

    # ---------------- runs
    def reset(self):
        self.st = State()
        self.done = 0           # number of fully processed (closed) bars
        self.firstBarT = self.chart[0][0]

    def state_at(self, n, nowSrv, nowUtc, skew=0, connected=True):
        """chart objects with n visible bars (the last one forming)"""
        if self.read_base(nowSrv, nowUtc, skew, connected) or not hasattr(self, "st"):
            self.reset()
        if not self.tfPdPwOk:
            return self.objects(State(), self.chart[n - 1][0], self.warning(State(), nowSrv, nowUtc, skew, connected))
        if self.done > n - 1:
            self.reset()
        while self.done < n - 1:
            t, u, h, l = self.chart[self.done]
            self.bar(self.st, t, h, l, True)
            self.done += 1
        tmp = self.st.clone()
        t, u, h, l = self.chart[n - 1]
        self.bar(tmp, t, 99999999.0, 1.0, False)
        return self.objects(tmp, t, self.warning(tmp, nowSrv, nowUtc, skew, connected))
