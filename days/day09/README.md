# Day09 · Pandas와 SQL이 같은 답을 내는가 (합성 대체본)

## 오늘 만든 것
- sql/day09_queries.sql — 분석 DB 설계도(표 3 · 뷰 2)
- days/day09/tools/build_db.py — 설계도로 db/health.duckdb 를 짓고 요약표를 CSV·Parquet으로 내보냄
- tests/test_cross_check.py — Pandas vs SQL 교차검증 테스트
- sql/day09/speedrun.sql — SQL 스피드런 10제 내 답

## 다시 만들기
~~~
uv run python days/day09/tools/make_sql_data.py
uv run python days/day09/tools/build_db.py
uv run pytest -q tests/test_cross_check.py
~~~

## 막힌 점과 해결 / 내일 확인할 것
- (여기에 적기)
