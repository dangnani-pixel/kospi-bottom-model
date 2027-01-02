"""차트 매매 연습(practice.html)에 쓰는 종목별 일봉.

기본 9종목과, new_highs.py가 만든 highs/list.json의 20일 고점 돌파 + 거래량 1.5배 종목(채권·머니마켓형 제외)의
일봉을 practice/<종목코드>.json으로 저장한다. 네이버는 짧은 시간에 요청이 몰리면 거부하므로(403) 여기서는 요청하지 않는다:
돌파 종목은 new_highs.py가 받아 둔 highs/<코드>.csv(최근 약 2년)를 그대로 쓰고, 기본 9종목은 최근 약 2년은 base_daily/<코드>.csv,
그 앞은 Yahoo Finance 일봉을 쓴다.
practice/list.json에는 페이지의 종목 선택 목록(코드, 이름, 묶음, 매도세 %, 봉 단위)을 쓴다.

기본 9종목은 60분봉도 만든다(practice/<코드>_60.json, 날짜 칸은 YYYYMMDDHH). Yahoo Finance 60분봉(최근 약 2년)은
09~14시 봉만 있고 15:00~15:30(종가 단일가 포함)이 빠져 있어, 그 구간을 네이버 일봉으로 채운 15시 봉을 붙인다:
시가 = 14시 봉 종가, 종가 = 그날 종가, 고가·저가 = 그날 고가·저가가 앞 봉들 밖에 있으면 그 값, 아니면 시가·종가 중 큰·작은 값,
거래량 = 그날 거래량 - 앞 봉 거래량 합. 값이 빈 봉은 버린다.
형식: {"d": [YYYYMMDD...], "o": [...], "h": [...], "l": [...], "c": [...], "v": [...]}
거래정지일처럼 시가·고가·저가가 0인 날은 종가로 채운다. 장중(15:40 KST 전)에 실행하면 오늘 값은 뺀다.
저장소에는 커밋하지 않고 사이트에만 배포.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import shutil
import sys
import time

import pandas as pd

from kospi_bottom_model import OUT, http_get

DIR = OUT / "practice"
MAX_GAP = 0.005  # Yahoo·네이버 종가 차이 허용치(겹친 날의 95%)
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


def tidy(df: pd.DataFrame, code: str, least: int) -> dict:
    """열 d(YYYYMMDD)·o·h·l·c·v → 사이트 형식. 시가·고가·저가가 0인 날은 종가로, 장중이면 오늘은 뺀다."""
    df = df[df["c"] > 0].sort_values("d").drop_duplicates("d", keep="last").copy()
    df["v"] = df["v"].fillna(0)
    for k in ["o", "h", "l"]:
        df[k] = df[k].where(df[k] > 0, df["c"])
    df["h"] = df[["o", "h", "l", "c"]].max(axis=1)
    df["l"] = df[["o", "h", "l", "c"]].min(axis=1)
    now = pd.Timestamp.now(tz="Asia/Seoul")
    if len(df) and df["d"].iloc[-1] == int(now.strftime("%Y%m%d")) and (now.hour, now.minute) < (15, 40):
        df = df.iloc[:-1]
    if len(df) < least:
        raise ValueError(f"{code} 일봉이 {len(df)}개뿐")
    return {k: [int(round(x)) for x in df[k]] for k in ["d", "o", "h", "l", "c", "v"]}


def saved(path) -> pd.DataFrame:
    """new_highs.py가 남긴 네이버 일봉 CSV(최근 약 2년)."""
    df = pd.read_csv(path)
    return pd.DataFrame({"d": df["date"].str.replace("-", "").astype(int), "o": df["open"], "h": df["high"],
                         "l": df["low"], "c": df["close"], "v": df["volume"]})


def yahoo_daily(code: str) -> pd.DataFrame:
    """Yahoo Finance 일봉(분할 반영, 배당 미반영). 네이버 일봉과 같은 가격 기준이다."""
    r = json.loads(http_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.KS?period1=946684800&period2={int(time.time()) + 86400}&interval=1d"))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    t = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("Asia/Seoul")
    return pd.DataFrame({"d": t.strftime("%Y%m%d").astype(int), "o": q["open"], "h": q["high"], "l": q["low"],
                         "c": q["close"], "v": q["volume"]}).dropna(subset=["c"])


def fetch(code: str) -> dict:
    """기본 종목: 최근 약 2년은 네이버(base_daily), 그 앞은 Yahoo. 겹치는 날의 종가가 어긋나면 잇지 않고 실패로 둔다."""
    old = yahoo_daily(code)
    path = OUT / "base_daily" / f"{code}.csv"
    if not path.exists():
        print(f"::warning::{code} 네이버 일봉이 없어 Yahoo만 씀")
        return tidy(old, code, 300)
    new = saved(path)
    m = old.merge(new, on="d", suffixes=("_y", "_n"))
    gap = (m["c_y"] / m["c_n"] - 1).abs()
    if len(m) < 100 or gap.quantile(.95) > MAX_GAP:
        raise ValueError(f"{code} Yahoo·네이버 종가가 어긋남(겹친 날 {len(m)}, 95% 구간 차이 {gap.quantile(.95):.2%})")
    print(f"  {code} 겹친 날 {len(m)}, 종가 차이 중앙값 {gap.median():.3%} 최대 {gap.max():.2%}, 거래량 비율 중앙값 {(m['v_y'] / m['v_n']).median():.2f}, "
          f"Yahoo {old['d'].min()}부터, 네이버 {new['d'].min()}부터")
    return tidy(pd.concat([old[old["d"] < new["d"].min()], new]), code, 300)


def fetch_60(code: str, day: dict) -> dict:
    raw = json.loads(http_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.KS?interval=60m&range=730d"))
    r = raw["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({"t": pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("Asia/Seoul"),
                       "o": q["open"], "h": q["high"], "l": q["low"], "c": q["close"], "v": q["volume"]}).dropna(subset=["o", "h", "l", "c"])
    df = df[(df["c"] > 0) & (df["t"].dt.hour >= 9) & (df["t"].dt.hour <= 14)]
    df["v"] = df["v"].fillna(0)
    daily = pd.DataFrame(day).set_index("d")
    rows = []
    for d, g in df.groupby(df["t"].dt.strftime("%Y%m%d").astype(int)):
        if d not in daily.index:
            continue  # 일봉이 없는 날(장중·휴장 표시 오류)은 쓰지 않음
        g = g.sort_values("t")
        for _, x in g.iterrows():
            rows.append([d * 100 + x["t"].hour, x["o"], x["h"], x["l"], x["c"], x["v"]])
        dd = daily.loc[d]
        o, c = float(g["c"].iloc[-1]), float(dd["c"])
        h = float(dd["h"]) if dd["h"] > g["h"].max() else max(o, c)
        lo = float(dd["l"]) if dd["l"] < g["l"].min() else min(o, c)
        rows.append([d * 100 + 15, o, max(h, o, c), min(lo, o, c), c, max(0.0, float(dd["v"]) - float(g["v"].sum()))])
    if len(rows) < 300:
        raise ValueError(f"{code} 60분봉이 {len(rows)}개뿐")
    out = pd.DataFrame(rows, columns=["d", "o", "h", "l", "c", "v"])
    return {k: [int(round(x)) for x in out[k]] for k in ["d", "o", "h", "l", "c", "v"]}


def targets() -> list[dict]:
    items = [{"code": c, "name": n, "group": "기본 종목", "tax": 0.2 if c in ("005930", "000660") else 0, "tf": ["day", "60"]} for c, n in SYMBOLS.items()]
    path = OUT / "highs" / "list.json"
    if path.exists():
        try:
            hl = json.loads(path.read_text(encoding="utf-8"))
            for it in hl.get("items", []):
                if it.get("cash_like") or it["code"] in SYMBOLS:
                    continue
                items.append({"code": it["code"], "name": it["name"], "group": f"20일 돌파·거래량 ({hl.get('date', '')})",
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
            hit = OUT / "highs" / f"{it['code']}.csv"
            data = fetch(it["code"]) if it["code"] in SYMBOLS else tidy(saved(hit), it["code"], 30)
            (DIR / f"{it['code']}.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            if "60" in it.get("tf", []):
                try:
                    h = fetch_60(it["code"], data)
                    (DIR / f"{it['code']}_60.json").write_text(json.dumps(h, separators=(",", ":")), encoding="utf-8")
                    print(f"  {it['name']} 60분봉 {len(h['d'])}개 ({h['d'][0]} ~ {h['d'][-1]})")
                except Exception as e:  # noqa: BLE001
                    it["tf"] = ["day"]
                    print(f"  {it['name']}({it['code']}) 60분봉 실패:", e)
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
