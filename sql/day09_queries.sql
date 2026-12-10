-- day09_queries.sql — 지역 의료자원 분석 DB(db/health.duckdb)를 만드는 SQL (Day09, 수업용 · 합성 대체본)
-- 실행: uv run python days/day09/tools/build_db.py  (과정 폴더에서)
-- 같은 계산을 Pandas로 한 결과와 같은지는 tests/test_cross_check.py 가 확인한다.

CREATE OR REPLACE TABLE hospitals AS
SELECT * FROM read_csv('data/synthetic/day09_hospitals_synth.csv',
  types = {'종별코드': 'VARCHAR', '시도코드': 'VARCHAR', '시군구코드': 'VARCHAR', '우편번호': 'VARCHAR', '개설일자': 'VARCHAR'});

CREATE OR REPLACE TABLE population AS
SELECT * FROM read_csv('data/synthetic/day09_population_synth.csv');

CREATE OR REPLACE TABLE kinds AS
SELECT * FROM read_csv('data/synthetic/day09_kind_codes.csv', types = {'종별코드': 'VARCHAR'});

-- 분자: 시군구별 기관 수 · 의사 수 · 병원급 이상 수
CREATE OR REPLACE VIEW v_sgg_counts AS
SELECT 시도코드명, 시군구코드, 시군구코드명,
       COUNT(*) AS 기관수,
       SUM(총의사수)::BIGINT AS 의사수,
       COUNT(*) FILTER (WHERE 종별코드명 IN ('상급종합병원', '종합병원', '병원')) AS 병원급이상
FROM hospitals
GROUP BY 시도코드명, 시군구코드, 시군구코드명;

-- 요약: 최신 기준월 인구와 1:1 로 붙여 10만 명당 값과 전국 순위
CREATE OR REPLACE VIEW v_region_summary AS
WITH pop_now AS (
  SELECT 시도, 시군구명, 인구 FROM population WHERE 기준월 = (SELECT MAX(기준월) FROM population)
)
SELECT c.시도코드명 AS 시도, c.시군구코드명 AS 시군구, c.시군구코드, c.기관수, c.의사수, c.병원급이상, p.인구,
       ROUND(c.기관수 * 100000.0 / p.인구, 1) AS 기관_10만명당,
       ROUND(c.의사수 * 100000.0 / p.인구, 1) AS 의사_10만명당,
       RANK() OVER (ORDER BY ROUND(c.기관수 * 100000.0 / p.인구, 1) DESC) AS 전국순위
FROM v_sgg_counts c
JOIN pop_now p ON c.시도코드명 = p.시도 AND c.시군구코드명 = p.시군구명
ORDER BY 전국순위, c.시군구코드;
