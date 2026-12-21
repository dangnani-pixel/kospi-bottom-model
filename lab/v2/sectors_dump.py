import urllib.request, json
UA={"User-Agent":"Mozilla/5.0"}
for url in ["https://m.stock.naver.com/api/stocks/industry/273?page=1&pageSize=100",
            "https://m.stock.naver.com/api/stocks/industry/273",
            "https://m.stock.naver.com/api/stocks/industry?page=2&pageSize=100",
            "https://m.stock.naver.com/api/stocks/group/industry/273?page=1&pageSize=100"]:
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=30).read()
        print("OK",url,len(b)); print(b[:700].decode("utf-8","ignore")); print()
    except Exception as e: print("ERR",url,e)
