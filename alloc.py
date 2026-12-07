"""다자산 배분 전략 (코스피 + 미국 주식 SPY + 미국 장기국채 TLT + 금 GLD, 원화 환산·환헤지 없음).

규칙 (P5·TLT·목표 10%):
  1) 미국 거래일 기준 매월 마지막 거래일 종가로 비중을 정한다. 아직 끝나지 않은 달의 최신 거래일은 월말로 보지 않는다.
     - 기본 비중: 각 자산 60거래일 변동성의 역수(위험균형).
     - 추세: 미국 자산은 원화 가격이 200일 이동평균 아래이면 그 몫은 현금.
     - 포트폴리오 변동성 목표 연 10%: 최근 60거래일 공분산으로 예상 변동성을 구해 비중 전체를 늘리거나 줄임(최대 2배).
  2) 코스피 몫은 매일 사이트 규칙으로 거른다: 종가 > 60일 지수이동평균 이고 판정이 '하락 진행'이 아닐 때만 보유.
  3) 비중은 그날 종가로 계산해 다음 거래일부터 적용.
가정 비용: 비중 변화 편도 0.05%, 차입 연 3%, 현금 연 2%. 코스피는 가격지수(배당 제외), 미국 ETF는 배당 반영 수정주가.

결과: alloc/alloc.json (사이트에만 배포, 저장소에는 커밋하지 않음).
참고용 분석이며 매수·매도 판단이나 투자 자문이 아닙니다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone

from pandas.tseries.holiday import USFederalHolidayCalendar

import numpy as np
import pandas as pd

from kospi_bottom_model import OUT, http_get

DIR = OUT / "alloc"
US = {"spy": "SPY", "tlt": "TLT", "gld": "GLD"}
NAMES = {"kospi": "코스피", "spy": "미국 주식 (SPY)", "tlt": "미국 장기국채 (TLT)", "gld": "금 (GLD)"}
ASSETS = ["kospi", "spy", "tlt", "gld"]
TARGET, MAX_LEV, VOL_WIN, SMA_WIN = 0.10, 2.0, 60, 200
RF, BORROW, COST = 0.02, 0.03, 0.0005
TRAIN, TEST = ("2005-01-01", "2015-12-31"), ("2016-01-01", "2100-01-01")


def yahoo_adj(ticker: str) -> pd.Series:
    p1 = int(datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp())
    p2 = int(time.time()) + 86400
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(ticker)}?period1={p1}&period2={p2}&interval=1d"
    j = json.loads(http_get(url))["chart"]["result"][0]
    gmt = j["meta"].get("gmtoffset", 0)
    idx = pd.to_datetime([t + gmt for t in j["timestamp"]], unit="s").normalize()
    adj = (j["indicators"].get("adjclose") or [{}])[0].get("adjclose") or j["indicators"]["quote"][0]["close"]
    s = pd.Series(adj, index=idx, dtype="float64")
    return s[~s.index.duplicated(keep="last")].dropna()


def load_inputs() -> tuple[dict, pd.Series]:
    local = os.environ.get("ALLOC_LOCAL")  # 시험용: 같은 이름의 CSV(날짜, close)가 있는 폴더
    rd = lambda n: pd.read_csv(f"{local}/{n}.csv", index_col=0, parse_dates=True).iloc[:, -1].astype(float).dropna()
    us = {k: (rd(k) if local else yahoo_adj(t)) for k, t in US.items()}
    fx = rd("usdkrw") if local else yahoo_adj("KRW=X")
    return us, fx


def main() -> None:
    us, fx = load_inputs()
    kospi = pd.read_csv(OUT / "kospi_ohlc.csv", index_col=0, parse_dates=True)["close"].astype(float)
    st = pd.read_csv(OUT / "signals_daily.csv", index_col=0, parse_dates=True)["state"].reindex(kospi.index)

    cal = us["spy"].index[us["spy"].index >= "2004-01-01"]
    P = pd.DataFrame({"kospi": kospi.reindex(cal, method="ffill")})
    fxc = fx.reindex(cal, method="ffill")
    for k, s in us.items():
        P[k] = s.reindex(cal, method="ffill") * fxc
    P = P.dropna()
    R = P.pct_change().fillna(0)

    ema = kospi.ewm(span=60, adjust=False, min_periods=60).mean()
    site_k = ((kospi > ema) & (st != "하락 진행") & st.notna()).astype(float)
    site = site_k.reindex(P.index, method="ffill")

    vol = R.rolling(VOL_WIN).std() * np.sqrt(252)
    sma = P.rolling(SMA_WIN).mean()
    me = P.index.to_series().groupby(P.index.to_period("M")).transform("max") == P.index.to_series()
    # 마지막 달은 자료의 최신일이 그 달의 마지막 미국 영업일일 때만 월말로 본다(진행 중인 달을 월말로 처리하지 않음).
    # 연방 공휴일로 영업일을 거르며, 성금요일처럼 증시만 쉬는 날이 달 끝에 오면 하루 늦게(다음 달 첫 자료에서) 확정된다.
    last_day = P.index[-1]
    month_last = last_day + pd.offsets.MonthEnd(0)
    left = pd.bdate_range(last_day + pd.Timedelta(days=1), month_last, freq="C",
                          holidays=USFederalHolidayCalendar().holidays(last_day, month_last))
    if len(left) > 0:
        me.iloc[-1] = False
    W = pd.DataFrame(np.nan, index=P.index, columns=ASSETS)
    detail = {}
    for t in P.index[me.values]:
        if vol.loc[t].isna().any() or sma.loc[t].isna().any():
            continue
        up = (P.loc[t] > sma.loc[t]).astype(float); up["kospi"] = 1.0
        base = 1 / vol.loc[t]
        w0 = base / base.sum() * up
        cov = R.loc[:t].iloc[-VOL_WIN:].cov() * 252
        pv = float(np.sqrt(w0.values @ cov.values @ w0.values))
        scale = min(MAX_LEV, TARGET / pv) if pv > 0 else 0.0
        W.loc[t] = w0 * scale
        detail[t] = {"pv": pv, "scale": scale}
    W = W.ffill().fillna(0)
    W["kospi"] = W["kospi"] * site

    Wl = W.shift(1).fillna(0); gross = Wl.sum(axis=1)
    d = ((Wl * R).sum(axis=1) - (gross - 1).clip(lower=0) * BORROW / 252 + (1 - gross).clip(lower=0) * RF / 252
         - W.diff().abs().sum(axis=1).fillna(0) * COST)
    d = d.loc[TRAIN[0]:]
    eq = (1 + d).cumprod()
    bh = (1 + R["kospi"].loc[TRAIN[0]:]).cumprod()

    def met(x: pd.Series) -> dict:
        e = (1 + x).cumprod(); yrs = len(x) / 252
        c = float(e.iloc[-1] ** (1 / yrs) - 1); m = float((e / e.cummax() - 1).min())
        return {"cagr": round(c, 4), "mdd": round(m, 4), "calmar": round(c / abs(m), 2) if m < 0 else None,
                "sharpe": round(float(x.mean() / x.std() * np.sqrt(252)), 2)}

    last = P.index[-1]
    last_me = [t for t in detail if t <= last][-1]
    prev_me = [t for t in detail if t < last_me][-1]
    w_now = W.loc[last]
    # 월말 비중(코스피는 사이트 규칙 적용 전) — 화면 설명용
    def raw_month(t):
        up = (P.loc[t] > sma.loc[t]).astype(float); up["kospi"] = 1.0
        base = 1 / vol.loc[t]; w0 = base / base.sum() * up
        return (w0 * detail[t]["scale"])
    wm, wp = raw_month(last_me), raw_month(prev_me)
    kospi_last = kospi.index[-1]

    assets = []
    for a in ASSETS:
        assets.append({
            "key": a, "name": NAMES[a],
            "price_krw": round(float(P[a].iloc[-1]), 2),
            "sma200": round(float(sma[a].iloc[-1]), 2),
            "above_sma": bool(P[a].iloc[-1] > sma[a].iloc[-1]),
            "vol60": round(float(vol[a].iloc[-1]), 4),
            "month_weight": round(float(wm[a]), 4),
            "prev_month_weight": round(float(wp[a]), 4),
            "weight_now": round(float(w_now[a]), 4),
            "weight_prev_day": round(float(W[a].iloc[-2]), 4),
            "trend_at_month_end": bool(P.loc[last_me, a] > sma.loc[last_me, a]),
        })
    gross_now = float(w_now.sum())

    # 차트용 자료: 최근 약 3년 원화 가격과 200일선, 전략·코스피 누적(주 단위), 낙폭
    tail = P.index[P.index >= last - pd.Timedelta(days=3 * 365)]
    wk = eq.resample("W-FRI").last().dropna()
    bhw = bh.resample("W-FRI").last().reindex(wk.index)
    ddw = (eq / eq.cummax() - 1).resample("W-FRI").min().reindex(wk.index)
    hist_w = W.loc[[t for t in detail]].copy()
    out = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "asof_us": str(last.date()), "asof_kospi": str(kospi_last.date()),
        "month_end": str(last_me.date()), "prev_month_end": str(prev_me.date()),
        "rebalance_today": bool(last == last_me),
        "kospi_rule": {"on": bool(site_k.iloc[-1]), "state": str(st.iloc[-1]), "close": round(float(kospi.iloc[-1]), 2),
                       "ema60": round(float(ema.iloc[-1]), 2), "date": str(kospi_last.date())},
        "port_vol_est": round(detail[last_me]["pv"], 4), "scale": round(detail[last_me]["scale"], 3),
        "gross_now": round(gross_now, 4), "cash_now": round(max(0.0, 1 - gross_now), 4), "borrow_now": round(max(0.0, gross_now - 1), 4),
        "assets": assets,
        "metrics": {"train": met(d.loc[TRAIN[0]:TRAIN[1]]), "test": met(d.loc[TEST[0]:]), "full": met(d),
                    "kospi_full": met(R["kospi"].loc[TRAIN[0]:]), "test_from": TEST[0], "train_period": list(TRAIN)},
        "prices": {"dates": [str(x.date()) for x in tail],
                   **{a: [round(float(v), 2) for v in P.loc[tail, a]] for a in ASSETS},
                   **{a + "_sma": [None if pd.isna(v) else round(float(v), 2) for v in sma.loc[tail, a]] for a in ASSETS}},
        "equity": {"dates": [str(x.date()) for x in wk.index], "strategy": [round(float(v), 4) for v in wk],
                   "kospi": [round(float(v), 4) for v in bhw], "dd": [round(float(v), 4) for v in ddw]},
        "weights_hist": {"dates": [str(x.date()) for x in hist_w.index],
                         **{a: [round(float(raw_month(t)[a]), 4) for t in hist_w.index] for a in ASSETS}},
    }
    DIR.mkdir(exist_ok=True)
    (DIR / "alloc.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"다자산 배분: 기준 {last.date()} / 월말 {last_me.date()} / 지금 비중", {a: round(float(w_now[a]), 3) for a in ASSETS},
          f"합계 {gross_now:.2f}", "| 성과", out["metrics"]["train"], out["metrics"]["test"])


if __name__ == "__main__":
    main()
