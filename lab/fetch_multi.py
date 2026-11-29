"""다자산 일봉 수집: 국내(네이버 fchart, 부족하면 Yahoo), 암호화폐(Coinbase Exchange 공개 캔들)."""
import re, json, time, datetime as dt, urllib.request, pathlib
import pandas as pd
OUT = pathlib.Path("lab/out/multi"); OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
log = []
def get(u, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return r.read()
        except Exception as e:
            if k == tries - 1: raise
            time.sleep(3)
def naver(sym):
    raw = get(f"https://fchart.stock.naver.com/sise.nhn?symbol={sym}&timeframe=day&count=7000&requestType=0").decode("euc-kr", "ignore")
    rows = re.findall(r'data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|', raw)
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"]); df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date").astype(float).sort_index()
def yahoo(t):
    p1 = int(dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc).timestamp()); p2 = int(time.time()) + 86400
    j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d"))["chart"]["result"][0]
    idx = pd.to_datetime([x + j["meta"].get("gmtoffset", 0) for x in j["timestamp"]], unit="s").normalize()
    q = j["indicators"]["quote"][0]; adj = j["indicators"].get("adjclose", [{}])[0].get("adjclose")
    s = pd.Series(adj if adj else q["close"], index=idx, dtype=float)
    return s[~s.index.duplicated(keep="last")].dropna()
for name, nsym, ysym in [("kospi200", "KPI200", "^KS200"), ("samsung", "005930", "005930.KS"), ("skhynix", "000660", "000660.KS"),
                         ("hyundai", "005380", "005380.KS"), ("posco", "005490", "005490.KS"), ("lgchem", "051910", "051910.KS")]:
    try:
        n = naver(nsym)["close"]; log.append(f"{name} naver {n.index[0].date()}~{n.index[-1].date()} {len(n)}")
    except Exception as e:
        n = pd.Series(dtype=float); log.append(f"{name} naver 실패 {e}")
    if len(n) == 0 or n.index[0] > pd.Timestamp("2001-01-01"):
        try:
            y = yahoo(ysym); log.append(f"{name} yahoo {y.index[0].date()}~{y.index[-1].date()} {len(y)}")
            if len(n):  # 네이버 앞부분을 Yahoo 수익률로 이어 붙임
                y = y[y.index < n.index[0]]; ratio = n.iloc[0] / yahoo(ysym).reindex([n.index[0]]).iloc[0]
                n = pd.concat([y * ratio, n])
            else: n = y
        except Exception as e: log.append(f"{name} yahoo 실패 {e}")
    n.rename("close").to_csv(OUT / f"{name}.csv")
# 암호화폐: Coinbase Exchange 일봉 (요청당 300개)
coins = ["BTC", "ETH", "LTC", "BCH", "XRP", "ADA", "SOL", "DOGE", "LINK", "XLM", "ETC", "DOT", "AVAX", "UNI", "ATOM"]
for c in coins:
    rows = []; end = dt.datetime.utcnow()
    try:
        for _ in range(15):
            start = end - dt.timedelta(days=299)
            u = f"https://api.exchange.coinbase.com/products/{c}-USD/candles?granularity=86400&start={start:%Y-%m-%dT00:00:00Z}&end={end:%Y-%m-%dT00:00:00Z}"
            data = json.loads(get(u))
            if not data: break
            rows += data; end = start; time.sleep(0.4)
        df = pd.DataFrame(rows, columns=["t", "low", "high", "open", "close", "vol"]).drop_duplicates("t")
        df["date"] = pd.to_datetime(df["t"], unit="s"); s = df.set_index("date")["close"].sort_index()
        s.rename("close").to_csv(OUT / f"crypto_{c}.csv"); log.append(f"crypto {c} {s.index[0].date()}~{s.index[-1].date()} {len(s)}")
    except Exception as e: log.append(f"crypto {c} 실패 {e!r}"[:200])
(OUT.parent / "multi_log.txt").write_text("\n".join(log))
