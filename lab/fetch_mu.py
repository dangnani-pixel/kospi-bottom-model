import json, time, datetime as dt, urllib.request, pathlib
import pandas as pd
OUT = pathlib.Path("lab/out/global"); OUT.mkdir(parents=True, exist_ok=True)
p1 = int(dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc).timestamp()); p2 = int(time.time()) + 86400
for name, t in [("micron", "MU")]:
    j = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d", headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())["chart"]["result"][0]
    idx = pd.to_datetime([x + j["meta"].get("gmtoffset", 0) for x in j["timestamp"]], unit="s").normalize()
    adj = j["indicators"].get("adjclose", [{}])[0].get("adjclose") or j["indicators"]["quote"][0]["close"]
    s = pd.Series(adj, index=idx, dtype=float); s = s[~s.index.duplicated(keep="last")].dropna()
    s.rename("close").to_csv(OUT / f"{name}.csv"); (OUT.parent / "mu_log.txt").write_text(f"{name} {s.index[0].date()}~{s.index[-1].date()} {len(s)}")
