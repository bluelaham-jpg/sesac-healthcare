"""hc.features — 만성질환·건강행태 지표의 조작적 정의 (Day23, 서울헬스데이터랩 수업용)

규칙
  · 지표 하나 = 함수 하나. 결과는 pandas "boolean" 형식: True(있음) · False(없음) · <NA>(판정할 재료 없음 = 분모에서 뺌)
  · 3값 논리: 하나라도 True 면 True / 모두 False 면 False / 그 밖(모름이 섞임)은 <NA>
  · 정의 문장·분모·출처는 DEFINITIONS 한 곳에만 적고, 변수정의서(md)는 여기서 자동으로 만든다
  · 변수 이름·코드는 Day21 대체본 규칙(8=비해당, 9=모름/무응답, 빈칸=측정 안 함)
출처: 질병관리청 「2025 만성질환 현황과 이슈」(2025-12-29) 지표 정의 각주 · 복부비만 기준은 질병관리청 국가건강정보포털
"""
from functools import reduce

import pandas as pd

DEFINITIONS = {
    "htn": ("고혈압", "수축기혈압 140mmHg 이상 또는 이완기혈압 90mmHg 이상 또는 고혈압약 매일 복용",
            "19세 이상 · 혈압을 잰 사람", "질병관리청 2025 만성질환 현황과 이슈 각주 3"),
    "dm": ("당뇨병", "공복혈당 126mg/dL 이상(8시간 이상 공복일 때만) 또는 의사진단 또는 혈당강하제 복용 또는 인슐린 주사 또는 당화혈색소 6.5% 이상",
           "19세 이상 · 채혈한 사람", "질병관리청 2025 만성질환 현황과 이슈 각주 7"),
    "hchol": ("고콜레스테롤혈증", "총콜레스테롤 240mg/dL 이상 또는 콜레스테롤약 복용",
              "19세 이상 · 8시간 이상 공복으로 채혈한 사람", "질병관리청 2025 만성질환 현황과 이슈 표 주석"),
    "obesity": ("비만", "체질량지수 25kg/m² 이상", "19세 이상 · 키·몸무게를 잰 사람", "질병관리청 2025 만성질환 현황과 이슈 각주 14"),
    "abd_obesity": ("복부비만", "허리둘레 남자 90cm 이상 · 여자 85cm 이상", "19세 이상 · 허리둘레를 잰 사람",
                    "질병관리청 국가건강정보포털 이달의 건강정보(복부비만)"),
    "smoker": ("현재흡연", "평생 담배 5갑(100개비) 이상 피웠고 지금 매일 또는 가끔 피움", "19세 이상 · 흡연 문항 응답자",
               "질병관리청 2025 만성질환 현황과 이슈 표 주석"),
    "hdrink": ("고위험음주", "1회 평균 음주량 남자 7잔 이상(여자 5잔 이상)이고 주 2회 이상 마심", "19세 이상 · 음주 문항 응답자",
               "질병관리청 2025 만성질환 현황과 이슈 각주 19"),
    "aerobic": ("유산소 신체활동 실천", "일주일 중강도 분 + 고강도 분 × 2 가 150분 이상", "19세 이상 · 신체활동 문항 응답자",
                "질병관리청 2025 만성질환 현황과 이슈 각주 20"),
}


def _num(s):
    """빈칸·글자 → 숫자(못 바꾸면 NaN)"""
    return pd.to_numeric(s, errors="coerce")


def ge(s, cut):
    """s >= cut 을 3값으로: 값이 없으면 <NA>"""
    x = _num(s)
    return pd.Series(x >= cut, index=s.index, dtype="boolean").mask(x.isna())


def code_in(s, yes, no, na=(9,)):
    """설문 코드 → 3값: yes 코드면 True, no 코드면 False, 모름 코드(9)·빈칸이면 <NA>"""
    x = _num(s)
    out = pd.Series(pd.NA, index=s.index, dtype="boolean")
    out[x.isin(yes)] = True
    out[x.isin(no)] = False
    out[x.isin(na)] = pd.NA
    return out


