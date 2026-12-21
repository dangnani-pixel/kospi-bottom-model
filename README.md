# 코스피 바닥 신호판

공개 시장 데이터로 코스피의 "바닥 조건"이 얼마나 갖춰졌는지 매일 계산하고, 그 결과를 그래프로 보는 저장소입니다.

- `kospi_bottom_model.py`: 데이터를 내려받아 `signals_daily.csv`(일별 판정)와 `report.md`(현재 상태, 과거 하락 구간 성적표)를 만듭니다. `kospi_history.csv`는 Yahoo 접속이 막힐 때 쓰는 지수 이력입니다.
- `index.html`: 같은 폴더의 결과 파일을 자동으로 읽어 보여 주는 페이지입니다.
- `reports.html`, `reports/`: 분석 보고서 목록 페이지입니다. 새 보고서는 PDF(요약본·원본)를 `reports/`에 넣고 `reports/reports.json`에 항목을 하나 추가하면 됩니다. 항목의 `files`에 판마다 `label`, `pdf`, `pages`를 적고, 먼저 보일 판에 `"primary": true`를 붙입니다.
- `practice.html`, `practice.py`: 차트 매매 연습 페이지입니다. KODEX 200·코스닥150·삼성전자·SK하이닉스·미국나스닥100·미국달러선물·미국채10년·금·WTI원유 9개 종목 일봉에서 매수·매도와 지지·저항·추세선을 직접 찍고, 리플레이·규칙 학습·선 긋기 습관 학습으로 분석합니다. 기본 9종목은 60분봉(Yahoo Finance 최근 약 2년, 빠진 15:00~15:30 구간은 네이버 일봉으로 채움)도 볼 수 있고, 이동평균은 EMA와 HMA 중에서 고릅니다. 그날 20일 고점 돌파 + 거래량 1.5배 종목(채권·머니마켓형 제외)도 고를 수 있고, `highs.html`의 종목 차트에서 바로 열 수 있습니다. 일봉은 `practice.py`가 네이버 금융에서 받아 `practice/`에 두며 사이트에만 배포합니다. 매매 기록은 보는 사람의 브라우저에만 저장됩니다.
- `highs.html`, `new_highs.py`, `sectors.py`: 20일 고점 돌파 + 거래량 1.5배 종목 목록입니다. 네이버 업종 분류로 '주도 업종'(최근 20거래일 같은 업종에서 같은 신호가 난 종목 3개 이상)과 '약한 업종'(업종 평균 수익률이 60·120거래일 모두 하위 20%)을 표시하고 체크박스로 거를 수 있습니다. 두 표시는 백테스트로 검증하지 않은 참고용입니다.
- `alloc.html`, `alloc.py`, `rotation.py`: 다자산 배분 전략 페이지입니다. 탭 두 개로 나뉩니다. '위험균형 4자산'은 `alloc.py`가 코스피·SPY·TLT·GLD로 계산하고(`alloc/alloc.json`), '6종목 순환'(`alloc.html#rotation`)은 `rotation.py`가 삼성전자·SK하이닉스·미국나스닥100·미국달러선물·미국채10년선물·WTI원유선물 네이버 일봉으로 계산합니다(`rotation/rotation.json`). 6종목 순환은 PVI·EMA 추세 조건을 만족한 후보 중 EMA20 기울기 상위 2종목에 나눠 담고 종목당 70%까지만 담으며, 종가로 판단해 다음 거래일 시가에 맞춥니다. 세전·세후(ETF 매매차익 15.4% 추정)·1.1배 비교와 KODEX 200 보유 성과를 함께 보여 줍니다. 두 결과 파일은 사이트에만 배포합니다.
- `foreign_flow.py`: KRX 정보데이터시스템(로그인 필요, `KRX_ID`/`KRX_PW`)에서 코스피 외국인 순매수(일별, 억원)를 받아 `foreign_flow.csv`에 쌓습니다.
- `regime.py`: 코스피 추세 국면을 규칙으로 나눕니다. HMA200의 20거래일 변화율이 +1% 초과이고 외국인 20거래일 순매수 합이 0보다 크면 상승, −1% 미만이고 순매도면 하락, 그 밖(엇갈리거나 평평)은 횡보입니다. 그날 장 마감까지 알 수 있던 값만 쓰며, 지난 추세와 수급을 분류할 뿐 앞으로의 방향을 예측하지 않습니다. 결과 `regime.csv`, `regime_meta.json`은 사이트에만 배포하고, `index.html` 차트 설정의 보조지표 '추세 국면'으로 봅니다.
- `.github/workflows/update.yml`: 평일 16:40(KST)에 스크립트를 돌려 결과를 커밋하고 GitHub Pages에 배포합니다.
- `intraday.py`, `.github/workflows/intraday.yml`: 장중(평일 09:00~15:40 KST) 약 5분 간격으로 오늘 지수와 'EMA 60 + 판정' 매매 신호를 잠정 계산해 `live-data` 브랜치의 `live.json`에 올립니다(한 커밋만 유지). 사이트는 이 파일을 직접 읽어 '최근 판정'과 그래프 마지막 점에 표시합니다. 짧은 간격 예약 실행은 GitHub에서 자주 빠져서, 아침에 한 번 시작된 실행이 장 마감까지 안에서 반복합니다. 바닥 판정(6개 항목)은 전 거래일 종가 기준입니다.

