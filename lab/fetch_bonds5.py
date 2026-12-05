import urllib.request, pathlib, time
OUT = pathlib.Path("lab/out/bonds5"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept":"application/json, text/plain, */*","Origin":"https://www.nasdaq.com","Referer":"https://www.nasdaq.com/"}
log=[]
for t in ["HYG","IEI","JNK","IEF","SHY"]:
    u=f"https://api.nasdaq.com/api/quote/{t}/dividends?assetclass=etf"
    try: b=urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=60).read(); (OUT/f"div_{t}.json").write_bytes(b); log.append(f"OK {t} {len(b)}")
    except Exception as e: log.append(f"FAIL {t} {e}")
    time.sleep(2)
(OUT/"log.txt").write_text("\n".join(log))
