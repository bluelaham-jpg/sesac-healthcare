# sesac-healthcare — 서울헬스데이터랩 수습 분석가 작업 저장소

## 문제
공공 보건의료 데이터는 글자표·코드·기준일·분모가 제각각이다. 그래서 받은 그대로 숫자를 내면 틀린다.
이 저장소는 SeSAC 헬스케어 데이터 과정에서 그 점을 하나씩 확인하는 도구와 실습을 모은다.
다루는 단계는 원자료 받기 → 읽기 → 정제 → 품질 검사 → 집계·시각화 → 서비스다.

## 데이터
- 수업용 **합성(가짜) 데이터**와 **공개 통계**만 쓴다. 실제 환자 정보는 없다.
- 원자료(`data/raw/`)는 저장소에 올리지 않는다. 대신 원자료를 받는 스크립트(`scripts/`)와 지문(SHA-256)을 올린다.

| 출처 | 쓰는 곳 | 메모 |
|---|---|---|
| 건강보험심사평가원 「전국 병의원 및 약국 현황」 | Day08·09·12 | CP949, 시도코드 360000 = 전남광주·전남 |
| 서울 열린데이터광장 실시간 도시·대기 API | Day11 | `.env`에 인증키 (올리지 않음) |
| 질병관리청 감염병포털 감염병 통계 | Day16 | CP949·머리글 없음·잠정 — [데이터 카드](docs/data_cards/kdca_infectious.md) |
| 합성 방문·검진·검사 기록 | Day07·10·13·14 | `data/synthetic/` |

## 실행
[uv](https://docs.astral.sh/uv/)로 환경을 만든다. Python 3.12 이상이 필요하다.

~~~bash
uv sync                          # 의존성 설치
uv run pytest -q                 # 테스트
~~~

| 하고 싶은 일 | 명령 |
|---|---|
| 남의 저장소 인수인계 점검 | `bash days/day05/tools/check_repo.sh 점검할폴더` |
| 활력징후 분류 | `from hc.vitals import ...` (Day07) |
| 시군구 의료자원 요약표 | `from hc.regions import ...` (Day08) |
| SQL 파일 실행(DuckDB) | `uv run python -m hc.sql sql/day11_hosp.sql` |
| 서울 실시간 API → 구별 요약 | `uv run python -m hc.seoul --help` |
| 병의원 현황 정리·서비스용 표 | `uv run python -m hc.hira --sido 서울` |
| 차트 3장(PNG) | `uv run python -m hc.charts` |
| 검사 결과 파일 품질 검사 | `uv run python -m hc.quality 파일.csv` (통과 0 · 실패 1) |
| 동네 병원 찾기 앱 | `uv run streamlit run app/hospital_finder.py` |
| 우리 동네 건강 알리미 앱 | `uv run streamlit run app/health_now.py` |
| 데이터 인사이트 웹앱(Apps Script) | `cd apps_script && clasp push -f` 뒤 편집기에서 `setup` 실행·웹 앱 배포 |

노트북(`notebooks/dayNN_*.ipynb`)은 저장소 루트를 스스로 찾으므로 `notebooks/`에서 열어도 된다.

## 결과
| Day | 주제 | 남긴 것 |
|---|---|---|
| 05 | 인수인계·README | 저장소 점검기 `days/day05/tools/check_repo.sh` |
| 07 | 활력징후 | `src/hc/vitals.py` + 경계값 테스트 |
| 08 | 지역 의료자원 | `src/hc/regions.py`, 인구 10만 명당 의료기관 수 |
| 09 | DuckDB | `sql/day09/`, pandas 교차검증 테스트 |
| 10 | 의료 코드 | `src/hc/codes.py`(KCD 표기·매핑), 데이터 사전 |
| 11 | 공공 API | `src/hc/seoul.py`, `app/health_now*.py` |
| 12 | HIRA 파일·API | `src/hc/hira.py`, `src/hc/charts.py`, `app/hospital_finder.py` |
| 13 | 정제 | `src/hc/clean.py` 규칙 R01~R10, [정제 규칙표](docs/cleaning_rules.md) |
| 14 | 품질 게이트 | `src/hc/quality.py`, `days/day14/tools/gate.sh` |
| 16 | 감염병 통계 | `notebooks/day16_kdca.ipynb`, [데이터 카드](docs/data_cards/kdca_infectious.md) |
| — | 데이터 인사이트 웹앱 | `apps_script/` — 공개 통계 7개 표 대시보드 + Claude Haiku 5.5 인사이트(Google Apps Script) |

날마다 자세한 내용은 `days/dayNN/README.md`에 있다. 만든 파일의 지문은 `docs/data_ledger.tsv`에 기록한다.

~~~
src/hc/     재사용 함수(모듈)        tests/      pytest
notebooks/  날마다 실습 노트북       sql/        DuckDB 쿼리
app/        Streamlit 앱             scripts/    원자료 받기
apps_script/ Apps Script 웹앱(appsscript.json·Code.gs·frontend.html)
days/       날마다 도구·메모         docs/       데이터 카드·사전·규칙표·원장
data/       raw(올리지 않음)·synthetic·interim·processed
~~~

## 한계
- 점검기와 품질 게이트는 형식 오류만 잡는다. 나이 230 같은 불가능한 값과 값은 약속 안이지만 틀린 값은 보낸 쪽 원장과 사람이 대조해야 한다.
- 감염병포털 통계는 잠정이다. 2026년 12월과 최근 주는 덜 찼으므로 같은 기간끼리만 비교한다.
- 공개 통계의 분모(인구)와 지역 경계는 해마다 바뀐다. 전남광주통합특별시가 그 예다.
- 합성 데이터로 낸 숫자는 실제 지역 현황이 아니다.