## 자동 갱신 켜기 (처음 한 번)

1. 이 저장소를 GitHub에 올립니다.
2. 저장소 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 바꿉니다.
3. **Actions** 탭에서 **Daily update → Run workflow**를 한 번 눌러 바로 배포합니다.

이후에는 평일마다 자동으로 갱신됩니다. GitHub 예약 실행은 몇십 분 늦어질 수 있고, 휴장일에는 새 데이터가 없어 커밋 없이 넘어갑니다. 스크립트가 실패하면 사이트는 이전 데이터를 그대로 보여 주고, 실행 기록이 빨간색으로 표시되며 GitHub에서 알림 메일이 옵니다.

참고: 저장소에 60일 동안 아무 활동이 없으면 GitHub가 예약 실행을 멈춥니다. 매일 데이터 커밋이 생기므로 보통은 해당되지 않지만, 멈췄다면 Actions 탭에서 다시 켜면 됩니다.

## 직접 갱신

```
pip install "pandas<3" numpy pykrx==1.2.9
python kospi_bottom_model.py   # KRX 공식 PBR까지 받으려면 KRX_ID, KRX_PW 환경변수 설정
```

장중(15:40 KST 전)에 실행하면 오늘 값은 종가가 아니라서 빼고 계산합니다.

## 데이터 출처

- 코스피: Yahoo Finance ^KS11(2014-08 이전) + 네이버 금융 KRX 종가(이후)
- 신용: FRED BAA10Y (하이일드 스프레드는 FRED에서 최근 3년치만 제공돼 대체)
- FRED 자료(신용·긴축, 환율 대체)는 그래프 CSV → 브라우저 머리글로 재요청 → 공식 API(저장소 Secrets에 `FRED_API_KEY`를 등록한 경우, 무료 발급: https://fredaccount.stlouisfed.org/apikeys) 순서로 받습니다. 모두 막히면 마지막으로 받아 둔 `fred_cache/`를 쓰고, 마지막 관측이 10일보다 오래되면 해당 항목은 '자료 없음'이 됩니다.
- 외환: Yahoo Finance KRW=X (2003-12부터). 접속이 안 되면 FRED DEXKOUS로 대체
- 긴축: FRED DGS2 (미국 2년물)
- 연준 금리: FRED DFF (연준 실효 기준금리, 일별). 6개 판정 항목에는 쓰지 않고 `signals_daily.csv`의 `fed_funds` 열에 기록만 합니다(시장 국면 분석용). 받지 못한 날은 비어 있고 모델은 그대로 돕니다.
- 변동성: 코스피 20일 실현변동성 (VKOSPI 대체)
- PBR(판정 항목 "PBR 저평가": 최근 약 5년 하위 20% 이하): KRX 정보데이터시스템 공식 코스피 PBR(2000년부터 일별). 로그인이 필요해서 저장소 **Settings → Secrets and variables → Actions**에 `KRX_ID`, `KRX_PW`를 등록해야 받습니다. 그날 공식 값이 아직 없으면 네이버 증권 종목별 시가총액·PBR로 계산한 추정치를 쓰고, 다음 실행 때 공식 값으로 바뀝니다. 기록은 `pbr_history.csv`(source 열: KRX / naver_est)

참고용 분석이며 매수·매도 판단이나 투자 자문이 아닙니다.
