"""네이버 금융 업종 분류: {종목코드: 업종명}.

네이버 증권 모바일 API의 업종 목록(/api/stocks/industry)에서 업종 번호를 읽고,
업종별 종목 목록(/api/stocks/industry/<번호>)을 쪽마다 읽어 종목 코드를 모은다.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
API = "https://m.stock.naver.com/api/stocks/industry"
PAGE = 100


def _get(url: str, tries: int = 3) -> dict:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))
    raise RuntimeError("unreachable")


def sector_map() -> dict[str, str]:
    groups = _get(f"{API}?page=1&pageSize={PAGE}").get("groups") or []
    if len(groups) < 30:
        raise RuntimeError(f"업종 목록이 {len(groups)}개뿐(응답 형식 변경 가능)")

    def one(g):
        codes, page = [], 1
        while page <= 20:
            rows = _get(f"{API}/{g['no']}?page={page}&pageSize={PAGE}").get("stocks") or []
            codes += [s["itemCode"] for s in rows if s.get("itemCode")]
            if len(rows) < PAGE:
                break
            page += 1
        return g["name"], codes

    out: dict[str, str] = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for name, codes in ex.map(one, groups):
            if name == "기타":  # 분류 없는 묶음(ETF·ETN 등 포함)은 업종으로 쓰지 않는다
                continue
            for c in codes:
                out.setdefault(c, name)
    if len(out) < 1000:
        raise RuntimeError(f"업종에 묶인 종목이 {len(out)}개뿐")
    return out


if __name__ == "__main__":
    from collections import Counter
    t = time.time()
    m = sector_map()
    cnt = Counter(m.values())
    print(f"업종 {len(cnt)}개, 종목 {len(m)}개, {time.time() - t:.0f}초")
    for k in ["005930", "000660", "247540", "035720", "263750"]:
        print(k, m.get(k))
    print(cnt.most_common(10))
