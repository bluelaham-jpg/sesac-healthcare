"""인플루엔자 감시 신호(ILI·검출률·입원·응급실)를 주 단위 한 표로 합치고, 유행 기준으로 판정한다.

사용 예)
  uv run python scripts/fetch_flu.py                                  # 원본 받기
  uv run python -m hc.flu --raw data/raw/kdca/20261222/flu            # data/processed/day17_flu_weekly.csv
  uv run python -m hc.flu --raw data/raw/kdca/20261222/flu --seed     # + apps_script/Code.gs 의 원본 표 갱신
"""
import argparse
import json
import re
from pathlib import Path

import pandas as pd

OUT = Path("data/processed")
CODE_GS = Path("apps_script/Code.gs")
DETECT_MIN = 5.0             # 2026-2027절기부터 발령 기준에 들어간 바이러스 검출률(%)
SIGNALS = ["ILI", "검출률_의원", "검출률_LAB", "입원_ARI_인플", "입원_ARI_코로나",
           "입원_SARI_전체", "입원_SARI_인플", "응급실_인플"]
COLUMNS = ["절기", "주", "절기주차", "유행기준", *SIGNALS]


def to_number(value) -> float | None:
    """'1,580' → 1580. 빈칸·'집계 중'·음수(포털의 '자료 없음')는 None."""
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return number if number >= 0 else None     # nan 도 비교가 False 라 None


def judge(ili, threshold, detect) -> str:
    """질병관리청 2026-2027절기 기준: ILI 분율이 유행기준 초과 + 검출률 5% 이상.
    실제 발령은 전문가 자문을 거치므로 '충족'은 발령과 같은 말이 아니다."""
    if any(v is None or pd.isna(v) for v in (ili, threshold, detect)):
        return "판정 보류"
    if ili > threshold:
        return "기준 충족" if detect >= DETECT_MIN else "ILI만 초과"
    return "기준 미만"


def _load(raw: Path, name: str) -> dict:
    return json.loads((raw / f"{name}.json").read_text(encoding="utf-8"))


def weekly(raw: Path) -> pd.DataFrame:
    """원본 JSON 폴더 → 절기·주마다 한 줄. ILI가 아직 없는 주는 뺀다."""
    ili = _load(raw, "ili")
    nedis = {r["week"]: r for r in _load(raw, "cmp_nedis")["chartData"]}
    ili_by_week = {r["week"]: r for r in ili["chartData"]}

    ari_body = _load(raw, "ari")["value"]
    names = [h["SUBTITLE"] for h in ari_body["headerList"]]
    flu_col, cov_col = (f"COLUMN{names.index(n) + 1}" for n in ("인플루엔자 바이러스", "코로나19 바이러스"))
    ari = {(int(r["TITLE"]), int(r["SUBTITLE"])): r for r in ari_body["data"]}

    rows = []
    for season in ili["seasons"]:
        year = 2000 + int(season[:2])
        rates = {}
        for m in ("kriss", "lab"):
            body = _load(raw, f"{m}_{year}")
            if body["selectedSeason"] != season:
                raise ValueError(f"{m}_{year}: {season}를 물었는데 {body['selectedSeason']}가 왔습니다")
            rates[m] = {r["week"]: r["total_rate"] for r in body["chartData"]}
        sari = _load(raw, f"sari_{year}")["value"]
        sari_rows = {r["TITLE"]: r for r in sari["data"]}

        # 주 목록은 포털 것을 쓴다: FluON은 53주가 없는 절기에도 52주 값을 53주 칸에 복사해 둔다
        for order, head in enumerate(sari["headerList"], start=1):
            y, w = int(head["TITLE"]), int(head["SUBTITLE"])
            value = to_number(ili_by_week[w][season])
            if value is None:
                continue
            a = ari.get((y, w), {})
            total = to_number(sari_rows["전체"][f"COLUMN{order}"]) or None   # 전체 0명 = 신고가 없던 주(2018·2019년 여름)로 보고 비운다
            rows.append([
                f"{year}-{year + 1}", w, order, ili["thresholds"][season], value,
                to_number(rates["kriss"].get(w)), to_number(rates["lab"].get(w)),
                to_number(a.get(flu_col)),
                to_number(a.get(cov_col)) if y >= 2024 else None,   # 포털: 코로나19는 2024년부터 공개
                total,
                to_number(sari_rows["인플루엔자 환자수"][f"COLUMN{order}"]) if total else None,
                to_number(nedis[w].get(season)),
            ])
    return pd.DataFrame(rows, columns=COLUMNS)


def to_long(df: pd.DataFrame) -> pd.DataFrame:
    """넓은 표 → (절기, 주, 절기주차, 지표, 값). 값이 없는 주는 뺀다."""
    return (df.melt(id_vars=["절기", "주", "절기주차"], value_vars=SIGNALS, var_name="지표", value_name="값")
            .dropna(subset="값").reset_index(drop=True))


