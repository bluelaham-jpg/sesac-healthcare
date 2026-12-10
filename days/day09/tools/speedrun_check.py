"""speedrun_check.py — SQL 스피드런 10제 채점기 (Day09, 수업용)

실행: uv run python days/day09/tools/speedrun_check.py   (과정 폴더에서)
답안지 sql/day09/speedrun.sql 의 '-- Qnn' 아래 SQL을 실행해 첫 칸 값을 정답 지문과 비교한다.
"""
import hashlib
import re
import time
from pathlib import Path

import duckdb

KEY = {"Q01": "891937cb3350", "Q02": "1fcbea3ba312", "Q03": "87e29676d583", "Q04": "b8aed072d294", "Q05": "9ac3f096d594",
       "Q06": "4523540f1504", "Q07": "4fc82b26aecb", "Q08": "4e07408562be", "Q09": "872261620421", "Q10": "f1edfbad07ab"}


def digest(v):
    return hashlib.sha256(str(v).strip().encode("utf-8")).hexdigest()[:12]


def main():
    text = Path("sql/day09/speedrun.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- (Q\d\d).*$", text, flags=re.M)       # '-- Q01 …' 줄을 기준으로 자르기
    answers = {parts[i]: parts[i + 1].strip().rstrip(";") for i in range(1, len(parts) - 1, 2)}
    con = duckdb.connect()
    con.execute(Path("sql/day09_queries.sql").read_text(encoding="utf-8"))
    ok = 0
    for q in sorted(KEY):
        sql = "\n".join(l for l in answers.get(q, "").splitlines() if not l.strip().startswith("--")).strip()
        if not sql:
            print(f"⬜ {q} 빈칸")
            continue
        try:
            rows = con.execute(sql).fetchall()
            got = rows[0][0] if rows and len(rows[0]) == 1 and len(rows) == 1 else None
            if got is None:
                print(f"⚠️ {q} 답은 1행 1열이어야 함(지금 {len(rows)}행)")
            elif digest(got) == KEY[q]:
                print(f"✅ {q}")
                ok += 1
            else:
                print(f"❌ {q} 값이 다름(내 값: {got})")
        except duckdb.Error as e:
            print(f"❌ {q} 오류: {str(e).splitlines()[0][:70]}")
    start = Path("days/day09/speedrun_start.txt")
    sec = int(time.time()) - int(start.read_text().strip()) if start.exists() else 0
    print(f"스피드런: 정답 {ok}/10 · 시작부터 {sec // 60}분 {sec % 60:02d}초")


if __name__ == "__main__":
    main()
