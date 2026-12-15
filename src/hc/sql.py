"""SQL 파일을 DuckDB로 실행하고 결과를 표로 출력한다.

실행:  uv run python -m hc.sql sql/day11_hosp.sql
       uv run python -m hc.sql sql/파일.sql --db db/hc.duckdb   # DB 파일에 연결
파일 안의 상대 경로(data/...)는 저장소 루트 기준이므로 루트에서 실행한다.
"""

import argparse
import sys
from pathlib import Path

import duckdb


def run(sql_path: str, db: str = ":memory:") -> None:
    sql = Path(sql_path).read_text(encoding="utf-8")
    with duckdb.connect(db) as con:
        rel = con.sql(sql)  # 여러 문장이면 마지막 문장의 결과가 돌아온다
        if rel is not None:
            rel.show(max_rows=100, max_width=200)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 터미널 한글 깨짐 방지
    p = argparse.ArgumentParser(description="SQL 파일을 DuckDB로 실행")
    p.add_argument("sql_file")
    p.add_argument("--db", default=":memory:", help="DuckDB 파일 경로 (기본: 메모리)")
    args = p.parse_args()
    run(args.sql_file, args.db)


if __name__ == "__main__":
    main()
