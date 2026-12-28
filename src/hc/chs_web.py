"""웹앱 '지역 건강' 화면용: 지역사회건강조사(CHS) 2025 통계표 엑셀 → 긴 표. Day19 실습 모듈은 hc.chs 다.

엑셀의 함정(그대로 읽으면 틀린다)
  - 값이 '17.1(0.4)*' 같은 글자다: 값(표준오차)별표. *는 변동계수 25~50%, **는 50% 이상.
  - 시군구 표에 '수원시'처럼 산하 보건소를 합친 행이 섞여 있다. 빼야 공식 기준 258곳이 된다.
  - sgg_behavior 의 지표 시트는 수식이다. 값은 DATA 시트에 있다.
  - DATA 시트에는 공표하지 않는 지표 6개(고혈압·당뇨병 진단자의 흡연·음주·걷기)도 들어 있다.
    비고에 '통계의 안정성을 위해 시·군·구 단위 결과 미산출'이라고 적혀 있으므로 쓰지 않는다.
"""
import re
from pathlib import Path

import openpyxl
import pandas as pd

RAW = Path("data/raw/chs/2025")
YEARS = list(range(2008, 2026))
NOT_RELEASED = "시·군·구 단위 결과 미산출"
N_REGIONS = 258                                          # 공식 요약 PDF 의 시·군·구(보건소) 수
_VALUE = re.compile(r"^(-?\d+(?:\.\d+)?)\((\d+(?:\.\d+)?)\)\s*(\*{0,2})$")

LOW, HIGH, NEUTRAL = "낮을수록 좋음", "높을수록 좋음", "판단 안 함"
# 엑셀 지표 번호 1~46 순서: (분야, 묶음, 방향). 묶음 = 비슷한 지표가 강점·약점 목록을 독차지하지 않게 하나만 고르는 단위.
# 진단 경험률은 검진을 많이 받아도 올라가므로 좋고 나쁨을 판단하지 않는다.
META = [
    ("흡연", "흡연", LOW), ("흡연", "흡연", LOW), ("흡연", "흡연", LOW), ("흡연", "흡연", LOW),
    ("흡연", "금연시도", HIGH), ("흡연", "간접흡연", LOW),
    ("음주", "음주", LOW), ("음주", "음주", LOW), ("음주", "음주", LOW),
    ("신체활동·비만", "신체활동", HIGH), ("신체활동·비만", "신체활동", HIGH), ("신체활동·비만", "신체활동", HIGH),
    ("신체활동·비만", "비만", LOW), ("신체활동·비만", "체중조절", NEUTRAL),
    ("식생활·구강·위생", "아침식사", HIGH), ("식생활·구강·위생", "영양표시", HIGH),
    ("정신건강·건강수준", "스트레스", LOW), ("정신건강·건강수준", "우울", LOW), ("정신건강·건강수준", "우울", LOW),
    ("식생활·구강·위생", "저작불편", LOW), ("식생활·구강·위생", "칫솔질", HIGH),
    ("정신건강·건강수준", "건강인지", HIGH),
    ("식생활·구강·위생", "손위생", HIGH), ("식생활·구강·위생", "손위생", HIGH),
    ("안전", "안전벨트", HIGH), ("안전", "안전벨트", HIGH), ("안전", "음주운전", LOW),
    ("고혈압", "혈압인지", HIGH), ("고혈압", "고혈압 진단", NEUTRAL), ("고혈압", "고혈압 치료", HIGH),
    ("고혈압", "흡연", LOW), ("고혈압", "음주", LOW), ("고혈압", "신체활동", HIGH),
    ("당뇨병", "혈당인지", HIGH), ("당뇨병", "당뇨병 진단", NEUTRAL), ("당뇨병", "당뇨병 치료", HIGH),
    ("당뇨병", "당뇨 합병증검사", HIGH), ("당뇨병", "당뇨 합병증검사", HIGH),
    ("당뇨병", "흡연", LOW), ("당뇨병", "음주", LOW), ("당뇨병", "신체활동", HIGH),
    ("응급증상·의료이용", "조기증상 인지", HIGH), ("응급증상·의료이용", "조기증상 인지", HIGH),
    ("응급증상·의료이용", "미충족의료", LOW), ("응급증상·의료이용", "예방접종", HIGH),
    ("응급증상·의료이용", "보건기관 이용", NEUTRAL),
]


def parse_value(cell) -> tuple[float | None, float | None, str]:
    """'17.1(0.4)*' → (17.1, 0.4, '*'). 빈칸·#N/A·'.(0.0)' 은 (None, None, '')."""
    m = _VALUE.match("" if cell is None else str(cell).strip())
    return (float(m[1]), float(m[2]), m[3]) if m else (None, None, "")


def clean_text(cell) -> str:
    return re.sub(r"\s+", " ", str(cell or "")).strip()


