"""지역사회건강조사 시군구 통계표 — 시트 하나를 tidy 표로 읽고, 구간으로 판정한다(Day19)."""
from pathlib import Path

import numpy as np
import pandas as pd

KEY = ["sido", "sgg", "year"]
COLUMNS = ["sido", "sgg", "year", "n", "crude", "crude_se", "std", "std_se", "cv_flag"]


def is_aggregate(sido: pd.Series, sgg: pd.Series) -> pd.Series:
    """합계 줄인가 — 같은 시도에 '내 이름 + 빈칸'으로 시작하는 다른 지역이 있으면 True(수원시 ← 수원시 권선구)."""
    base = sgg.str.split("(").str[0]                       # '청주시(통합 후)' → '청주시'
    return pd.Series([
        bool(sgg[(sido == s) & (sgg != n)].str.startswith(b + " ").any())
        for s, n, b in zip(sido, sgg, base)
    ], index=sgg.index)


def judge(std, se, ref: float) -> np.ndarray:
    """95% 신뢰구간(값 ± 1.96×표준오차)을 기준값과 비교 — 높음·낮음·불분명. 구간은 반올림하지 않는다."""
    std, se = np.asarray(std, dtype=float), np.asarray(se, dtype=float)
    return np.where(std - 1.96 * se > ref, "높음", np.where(std + 1.96 * se < ref, "낮음", "불분명"))


def read_sheet_tidy(path: Path, sheet: str) -> pd.DataFrame:
    """시군구 이환·의료이용 엑셀의 시트 하나 → 한 줄 = 한 지역·한 해(COLUMNS 순서). 합계 줄과 빈 칸은 뺀다."""
    raw = pd.read_excel(path, sheet_name=sheet, header=None, dtype=str)
    years = raw.iloc[11, 4:].ffill()                       # 12행: 연도(병합 칸이라 첫 칸에만 있음)
    kinds = raw.iloc[12, 4:].map({"N": "n", "조율": "crude", "표준화율": "std"})   # 13행: 종류
    body = raw.iloc[13:, 2:].copy()
    body.columns = ["sido", "sgg"] + [f"{y}|{k}" for y, k in zip(years, kinds)]
    body = body[body["sgg"].notna()].copy()                # 맨 아래 각주 줄 빼기
    body["sido"] = body["sido"].ffill()
    body = body[~is_aggregate(body["sido"], body["sgg"])]

    long = body.melt(id_vars=["sido", "sgg"], var_name="col", value_name="raw").dropna(subset=["raw"])
    long[["year", "kind"]] = long["col"].str.split("|", expand=True)
    part = long["raw"].str.extract(r"^([\d.,]+)(?:\(([\d.]+)\))?(\**)$")   # 값 · (표준오차) · 별표
    if part[0].isna().any():
        raise ValueError(f"{sheet}: 읽지 못한 칸 {long.loc[part[0].isna(), 'raw'].unique()[:5].tolist()}")
    long["value"] = pd.to_numeric(part[0].str.replace(",", ""))
    long["se"] = pd.to_numeric(part[1])
    long["flag"] = part[2]

    value = long.pivot(index=KEY, columns="kind", values="value")
    error = long.pivot(index=KEY, columns="kind", values="se")[["crude", "std"]].add_suffix("_se")
    flag = long.groupby(KEY)["flag"].max().rename("cv_flag")
    tidy = value.join(error).join(flag).reset_index()
    tidy["year"] = tidy["year"].astype(int)
    tidy["n"] = tidy["n"].astype("Int64")
    return tidy[COLUMNS].sort_values(KEY).reset_index(drop=True)
