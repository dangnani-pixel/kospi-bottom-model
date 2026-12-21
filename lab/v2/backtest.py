"""돌파 전략 V2 백테스트(실험). 규칙은 결과를 보기 전에 아래와 같이 고정했다.

신호일 t (종가 기준, 직전 20거래일은 t 제외):
  기본(사이트 규칙): 종가 > 직전 20일 최고 종가, 거래량 >= 1.5 x 직전 20일 평균 거래량
  V2: 거래량 >= 3 x 직전 20일 평균, 그리고 직전 20거래일 안에 같은 V2 신호가 없던 종목
대상: 매일 직전 60거래일 평균 거래대금 상위 150 코스닥 보통주(그날 기준으로만 계산, 미래 정보 없음).
     비교용으로 '현재 시가총액 상위 150'(미래 정보 포함)도 계산한다.
진입: t+1 시가. 관찰: t+1 ~ t+20 (20거래일).
결과 지표:
  hit10  : +10%(고가)가 -10%(저가)보다 먼저 닿음. 같은 날 둘 다 닿으면 실패로 센다.
  stop10 : -10%가 먼저 닿음.
  ret20  : t+20 종가 / 진입가 - 1 - 왕복 비용 0.3%(가정).
  orig10 : t 종가 대비 t+1~t+20 최고 고가 +10% 이상(원 분석 방식 재현용).
기준선: 같은 날 대상 150종목 전체를 같은 방식으로 t+1 시가 진입했을 때의 평균.
가격 단절: 일간 종가 변화 31% 초과 또는 거래일 간격 10일 초과가 t-20~t+20 안에 있으면 그 신호와 기준선 표본에서 뺀다.
집계: 같은 신호일의 신호를 먼저 평균한 뒤 날짜끼리 평균(날짜 가중). 95% 구간은 신호일 단위 부트스트랩 2000회.
기간: 원 분석 구간(신호일 2026-09-21~2026-11-20)=표본 내, 그 이전=표본 외.
한계: 현재 상장 종목만 있어 상장폐지 종목이 빠진다(생존 편향, 성과를 높게 보이게 하는 방향).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(sys.argv[1] if len(sys.argv) > 1 else "lab/out/v2")
IDX = Path(sys.argv[2] if len(sys.argv) > 2 else "kosdaq_ohlc.csv")
W, H, TOP, COST = 20, 20, 150, 0.003
IS_START, IS_END = pd.Timestamp("2026-09-21"), pd.Timestamp("2026-11-20")
rng = np.random.default_rng(0)

px = pd.read_csv(D / "kosdaq_px.csv.gz", dtype={"code": str}, parse_dates=["date"])
px = px[(px["close"] > 0)]
uni = pd.read_csv(D / "universe.csv", dtype={"code": str})
P = {k: px.pivot(index="date", columns="code", values=k).sort_index() for k in ["open", "high", "low", "close", "volume"]}
O, Hh, L, C, V = P["open"], P["high"], P["low"], P["close"], P["volume"].fillna(0)
dates = C.index
print(f"종목 {C.shape[1]}, 거래일 {len(dates)} ({dates[0].date()} ~ {dates[-1].date()})")

# 가격 단절: 종가 31% 초과 변화, 또는 종목의 직전 관측일과 10일 넘게 떨어짐(거래정지 추정)
jump = (C / C.ffill().shift(1) - 1).abs() > 0.31
obs = C.notna()
lastobs = pd.DataFrame(np.where(obs, dates.values[:, None], np.datetime64("NaT")), index=dates, columns=C.columns).ffill().shift(1)
gap = obs & ((pd.DataFrame(dates.values[:, None].repeat(C.shape[1], 1), index=dates, columns=C.columns) - lastobs).apply(lambda s: s.dt.days) > 10)
brk = (jump | gap).astype(float)
brk_win = brk.rolling(W + H + 1, min_periods=1).max().shift(-H)  # t-20 ~ t+20 안의 단절

# 그날 기준 대상: 60일 평균 거래대금 상위 150 (최소 80거래일 기록)
tv = (C * V).rolling(60, min_periods=60).mean()
tv = tv.where(obs.cumsum() >= 80)
rank = tv.rank(axis=1, ascending=False)
inuni = rank <= TOP
top_now = set(uni.assign(m=pd.to_numeric(uni["mcap"], errors="coerce")).nlargest(TOP, "m")["code"])
inuni_now = pd.DataFrame(False, index=dates, columns=C.columns)
inuni_now.loc[:, [c for c in C.columns if c in top_now]] = True
inuni_now &= obs

prev_high = C.rolling(W, min_periods=W).max().shift(1)
vol_avg = V.rolling(W, min_periods=W).mean().shift(1)
brk_ok = C > prev_high
vr = V / vol_avg.where(vol_avg > 0)
breakout_pct = C / prev_high - 1

# 진입 후 결과(t 기준으로 정렬)
entry = O.shift(-1)
entry = entry.where(entry > 0)
up, dn = entry * 1.10, entry * 0.90
hit = pd.DataFrame(np.nan, index=dates, columns=C.columns)
stop = hit.copy()
first_up = pd.DataFrame(np.inf, index=dates, columns=C.columns)
first_dn = first_up.copy()
for k in range(1, H + 1):
    hk, lk = Hh.shift(-k), L.shift(-k)
    first_up = first_up.where(~((hk >= up) & np.isinf(first_up)), k)
    first_dn = first_dn.where(~((lk <= dn) & np.isinf(first_dn)), k)
complete = C.shift(-H).notna() & entry.notna()
hit10 = ((first_up < first_dn) & complete).astype(float).where(complete)
stop10 = ((first_dn <= first_up) & np.isfinite(first_dn) & complete).astype(float).where(complete)
ret20 = (C.shift(-H) / entry - 1 - COST).where(complete)
maxhigh = pd.concat([Hh.shift(-k) for k in range(1, H + 1)]).groupby(level=0).max().reindex(dates)
orig10 = (maxhigh >= C * 1.10).astype(float).where(complete)
valid = complete & (brk_win == 0)

# 지수 국면: 코스닥지수 종가 > EMA20 이고 EMA20이 5거래일 전보다 높음
ix = pd.read_csv(IDX, parse_dates=["date"]).set_index("date")["close"].reindex(dates).ffill()
ema = ix.ewm(span=20, adjust=False).mean()
mkt_up = (ix > ema) & (ema > ema.shift(5))
e20, e60 = C.ewm(span=20, adjust=False).mean(), C.ewm(span=60, adjust=False).mean()
near_high = C >= 0.97 * Hh


def signals(univ, mult, first20=False):
    s = brk_ok & (vr >= mult) & univ & valid
    if first20:
        raw = (brk_ok & (vr >= mult) & univ).astype(float)
        s &= raw.shift(1).rolling(W, min_periods=1).max().fillna(0) == 0
    return s


def summarize(mask, univ, label, period):
    lo, hi = period
    m = mask.loc[lo:hi]
    base = (univ & valid & ~mask).loc[lo:hi]
    rows = m.stack()
    rows = rows[rows]
    if rows.empty:
        return {"조건": label, "신호": 0}
    idx = rows.index
    df = pd.DataFrame({"date": idx.get_level_values(0),
                       "hit10": hit10.stack().reindex(idx).values, "stop10": stop10.stack().reindex(idx).values,
                       "ret20": ret20.stack().reindex(idx).values, "orig10": orig10.stack().reindex(idx).values})
    by = df.groupby("date").mean()
    bl = pd.DataFrame({k: v.where(base).loc[lo:hi].mean(axis=1) for k, v in
                       [("hit10", hit10), ("stop10", stop10), ("ret20", ret20), ("orig10", orig10)]}).reindex(by.index)
    ex = by - bl
    boots = [ex.iloc[rng.integers(0, len(ex), len(ex))].mean() for _ in range(2000)]
    bq = pd.DataFrame(boots).quantile([0.025, 0.975])
    f = lambda x: f"{x * 100:.1f}"
    return {"조건": label, "신호": len(df), "신호일": len(by),
            "hit10%": f(by.hit10.mean()), "기준hit10%": f(bl.hit10.mean()),
            "stop10%": f(by.stop10.mean()), "기준stop10%": f(bl.stop10.mean()),
            "ret20%": f(by.ret20.mean()), "기준ret20%": f(bl.ret20.mean()),
            "초과ret20%": f(ex.ret20.mean()), "초과ret20 95%": f"[{f(bq.ret20.iloc[0])}, {f(bq.ret20.iloc[1])}]",
            "초과hit10 95%": f"[{f(bq.hit10.iloc[0])}, {f(bq.hit10.iloc[1])}]",
            "orig10%(단순)": f(df.orig10.mean())}


def table(rows, title):
    print(f"\n## {title}")
    print(pd.DataFrame(rows).to_string(index=False))


first_sig = dates[(tv.notna().sum(axis=1) >= TOP).values.argmax()]
oos = (first_sig, IS_START - pd.Timedelta(days=1))
ins = (IS_START, IS_END)
print(f"표본 외 신호일 {oos[0].date()} ~ {oos[1].date()}, 표본 내 {ins[0].date()} ~ {ins[1].date()}")

base15 = signals(inuni, 1.5)
v2 = signals(inuni, 3.0, first20=True)
v3 = signals(inuni, 3.0)
for period, name in [(oos, "표본 외"), (ins, "표본 내")]:
    table([summarize(base15, inuni, "기본(1.5배)", period),
           summarize(v3, inuni, "3배", period),
           summarize(v2, inuni, "V2(3배+20일 첫 신호)", period),
           summarize(v2 & mkt_up.values[:, None], inuni, "V2+지수EMA20 상승", period),
           summarize(v2 & ~mkt_up.values[:, None], inuni, "V2+지수EMA20 비상승", period),
           summarize(v2 & (e20 > e60), inuni, "V2+EMA20>EMA60", period),
           summarize(v2 & near_high, inuni, "V2+종가>=고가97%", period)],
          f"{name} · 그날 기준 거래대금 상위 150")

table([summarize(signals(inuni_now, 1.5), inuni_now, "기본(1.5배)", oos), summarize(signals(inuni_now, 3.0, True), inuni_now, "V2", oos)],
      "표본 외 · 현재 시가총액 상위 150(미래 정보 포함, 비교용)")

# 연도별 V2 (표본 외)
rows = []
for y in sorted({d.year for d in dates if oos[0] <= d <= oos[1]}):
    a, b = max(oos[0], pd.Timestamp(f"{y}-01-01")), min(oos[1], pd.Timestamp(f"{y}-12-31"))
    for lab_, msk in [("기본", base15), ("V2", v2)]:
        r = summarize(msk, inuni, f"{y} {lab_}", (a, b))
        rows.append(r)
table(rows, "연도별(표본 외 구간)")

# 거래량 배율 구간(표본 외, 기본 신호 안에서)
rows = []
for lo_, hi_ in [(1.5, 2), (2, 3), (3, 5), (5, 1e9)]:
    rows.append(summarize(base15 & (vr >= lo_) & (vr < hi_), inuni, f"거래량 {lo_}~{hi_ if hi_ < 1e9 else ''}배", oos))
for lo_, hi_ in [(0, .01), (.01, .03), (.03, .05), (.05, 9)]:
    rows.append(summarize(base15 & (breakout_pct >= lo_) & (breakout_pct < hi_), inuni, f"돌파폭 {lo_*100:.0f}~{hi_*100 if hi_ < 9 else '':}%", oos))
table(rows, "표본 외 · 기본 신호의 거래량·돌파폭 구간")
