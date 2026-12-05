import json, time, datetime as dt, urllib.request, pathlib
import pandas as pd
OUT = pathlib.Path("lab/out/ohlc"); OUT.mkdir(parents=True, exist_ok=True)
p1 = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp()); p2 = int(time.time()) + 86400
log = []
for name, t in [("sec","005930.KS"),("hynix","000660.KS"),("kospi","^KS11")]:
    j = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(t)}?period1={p1}&period2={p2}&interval=1d", headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())["chart"]["result"][0]
    idx = pd.to_datetime([x + j["meta"].get("gmtoffset", 0) for x in j["timestamp"]], unit="s").normalize()
    q = j["indicators"]["quote"][0]
    df = pd.DataFrame({"open": q["open"], "close": q["close"]}, index=idx).dropna()
    df = df[~df.index.duplicated(keep="last")]; df.to_csv(OUT / f"{name}.csv"); log.append(f"{name} {df.index[0].date()}~{df.index[-1].date()} {len(df)}")
(OUT.parent / "ohlc_log.txt").write_text("\n".join(log))