# ── Apps Script 웹앱의 원본 표(SEED_DATASETS) ─────────────────────
KDCA = "질병관리청 감염병포털"
FLU_META = {
    "id": "d17_flu_weekly", "sheet": "D17_독감신호_주별", "title": "인플루엔자 감시 신호(주별·10절기)",
    "day": "Day17", "group": "독감 경보", "origin": "공개 통계",
    "source": f"{KDCA} › FluON·SARI·ARI 통계",
    "caveats": [
        "잠정통계 — 최근 주는 지연 신고로 바뀜",
        "2026-2027절기부터 ILI 감시 의원 300→800곳 — 지난 절기와 높이를 직접 비교하지 않음",
        "입원·응급실은 신고 기관의 환자 수(발생률 아님)",
        "검출률 5% 기준은 2026-2027절기에 도입 — 지난 절기 판정은 소급 계산",
    ],
    "description": "ILI=외래 1,000명당 의사환자, 검출률=인플루엔자 바이러스 검출률(%, 의원 K-RISS·검사기관 LAB), "
                   "입원=ARI·SARI 표본감시 입원환자(명), 응급실=NEDIS 인플루엔자 환자(명).",
}
SEWAGE_CAVEATS = ["시·도별 장비·처리장이 달라 지역 간 비교 불가(질병관리청)", "보조 지표 — 참고용"]


def _dataset(meta: dict, df: pd.DataFrame, period: str) -> dict:
    types = ["number" if pd.api.types.is_numeric_dtype(df[c]) else "text" for c in df]
    clean = [[None if pd.isna(v) else int(v) if isinstance(v, float) and v.is_integer() else v for v in row]
             for row in df.astype(object).itertuples(index=False)]
    return {**meta, "period": period, "columns": list(df), "types": types, "rows": clean}


def datasets(week: pd.DataFrame) -> list[dict]:
    """웹앱에 넣을 표 4개."""
    last = week.iloc[-1]
    nat = pd.read_csv(OUT / "day17_sewage_national.csv")
    sido = pd.read_csv(OUT / "day17_sewage_sido.csv")
    src = pd.read_csv("docs/data_sources/flu_sources.csv")
    kowas = f"{KDCA} › 간행물·소식지 › 하수 기반 감염병 감시 주간 분석보고"
    sew_period = f"2026년 {nat['주'].iloc[0]}~{nat['주'].iloc[-1]}주"
    common = {"day": "Day17", "group": "독감 경보", "origin": "공개 통계"}
    return [
        _dataset(FLU_META, week, f"2017년 36주 ~ {last['절기']}절기 {last['주']}주"),
        _dataset({**common, "id": "d17_sewage_nat", "sheet": "D17_하수_전국", "title": "하수 속 바이러스 농도(전국)",
                  "source": kowas,
                  "caveats": ["보고서에 숫자가 없어 그래프 막대 높이를 읽은 근삿값", "3주 이동평균 — 변화가 늦게 보임",
                              *SEWAGE_CAVEATS],
                  "description": "전국 114개 하수처리장의 주간 농도(copies/mL, 3주 이동평균)."}, nat, sew_period),
        _dataset({**common, "id": "d17_sewage_sido", "sheet": "D17_하수_시도", "title": "시·도별 하수 농도 등급",
                  "source": kowas, "caveats": SEWAGE_CAVEATS,
                  "description": "그 지역의 누적 자료 안에서 이번 주 농도가 놓인 구간(1=0~20% … 5=81~100%)과 전주 대비 증감."},
                 sido, f"2026년 {nat['주'].iloc[-1]}주"),
        _dataset({**common, "id": "d17_sources", "sheet": "D17_자료원", "title": "독감 감시 자료원과 쓰임",
                  "source": "이 표의 주소 열", "caveats": ["주소·주기는 2026-12-22 확인"],
                  "description": "신호마다 어디서 오고, 얼마나 자주 바뀌고, 경보에 쓸 수 있는지."}, src, "2026-12-22 확인"),
    ]


def write_seed(new: list[dict], path: Path = CODE_GS) -> None:
    """Code.gs 의 SEED_DATASETS 한 줄에서 같은 id 는 바꾸고 없는 id 는 앞에 넣는다."""
    text = path.read_text(encoding="utf-8")
    found = re.search(r"^const SEED_DATASETS = (\[.*\]);$", text, flags=re.M)
    if not found:
        raise ValueError(f"{path}에서 SEED_DATASETS 줄을 찾지 못했습니다")
    ids = {d["id"] for d in new}
    merged = new + [d for d in json.loads(found[1]) if d["id"] not in ids]
    line = json.dumps(merged, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text[:found.start(1)] + line + text[found.end(1):], encoding="utf-8", newline="\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--raw", type=Path, required=True, help="fetch_flu.py 가 만든 폴더")
    p.add_argument("--seed", action="store_true", help="apps_script/Code.gs 의 원본 표도 바꾼다")
    args = p.parse_args()

    week = weekly(args.raw)
    week.to_csv(OUT / "day17_flu_weekly.csv", index=False, encoding="utf-8-sig")
    to_long(week).to_csv(OUT / "day17_flu_long.csv", index=False, encoding="utf-8-sig")
    last = week.iloc[-1]
    print(f"{len(week)}주 · 최근 {last['절기']} {last['주']}주 · "
          f"{judge(last['ILI'], last['유행기준'], last['검출률_의원'])}")
    if args.seed:
        write_seed(datasets(week))
        print(f"{CODE_GS} 원본 표 갱신")


if __name__ == "__main__":
    main()
