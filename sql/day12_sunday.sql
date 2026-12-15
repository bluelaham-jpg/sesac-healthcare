-- 일요일 진료 기관 수: 느슨한 규칙(여는 시각만 봄) vs 엄격한 규칙(여는 < 닫는 ≤ 2400) · 전국과 서울
WITH d AS (SELECT * FROM read_csv('data/interim/hira/2026Q3/detail.csv')),
     h AS (SELECT * FROM read_csv('data/interim/hira/2026Q3/hospitals.csv'))
SELECT
  count(*) FILTER (WHERE d.진료시작시간_일요일 > 0)                                  AS 느슨한_전국,
  count(*) FILTER (WHERE d.진료시작시간_일요일 > 0
                     AND d.진료종료시간_일요일 > d.진료시작시간_일요일
                     AND d.진료종료시간_일요일 <= 2400)                             AS 엄격한_전국,
  count(*) FILTER (WHERE h.시도코드명 = '서울' AND d.진료시작시간_일요일 > 0
                     AND d.진료종료시간_일요일 > d.진료시작시간_일요일
                     AND d.진료종료시간_일요일 <= 2400)                             AS 엄격한_서울
FROM d LEFT JOIN h ON d.암호화요양기호 = h.암호화요양기호;