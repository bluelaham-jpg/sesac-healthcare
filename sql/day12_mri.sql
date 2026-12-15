-- 장비 표와 기관 표를 '암호화요양기호'로 이어 붙여(JOIN) 시도별 MRI·CT 대수를 센다
WITH h AS (SELECT * FROM read_csv('data/interim/hira/2026Q3/hospitals.csv')),
     e AS (SELECT * FROM read_csv('data/interim/hira/2026Q3/equipment.csv'))
SELECT h.시도코드명                                         AS 시도,
       sum(e.장비대수) FILTER (WHERE e.장비코드명 = 'MRI')   AS MRI,
       sum(e.장비대수) FILTER (WHERE e.장비코드명 = 'CT')    AS CT,
       count(DISTINCT h.암호화요양기호) FILTER (WHERE e.장비코드명 = 'MRI') AS MRI_보유기관
FROM e JOIN h ON e.암호화요양기호 = h.암호화요양기호
GROUP BY 시도
ORDER BY MRI DESC;