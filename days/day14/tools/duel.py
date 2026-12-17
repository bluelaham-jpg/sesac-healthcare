"""duel.py — 오류 주입 대결 심판 (Day14 7교시)
my_injections.py 의 inject_ 함수마다: 깨끗한 200행에 오류를 넣고 → 임시 폴더에 접수 파일·대장(200행)으로 쓰고 → 게이트 검사기로 검사.
"""
import importlib.util
import inspect
import tempfile
from pathlib import Path

import pandas as pd

from hc.quality import check_file

SRC = Path("data/synthetic/day14/inbox/lab_results_2026-12-10.csv")
MINE = Path("days/day14/my_injections.py")

spec = importlib.util.spec_from_file_location("my_injections", MINE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
funcs = [f for name, f in inspect.getmembers(mod, inspect.isfunction) if name.startswith("inject_")]

caught, lines = 0, []
for f in funcs:
    d = pd.read_csv(SRC).head(200).copy()
    try:
        bad = f(d)
    except Exception as e:                       # 내 오류 함수 자체가 틀렸을 때
        lines.append(f"⚠️ {f.__name__}: 함수 실행 오류 {type(e).__name__} → my_injections.py 확인")
        continue
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / SRC.name
        bad.to_csv(p, index=False, lineterminator="\n")
        (Path(tmp) / "manifest.csv").write_text(f"report_date,file,declared_rows\n2026-12-10,{SRC.name},200\n", encoding="utf-8")
        r = check_file(p)
    desc = (f.__doc__ or "").strip()
    if r["passed"]:
        lines.append(f"🕳 놓침 {f.__name__} {desc}")
    else:
        caught += 1
        lines.append(f"🎯 잡힘 {f.__name__} {desc} ← {', '.join(sorted(r['problems']))}")
print("\n".join(lines))
print(f"게이트가 잡은 내 오류: {caught}/{len(funcs)}")