def read_sido(raw: Path = RAW) -> tuple[pd.DataFrame, pd.DataFrame]:
    """→ (지표 46행: 번호·지표·정의·비고, 시도 표준화율 긴 표)"""
    info, rows = [], []
    for name in ("sido_behavior.xlsx", "sido_morbidity.xlsx"):
        book = openpyxl.load_workbook(raw / name, read_only=True)
        for sheet in book.sheetnames:
            if sheet == "목록":
                continue
            table = list(book[sheet].iter_rows(values_only=True))
            head = next(i for i, r in enumerate(table) if r[2] == "구분")
            if list(table[head][5:23]) != YEARS:
                raise ValueError(f"{name} {sheet}: 연도 열이 바뀌었습니다")
            title_cell = next(t for t in (clean_text(r[2]) for r in table[:head]) if re.match(r"\d+\.", t))
            number, title = re.match(r"(\d+)\.\s*(.+)", title_cell).groups()
            about = {clean_text(r[5]): str(r[6]).strip() for r in table[:head] if r[5] and r[6]}
            info.append((int(number), title, clean_text(about.get("정의")), about.get("비고", "")))
            region = None
            for r in table[head + 1:]:
                region = r[2] or region
                if r[4] == "(표준화율)":
                    rows += [(int(number), region, "", y, *parse_value(v)) for y, v in zip(YEARS, r[5:23])]
    info = pd.DataFrame(info, columns=["번호", "지표", "정의", "비고"]).sort_values("번호", ignore_index=True)
    return info, pd.DataFrame(rows, columns=["번호", "시도", "시군구", "연도", "값", "표준오차", "표시"])


def read_sgg(raw: Path = RAW) -> pd.DataFrame:
    """시군구 표준화율 긴 표(합계 행 포함). 지표 번호는 DATA 시트에 나온 순서다."""
    sheet = openpyxl.load_workbook(raw / "sgg_behavior.xlsx", read_only=True)["DATA"]
    table = sheet.iter_rows(values_only=True)
    head = next(table)
    if [h for h in head if str(h).startswith("s_me")] != [f"s_me{y % 100:02d}" for y in YEARS]:
        raise ValueError("DATA 시트의 열이 바뀌었습니다")
    number, rows = {}, []
    for r in table:
        if not r[0]:
            continue
        no = number.setdefault(r[0], len(number) + 1)
        rows += [(no, r[0], r[1], r[2].strip(), y, *parse_value(r[6 + 3 * k])) for k, y in enumerate(YEARS)]
    return pd.DataFrame(rows, columns=["번호", "원래이름", "시도", "시군구", "연도", "값", "표준오차", "표시"])


def _parent(name: str) -> str | None:
    """보건소 단위 이름 → 그 시의 합계 행 이름. '수원시 권선구' → '수원시'."""
    if name.startswith("(통합 전) "):
        return "청주시(통합 전)"
    if name.startswith("청주시 "):
        return "청주시(통합 후)"
    return name.split()[0] if " " in name else None


def drop_totals(sgg: pd.DataFrame) -> pd.DataFrame:
    """산하 보건소 값이 있는 해에만 시의 합계 값을 뺀다.
    화성시·천안시·남양주시처럼 나중에 나뉜 시는 나뉘기 전 해의 값을 남겨야 그해 중앙값이 맞는다."""
    key = ["번호", "연도", "시도", "시군구"]
    child = sgg[sgg["값"].notna()].assign(시군구=lambda d: d["시군구"].map(_parent)).dropna(subset=["시군구"])
    totals = pd.MultiIndex.from_frame(child[key].drop_duplicates())
    return sgg[~pd.MultiIndex.from_frame(sgg[key]).isin(totals)]


def load(raw: Path = RAW) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """→ (지표 40개, 시군구 258곳, 시도 17곳). 시군구 결과를 공표하지 않는 6개는 뺀다. 지표에는 전국 중앙값(시군구 기준)이 연도별로 붙는다."""
    info, sido = read_sido(raw)
    every = drop_totals(read_sgg(raw))
    if list(info["번호"]) != list(range(1, 47)) or every["번호"].nunique() != 46:
        raise ValueError("지표가 46개가 아닙니다")
    info[["분야", "묶음", "방향"]] = META
    info["원래이름"] = every.drop_duplicates("번호").sort_values("번호")["원래이름"].values
    info = info[~info["비고"].str.contains(NOT_RELEASED)].reset_index(drop=True)
    every, sido = (d[d["번호"].isin(info["번호"])] for d in (every, sido))
    median = every.groupby(["번호", "연도"])["값"].median().unstack()   # 그해에 있던 시군구 전부로 계산
    info = info.join(median.round(2), on="번호")
    now = every[(every["연도"] == YEARS[-1]) & every["값"].notna()]
    keep = pd.MultiIndex.from_frame(now[["시도", "시군구"]].drop_duplicates())
    if len(keep) != N_REGIONS:
        raise ValueError(f"시군구가 {len(keep)}곳입니다({N_REGIONS}곳이어야 함)")
    sgg = every[pd.MultiIndex.from_frame(every[["시도", "시군구"]]).isin(keep)].drop(columns="원래이름")
    return info, sgg.reset_index(drop=True), sido.reset_index(drop=True)
