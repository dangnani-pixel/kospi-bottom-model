import urllib.request, pathlib, time
OUT = pathlib.Path("lab/out/bonds4"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept":"*/*", "Accept-Language":"en-US,en;q=0.9"}
log = []
def get(n, u, to=90, h=H):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=to); b=r.read(); (OUT / n).write_bytes(b); log.append(f"OK {n} {r.status} {len(b)}")
    except Exception as e: log.append(f"FAIL {n} {u} {e}")
IS="https://www.ishares.com/us/products/239565/ishares-iboxx-high-yield-corporate-bond-etf/1467271812596.ajax?fileType=csv&fileName=HYG_holdings&dataType=fund"
get("hyg_now.csv", IS)
for d in ["20251031","20260430","20260930","20261203"]:
    get(f"hyg_{d}.csv", IS+f"&asOfDate={d}"); time.sleep(3)
NH = dict(H, **{"Origin":"https://www.nasdaq.com","Referer":"https://www.nasdaq.com/"})
for t in ["HYG","IEI","IEF","SHY","JNK"]:
    get(f"nq_{t}.json", f"https://api.nasdaq.com/api/quote/{t}/historical?assetclass=etf&fromdate=2025-01-01&todate=2026-12-05&limit=9999&offset=0", 90, NH); time.sleep(2)
get("alfred_hy.csv","https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=BAMLH0A0HYM2",120)
(OUT/"log.txt").write_text("\n".join(log))
