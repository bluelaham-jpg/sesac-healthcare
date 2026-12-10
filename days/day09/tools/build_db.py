"""build_db.py — sql/day09_queries.sql 을 실행해 db/health.duckdb 를 짓는다 (Day09, 수업용)

실행: uv run python days/day09/tools/build_db.py   (과정 폴더에서)
결과: db/health.duckdb(표 3 · 뷰 2) · reports/tables/day09_region_summary_db.csv · data/processed/day09_region_summary.parquet
"""
import hashlib
from pathlib import Path

import duckdb

DB = Path("db/health.duckdb")
SQL = Path("sql/day09_queries.sql")
CSV_OUT = Path("reports/tables/day09_region_summary_db.csv")
PARQUET_OUT = Path("data/processed/day09_region_summary.parquet")


def main():
    DB.parent.mkdir(parents=True, exist_ok=True)
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    PARQUET_OUT.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DB)) as con:                       # 파일 DB 열기(없으면 새로 만듦) · with = 끝나면 자동으로 닫기
        con.execute(SQL.read_text(encoding="utf-8"))           # SQL 파일 전체를 한 번에 실행
        for name, kind in con.execute("SELECT table_name, table_type FROM information_schema.tables ORDER BY table_type, table_name").fetchall():
            n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchall()[0][0]
            print(f"  {'표' if kind == 'BASE TABLE' else '뷰'} {name:<17} {n:>6}행")
        con.execute(f"COPY (SELECT * FROM v_region_summary) TO '{CSV_OUT.as_posix()}' (HEADER, DELIMITER ',')")
        con.execute(f"COPY (SELECT * FROM v_region_summary) TO '{PARQUET_OUT.as_posix()}' (FORMAT parquet)")
        back = con.execute(f"SELECT COUNT(*) FROM '{PARQUET_OUT.as_posix()}'").fetchall()[0][0]   # 내보낸 파일을 다시 읽어 행 수 확인
    print(f"DB: {DB.as_posix()} · CSV 지문 {hashlib.sha256(CSV_OUT.read_bytes()).hexdigest()[:12]} · Parquet {back}행")


if __name__ == "__main__":
    main()
