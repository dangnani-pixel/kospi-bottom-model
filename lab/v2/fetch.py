"""돌파 V2 백테스트용 시세 수집: 현재 코스닥 상장 보통주 전 종목 일봉(약 1000거래일).

출처: 네이버 금융 시가총액 목록(종목·현재 시가총액) + fchart 일봉(시가·고가·저가·종가·거래량).
한계: 현재 상장 종목만 받으므로 상장폐지 종목이 빠진다(생존 편향).
결과: lab/out/v2/kosdaq_px.csv.gz (code,date,open,high,low,close,volume), lab/out/v2/universe.csv
"""
from __future__ import annotations

import concurrent.futures as cf
import gzip
import json
import re
import time
import urllib.request
from pathlib import Path

OUT = Path("lab/out/v2")
UA = {"User-Agent": "Mozilla/5.0"}
COUNT = 1000


def get(url: str, tries: int = 3) -> bytes:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if k == tries - 1:
                raise
            print("retry", k + 1, url[-60:], e)
            time.sleep(3 * (k + 1))
    raise RuntimeError


def universe() -> list[dict]:
    out, page = [], 1
    while page <= 30:
        j = json.loads(get(f"https://m.stock.naver.com/api/stocks/marketValue/KOSDAQ?page={page}&pageSize=100"))
        rows = j.get("stocks") or []
        if not rows:
            break
        for s in rows:
            out.append({"code": s["itemCode"], "name": s["stockName"], "type": s.get("stockEndType", ""),
                        "mcap": str(s.get("marketValue", "")).replace(",", "")})
        page += 1
    return out


def daily(code: str) -> str:
    raw = get(f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count={COUNT}&requestType=0")
    rows = re.findall(r'data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^"|]*)', raw.decode("euc-kr", errors="ignore"))
    return "".join(f"{code},{d[:4]}-{d[4:6]}-{d[6:]},{o},{h},{lo},{c},{v}\n" for d, o, h, lo, c, v in rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    uni = universe()
    stocks = [u for u in uni if u["type"] == "stock" and "스팩" not in u["name"]]
    print(f"목록 {len(uni)}, 보통주(스팩 제외) {len(stocks)}")
    with open(OUT / "universe.csv", "w", encoding="utf-8") as f:
        f.write("code,name,mcap\n")
        for u in stocks:
            f.write(f"{u['code']},{u['name'].replace(',', ' ')},{u['mcap']}\n")
    fails = []

    def one(u):
        try:
            return daily(u["code"])
        except Exception as e:  # noqa: BLE001
            fails.append(u["code"])
            print("fail", u["code"], e)
            return ""

    with cf.ThreadPoolExecutor(8) as ex:
        parts = list(ex.map(one, stocks))
    with gzip.open(OUT / "kosdaq_px.csv.gz", "wt", encoding="utf-8") as f:
        f.write("code,date,open,high,low,close,volume\n")
        for p in parts:
            f.write(p)
    print(f"완료 {len(stocks) - len(fails)}종목, 실패 {len(fails)}: {fails[:20]}")


if __name__ == "__main__":
    main()
