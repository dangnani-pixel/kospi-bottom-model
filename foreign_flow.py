"""코스피 외국인 순매수(일별) 수집 → foreign_flow.csv

KRX 정보데이터시스템(투자자별 거래실적 일별추이, 코스피 시장 전체)을 pykrx로 받는다.
로그인이 필요해 환경변수 KRX_ID / KRX_PW가 있어야 한다(바닥 모델의 PBR과 같은 계정).
처음에는 2000년부터 전부, 그 뒤로는 마지막 기록 10일 전부터만 받아 덮어쓴다.

foreign_flow.csv: date, foreign_net_eok (외국인 순매수, 억원)
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "foreign_flow.csv"
START = "2000-01-04"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if not (os.environ.get("KRX_ID") and os.environ.get("KRX_PW")):
        print("KRX_ID/KRX_PW가 없어 외국인 순매수는 건너뜀")
        return 0
    from pykrx import stock

    old = pd.read_csv(OUT, dtype={"date": str}) if OUT.exists() else pd.DataFrame(columns=["date", "foreign_net_eok"])
    start = (pd.Timestamp(old["date"].max()) - pd.Timedelta(days=10)) if len(old) else pd.Timestamp(START)
    end = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    frames, a = [], start
    while a <= end:  # KRX가 긴 기간을 한 번에 주지 않을 수 있어 1년씩
        b = min(a + pd.Timedelta(days=364), end)
        for attempt in range(3):
            try:
                df = stock.get_market_trading_value_by_date(a.strftime("%Y%m%d"), b.strftime("%Y%m%d"), "KOSPI")
                break
            except Exception as e:  # noqa: BLE001
                print(f"  {a.date()}~{b.date()} 실패({attempt + 1}/3): {e}")
                df = None
                time.sleep(2)
        if df is not None and len(df) and "외국인합계" in df:
            frames.append(df[["외국인합계"]])
        a = b + pd.Timedelta(days=1)
        time.sleep(0.5)
    if not frames:
        raise RuntimeError("KRX에서 외국인 순매수를 하나도 받지 못함 (로그인 실패 또는 응답 형식 변경)")
    df = pd.concat(frames)
    new = pd.DataFrame({
        "date": pd.to_datetime(df.index).strftime("%Y-%m-%d"),
        "foreign_net_eok": (df["외국인합계"].astype(float) / 1e8).round(1).values,
    })
    out = pd.concat([old, new]).drop_duplicates("date", keep="last").sort_values("date")
    out.to_csv(OUT, index=False)
    print(f"외국인 순매수 {len(out)}일치 ({out['date'].iloc[0]} ~ {out['date'].iloc[-1]}), 이번에 받은 날 {len(new)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
