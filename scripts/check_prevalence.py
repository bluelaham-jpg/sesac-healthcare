"""scripts/check_prevalence.py — 우리 가중 유병률 ↔ 공식 통계(대체본) 대조 검증 실행기 (Day23)

판정: |차이| <= max(1.5%p, 2 × 표준오차) → ✅ / 넘으면 ❌
      ❌ 인데 docs/definitions/reasons.tsv 에 '출처<TAB>지표<TAB>이유' 가 있으면 ❌(이유 있음)
게이트: 이유 없는 ❌ 가 하나라도 있으면 종료 코드 1(다음 단계 금지), 없으면 0
방법 검증: 같은 대조를 가중치 없이(단순 비율로) 한 번 더 해서 ❌ 가 몇 개 생기는지 보여 준다
결과: reports/knhanes/day23_prevalence_check.md
실행: uv run python scripts/check_prevalence.py
"""
import csv
import sys
from pathlib import Path

import pandas as pd

from hc.features import compare, rate_table

DATA = Path("data/synthetic/knhanes/day23_hn25_adult.csv")
OFFICIAL = Path("data/synthetic/knhanes/day23_official_SYNTH.csv")
REASONS = Path("docs/definitions/reasons.tsv")
REPORT = Path("reports/knhanes/day23_prevalence_check.md")


def load_reasons():
    if not REASONS.exists():
        return {}
    with open(REASONS, encoding="utf-8") as f:
        return {(r[0], r[1]): r[2] for r in csv.reader(f, delimiter="\t") if len(r) >= 3 and not r[0].startswith("#")}


def main():
    for p in (DATA, OFFICIAL):
        if not p.exists():
            print(f"❌ {p} 없음 → 1교시 D23-02B 먼저")
            return 1
    df = pd.read_csv(DATA)
    est = rate_table(df)
    off = pd.read_csv(OFFICIAL)
    reasons = load_reasons()
    tab = compare(est, off, reasons)
    print(f"{'출처':<14}{'지표':<12}{'공식':>6}{'우리':>7}{'차이':>7}{'한계':>6}  판정")
    for r in tab.itertuples():
        print(f"{r.source:<14}{r.indicator:<12}{r.value:>6.1f}{r.weighted:>7.1f}{r.diff:>+7.1f}{r.limit:>6.1f}  {r.status} {r.reason}")
    ok = int((tab["status"] == "✅").sum())
    why = int((tab["status"] == "❌(이유 있음)").sum())
    bad = int((tab["status"] == "❌").sum())
    print(f"대조 결과: ✅ {ok} · ❌(이유 있음) {why} · ❌ {bad}")
    crude = est.drop(columns=["weighted"]).rename(columns={"crude": "weighted"})
    bad_crude = int((compare(crude, off, {})["status"] == "❌").sum())
    print(f"방법 검증: 가중치 없이(단순 비율) 대조하면 ❌ {bad_crude}개")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Day23 유병률 대조 검증 (합성 대체본 — 실제 통계 아님)", "",
             "| 출처 | 지표 | 분모 | 공식 | 우리(가중) | 차이 | 한계 | 판정 | 이유 |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in tab.itertuples():
        lines.append(f"| {r.source} | {r.indicator} | {r.denominator} | {r.value:.1f} | {r.weighted:.1f} | {r.diff:+.1f} | {r.limit:.1f} | {r.status} | {r.reason} |")
    lines += ["", f"- 대조 결과: ✅ {ok} · ❌(이유 있음) {why} · ❌ {bad}",
              f"- 방법 검증: 가중치 없이 계산하면 ❌ {bad_crude}개 → 가중치를 써야 공식 통계와 맞는다",
              "- 한계 = max(1.5%p, 2 × 표준오차). 표준오차는 층·조사구를 반영한 선형화 근사."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"만든 파일: {REPORT}")
    if bad:
        print(f"게이트: 막힘 — 이유 없는 ❌ {bad}개(종료 코드 1). 이유를 찾아 {REASONS} 에 적기 전에는 다음 단계 금지")
        return 1
    print("게이트: 통과(종료 코드 0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
