"""코스피 추세 국면(HMM 3국면: 하락·횡보·상승) 확률 계산.

signals_daily.csv(코스피·신용 스프레드·원/달러·미국 2년물·연준 기준금리)를 읽어
3국면 가우시안 HMM을 학습하고, 날마다 '그날까지의 데이터만으로 본' 국면 확률(필터 확률)을 낸다.

입력 변수(모두 그날 장 마감 시점에 알 수 있던 값):
  - 코스피 20일 로그수익률(%)
  - 코스피 60일 로그수익률(%)
  - 신용 스프레드 20일 변화
  - 원/달러 20일 변화(%)
  - 금리 63일 변화: 연준 실효 기준금리(fed_funds 열)가 충분히 쌓여 있으면 그것, 없으면 미국 2년물(ust2y)

국면 이름은 학습된 국면의 평균 20일 수익률 순서로 붙인다: 하락 / 횡보 / 상승.
지난 수익률로 지금의 추세를 분류하는 것이라 전환은 늦게 잡히며, 앞으로의 방향을 예측하지 않는다.
주의: 모델 계수(평균·공분산·전환 확률)는 전체 기간으로 학습한다. 국면 확률 자체는 그날까지의
데이터만 쓰지만(미래 데이터 미사용), 계수에는 나중 기간의 정보가 들어 있다.

결과: regime.csv (date, p_down, p_side, p_up: %), regime_meta.json (사이트 전용, 커밋하지 않음)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM
from scipy.special import logsumexp

OUT = Path(__file__).resolve().parent
N_STATES = 3
SEEDS = 10
START = "2004-03-01"  # 원/달러(2003-12부터) 20일 변화가 생긴 뒤
NAMES = ["하락", "횡보", "상승"]


def features(s: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    df = pd.DataFrame(index=s.index)
    lc = np.log(s["kospi"])
    df["r20"] = lc.diff(20) * 100
    df["r60"] = lc.diff(60) * 100
    df["ret"] = lc.diff() * 100  # 통계 표시용(모델 입력 아님)
    df["lvol"] = np.log(df["ret"].rolling(20).std() * np.sqrt(252))  # 통계 표시용
    df["cs_chg"] = s["credit_spread"].ffill().diff(20)
    df["fx_chg"] = np.log(s["usdkrw"].ffill()).diff(20) * 100
    use_fed = "fed_funds" in s.columns and s["fed_funds"].notna().sum() > 1000
    rate = s["fed_funds"] if use_fed else s["ust2y"]
    df["rate_chg"] = rate.ffill().diff(63)
    df = df.replace([np.inf, -np.inf], np.nan).dropna()
    return df[df.index >= START], ("연준 실효 기준금리(FRED DFF)" if use_fed else "미국 2년물(FRED DGS2, 연준 금리 대용)")


def fit(Z: np.ndarray) -> GaussianHMM:
    best = None
    for seed in range(SEEDS):
        m = GaussianHMM(N_STATES, covariance_type="full", n_iter=300, random_state=seed, min_covar=1e-4)
        try:
            m.fit(Z)
            sc = m.score(Z)
        except Exception:  # noqa: BLE001
            continue
        if np.isfinite(sc) and (best is None or sc > best[0]):
            best = (sc, m)
    if best is None:
        raise RuntimeError("HMM 학습 실패")
    return best[1]


def filtered(m: GaussianHMM, Z: np.ndarray) -> np.ndarray:
    """전방 필터: P(국면_t | 관측_1..t). 뒷날 데이터를 쓰지 않는다."""
    ll = m._compute_log_likelihood(Z)
    la = np.log(m.transmat_ + 1e-300)
    a = np.log(m.startprob_ + 1e-300) + ll[0]
    a -= logsumexp(a)
    out = np.empty_like(ll)
    out[0] = a
    for t in range(1, len(Z)):
        a = logsumexp(a[:, None] + la, axis=0) + ll[t]
        a -= logsumexp(a)
        out[t] = a
    return np.exp(out)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    s = pd.read_csv(OUT / "signals_daily.csv", parse_dates=["date"]).set_index("date").sort_index()
    df, rate_name = features(s)
    cols = ["r20", "r60", "cs_chg", "fx_chg", "rate_chg"]
    X = df[cols].to_numpy()
    mu, sd = X.mean(0), X.std(0)
    Z = (X - mu) / sd
    m = fit(Z)
    order = np.argsort(m.means_[:, cols.index("r20")])  # 20일 수익률 낮은 순 → 하락, 횡보, 상승
    P = filtered(m, Z)[:, order]
    T = m.transmat_[np.ix_(order, order)]
    st = P.argmax(1)

    out = pd.DataFrame(P * 100, index=df.index, columns=["p_down", "p_side", "p_up"]).round(1)
    out.index.name = "date"
    out.to_csv(OUT / "regime.csv", date_format="%Y-%m-%d")

    states = []
    for j in range(N_STATES):
        sel = st == j
        states.append({
            "name": NAMES[j],
            "share_pct": round(float(sel.mean() * 100), 1),
            "r20_pct": round(float(df["r20"].to_numpy()[sel].mean()), 2) if sel.any() else None,
            "ret_daily_pct": round(float(df["ret"].to_numpy()[sel].mean()), 3) if sel.any() else None,
            "vol_ann_pct": round(float(np.exp(df["lvol"].to_numpy()[sel]).mean()), 1) if sel.any() else None,
            "avg_days": round(float(1 / max(1e-9, 1 - T[j, j])), 1),
        })
    meta = {
        "model": "3국면 가우시안 HMM(전체 공분산), 필터 확률. 국면 이름은 평균 20일 수익률 순",
        "inputs": ["코스피 20일 수익률", "코스피 60일 수익률", "신용 스프레드 20일 변화", "원/달러 20일 변화", f"{rate_name} 63일 변화"],
        "rate": rate_name,
        "from": df.index[0].strftime("%Y-%m-%d"), "to": df.index[-1].strftime("%Y-%m-%d"),
        "states": states,
        "transmat": [[round(float(v), 4) for v in row] for row in T],
        "latest": {"date": df.index[-1].strftime("%Y-%m-%d"), **{k: float(out.iloc[-1][k]) for k in out.columns}},
        "time_kst": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
        "note": "계수는 전체 기간으로 학습. 확률은 그날까지의 데이터만 사용. 참고용이며 투자 자문이 아님",
    }
    (OUT / "regime_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    L = meta["latest"]
    print(f"HMM 추세 국면: {meta['from']} ~ {meta['to']} · 금리 변수 {rate_name}")
    for x in states:
        print(f"  {x['name']}: 비중 {x['share_pct']}%, 20일 수익률 {x['r20_pct']}%, 연율 변동성 {x['vol_ann_pct']}%, 평균 {x['avg_days']}일")
    print(f"  최근 {L['date']}: 하락 {L['p_down']}% · 횡보 {L['p_side']}% · 상승 {L['p_up']}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