def any_of(*conds):
    """하나라도 True → True, 모두 False → False, 나머지 → <NA> (pandas boolean 의 | 가 이 규칙을 따른다)"""
    return reduce(lambda a, b: a | b, conds)


def all_of(*conds):
    """모두 True → True, 하나라도 False → False, 나머지 → <NA>"""
    return reduce(lambda a, b: a & b, conds)


def adult(df, flag):
    """19세 미만은 판정하지 않는다(<NA>)"""
    return flag.mask(_num(df["dm_age"]) < 19)


def measured(df, flag, col):
    """측정값이 없는 사람(검진 불참)은 약을 먹어도 판정하지 않는다 → 분모 = 측정한 사람"""
    return flag.mask(_num(df[col]).isna())


def htn(df):
    med = code_in(df["dx_htn_med"], yes=(1,), no=(2, 3, 8))
    f = any_of(ge(df["ex_sbp"], 140), ge(df["ex_dbp"], 90), med)
    return adult(df, measured(df, f, "ex_sbp"))


def fasting(df):
    return ge(df["ex_fast_hr"], 8)


def dm(df):
    glu = all_of(fasting(df), ge(df["ex_glu"], 126)).fillna(False)   # 공복이 아니면 공복혈당 조건은 쓰지 않음
    f = any_of(glu,
               code_in(df["dx_dm"], yes=(1,), no=(2,)),
               code_in(df["dx_dm_med"], yes=(1,), no=(2, 8)),
               code_in(df["dx_dm_ins"], yes=(1,), no=(2, 8)),
               ge(df["ex_hba1c"], 6.5))
    return adult(df, measured(df, f, "ex_hba1c"))


def hchol(df):
    f = any_of(ge(df["ex_tchol"], 240), code_in(df["dx_dl_med"], yes=(1,), no=(2, 8)))
    not_fast = ~fasting(df).fillna(False).astype(bool)                # 8시간 미만 공복(또는 모름)은 분모에서 뺌
    f = measured(df, f, "ex_tchol").mask(not_fast)
    return adult(df, f)


def obesity(df):
    return adult(df, ge(df["ex_bmi"], 25))


def abd_obesity(df):
    cut = _num(df["dm_sex"]).map({1: 90, 2: 85})
    w = _num(df["ex_waist"])
    f = pd.Series(w >= cut, index=df.index, dtype="boolean").mask(w.isna() | cut.isna())
    return adult(df, f)


def smoker(df):
    life = code_in(df["bh_smk_life"], yes=(1,), no=(2,))
    now = code_in(df["bh_smk_now"], yes=(1, 2), no=(3, 8))         # 8 = 비해당(평생 안 피움) → 아니오
    return adult(df, all_of(life, now))


def hdrink(df):
    often = code_in(df["bh_alc_freq"], yes=(5, 6), no=(1, 2, 3, 4))  # 5 = 주 2~3회, 6 = 주 4회 이상
    amt = _num(df["bh_alc_amt"])
    male = _num(df["dm_sex"]) == 1
    big = pd.Series(pd.NA, index=df.index, dtype="boolean")
    big[amt.isin((1, 2, 3, 4, 5, 8))] = False                       # 8 = 비해당(안 마심) → 아니오
    big[male & amt.isin((4, 5))] = True                             # 남: 4 = 7~9잔, 5 = 10잔 이상
    big[~male & amt.isin((3, 4, 5))] = True                         # 여: 3 = 5~6잔 이상
    return adult(df, all_of(often, big))


def aerobic(df):
    mod, vig = _num(df["bh_pa_mod"]), _num(df["bh_pa_vig"])
    mod, vig = mod.mask(mod >= 8888), vig.mask(vig >= 8888)          # 8888·9999 = 비해당·모름
    mins = mod + 2 * vig
    return adult(df, pd.Series(mins >= 150, index=df.index, dtype="boolean").mask(mins.isna()))


