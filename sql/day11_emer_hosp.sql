-- 종합병원이면서 응급실도 운영하는 병원이 있는 구: 구별 병원 수와 병원 이름
-- 실행: uv run python -m hc.sql sql/day11_emer_hosp.sql
WITH h AS (
  SELECT unnest(TbHospitalInfo.row, recursive := true)
  FROM read_json_auto('data/raw/seoul/TbHospitalInfo/*/page_*.json')
)
SELECT split_part(DUTYADDR, ' ', 2)                  AS 구,
       count(*)                                      AS 응급실_종합병원,
       string_agg(DUTYNAME, ', ' ORDER BY DUTYNAME)  AS 병원명
FROM h
WHERE DUTYDIVNAM = '종합병원'
  AND DUTYERYN = '1'          -- 1 = 응급실 운영, 2 = 미운영
GROUP BY 구
ORDER BY 응급실_종합병원 DESC, 구;
