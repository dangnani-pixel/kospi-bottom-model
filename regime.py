"""코스피 추세 국면(상승·횡보·하락): HMA200 기울기 + 외국인 수급 규칙.

규칙(그날 장 마감 시점에 알 수 있던 값만 사용):
  - HMA200 기울기 = HMA200(오늘) / HMA200(20거래일 전) − 1
      +1% 초과: 위,  −1% 미만: 아래,  그 사이: 평평
  - 외국인 수급 = 코스피 외국인 순매수 최근 20거래일 합계
      0보다 크면 순매수, 작으면 순매도
  - 상승: 기울기 위 + 외국인 순매수
    하락: 기울기 아래 + 외국인 순매도
    횡보: 그 밖(엇갈리거나 기울기가 평평)
HMA(n) = WMA(2·WMA(n/2) − WMA(n), √n). 사이트 차트의 HMA와 같은 식이다.

입력: signals_daily.csv(코스피 종가), foreign_flow.csv(외국인 순매수, 억원)
결과: regime.csv, regime_meta.json (사이트 전용, 커밋하지 않음)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
HMA_N, SLOPE_D, SLOPE_BAND, FLOW_D = 200, 20, 1.0, 20
NAMES = {"down": "하락", "side": "횡보", "up": "상승"}


def wma(v: np.ndarray, n: int) -> np.ndarray:
    """가중이동평균(최근 값 가중치 n). 앞쪽 n−1개는 비움."""
    out = np.full(len(v), np.nan)
    if len(v) >= n:
        w = np.arange(1, n + 1, dtype=float)
        out[n - 1:] = np.convolve(v, w[::-1], mode="valid") / w.sum()  # 창의 가장 최근 값에 가중치 n
    return out


def hma(v: np.ndarray, n: int) -> np.ndarray:
    d = 2 * wma(v, max(1, n // 2)) - wma(v, n)
    out = np.full(len(v), np.nan)
    idx = np.where(~np.isnan(d))[0]
    if len(idx):
        out[idx] = wma(d[idx], max(1, int(np.sqrt(n))))
    return out


def build() -> pd.DataFrame:
    s = pd.read_csv(OUT / "signals_daily.csv", parse_dates=["date"]).set_index("date").sort_index()
    c = s["kospi"].dropna()
    df = pd.DataFrame({"close": c})
    df["hma200"] = hma(c.to_numpy(dtype=float), HMA_N)
    df["slope20_pct"] = (df["hma200"] / df["hma200"].shift(SLOPE_D) - 1) * 100
    ff = OUT / "foreign_flow.csv"
    if ff.exists():
        f = pd.read_csv(ff, parse_dates=["date"]).set_index("date")["foreign_net_eok"]
        df["foreign20_eok"] = f.reindex(df.index).rolling(FLOW_D, min_periods=FLOW_D).sum()
    else:
        df["foreign20_eok"] = np.nan
    slope_dir = np.where(df["slope20_pct"] > SLOPE_BAND, 1, np.where(df["slope20_pct"] < -SLOPE_BAND, -1, 0))
    flow_dir = np.sign(df["foreign20_eok"].fillna(0))
    state = np.where((slope_dir == 1) & (flow_dir > 0), "up",
                     np.where((slope_dir == -1) & (flow_dir < 0), "down", "side"))
    valid = df["slope20_pct"].notna() & df["foreign20_eok"].notna()
    df["state"] = np.where(valid, state, "")
    return df


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    df = build()
    v = df[df["state"] != ""]
    if v.empty:
        print("추세 국면: 외국인 순매수 자료(foreign_flow.csv)가 없어 계산하지 못함")
        return 1
    out = v[["state", "hma200", "slope20_pct", "foreign20_eok"]].copy()
    out["hma200"] = out["hma200"].round(2)
    out["slope20_pct"] = out["slope20_pct"].round(2)
    out["foreign20_eok"] = out["foreign20_eok"].round(0)
    out.index.name = "date"
    out.to_csv(OUT / "regime.csv", date_format="%Y-%m-%d")

    # 참고 통계(사후 기술 통계, 성과 주장 아님): 국면별 비중·지속일수·다음 20거래일 수익률
    fwd = ((np.log(df["close"]).shift(-20) - np.log(df["close"])) * 100).reindex(v.index)
    run_id = (v["state"] != v["state"].shift()).cumsum()
    stats = []
    for k in ["down", "side", "up"]:
        sel = v["state"] == k
        f = fwd[sel].dropna()
        stats.append({
            "key": k, "name": NAMES[k],
            "share_pct": round(float(sel.mean() * 100), 1),
            "avg_run_days": round(float(run_id[sel].value_counts().mean()), 1) if sel.any() else None,
            "fwd20_median_pct": round(float(f.median()), 2) if len(f) else None,
            "fwd20_up_ratio": round(float((f > 0).mean()), 2) if len(f) else None,
        })
    last = out.iloc[-1]
    since = run_id[run_id == run_id.iloc[-1]].index[0]
    meta = {
        "rule": f"상승: HMA{HMA_N} {SLOPE_D}일 변화율 > +{SLOPE_BAND:g}% 이고 외국인 {FLOW_D}일 순매수 합 > 0 · "
                f"하락: 변화율 < −{SLOPE_BAND:g}% 이고 순매수 합 < 0 · 횡보: 그 밖",
        "from": v.index[0].strftime("%Y-%m-%d"), "to": v.index[-1].strftime("%Y-%m-%d"),
        "states": stats,
        "latest": {"date": out.index[-1].strftime("%Y-%m-%d"), "state": NAMES[last["state"]],
                   "since": since.strftime("%Y-%m-%d"),
                   "slope20_pct": float(last["slope20_pct"]), "foreign20_eok": float(last["foreign20_eok"])},
        "time_kst": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
        "note": "규칙 기반 분류. 지난 추세와 수급을 나타낼 뿐 앞으로의 방향을 예측하지 않음. 참고용이며 투자 자문이 아님",
    }
    (OUT / "regime_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"추세 국면: {meta['from']} ~ {meta['to']}")
    for x in stats:
        print(f"  {x['name']}: 비중 {x['share_pct']}%, 평균 {x['avg_run_days']}일 지속, "
              f"다음 20일 수익률 중앙값 {x['fwd20_median_pct']}% (오른 비율 {x['fwd20_up_ratio']})")
    L = meta["latest"]
    print(f"  최근 {L['date']}: {L['state']} ({L['since']}부터) · HMA200 20일 변화 {L['slope20_pct']}% · "
          f"외국인 20일 순매수 {L['foreign20_eok']:,.0f}억원")
    return 0


if __name__ == "__main__":
    sys.exit(main())
