import urllib.request, pathlib, time, datetime as dt
OUT = pathlib.Path("lab/out/bonds6"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
log=[]
def get(n,u,to=90):
    try: b=urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=to).read(); (OUT/n).write_bytes(b); log.append(f"OK {n} {len(b)}")
    except Exception as e: log.append(f"FAIL {n} {e}")
p1=int(dt.datetime(2025,1,1,tzinfo=dt.timezone.utc).timestamp()); p2=int(time.time())+86400
for t in ["HYG","IEI","JNK"]:
    get(f"y_{t}.json", f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d&events=div"); time.sleep(8)
for t in ["HYG","IEI","JNK"]:
    get(f"atl_div_{t}.json", f"https://atlantisdatasolutions.com/v1/us/etf/{t}/distributions"); time.sleep(2)
get("ust_2026.csv","https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv")
(OUT/"log.txt").write_text("\n".join(log))
