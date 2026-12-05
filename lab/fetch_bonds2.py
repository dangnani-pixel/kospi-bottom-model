import urllib.request, pathlib, time, json, datetime as dt
OUT = pathlib.Path("lab/out/bonds2"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
log = []
def get(n, u, to=120):
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=to).read(); (OUT / n).write_bytes(b); log.append(f"OK {n} {len(b)}"); return b
    except Exception as e: log.append(f"FAIL {n} {u} {e}")
for n,u in {
 "trace_enh.pdf":"https://www.finra.org/sites/default/files/TRACE_Enhanced_Historical_Data.pdf",
 "trace_acad.pdf":"https://www.finra.org/sites/default/files/TRACE_Academic_Data_sheet.pdf",
 "finra_hist.html":"https://www.finra.org/filing-reporting/trace/historical-academic-market-data",
 "finra_pricing.html":"https://www.finra.org/filing-reporting/trace/trace-pricing",
 "finra_fi_terms.html":"https://www.finra.org/finra-data/fixed-income/data-user-agreement",
 "finra_apifees.html":"https://developer.finra.org/fees",
 "atl_home.html":"https://atlantisdatasolutions.com/",
 "atl_api.html":"https://atlantisdatasolutions.com/api",
 "atl_docs.html":"https://atlantisdatasolutions.com/docs",
 "atl_pricing.html":"https://atlantisdatasolutions.com/pricing",
 "fred_hy_txt.txt":"https://fred.stlouisfed.org/data/BAMLH0A0HYM2.txt",
 "fred_hy.csv":"https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A0HYM2",
 "fred_b.csv":"https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A2HYB",
}.items(): get(n,u,180); time.sleep(1)
# Wayback 보관본 목록
for c in ["21873sab4","21873sac2","21873sag3"]:
    get(f"cdx_{c}.json", f"https://web.archive.org/cdx/search/cdx?url=news.kilambi.com/leverage/bond/{c}/&output=json&fl=timestamp,statuscode,digest", 120); time.sleep(2)
# 시장 대용치(야후)
p1 = int(dt.datetime(2025,1,1,tzinfo=dt.timezone.utc).timestamp()); p2=int(time.time())+86400
for n,t in [("hyg","HYG"),("jnk","JNK"),("ief","IEF"),("shy","SHY"),("iei","IEI")]:
    b=get(f"y_{n}.json", f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d",60)
(OUT/"log.txt").write_text("\n".join(log))
