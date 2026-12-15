"""서울시 실시간 대기질(RealtimeCityAir) 25개 구를 받아 시계열 CSV에 누적한다.

실행:  uv run python scripts/air_snapshot.py
결과:  data/interim/air_timeseries.csv  (같은 측정시각·구는 한 번만 저장)

인증키는 환경변수 SEOUL_KEY, 없으면 저장소 루트 .env 의 SEOUL_KEY= 줄에서 읽는다.
"""

import csv
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "interim" / "air_timeseries.csv"

HEADER = ["측정시각", "권역", "구", "PM10", "PM25", "통합지수", "등급"]
FIELDS = ["MSRMT_DT", "SAREA_NM", "MSRSTN_NM", "PM", "FPM", "CAI_IDX", "CAI_GRD"]


def load_key() -> str:
    key = os.environ.get("SEOUL_KEY", "").strip()
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("SEOUL_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        sys.exit("SEOUL_KEY가 없습니다. .env에 SEOUL_KEY=발급받은키 를 저장하세요.")
    return key


def fetch_rows(key: str) -> list[list]:
    url = f"http://openapi.seoul.go.kr:8088/{key}/json/RealtimeCityAir/1/25/"
    with urllib.request.urlopen(url, timeout=10) as resp:
        body = resp.read().decode("utf-8")

    # 이 API는 에러여도 HTTP 200이고, 에러 본문이 XML일 때도 있다 → 본문의 결과 코드로 판단
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        sys.exit(f"JSON이 아닌 응답:\n{body[:300]}")
    result = data.get("RealtimeCityAir", data).get("RESULT", {})
    if result.get("CODE") != "INFO-000":
        sys.exit(f"API 오류 {result.get('CODE')}: {result.get('MESSAGE')}")

    return [[row[f] for f in FIELDS] for row in data["RealtimeCityAir"]["row"]]


def read_existing() -> list[list]:
    if not OUT.exists():
        return []
    with OUT.open(encoding="utf-8", newline="") as f:
        f.readline()  # 헤더는 따옴표가 없어 숫자 변환에서 제외
        return [row for row in csv.reader(f, quoting=csv.QUOTE_NONNUMERIC)]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 터미널에서 한글 깨짐 방지
    old = read_existing()
    new = fetch_rows(load_key())

    seen, merged = set(), []
    for row in old + new:
        k = (row[0], row[2])  # (측정시각, 구)
        if k not in seen:
            seen.add(k)
            merged.append(row)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        f.write(",".join(HEADER) + "\n")
        csv.writer(f, quoting=csv.QUOTE_NONNUMERIC, lineterminator="\n").writerows(merged)

    added = len(merged) - len(old)
    print(f"측정시각 {new[0][0]}: {added}행 추가 → 총 {len(merged)}행 ({OUT.relative_to(ROOT)})")


if __name__ == "__main__":
    main()
