import urllib.request, re
UA={"User-Agent":"Mozilla/5.0"}
for name,url in [("list","https://finance.naver.com/sise/sise_group.naver?type=upjong"),
                 ("m_industry","https://m.stock.naver.com/api/stocks/industry?page=1&pageSize=100"),
                 ("m_integ","https://m.stock.naver.com/api/stock/005930/integration")]:
    try:
        b=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=30).read()
        open(f"lab/out/sec_{name}.raw","wb").write(b[:400000])
        print(name,len(b))
    except Exception as e: print(name,"ERR",e)
t=open("lab/out/sec_list.raw","rb").read().decode("euc-kr","ignore")
m=re.findall(r'sise_group_detail[^"\']*',t)[:5]; print(m)
nos=re.findall(r'no=(\d+)',t)
if nos:
    b=urllib.request.urlopen(urllib.request.Request(f"https://finance.naver.com/sise/sise_group_detail.naver?type=upjong&no={nos[0]}",headers=UA),timeout=30).read()
    open("lab/out/sec_detail.raw","wb").write(b[:400000]); print("detail",len(b))
