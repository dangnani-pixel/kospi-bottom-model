"""해외 자산(Yahoo)과 외국인 순매수(pykrx) 일봉 수집."""
import os, json, time, datetime as dt, urllib.request, pathlib
import pandas as pd
OUT = pathlib.Path("lab/out/global"); OUT.mkdir(parents=True, exist_ok=True)
log = []
def get(u):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r: return r.read()
        except Exception:
            if k == 2: raise
            time.sleep(3)
def yahoo(t):
    p1 = int(dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc).timestamp()); p2 = int(time.time()) + 86400
    j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(t)}?period1={p1}&period2={p2}&interval=1d"))["chart"]["result"][0]
    idx = pd.to_datetime([x + j["meta"].get("gmtoffset", 0) for x in j["timestamp"]], unit="s").normalize()
    s = pd.Series(j["indicators"]["quote"][0]["close"], index=idx, dtype=float)
    return s[~s.index.duplicated(keep="last")].dropna()
for name, t in [("ndx", "^NDX"), ("sox", "^SOX"), ("gold", "GC=F"), ("oil", "CL=F"), ("us10y", "^TNX"), ("usdkrw", "KRW=X")]:
    try:
        s = yahoo(t); s.rename("close").to_csv(OUT / f"{name}.csv"); log.append(f"{name} {s.index[0].date()}~{s.index[-1].date()} {len(s)}")
    except Exception as e: log.append(f"{name} 실패 {e!r}"[:200])
try:
    from pykrx import stock
    frames = []
    for y in range(2003, dt.date.today().year + 1):
        df = stock.get_market_trading_value_by_date(f"{y}0101", f"{y}1231", "KOSPI")
        frames.append(df); time.sleep(1)
    f = pd.concat(frames); f.to_csv(OUT / "kospi_flows.csv"); log.append(f"flows {f.index[0]}~{f.index[-1]} {len(f)} cols={list(f.columns)}")
except Exception as e: log.append(f"flows 실패 {e!r}"[:300])
(OUT.parent / "global_log.txt").write_text("\n".join(log))
