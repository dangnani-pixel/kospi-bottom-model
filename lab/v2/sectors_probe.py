"""네이버 금융 업종 분류: {종목코드: 업종명}.

업종 목록(sise_group.naver?type=upjong)에서 업종 번호를 읽고, 업종별 상세 페이지에서 소속 종목 코드를 읽는다.
"""
from __future__ import annotations

import concurrent.futures as cf
import html
import re
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
BASE = "https://finance.naver.com/sise/"


def _get(url: str, tries: int = 3) -> str:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode("euc-kr", errors="ignore")
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))
    raise RuntimeError("unreachable")


def sector_map() -> dict[str, str]:
    page = _get(BASE + "sise_group.naver?type=upjong")
    groups = re.findall(r'sise_group_detail\.naver\?type=upjong&(?:amp;)?no=(\d+)"[^>]*>([^<]+)</a>', page)
    groups = list(dict.fromkeys((no, html.unescape(name).strip()) for no, name in groups))
    if len(groups) < 30:
        raise RuntimeError(f"업종 목록이 {len(groups)}개뿐(응답 형식 변경 가능)")

    def one(g):
        no, name = g
        detail = _get(BASE + f"sise_group_detail.naver?type=upjong&no={no}")
        return name, set(re.findall(r'/item/main\.naver\?code=(\d{6})', detail))

    out: dict[str, str] = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for name, codes in ex.map(one, groups):
            for c in codes:
                out.setdefault(c, name)
    if len(out) < 1000:
        raise RuntimeError(f"업종에 묶인 종목이 {len(out)}개뿐")
    return out


if __name__ == "__main__":
    m = sector_map()
    from collections import Counter
    cnt = Counter(m.values())
    print(f"업종 {len(cnt)}개, 종목 {len(m)}개")
    for k in ["005930", "000660", "247540", "035720", "263750"]:
        print(k, m.get(k))
    print(cnt.most_common(10))
