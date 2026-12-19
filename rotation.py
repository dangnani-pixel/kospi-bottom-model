"""6종목 순환 전략 (상위 2종목 + 종목당 70% 상한, 신용 없이 1.0배).

대상: 삼성전자, SK하이닉스, TIGER 미국나스닥100, KODEX 미국달러선물, TIGER 미국채10년선물, KODEX WTI원유선물(H).
KODEX 200은 비교(보유 성과)와 1.1배 비교안의 상승장 판단에만 쓴다.

규칙 (일봉 종가로 판단하고 다음 거래일 시가에 체결):
  1) 후보 진입: PVI(거래량이 늘어난 날의 종가 변화만 누적)의 EMA20이 전일보다 오르고 EMA5 > EMA20 > EMA60.
  2) 후보 해제: 종가가 EMA200 이상이면 EMA60 아래, EMA200 아래이면 EMA20 아래로 마감.
  3) 후보 구성이 바뀐 날에만 비중을 다시 정한다: EMA20 전일 대비 변화율이 양수인 상위 2종목에 변화율 비례 배분,
     종목당 최대 70%, 남는 몫은 현금(한 종목뿐이면 70%). 순위만 바뀌면 거래하지 않는다.
  4) 정수 주식 수로 시가에 매도 먼저, 그다음 매수.
가정 비용: 편도 수수료 0.015%, 슬리피지 0.05%, 두 개별주 매도세 0.2%. 세후 결과는 주식형이 아닌 ETF 4종의
매매차익에 매도 때마다 15.4%를 뗀 값(손실 상계 없음, 과표기준가 대신 실제 차익을 써서 세금을 크게 잡은 추정).
비교안 1.1배: KODEX 200이 종가 > EMA20 > EMA60 > EMA200이고 EMA200이 오를 때 목표 비중에 1.1을 곱한다
(종목당 70% 상한 유지, 부족분은 연 6% 차입 가정). 담보비율·반대매매·종목별 신용 가능 여부는 반영하지 않는다.

자료: 네이버 금융 일봉(practice.py가 받아 둔 practice/<코드>.json이 있으면 그것을, 없으면 직접 받음).
시험용으로 ROTATION_LOCAL 환경변수에 <코드>.csv(date, open, high, low, close, volume) 폴더를 주면 그 파일을 쓴다.
결과: rotation/rotation.json (사이트에만 배포, 저장소에는 커밋하지 않음).
규칙과 수치는 2021~2026년 자료를 보고 고른 것이라 앞으로의 성과는 표보다 낮을 수 있다.
참고용 분석이며 매수·매도 판단이나 투자 자문이 아니다.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from kospi_bottom_model import OUT

DIR = OUT / "rotation"
CODES = ["005930", "000660", "133690", "261240", "305080", "261220"]
KEYS = ["sam", "hyn", "ndq", "usd", "ust", "wti"]
NAMES = ["삼성전자", "SK하이닉스", "TIGER 미국나스닥100", "KODEX 미국달러선물", "TIGER 미국채10년선물", "KODEX WTI원유선물(H)"]
INDEX = "069500"
START, CAPITAL, CAP = "2021-01-01", 5_000_000, 0.70
SPLIT = ("2024-12-30", "2025-01-02")  # 구간 나누기: 2021~2024 / 2025~
BUY = 1.0005 * 1.00015
SELL = 0.9995 * (1 - 0.00015 - np.array([0.002, 0.002, 0, 0, 0, 0]))
TAXABLE = np.array([False, False, True, True, True, True])
TAX, RATE, LEV_ALT = 0.154, 0.06, 1.1


def load_one(code: str) -> pd.DataFrame:
    local = os.environ.get("ROTATION_LOCAL")
    if local:
        df = pd.read_csv(f"{local}/{code}.csv", index_col="date", parse_dates=True)
        return df[["open", "high", "low", "close", "volume"]].astype(float)
    path = OUT / "practice" / f"{code}.json"
    if path.exists():
        d = json.loads(path.read_text(encoding="utf-8"))
    else:
        from practice import fetch
        d = fetch(code)
    df = pd.DataFrame({"open": d["o"], "high": d["h"], "low": d["l"], "close": d["c"], "volume": d["v"]},
                      index=pd.to_datetime([str(x) for x in d["d"]], format="%Y%m%d"), dtype=float)
    return df


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series]:
    frames = {c: load_one(c) for c in CODES}
    for c, df in frames.items():
        if not df.index.is_monotonic_increasing or not df.index.is_unique:
            raise ValueError(f"{c} 날짜 순서 또는 중복 오류")
    O, C, V = [pd.concat([frames[c][k] for c in CODES], axis=1, keys=CODES).sort_index() for k in ("open", "close", "volume")]
    # 한 종목만 빠진 날(거래정지 등)은 직전 종가로 채우고 거래량 0으로 본다
    C = C.ffill()
    O = O.fillna(C)
    V = V.fillna(0)
    idx = load_one(INDEX)["close"]
    return O, C, V, idx


def ema(x, n):
    return x.ewm(span=n, adjust=False).mean()


def signals(C: pd.DataFrame, V: pd.DataFrame, idx: pd.Series) -> dict:
    f, m, b, h = [ema(C, n) for n in (5, 20, 60, 200)]
    pvi = (1 + C.pct_change(fill_method=None).where(V.diff() > 0, 0)).cumprod()
    sig = ema(pvi, 20)
    u, v, z = [ema(idx, n) for n in (20, 60, 200)]
    bull = ((idx > u) & (u > v) & (v > z) & (z.diff() > 0)).reindex(C.index, fill_value=False).astype(bool)
    return {"f": f, "m": m, "b": b, "h": h, "sig": sig, "sig_up": sig.diff() > 0,
            "enter": ((sig.diff() > 0) & (f > m) & (m > b)).values,
            "leave": (C < b.where(C >= h, m)).values,
            "slope": m.pct_change(fill_method=None).values, "bull": bull.values}


def simulate(O, C, S, start=START, end=None, leverage=1.0, tax=0.0, capital=CAPITAL) -> dict:
    a = C.index.searchsorted(pd.Timestamp(start))
    z = len(C) if end is None else C.index.searchsorted(pd.Timestamp(end), side="right")
    if z - a < 2 or (C.iloc[:a].count() < 200).any():
        raise ValueError("시작 전 종목별 200거래일 이상, 거래일 2일 이상 필요")
    if not np.isfinite(O.values[a:z]).all() or not np.isfinite(C.values[a:z]).all():
        raise ValueError("6종목 공통 거래일에 빈 시세가 있음")
    cash, interest = float(capital), 0.0
    shares, avg = np.zeros(6, dtype=int), np.zeros(6)
    active, base = np.zeros(6, dtype=bool), np.zeros(6)
    target, pending, previous = np.zeros(6), None, None
    curve, nav, expo, changes = [cash], [], [], []

    def sell_tax(k, n, px):
        if tax and TAXABLE[k]:
            gain = n * (px * SELL[k] - avg[k])
            if gain > 0:
                return gain * tax
        return 0.0

    for i in range(a, z):
        t, px, cl = C.index[i], O.values[i], C.values[i]
        if i > a:
            fee = max(0.0, -cash) * RATE * (t - C.index[i - 1]).days / 365
            cash -= fee
            interest += fee
        if pending is not None:
            equity = cash + shares @ px
            limit = equity * max(0.0, pending.sum() - 1)
            goal = np.floor(equity * pending / px).astype(int)
            for k in np.argsort(goal - shares):
                delta = goal[k] - shares[k]
                if delta > 0:
                    delta = min(delta, max(0, int((cash + limit) / (px[k] * BUY))))
                if delta > 0:
                    avg[k] = (avg[k] * shares[k] + delta * px[k] * BUY) / (shares[k] + delta)
                    cash -= delta * px[k] * BUY
                elif delta < 0:
                    cash += -delta * px[k] * SELL[k] - sell_tax(k, -delta, px[k])
                shares[k] += delta
            changes.append([t, *pending])
        morning, closing = cash + shares @ px, cash + shares @ cl
        if min(morning, closing) <= 0:
            raise ArithmeticError("순자산 소진")
        curve.extend([morning, closing])
        nav.append(closing)
        expo.append(shares * cl / closing)
        new = np.where(active, ~S["leave"][i], S["enter"][i])
        if not np.array_equal(new, active):
            g = S["slope"][i]
            ids = np.flatnonzero(new & (g > 0))
            picks = ids[np.argsort(-g[ids])[:2]]
            base = np.zeros(6)
            if len(picks):
                base[picks] = g[picks] / g[picks].sum()
        active = new
        target = np.minimum(base * (leverage if S["bull"][i] else 1.0), CAP)
        key = (tuple(active), tuple(target))
        pending = target.copy() if key != previous else None
        previous = key
    last = z - 1
    for k in np.flatnonzero(shares):  # 성과 집계용 마지막 종가 청산
        cash += shares[k] * C.values[last][k] * SELL[k] - sell_tax(k, shares[k], C.values[last][k])
    curve.append(cash)
    days = C.index[a:z]
    yrs = (days[-1] - days[0]).days / 365.25
    mdd = float(1 - min(np.array(curve) / np.maximum.accumulate(curve)))
    cagr = float((cash / capital) ** (1 / yrs) - 1) if yrs > 0 else 0.0
    return {"ret": cash / capital - 1, "cagr": cagr, "mdd": mdd, "final": cash, "interest": interest,
            "nav": pd.Series(nav, index=days), "expo": pd.DataFrame(expo, index=days, columns=CODES),
            "changes": changes, "active": active, "target": target, "pending": pending, "last": last}


def hold(series: pd.Series, start, end=None) -> dict:
    s = series.loc[pd.Timestamp(start):] if end is None else series.loc[pd.Timestamp(start):pd.Timestamp(end)]
    s = s.dropna()
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    r = float(s.iloc[-1] / s.iloc[0] - 1)
    return {"ret": r, "cagr": float((1 + r) ** (1 / yrs) - 1), "mdd": float(1 - (s / s.cummax()).min())}


def met(x: dict) -> dict:
    return {k: round(float(x[k]), 4) for k in ("ret", "cagr", "mdd")}


def main() -> None:
    O, C, V, idx = load()
    S = signals(C, V, idx)
    base = simulate(O, C, S)
    after = simulate(O, C, S, tax=TAX)
    alt = simulate(O, C, S, leverage=LEV_ALT)
    alt_after = simulate(O, C, S, leverage=LEV_ALT, tax=TAX)
    i = base["last"]
    day = C.index[i]

    first_day = base["nav"].index[0]
    periods = [("전체", START, None), (f"{START[:4]}~{SPLIT[0][:4]}", START, SPLIT[0]), (f"{SPLIT[1][:4]}~", SPLIT[1], None)]
    rows = []
    for name, st, en in periods:
        b0 = simulate(O, C, S, start=st, end=en)
        b1 = simulate(O, C, S, start=st, end=en, tax=TAX)
        a0 = simulate(O, C, S, start=st, end=en, leverage=LEV_ALT)
        k0 = hold(idx.reindex(C.index), b0["nav"].index[0], b0["nav"].index[-1])
        rows.append({"name": name, "from": str(b0["nav"].index[0].date()), "to": str(b0["nav"].index[-1].date()),
                     "pre": met(b0), "post": met(b1), "lev": met(a0), "kodex200": met(k0)})

    assets = []
    for k, code in enumerate(CODES):
        cl = float(C.values[i][k])
        above = cl >= S["h"].values[i][k]
        line = S["b"].values[i][k] if above else S["m"].values[i][k]
        assets.append({
            "key": KEYS[k], "code": code, "name": NAMES[k], "close": round(cl, 2),
            "ema5": round(float(S["f"].values[i][k]), 2), "ema20": round(float(S["m"].values[i][k]), 2),
            "ema60": round(float(S["b"].values[i][k]), 2), "ema200": round(float(S["h"].values[i][k]), 2),
            "pvi_up": bool(S["sig_up"].values[i][k]),
            "aligned": bool(S["f"].values[i][k] > S["m"].values[i][k] > S["b"].values[i][k]),
            "enter_today": bool(S["enter"][i][k]),
            "candidate": bool(base["active"][k]),
            "above_ema200": bool(above), "exit_line": "EMA60" if above else "EMA20",
            "exit_value": round(float(line), 2), "exit_gap": round(cl / float(line) - 1, 4),
            "slope20": round(float(S["slope"][i][k]), 5),
            "target": round(float(base["target"][k]), 4),
            "expo": round(float(base["expo"].iloc[-1][code]), 4),
        })

    # 화면용 기록: 목표 비중이 실제로 달라진 체결일만 (후보만 바뀌고 비중이 같으면 뺌)
    ch, last_w = [], np.zeros(6)
    for c in base["changes"]:
        w = np.array(c[1:], dtype=float)
        if not np.allclose(w, last_w, atol=1e-6):
            ch.append(c)
            last_w = w
    applied = ch[-1][1:] if ch else [0.0] * 6          # 지금 들고 있어야 할 비중(마지막 체결)
    prev_applied = ch[-2][1:] if len(ch) > 1 else [0.0] * 6
    nav, nav_after = base["nav"], after["nav"]
    k200 = idx.reindex(nav.index).ffill()
    dd = nav / nav.cummax() - 1
    out = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "asof": str(day.date()), "start": str(first_day.date()), "capital": CAPITAL, "cap": CAP,
        "rebalance_next": base["pending"] is not None,
        "target_now": [round(float(x), 4) for x in base["target"]],
        "applied": [round(float(x), 4) for x in applied],
        "prev_applied": [round(float(x), 4) for x in prev_applied],
        "last_change": str(ch[-1][0].date()) if ch else None,
        "bull_kodex200": bool(S["bull"][i]),
        "assets": assets,
        "metrics": rows,
        "full": {"pre": met(base), "post": met(after), "lev": met(alt), "lev_post": met(alt_after),
                 "interest_lev": round(alt["interest"])},
        "equity": {"dates": [str(x.date()) for x in nav.index],
                   "strategy": [round(float(v / CAPITAL), 4) for v in nav],
                   "after_tax": [round(float(v / CAPITAL), 4) for v in nav_after],
                   "kodex200": [round(float(v / k200.iloc[0]), 4) for v in k200],
                   "dd": [round(float(v), 4) for v in dd]},
        "changes": [{"date": str(c[0].date()), "w": [round(float(x), 4) for x in c[1:]]} for c in ch[-40:]],
        "n_changes": len(ch),
        "years": round((nav.index[-1] - nav.index[0]).days / 365.25, 2),
    }
    DIR.mkdir(exist_ok=True)
    (DIR / "rotation.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    tgt = {NAMES[k]: round(float(base["target"][k]), 3) for k in range(6) if base["target"][k] > 0}
    print(f"6종목 순환: 기준 {day.date()} / 목표 {tgt or '전액 현금'} / 다음 거래일 조정 {out['rebalance_next']}"
          f" | {START[:4]}~ 세전 {base['ret']:.1%} MDD {base['mdd']:.1%}, 세후 {after['ret']:.1%}")


if __name__ == "__main__":
    main()
