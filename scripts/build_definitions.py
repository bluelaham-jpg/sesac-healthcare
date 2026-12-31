"""scripts/build_definitions.py — 변수정의서를 hc.features.DEFINITIONS 에서 자동으로 만든다 (Day23)

정의 문장을 바꾸고 싶으면 이 파일이나 md 가 아니라 src/hc/features.py 의 DEFINITIONS 를 고친 뒤 다시 실행한다.
실행: uv run python scripts/build_definitions.py
결과: docs/definitions/chronic_disease_definitions.md
"""
from pathlib import Path

from hc.features import DEFINITIONS, definitions_md

OUT = Path("docs/definitions/chronic_disease_definitions.md")
OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(definitions_md())
n = sum(1 for _ in open(OUT, encoding="utf-8"))
print(f"만든 파일: {OUT} ({n}줄 · 지표 {len(DEFINITIONS)}개)")
