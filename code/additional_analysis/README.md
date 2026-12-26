# 최종 보고서 추가 분석

발표 때 만든 시세 패널과 검토를 마친 사건별 CSV에서 출발한다. 원본 HTML 수집 및 정제는 [기존 분석 과정](../../README.md)을 따른다. 이 폴더의 스크립트는 입력을 읽기 전용으로 열고 결과를 별도 파일에 저장한다.

## 실행

Python 3.10 이상과 NumPy가 필요하다. 저장소 최상위에서 아래 명령을 실행한다. 첫 번째 명령은 NumPy가 이미 설치되어 있으면 생략한다.

```bash
python3 -m pip install numpy
python3 code/additional_analysis/recalculate.py
python3 code/additional_analysis/verify.py
```

추가 분석용 입력 10개를 `data/processed/repro_data/`에 정리했다. 이 폴더까지 함께 내려받으면 위 명령만으로 추가 분석을 실행할 수 있다. 학교 서버 접속이나 개인 PC의 파일 경로는 필요하지 않다. 별도의 입력을 쓰려면 `--input`으로 파일이 있는 폴더를 지정한다. 여러 폴더를 지정하면 먼저 적은 폴더의 동명 파일을 사용한다. 아래는 원래 입력으로 재실행하는 PowerShell 예시다.

```powershell
python code/additional_analysis/recalculate.py --input "$HOME/Downloads" --input ..
python code/additional_analysis/verify.py
```

| 입력 | 용도 |
| --- | --- |
| `krx_20240327.csv`, `krx_20260902.csv` | KRX 두 기준일 종목코드·종목명·시장구분·시가총액만 추출, CP949 |
| `price_panel.npz` | [거래량 분석](../volume_surge_and_price_movement_analysis/build_volume_price_report.py)에서 만든 2,586종목 × 550일 종가·거래량 패널. 기존 HTML의 숫자를 보존한 압축 NumPy 파일 |
| `margin_events.csv` | 분기별 이익률과 20일 수익률 |
| `pharma_sector_margin_price_recovered_windows.csv`, `pharma_sector_margin_gap_review.csv` | 검토한 수익률과 직전 분기 이익률 보완 자료 |
| `pharma_sector_calendar.csv`, `q2_event_audit.csv`, `forecast_events.csv` | 공시 시각, 실적 표 변경일, 발표 전 추정치와 실제 영업이익 |
| `pharma_sector_low_pbr_results.csv` | 종목별 PBR, ROE, 검토 후 수익률 |

두 기준일 KRX 파일 외의 CSV는 UTF-8이다. [업종표](../../data/processed/repro_data/volume_report_sectors.csv)와 [2차 발표 자료](../../docs/presentations/second_presentation_pharma_financials.html)는 저장소에서 자동으로 읽는다. 실행 결과는 Git에 포함하지 않는다. `data/processed/repro_data/manifest.json`에는 각 파일의 크기와 SHA-256, 변환 전 입력의 SHA-256을 기록했다. 원래 입력으로 만든 결과와 이 묶음으로 만든 Q1–Q9 결과가 모두 동일한지 확인했다.

[데이터 묶음 생성 코드](prepare_repro_data.py)는 원래의 `volume_price_lead_lag.html`과 CSV가 있을 때 묶음을 다시 생성할 수 있도록 남겼다. 원본 수집 HTML과 학교 서버의 수집 기록은 포함하지 않는다. 데이터 제공처 또는 수업의 외부 공개 조건을 확인한 후 저장소에 게시한다.

## 결과 확인

[실행 코드](recalculate.py)가 `outputs/additional_analysis/recalculated.json`에 Q1–Q9 결과와 입력별 SHA-256을 기록한다. 수익률과 변동성은 %, 차이는 %p, 상관은 계수, 영업이익 오차는 억 원 단위다. [검증 코드](verify.py)는 보고서 기준값과 59개 항목을 대조한다. 표본 수는 그대로 비교하고 소수는 표시 자릿수에 맞춰 반올림한다. 다른 출력 폴더를 쓰려면 실행할 때 `--output 폴더명`을 붙이고 검증할 때 해당 JSON 경로를 인수로 준다.

| 결과 키 | [시장 분석](market.py) 및 [재무 분석](financial.py)에서 다시 계산한 내용 |
| --- | --- |
| Q1 · 공통 1 | 상위 10·30·50위 잔류, 신규 진입, 순위 이동 중앙값, 제약 시가총액 비중 |
| Q2 · 공통 2 | 41개 업종 누적수익률, 30·45·60일 창의 표준편차, 겹치지 않는 48,828쌍 비교 |
| Q3 · 공통 3 | 60일 이동 상관, 급변일 상위 5·10·15%, 상위 10%에서 업종 쌍별 시장 분산비 보정 |
| Q4 · 공통 4 | 직전 20일 평균의 2·3·5배 급증 후 5·10·20일 수익률과 제외 건수, 전체와 제약 비교 |
| Q5 · 재무 1 | 이익률 수준과 방향의 교차 비교, 동일 표본 20일·60일 수익률 격차 |
| Q6 · 재무 2 | 실적 표 반영 지연, 상회·하회 집단의 중앙값 차이, 안정 허용 폭 변경 |
| Q7 · 재무 3 | 직접 발표 및 정기보고서 포함 표본의 종목별 절대오차 중앙값 순위와 오차 방향 |
| Q8 · 재무 4 | 발표표의 20종목 부채비율과 2026년 2분기 급락일 하위 5·10·15% 변동성 |
| Q9 · 재무 5 | 시작 PBR 1 미만과 0.8 미만의 ROE별 수익률, 종료 PBR 1 이상 도달 건수 |

Q6의 `beat`와 `miss`는 발표 전 10일부터 이후 10일까지 순서대로 저장한다. `gap`은 발표 당일부터 이후 10일까지다. `first_stable`의 null은 0~7일 중 이후 10일까지 허용 폭을 지킨 날이 없다는 뜻이다. 발표 시각 미확인 건은 당일부터, 15시 30분 이후 공시는 다음 관측일부터 계산한다.

## 2025년 7월 공백과 재현 범위

학교 서버에서만 아래 명령으로 원본 날짜 폴더와 수집 기록을 점검할 수 있다.

```bash
python3 code/additional_analysis/check_july_2025.py
```

7월 2~31일 폴더 부재가 확인됐고 누락 원인은 확인되지 않았다. `full`은 7월 1일과 8월 1일을 연결한다. `omit_gap`은 Q2·Q3에서 그 구간의 수익률 하나를, Q4에서 직전 20일부터 측정 종료일까지 공백을 지나는 사건을, Q6에서 전후 10일이 공백을 지나는 사건을 뺀다. 누락 시세를 보간하지 않는다.

Q6은 연결 가능한 95건을 사용한다. 발표 당시 106건의 개별 표본, Q7의 월별 추정치 수정 경로 원자료, Q8 전체 733건의 개별 부채비율은 이 코드에서 재구성하지 않았다. Q4의 양방향 선후관계 검정도 이번 추가 계산 범위에 포함하지 않았다.
