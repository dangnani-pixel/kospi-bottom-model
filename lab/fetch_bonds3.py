import urllib.request, pathlib, time, datetime as dt
OUT = pathlib.Path("lab/out/bonds3"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept":"*/*"}
log = []
def get(n, u, to=90):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=to); b=r.read(); (OUT / n).write_bytes(b); log.append(f"OK {n} {r.status} {len(b)}")
    except Exception as e:
        body=""
        if hasattr(e,"read"):
            try: body=e.read()[:300].decode("utf-8","replace")
            except Exception: pass
        log.append(f"FAIL {n} {u} {e} {body}")
A="https://atlantisdatasolutions.com"
for c in ["21873SAB4","21873SAC2","21873SAG3"]:
    for n,p in [("bond",f"/v1/bond/{c}"),("hist",f"/v1/bond/{c}/history"),("spr",f"/v1/bond/{c}/spread-history?start=2025-05-01&end=2026-12-05"),("page",f"/bond/{c}")]:
        get(f"atl_{c}_{n}.txt", A+p); time.sleep(2)
get("atl_v1.txt", A+"/v1"); get("atl_curves_us.txt", A+"/v1/curves/us")
get("atl_etf_hyg.txt", A+"/v1/us/etfs/HYG/prices"); get("atl_bondetf.html", A+"/bond-etf-yields")
for n,u in [("stooq_hyg.csv","https://stooq.com/q/d/l/?s=hyg.us&i=d"),("stooq_ief.csv","https://stooq.com/q/d/l/?s=ief.us&i=d"),
            ("fred_hy.csv","https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A0HYM2&cosd=2025-01-01")]:
    get(n,u,200); time.sleep(2)
time.sleep(20)
p1 = int(dt.datetime(2025,1,1,tzinfo=dt.timezone.utc).timestamp()); p2=int(time.time())+86400
for n,t in [("hyg","HYG"),("ief","IEF")]:
    get(f"y_{n}.json", f"https://query2.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d"); time.sleep(10)
(OUT/"log.txt").write_text("\n".join(log))
