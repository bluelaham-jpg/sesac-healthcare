#!/usr/bin/env bash
# 서울시 실시간 대기질(RealtimeCityAir) 25개 구를 받아 시계열 CSV에 누적한다.
#
# 실행:  bash scripts/air_snapshot.sh
# 결과:  data/interim/air_timeseries.csv  (같은 측정시각·구는 한 번만 저장)
# 필요:  curl, jq.  인증키는 환경변수 SEOUL_KEY, 없으면 .env 의 SEOUL_KEY= 줄.
set -euo pipefail

cd "$(dirname "$0")/.."
OUT=data/interim/air_timeseries.csv
HEADER='측정시각,권역,구,PM10,PM25,통합지수,등급'

if [ -z "${SEOUL_KEY:-}" ] && [ -f .env ]; then
  SEOUL_KEY=$(grep '^SEOUL_KEY=' .env | cut -d= -f2- | tr -d '\r' || true)
fi
if [ -z "${SEOUL_KEY:-}" ]; then
  echo "SEOUL_KEY가 없습니다. .env에 SEOUL_KEY=발급받은키 를 저장하세요." >&2
  exit 1
fi

body=$(curl -sS --max-time 10 "http://openapi.seoul.go.kr:8088/$SEOUL_KEY/json/RealtimeCityAir/1/25/")

# 이 API는 에러여도 HTTP 200이고, 에러 본문이 XML일 때도 있다 → 본문의 결과 코드로 판단
code=$(jq -r '(.RealtimeCityAir.RESULT // .RESULT).CODE' <<<"$body" 2>/dev/null || echo "NOT_JSON")
if [ "$code" != "INFO-000" ]; then
  echo "API 오류 ($code):" >&2
  echo "${body:0:300}" >&2
  exit 1
fi

new=$(jq -r '.RealtimeCityAir.row[]
  | [.MSRMT_DT, .SAREA_NM, .MSRSTN_NM, .PM, .FPM, .CAI_IDX, .CAI_GRD] | @csv' <<<"$body")

mkdir -p "$(dirname "$OUT")"
before=0
[ -f "$OUT" ] && before=$(($(wc -l <"$OUT") - 1))

# 기존 행 뒤에 새 행을 붙이고, (측정시각, 구)가 겹치면 먼저 나온 것만 남긴다
tmp=$(mktemp)
{
  echo "$HEADER"
  { [ -f "$OUT" ] && tail -n +2 "$OUT"; echo "$new"; } | awk -F, '!seen[$1 FS $3]++'
} >"$tmp"
mv "$tmp" "$OUT"

after=$(($(wc -l <"$OUT") - 1))
echo "측정시각 $(head -c 14 <<<"$new" | tr -d '"'): $((after - before))행 추가 → 총 ${after}행 ($OUT)"