FUNCS = {"htn": htn, "dm": dm, "hchol": hchol, "obesity": obesity, "abd_obesity": abd_obesity,
         "smoker": smoker, "hdrink": hdrink, "aerobic": aerobic}


def add_flags(df):
    out = df.copy()
    for k, fn in FUNCS.items():
        out[k] = fn(df)
    return out


def weighted_rate(flag, w, strata=None, cluster=None):
    """가중 비율(%)과 표준오차(%p) — 표준오차는 층·집락을 반영한 선형화 근사(조사구를 복원추출로 보는 방식)"""
    ok = flag.notna()
    y, w = flag[ok].astype(float), _num(w)[ok]
    p = float((y * w).sum() / w.sum())
    if strata is None:
        return 100 * p, None
    z = pd.DataFrame({"h": strata[ok].values, "c": cluster[ok].values, "z": (w * (y - p)).values})
    tot = z.groupby(["h", "c"])["z"].sum().reset_index()
    var = 0.0
    for _, g in tot.groupby("h"):
        n = len(g)
        if n > 1:
            var += n / (n - 1) * float(((g["z"] - g["z"].mean()) ** 2).sum())
    return 100 * p, 100 * var ** 0.5 / float(w.sum())


def rate_table(df, weight="wt"):
    """지표마다: 판정 n · 모름 n · 단순 비율 · 가중 비율 · 표준오차"""
    f = add_flags(df)
    rows = []
    for k in FUNCS:
        s = f[k]
        wr, se = weighted_rate(s, f[weight], f["strata"], f["cluster"])
        rows.append({"indicator": k, "label": DEFINITIONS[k][0], "n": int(s.notna().sum()), "na": int(s.isna().sum()),
                     "crude": round(100 * float(s.dropna().astype(float).mean()), 1), "weighted": round(wr, 1), "se": round(se, 2)})
    return pd.DataFrame(rows)


def compare(est, official, reasons, tol=1.5):
    """공식 통계 대조표: |차이| <= max(tol, 2 × 표준오차) 면 ✅, 넘으면 ❌. ❌ 인데 reasons 에 이유가 있으면 '❌(이유 있음)'"""
    m = official.merge(est[["indicator", "weighted", "se"]], on="indicator", how="left")
    m["diff"] = (m["weighted"] - m["value"]).round(1)
    m["limit"] = [round(max(tol, 2 * s), 1) for s in m["se"]]
    keys = list(zip(m["source"], m["indicator"]))
    m["status"] = ["✅" if abs(d) <= lim else ("❌(이유 있음)" if k in reasons else "❌")
                   for d, lim, k in zip(m["diff"], m["limit"], keys)]
    m["reason"] = [reasons.get(k, "") for k in keys]
    return m


def definitions_md():
    """변수정의서 본문(md) — DEFINITIONS 에서만 만든다(코드와 문서가 어긋나지 않게)"""
    lines = ["# 만성질환·건강행태 변수정의서 (Day23 · hc.features 에서 자동 생성 — 손으로 고치지 말 것)", "",
             "| 열 이름 | 지표 | 정의(조작적 정의) | 분모 | 출처 |", "| --- | --- | --- | --- | --- |"]
    for k, (lab, rule, den, src) in DEFINITIONS.items():
        lines.append(f"| {k} | {lab} | {rule} | {den} | {src} |")
    lines += ["", "- 값: True = 있음 · False = 없음 · 빈칸(<NA>) = 판정할 재료 없음 → 분모에서 뺌",
              "- 설문 코드: 8 = 비해당(질문 대상 아님 → 대부분 '없음'), 9 = 모름/무응답(→ 빈칸), 측정값 빈칸 = 검진 불참",
              "- 이 정의는 연령표준화 전 값(조율)을 만든다. 공식 보도의 연도 비교 숫자는 2005년 추계인구로 표준화한 값이다."]
    return "\n".join(lines) + "\n"
