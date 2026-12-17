# Day14 · 품질 게이트 — 운영팀 인계 메모

- 검사기: `uv run python -m hc.quality 파일.csv` (통과 0 · 실패 1) · 전체 리포트: `--report 폴더`
- 게이트: `bash days/day14/tools/gate.sh 파일.csv` — 통과한 파일만 data/processed/day14/accepted/ 로
- 테스트: `uv run pytest -q tests/test_quality.py`
- 게이트가 못 잡는 오류(값은 약속 안이지만 틀린 값)는 보낸 쪽 원장과 대조해야 한다.

## 오늘 한 일 / 막힌 점과 해결 / 내일 확인할 것
(직접 채우기)
