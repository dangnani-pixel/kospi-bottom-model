"""코스피·코스닥 20일 고점 돌파 + 거래량 증가 종목 (종가 기준).

두 조건을 모두 만족하는 종목을 고른다.
  1) 그날 종가가 직전 20거래일(그날 제외) 종가 중 최고보다 높다(같으면 돌파 아님).
  2) 그날 거래량이 직전 20거래일(그날 제외) 평균 거래량의 1.5배 이상이다. 평균이 0이면(거래 없는 종목) 뺀다.
대상: 네이버 금융 시가총액 목록의 코스피·코스닥 전 종목(ETF·ETN·우선주·스팩 포함).
상장 후 21거래일이 안 된 종목은 기록이 짧아 뺀다. 거래정지 종목(네이버 목록의 정지 표시)과 관리종목(KRX KIND 관리종목 목록, 이름·시장으로 대조)도 뺀다.
업종 표시(네이버 금융 업종 분류, 주식만):
  주도 업종: 최근 20거래일(그날 포함) 안에 같은 조건의 신호가 난 서로 다른 종목이 그 업종에 3개 이상.
  약한 업종: 업종 소속 종목의 단순 평균 수익률이 최근 60거래일과 120거래일 모두 전체 업종 중 하위 20%(종목 3개 이상인 업종만 순위).
결과: highs/list.json, highs/<종목코드>.csv(최근 약 2년 일봉 시가·고가·저가·종가·거래량).
차트 매매 연습의 기본 종목 일봉도 여기서 받은 값을 base_daily/<종목코드>.csv에 남긴다(practice.py가 네이버에 다시 요청하지 않게). 저장소에는 커밋하지 않고 사이트에만 배포.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import shutil
import sys
import time

import pandas as pd

from kospi_bottom_model import OUT, http_get
from practice import SYMBOLS

DIR = OUT / "highs"
BASE = OUT / "base_daily"
WINDOW = 20        # 직전 N거래일(그날 제외)
VOL_MULT = 1.5     # 거래량 배수 기준
LEAD_MIN = 3      # 주도 업종: 최근 20거래일 신호 종목 수 하한
WEAK_PCT = 0.2    # 약한 업종: 60·120거래일 수익률 하위 비율
SECTOR_MIN = 3    # 약한 업종 순위에 넣을 최소 종목 수
LEVELS_BUDGET = 240  # 종목 추세선 계산에 쓰는 최대 초(거래량 배수가 큰 종목부터)
TYPE_LABEL = {"stock": "주식", "etf": "ETF", "etn": "ETN"}
# 채권형·머니마켓·금리형 ETF/ETN: 이자가 쌓여 가격이 거의 매일 오르므로 사이트에서 따로 보여 준다
CASH_LIKE = re.compile(r"머니마켓|MMF|CD\d?|KOFR|SOFR|금리|채|통안|크레딧")


def universe() -> list[dict]:
    out = []
    for market in ["KOSPI", "KOSDAQ"]:
        page = 1
        while page <= 80:
            j = json.loads(http_get(f"https://m.stock.naver.com/api/stocks/marketValue/{market}?page={page}&pageSize=100"))
            rows = j.get("stocks") or []
            if not rows:
                break
            for s in rows:
                # 거래정지: 네이버 목록의 tradeStopType.name == "HALTED" (tradableStatus == "halt")
                stop = (s.get("tradeStopType") or {}).get("name") == "HALTED" or s.get("tradableStatus") == "halt"
                out.append({"code": s["itemCode"], "name": s["stockName"], "market": market,
                            "type": s.get("stockEndType", ""), "mcap": s.get("marketValue", ""), "stop_flag": stop})
            page += 1
    return out


def admin_issues() -> set[tuple[str, str]]:
    """KRX KIND 관리종목 목록 → {(시장, 종목명)}. 코드가 없어 이름과 시장으로 맞춘다."""
    import html as _html
    import urllib.parse
    import urllib.request
    data = urllib.parse.urlencode({"method": "searchAdminIssueSub", "currentPageSize": "3000", "pageIndex": "1",
                                   "orderMode": "1", "orderStat": "D", "forward": "adminissue_sub"}).encode()
    req = urllib.request.Request("https://kind.krx.co.kr/investwarn/adminissue.do", data=data, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")
    mk = {"유가증권": "KOSPI", "코스닥": "KOSDAQ"}
    rows = re.findall(r"<td class=\"first\"><img[^>]*alt='([^']+)'>\s*([^<]+?)\s*</a>", raw)
    out = {(mk[m], _html.unescape(n).replace(" ", "")) for m, n in rows if m in mk}
    if not out:
        raise RuntimeError("관리종목 목록을 읽지 못함(응답 형식 변경 가능)")
    return out


def daily(code: str, count: int = 520) -> pd.DataFrame:
    raw = http_get(f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count={count}&requestType=0", tries=2)
    rows = re.findall(r'data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^"|]*)', raw.decode("euc-kr", errors="ignore"))
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").apply(pd.to_numeric, errors="coerce").dropna(subset=["close"])
    return df[df["close"] > 0]


def sector_flags(res, last_day, smap: dict[str, str]) -> dict[str, dict]:
    """업종별 {lead_n, lead, weak, ret60, ret120}. 주식만, 마지막 날이 last_day인 종목만 쓴다."""
    lead: dict[str, set] = {}
    rets: dict[str, dict[int, list]] = {}
    for u, df, err in res:
        sec = smap.get(u["code"])
        if df is None or not sec or u["type"] != "stock":
            continue
        df = df[df.index <= last_day]
        if len(df) < WINDOW + 1 or df.index[-1] != last_day:
            continue
        c, v = df["close"], df["volume"].fillna(0)
        ph, va = c.rolling(WINDOW).max().shift(1), v.rolling(WINDOW).mean().shift(1)
        sig = (c > ph) & (va > 0) & (v >= VOL_MULT * va)
        if bool(sig.iloc[-WINDOW:].any()):
            lead.setdefault(sec, set()).add(u["code"])
        r = rets.setdefault(sec, {60: [], 120: []})
        for n in (60, 120):
            if len(c) > n and c.iloc[-1 - n] > 0:
                r[n].append(float(c.iloc[-1] / c.iloc[-1 - n] - 1))
    mean = {n: pd.Series({s: sum(r[n]) / len(r[n]) for s, r in rets.items() if len(r[n]) >= SECTOR_MIN}) for n in (60, 120)}
    pct = {n: m.rank(pct=True) for n, m in mean.items()}
    out = {}
    for sec in rets:
        p60, p120 = pct[60].get(sec), pct[120].get(sec)
        out[sec] = {"lead_n": len(lead.get(sec, ())), "lead": len(lead.get(sec, ())) >= LEAD_MIN,
                    "weak": bool(p60 is not None and p120 is not None and p60 <= WEAK_PCT and p120 <= WEAK_PCT),
                    "ret60": None if sec not in mean[60] else round(float(mean[60][sec]) * 100, 2),
                    "ret120": None if sec not in mean[120] else round(float(mean[120][sec]) * 100, 2)}
    return out


def sector_fields(u, smap, sflags) -> dict:
    sec = smap.get(u["code"]) if u["type"] == "stock" else None
    f = (sflags or {}).get(sec) if sec else None
    if not f:
        return {"sector": sec, "sector_lead": None, "sector_weak": None}
    return {"sector": sec, "sector_lead": f["lead"], "sector_lead_n": f["lead_n"], "sector_weak": f["weak"],
            "sector_ret60": f["ret60"], "sector_ret120": f["ret120"]}


def main() -> int:
    t0 = time.time()
    uni = universe()
    print(f"거래정지 {sum(u['stop_flag'] for u in uni)}종목")
    try:
        admin = admin_issues()
        print(f"관리종목 {len(admin)}종목 (KRX KIND)")
    except Exception as e:  # noqa: BLE001
        admin = None
        print("::warning::관리종목 목록 실패, 이번에는 관리종목을 빼지 못함:", e)
    for u in uni:
        u["admin"] = bool(admin) and (u["market"], u["name"].replace(" ", "")) in admin
    print(f"대상 {len(uni)}종목 ({pd.Series([u['type'] for u in uni]).value_counts().to_dict()})")
    now = pd.Timestamp.now(tz="Asia/Seoul")
    intraday = now.weekday() < 5 and (now.hour, now.minute) < (15, 40)

    BASE.mkdir(exist_ok=True)

    def one(u):
        try:
            if u["code"] in SYMBOLS:  # 연습용 기본 종목은 같은 요청 한 번에 길게 받아 따로 남긴다
                df = daily(u["code"], 6000)
                if len(df):
                    df.rename_axis("date").to_csv(BASE / f"{u['code']}.csv", date_format="%Y-%m-%d")
                return u, df.iloc[-520:], None
            df = daily(u["code"])
        except Exception as e:  # noqa: BLE001
            return u, None, str(e)
        return u, df, None

    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, uni))
    fails = [u["code"] for u, df, err in res if err]
    last_day = max((df.index[-1] for _, df, err in res if df is not None and len(df)), default=None)
    if last_day is None:
        raise RuntimeError("시세를 하나도 받지 못함")
    if intraday and last_day.date() == now.date():
        last_day = max(d for _, df, _ in res if df is not None and len(df) for d in df.index if d < last_day)
    hits, halted, admins = [], [], []
    for u, df, err in res:
        if df is None or len(df) == 0:
            continue
        df = df[df.index <= last_day]
        if len(df) < WINDOW + 1 or df.index[-1] != last_day:
            continue
        c, v = df["close"], df["volume"].fillna(0)
        prev_high = float(c.iloc[-WINDOW - 1:-1].max())
        vol_avg = float(v.iloc[-WINDOW - 1:-1].mean())
        if not (c.iloc[-1] > prev_high and vol_avg > 0 and v.iloc[-1] >= VOL_MULT * vol_avg):
            continue
        if u.get("stop_flag"):
            halted.append(u["name"])
            continue
        if u.get("admin"):
            admins.append(u["name"])
            continue
        hits.append((u, df, prev_high, float(v.iloc[-1]), vol_avg))
    try:
        import sectors
        smap = sectors.sector_map()
        sflags = sector_flags(res, last_day, smap)
        print(f"업종 {len(sflags)}개, 업종 연결 종목 {len(smap)}개, 주도 {sorted(k for k, v in sflags.items() if v['lead'])}, "
              f"약함 {sorted(k for k, v in sflags.items() if v['weak'])}")
    except Exception as e:  # noqa: BLE001
        smap, sflags = {}, None
        print("::warning::업종 분류 실패, 이번에는 주도·약한 업종 표시를 하지 못함:", e)
    if DIR.exists():
        shutil.rmtree(DIR)
    DIR.mkdir()
    try:
        import levels  # trendln 추세선·지지·저항 (없으면 건너뜀)
    except Exception as e:  # noqa: BLE001
        levels = None
        print("::warning::trendln을 불러오지 못해 종목 추세선은 건너뜀:", e)
    items = []
    hits.sort(key=lambda h: -h[3] / h[4])  # 추세선 계산 순서: 거래량 배수가 큰 종목부터
    t_lv = time.time()
    for u, df, prev_high, vol, vol_avg in hits:
        c = df["close"]
        items.append({"code": u["code"], "name": u["name"], "market": u["market"],
                      "type": TYPE_LABEL.get(u["type"], u["type"] or "기타"),
                      "close": round(float(c.iloc[-1]), 2), "change_pct": round((c.iloc[-1] / c.iloc[-2] - 1) * 100, 2),
                      "prev_high20": round(prev_high, 2), "breakout_pct": round((c.iloc[-1] / prev_high - 1) * 100, 2),
                      "volume": int(vol), "vol_avg20": int(round(vol_avg)), "vol_ratio": round(vol / vol_avg, 2), "mcap": u["mcap"],
                      "cash_like": u["type"] in ("etf", "etn") and bool(CASH_LIKE.search(u["name"])),
                      **sector_fields(u, smap, sflags)})
        df[["open", "high", "low", "close", "volume"]].round(2).rename_axis("date").to_csv(DIR / f"{u['code']}.csv", date_format="%Y-%m-%d")
        if levels is not None and time.time() - t_lv < LEVELS_BUDGET:
            try:
                (DIR / f"{u['code']}.levels.json").write_text(json.dumps(levels.for_frame(df[["open", "high", "low", "close"]], heavy=False)), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                print("  추세선 계산 실패", u["code"], e)
    items.sort(key=lambda r: -r["change_pct"])
    (DIR / "list.json").write_text(json.dumps({"date": f"{last_day:%Y-%m-%d}", "generated_kst": now.strftime("%Y-%m-%d %H:%M"),
                                               "rule": {"window": WINDOW, "vol_mult": VOL_MULT},
                                               "sector_rule": {"lead_min": LEAD_MIN, "weak_pct": WEAK_PCT, "periods": [60, 120], "min_stocks": SECTOR_MIN},
                                               "sectors_ok": sflags is not None, "universe": len(uni), "failed": len(fails), "excluded_halted": len(halted),
                                               "excluded_admin": len(admins), "admin_list_ok": admin is not None,
                                               "items": items},
                                              ensure_ascii=False), encoding="utf-8")
    print(f"{last_day:%Y-%m-%d} 20일 고점 돌파 + 거래량 {VOL_MULT}배 {len(items)}종목, 추세선 {time.time() - t_lv:.0f}초, 거래정지 제외 {len(halted)} {halted[:20]}, 관리종목 제외 {len(admins)} {admins[:20]}, 실패 {len(fails)}, {time.time() - t0:.0f}초")
    return 0


if __name__ == "__main__":
    sys.exit(main())
