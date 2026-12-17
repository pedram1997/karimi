# Downloads YM=F (Dow futures) candles from Yahoo Finance into the data folder given as argv[1].
import json, sys, time, urllib.request
out = sys.argv[1]
UA = {"User-Agent": "Mozilla/5.0"}
def get(params, name):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/YM=F?" + params + "&includePrePost=true"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
            json.loads(data)["chart"]["result"][0]["timestamp"]
            open(f"{out}/{name}.json", "wb").write(data)
            print("ok", name, len(data)); return
        except Exception as e:
            print("retry", name, e); time.sleep(3 * (attempt + 1))
    print("FAILED", name)
now = int(time.time())
for i in range(4):                                  # 1m: last ~28 days in 7-day chunks
    p2 = now - i * 7 * 86400; p1 = p2 - 7 * 86400
    get(f"interval=1m&period1={p1}&period2={p2}", f"m1_{i}")
get("interval=5m&range=60d", "m5")
get("interval=15m&range=60d", "m15")
get("interval=30m&range=60d", "m30")
get("interval=1d&range=5y", "d1")
