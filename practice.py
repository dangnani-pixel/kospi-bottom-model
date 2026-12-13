"""차트 매매 연습(practice.html)에 쓰는 종목별 일봉.

기본 9종목과, new_highs.py가 만든 highs/list.json의 52주 신고가 종목(채권·머니마켓형 제외)의
네이버 금융 일봉(상장 이후 최대 6000거래일)을 받아 practice/<종목코드>.json으로 저장한다.
practice/list.json에는 페이지의 종목 선택 목록(코드, 이름, 묶음, 매도세 %)을 쓴다.
형식: {"d": [YYYYMMDD...], "o": [...], "h": [...], "l": [...], "c": [...], "v": [...]}
거래정지일처럼 시가·고가·저가가 0인 날은 종가로 채운다. 장중(15:40 KST 전)에 실행하면 오늘 값은 뺀다.
저장소에는 커밋하지 않고 사이트에만 배포.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import shutil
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


def targets() -> list[dict]:
    items = [{"code": c, "name": n, "group": "기본 종목", "tax": 0.2 if c in ("005930", "000660") else 0} for c, n in SYMBOLS.items()]
    path = OUT / "highs" / "list.json"
    if path.exists():
        try:
            hl = json.loads(path.read_text(encoding="utf-8"))
            for it in hl.get("items", []):
                if it.get("cash_like") or it["code"] in SYMBOLS:
                    continue
                items.append({"code": it["code"], "name": it["name"], "group": f"52주 신고가 ({hl.get('date', '')})",
                              "tax": 0.2 if it.get("type") == "주식" else 0})
        except Exception as e:  # noqa: BLE001
            print("신고가 목록을 읽지 못함:", e)
    return items


def main() -> int:
    if DIR.exists():
        shutil.rmtree(DIR)
    DIR.mkdir()
    items = targets()

    def one(it):
        try:
            data = fetch(it["code"])
            (DIR / f"{it['code']}.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            return it, len(data["d"]), None
        except Exception as e:  # noqa: BLE001
            return it, 0, e

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(one, items))
    ok = [it for it, n, err in res if err is None]
    for it, n, err in res:
        if err is not None:
            print(f"{it['name']}({it['code']}) 실패:", err)
    (DIR / "list.json").write_text(json.dumps({"items": ok}, ensure_ascii=False), encoding="utf-8")
    base = sum(1 for it in ok if it["group"] == "기본 종목")
    print(f"차트 연습 일봉: 기본 {base}/{len(SYMBOLS)}종목, 신고가 {len(ok) - base}/{len(items) - len(SYMBOLS)}종목")
    return 0 if base else 1


if __name__ == "__main__":
    sys.exit(main())
