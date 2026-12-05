import urllib.request, pathlib, time, json
OUT = pathlib.Path("lab/out/bonds"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept": "text/html,application/json,*/*"}
urls = {
 "k_sab4.html": "https://news.kilambi.com/leverage/bond/21873sab4/",
 "k_sac2.html": "https://news.kilambi.com/leverage/bond/21873sac2/",
 "k_sag3.html": "https://news.kilambi.com/leverage/bond/21873sag3/",
 "k_leverage.html": "https://news.kilambi.com/leverage/",
 "k_robots.txt": "https://news.kilambi.com/robots.txt",
 "fred_hy.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A0HYM2",
 "fred_hyb.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A3HYC",
 "fred_dgs.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1,DGS2,DGS3,DGS5,DGS7,DGS10",
 "ust_2025.csv": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2025/all?type=daily_treasury_yield_curve&field_tdr_date_value=2025&page&_format=csv",
 "ust_2026.csv": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv",
 "finra_tracedocs.html": "https://www.finra.org/filing-reporting/trace/data",
 "finra_api.html": "https://developer.finra.org/docs",
 "finra_md.html": "https://www.finra.org/finra-data/fixed-income/corp-and-agency",
 "atlantis.html": "https://atlantis.markets/",
}
log = []
for n, u in urls.items():
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60).read()
        (OUT / n).write_bytes(b); log.append(f"OK {n} {len(b)}")
    except Exception as e:
        log.append(f"FAIL {n} {e}")
    time.sleep(1)
(OUT / "log.txt").write_text("\n".join(log))
