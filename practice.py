"""차트 매매 연습(practice.html)에 쓰는 종목별 일봉.

네이버 금융 일봉(상장 이후 최대 6000거래일)을 받아 practice/<종목코드>.json으로 저장한다.
형식: {"d": [YYYYMMDD...], "o": [...], "h": [...], "l": [...], "c": [...], "v": [...]}
거래정지일처럼 시가·고가·저가가 0인 날은 종가로 채운다. 장중(15:40 KST 전)에 실행하면 오늘 값은 뺀다.
저장소에는 커밋하지 않고 사이트에만 배포.
"""
from __future__ import annotations

import json
import re
import sys

import pandas as pd

from kospi_bottom_model import OUT, http_get

DIR = OUT / "practice"
SYMBOLS = {
    "069500": "KODEX 200",
    "229200": "KODEX 코스닥150",
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "133690": "TIGER 미국나스닥100",
    "261240": "KODEX 미국달러선물",
    "305080": "TIGER 미국채10년선물",
    "132030": "KODEX 골드선물(H)",
    "261220": "KODEX WTI원유선물(H)",
}


def fetch(code: str) -> dict:
    raw = http_get(f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count=6000&requestType=0")
    rows = re.findall(r'item data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^"]*)"', raw.decode("euc-kr", errors="ignore"))
    df = pd.DataFrame(rows, columns=["d", "o", "h", "l", "c", "v"]).astype({"d": int, "o": float, "h": float, "l": float, "c": float, "v": float})
    df = df[df["c"] > 0].sort_values("d").drop_duplicates("d", keep="last")
    for k in ["o", "h", "l"]:
        df[k] = df[k].where(df[k] > 0, df["c"])
    df["h"] = df[["o", "h", "l", "c"]].max(axis=1)
    df["l"] = df[["o", "h", "l", "c"]].min(axis=1)
    now = pd.Timestamp.now(tz="Asia/Seoul")
    if len(df) and df["d"].iloc[-1] == int(now.strftime("%Y%m%d")) and (now.hour, now.minute) < (15, 40):
        df = df.iloc[:-1]
    if len(df) < 300:
        raise ValueError(f"{code} 일봉이 {len(df)}개뿐")
    return {k: [int(round(x)) for x in df[k]] for k in ["d", "o", "h", "l", "c", "v"]}


def main() -> int:
    DIR.mkdir(exist_ok=True)
    fails = 0
    for code, name in SYMBOLS.items():
        try:
            data = fetch(code)
            (DIR / f"{code}.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            print(f"{name}({code}) {len(data['d'])}일 ({data['d'][0]} ~ {data['d'][-1]})")
        except Exception as e:  # noqa: BLE001
            fails += 1
            print(f"{name}({code}) 실패:", e)
    return 0 if fails < len(SYMBOLS) else 1


if __name__ == "__main__":
    sys.exit(main())
