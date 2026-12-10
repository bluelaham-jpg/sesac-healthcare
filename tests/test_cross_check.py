"""Pandas vs SQL 교차검증 테스트 (Day09, 수업용 · 합성 대체본)

SQL 쪽은 sql/day09_queries.sql 을 메모리 DB에 실행해 만든다(DB 파일이 없어도 돌아감).
Pandas 쪽은 같은 CSV를 Pandas로 읽어 같은 계산을 한다. 둘이 다르면 어느 한쪽이 틀린 것이다.
실행: uv run pytest -q tests/test_cross_check.py
"""
import os
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SYN = ROOT / "data" / "synthetic"
CODE_COLS = {"종별코드": str, "시도코드": str, "시군구코드": str, "우편번호": str, "개설일자": str}
HOSPITAL_KINDS = ["상급종합병원", "종합병원", "병원"]


@pytest.fixture(scope="module")
def con():
    """SQL 파일을 메모리 DB에 실행한 연결(테스트 파일 하나에 한 번만 만든다)."""
    here = os.getcwd()
    os.chdir(ROOT)                                   # SQL 파일 안의 경로가 과정 폴더 기준이라
    try:
        c = duckdb.connect()
        c.execute((ROOT / "sql" / "day09_queries.sql").read_text(encoding="utf-8"))
        c.execute("CREATE TABLE region_summary AS SELECT * FROM v_region_summary")   # 경로가 필요한 계산을 여기서 끝냄
    finally:
        os.chdir(here)
    yield c
    c.close()


@pytest.fixture(scope="module")
def hosp():
    return pd.read_csv(SYN / "day09_hospitals_synth.csv", dtype=CODE_COLS)


@pytest.fixture(scope="module")
def pop():
    return pd.read_csv(SYN / "day09_population_synth.csv")


def one(con, sql, params=None):
    """SQL 결과의 첫 칸 하나."""
    return con.execute(sql, params or []).fetchall()[0][0]


def pandas_sgg(hosp):
    w = hosp.assign(병원급=hosp["종별코드명"].isin(HOSPITAL_KINDS))
    s = w.groupby(["시도코드명", "시군구코드", "시군구코드명"], as_index=False).agg(
        기관수=("요양기호", "size"), 의사수=("총의사수", "sum"), 병원급이상=("병원급", "sum"))
    s["의사수"] = s["의사수"].astype(int)
    return s


def pandas_summary(hosp, pop):
    p1 = pop[pop["기준월"] == pop["기준월"].max()]
    m = pandas_sgg(hosp).merge(p1, left_on=["시도코드명", "시군구코드명"], right_on=["시도", "시군구명"], validate="one_to_one")
    m["시군구"] = m["시군구코드명"]
    m["기관_10만명당"] = (m["기관수"] * 100000 / m["인구"]).round(1)
    m["의사_10만명당"] = (m["의사수"] * 100000 / m["인구"]).round(1)
    m["전국순위"] = m["기관_10만명당"].rank(ascending=False, method="min").astype(int)
    cols = ["시도", "시군구", "시군구코드", "기관수", "의사수", "병원급이상", "인구", "기관_10만명당", "의사_10만명당", "전국순위"]
    return m[cols].sort_values(["전국순위", "시군구코드"]).reset_index(drop=True)


def test_row_count(con, hosp):
    assert one(con, "SELECT COUNT(*) FROM hospitals") == len(hosp) == 30000


def test_code_keeps_leading_zero(con, hosp):
    assert one(con, "SELECT COUNT(*) FROM hospitals WHERE 종별코드 = '01'") == int((hosp["종별코드"] == "01").sum()) > 0


def test_null_is_not_zero(con, hosp):
    assert one(con, "SELECT COUNT(총의사수) FROM hospitals") == int(hosp["총의사수"].count())
    assert one(con, "SELECT ROUND(AVG(총의사수), 3) FROM hospitals") == round(hosp["총의사수"].mean(), 3)


@pytest.mark.parametrize("sido", ["서울", "경기", "세종"])
def test_sido_count(con, hosp, sido):
    assert one(con, "SELECT COUNT(*) FROM hospitals WHERE 시도코드명 = ?", [sido]) == int((hosp["시도코드명"] == sido).sum())


def test_sgg_counts_table(con, hosp):
    sql = con.execute("SELECT * FROM v_sgg_counts ORDER BY 시도코드명, 시군구코드").df()
    pd.testing.assert_frame_equal(pandas_sgg(hosp), sql, check_dtype=False)


def test_unmatched_kind_code(con, hosp):
    kinds = pd.read_csv(SYN / "day09_kind_codes.csv", dtype={"종별코드": str})
    by_pd = sorted(set(hosp["종별코드"]) - set(kinds["종별코드"]))
    by_sql = [r[0] for r in con.execute("SELECT DISTINCT h.종별코드 FROM hospitals h LEFT JOIN kinds k USING (종별코드) WHERE k.종별코드 IS NULL ORDER BY 1").fetchall()]
    assert by_pd == by_sql == ["72"]


def test_population_key_unique_after_filter(con, pop):
    p1 = pop[pop["기준월"] == pop["기준월"].max()]
    assert int(p1.duplicated(["시도", "시군구명"]).sum()) == 0
    assert one(con, "SELECT COUNT(*) FROM region_summary") == len(p1) == 229


def test_region_summary_equal(con, hosp, pop):
    sql = con.execute("SELECT * FROM region_summary").df()
    pd.testing.assert_frame_equal(pandas_summary(hosp, pop), sql, check_dtype=False)
