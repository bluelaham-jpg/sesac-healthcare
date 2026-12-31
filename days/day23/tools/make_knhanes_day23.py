"""make_knhanes_day23.py — 만성질환 정의 실습용 국민건강영양조사(KNHANES) 모양 합성 대체본 (Day23, 서울헬스데이터랩 수업용)

⚠️ 실제 원시자료도, 실제 통계도 아니다. 실제 사람 정보는 하나도 없다(번호 SYN-NNNN 은 가짜).
변수 이름·코드는 Day21 대체본 규칙(dm_·bh_·ex_·dx_ 접두어, 8=비해당 9=모름/무응답)을 따른다.
오늘 새로 넣은 변수 2개: ex_fast_hr(채혈 전 공복 시간) · dx_dl_med(콜레스테롤약 복용).
실제 이용지침서의 이름·코드와 다를 수 있다 → 원시자료를 받으면 이용지침서와 대조한다.

만드는 순서
  ① 가상 모집단(성인 60,000명 = 조사구 400곳 × 150명)을 만든다.
  ② 층(권역 3 × 동/읍면) 안에서 조사구 120곳을 뽑고(읍면을 일부러 더 뽑음), 조사구마다 25명을 뽑는다 → 3,000명.
  ③ 가중치 wt = (층의 조사구 수 ÷ 뽑은 조사구 수) × (150 ÷ 25). 가중치 합 = 60,000.
  ④ 공식 통계 대체본 = 모집단 전원에게 공식 정의를 적용한 참값(질병관리청 「2025 만성질환 현황과 이슈」 각주의 정의).
실행: uv run python days/day23/tools/make_knhanes_day23.py
결과: data/synthetic/knhanes/day23_hn25_adult.csv     응답자 1명 = 1행(3,000행)
      data/synthetic/knhanes/day23_official_SYNTH.csv  '공식 통계' 대체본(모집단 참값 · 지역 통계 1줄 포함)
시드 20261231(수업 날짜). 난수는 random.Random 만, 정규분포 대신 균등 난수 12개 합을 쓴다(운영체제가 달라도 같은 파일).
"""
import csv
import random
from pathlib import Path

SEED = 20261231
OUT = Path("data/synthetic/knhanes")
CL_POP = [120, 40, 90, 40, 70, 40]      # 층 1~6(권역1 동·읍면, 권역2 동·읍면, 권역3 동·읍면) 모집단 조사구 수
CL_SAMPLE = [20, 22, 16, 22, 18, 22]    # 뽑는 조사구 수 → 120곳, 읍면(층 2·4·6)을 일부러 더 뽑음
PER_CL, PICK = 150, 25
AGE_BANDS = [(19, 29), (30, 39), (40, 49), (50, 59), (60, 69), (70, 80)]
AGE_SHARE = {1: [0.20, 0.19, 0.19, 0.18, 0.14, 0.10], 2: [0.08, 0.08, 0.12, 0.20, 0.24, 0.28]}
COLS = ["id", "year", "strata", "cluster", "wt", "dm_sex", "dm_age", "dm_town", "part_ex",
        "bh_smk_life", "bh_smk_now", "bh_alc_freq", "bh_alc_amt", "bh_pa_mod", "bh_pa_vig",
        "ex_ht", "ex_wt", "ex_bmi", "ex_waist", "ex_sbp", "ex_dbp", "ex_fast_hr", "ex_glu", "ex_hba1c", "ex_tchol",
        "dx_htn", "dx_htn_med", "dx_dm", "dx_dm_med", "dx_dm_ins", "dx_dl", "dx_dl_med"]


def norm(r, mu, sd):
    return mu + sd * (sum(r.random() for _ in range(12)) - 6)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def pick(r, probs):
    u, acc = r.random(), 0.0
    for i, p in enumerate(probs):
        acc += p
        if u < acc:
            return i
    return len(probs) - 1


def person(r, town):
    sex = 1 if r.random() < 0.5 else 2
    lo, hi = AGE_BANDS[pick(r, AGE_SHARE[town])]
    age = lo + int(r.random() * (hi - lo + 1))
    m, a = sex == 1, age - 19
    v = {"dm_sex": sex, "dm_age": age, "dm_town": town}
    # 혈압 — 고혈압 바탕 확률은 나이·성별·읍면에 따라 오른다
    p_h = clamp(0.005 + 0.0090 * a + (0.06 if m else 0) + (0.03 if town == 2 else 0), 0, 0.75)
    has_h = r.random() < p_h
    aware = has_h and r.random() < clamp(0.30 + 0.011 * a, 0, 0.88)
    v["dx_htn"] = 1 if aware or (not has_h and r.random() < 0.01) else 2
    v["dx_htn_med"] = (1 if r.random() < 0.88 else (2 if r.random() < 0.4 else 3)) if v["dx_htn"] == 1 else 8
    if v["dx_htn_med"] == 1 and has_h:
        sbp = norm(r, 131, 11)
    elif has_h:
        sbp = norm(r, 147, 10)
    else:
        sbp = norm(r, 110 + 0.18 * a + (5 if m else 0), 9)
    v["ex_sbp"] = int(round(clamp(sbp, 85, 210)))
    v["ex_dbp"] = int(round(clamp(0.42 * sbp + norm(r, 26 + (3 if m else 0), 6), 50, 125)))
    # 당뇨병
    p_d = clamp(0.003 + 0.0036 * a + (0.025 if m else 0), 0, 0.35)
    has_d = r.random() < p_d
    v["dx_dm"] = 1 if has_d and r.random() < 0.68 else 2
    v["dx_dm_med"] = (1 if r.random() < 0.86 else 2) if v["dx_dm"] == 1 else 8
    v["dx_dm_ins"] = (1 if r.random() < 0.08 else 2) if v["dx_dm"] == 1 else 8
    fast = 8 + int(r.random() * 7) if r.random() < 0.88 else 1 + int(r.random() * 7)   # 12%는 공복 8시간 미만
    v["ex_fast_hr"] = fast
    glu = norm(r, 138, 18) if has_d else norm(r, 91 + 0.16 * a, 8)
    if fast < 8:
        glu += 35 + r.random() * 30                       # 밥 먹고 잰 혈당은 높게 나온다(함정)
    v["ex_glu"] = int(round(clamp(glu, 65, 320)))
    v["ex_hba1c"] = round(clamp(norm(r, 7.0, 0.7) if has_d else norm(r, 5.25 + 0.009 * a, 0.28), 4.2, 12.0), 1)
    # 콜레스테롤 — 약(스타틴)을 먹으면 수치가 내려가 있다
    p_s = clamp(-0.06 + 0.0075 * a, 0, 0.42)
    statin = r.random() < p_s
    tc = norm(r, 172 + 0.55 * min(a, 40) + (0 if m else 6), 30) - (45 if statin else 0)
    if fast < 8:
        tc += 4
    v["ex_tchol"] = int(round(clamp(tc, 95, 380)))
    v["dx_dl"] = 1 if statin or (tc >= 240 and r.random() < 0.35) else 2
    v["dx_dl_med"] = (1 if statin else 2) if v["dx_dl"] == 1 else 8
    # 체격
    ht = norm(r, 172 - 0.06 * a if m else 159 - 0.06 * a, 6)
    bmi = clamp(norm(r, 23.0 + (1.3 if m else -0.2) + 0.02 * min(a, 35), 3.3), 15.5, 42)
    v["ex_ht"] = round(ht, 1)
    v["ex_wt"] = round(bmi * (ht / 100) ** 2, 1)
    v["ex_bmi"] = round(bmi, 1)
    v["ex_waist"] = round(clamp(2.55 * bmi + (21 if m else 12) + 0.06 * a + norm(r, 0, 3.5), 55, 140), 1)
    # 흡연 — 비흡연자는 '현재 흡연' 문항이 비해당(8)
    life = r.random() < (0.58 if m else 0.10)
    v["bh_smk_life"] = 1 if life else 2
    if life:
        now = r.random() < (0.55 - 0.004 * a if m else 0.55)
        v["bh_smk_now"] = (1 if r.random() < 0.88 else 2) if now else 3
    else:
        v["bh_smk_now"] = 8
    # 음주 — 안 마시면 1회 음주량이 비해당(8)
    freq = 1 + pick(r, [0.17, 0.13, 0.11, 0.24, 0.21, 0.14] if m else [0.30, 0.22, 0.14, 0.20, 0.09, 0.05])
    v["bh_alc_freq"] = freq
    v["bh_alc_amt"] = 8 if freq == 1 else 1 + pick(r, [0.16, 0.24, 0.22, 0.22, 0.16] if m else [0.36, 0.30, 0.20, 0.09, 0.05])
    # 신체활동(일주일 분) — 0분인 사람이 많다
    v["bh_pa_mod"] = 0 if r.random() < 0.22 + 0.006 * a else 10 * int(clamp(norm(r, 15, 9), 1, 60))
    v["bh_pa_vig"] = 0 if r.random() < (0.70 if m else 0.82) else 10 * int(clamp(norm(r, 8, 5), 1, 30))
    return v


def flags(v):
    """공식 정의를 모집단 전원(모두 측정했다고 가정)에게 적용 — 참값 계산용"""
    m = v["dm_sex"] == 1
    fast = v["ex_fast_hr"] >= 8
    amt7 = v["bh_alc_amt"] in ((4, 5) if m else (3, 4, 5))
    return {
        "htn": v["ex_sbp"] >= 140 or v["ex_dbp"] >= 90 or v["dx_htn_med"] == 1,
        "dm": (fast and v["ex_glu"] >= 126) or v["dx_dm"] == 1 or v["dx_dm_med"] == 1 or v["dx_dm_ins"] == 1 or v["ex_hba1c"] >= 6.5,
        "hchol": (v["ex_tchol"] >= 240 or v["dx_dl_med"] == 1) if fast else None,
        "obesity": v["ex_bmi"] >= 25,
        "abd_obesity": v["ex_waist"] >= (90 if m else 85),
        "smoker": v["bh_smk_life"] == 1 and v["bh_smk_now"] in (1, 2),
        "hdrink": v["bh_alc_freq"] >= 5 and amt7,
        "aerobic": v["bh_pa_mod"] + 2 * v["bh_pa_vig"] >= 150,
    }


def noise(r, v):
    """설문 무응답(9)과 검진 불참(빈칸)을 넣는다 — 실습에서 '모름'을 다루게 하는 심어 둔 문제"""
    for c in ["bh_smk_life", "bh_alc_freq", "dx_htn", "dx_dm", "dx_dl"]:
        if r.random() < 0.012:
            v[c] = 9
    for dx, meds in [("dx_htn", ["dx_htn_med"]), ("dx_dm", ["dx_dm_med", "dx_dm_ins"]), ("dx_dl", ["dx_dl_med"])]:
        if v[dx] == 9:
            for c in meds:
                v[c] = 9
    if v["bh_smk_life"] == 9:
        v["bh_smk_now"] = 9
    if v["bh_alc_freq"] == 9:
        v["bh_alc_amt"] = 9
    for c in ["bh_pa_mod", "bh_pa_vig"]:
        if r.random() < 0.01:
            v[c] = 9999
    if r.random() < 0.20:                                    # 20%는 검진을 받지 않음 → 검진 값이 빈칸
        v["part_ex"] = 2
        for c in COLS:
            if c.startswith("ex_"):
                v[c] = ""
    else:
        v["part_ex"] = 1
    return v


def main():
    r = random.Random(SEED)
    pop = []                                                 # [층, 조사구, 사람 사전]
    cid = 0
    for h, ncl in enumerate(CL_POP, start=1):
        town = 1 if h % 2 == 1 else 2
        for _ in range(ncl):
            cid += 1
            pop.append((h, cid, [person(r, town) for _ in range(PER_CL)]))
    # ④ 공식 통계 대체본 — 모집단 참값(%)
    names = ["htn", "dm", "hchol", "obesity", "abd_obesity", "smoker", "hdrink", "aerobic"]
    num, den = {k: 0 for k in names}, {k: 0 for k in names}
    drink_num = drink_den = 0
    for _, _, people in pop:
        for v in people:
            f = flags(v)
            for k in names:
                if f[k] is not None:
                    den[k] += 1
                    num[k] += 1 if f[k] else 0
            if v["bh_alc_freq"] >= 2:
                drink_den += 1
                drink_num += 1 if f["hdrink"] else 0
    # ②③ 표본 — 층마다 조사구를 뽑고, 조사구마다 25명
    rs = random.Random(SEED + 2)
    rows, n = [], 0
    for h, ncl in enumerate(CL_POP, start=1):
        cls = [c for c in pop if c[0] == h]
        chosen = sorted(rs.sample(range(len(cls)), CL_SAMPLE[h - 1]))
        wt = round(ncl / CL_SAMPLE[h - 1] * PER_CL / PICK, 4)
        for ci in chosen:
            _, cno, people = cls[ci]
            for pi in sorted(rs.sample(range(PER_CL), PICK)):
                n += 1
                v = noise(rs, dict(people[pi]))
                v.update({"id": f"SYN-{n:04d}", "year": 2025, "strata": h, "cluster": cno, "wt": wt})
                rows.append(v)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "day23_hn25_adult.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    label = {"htn": "고혈압 유병률", "dm": "당뇨병 유병률", "hchol": "고콜레스테롤혈증 유병률", "obesity": "비만 유병률",
             "abd_obesity": "복부비만 유병률", "smoker": "현재흡연율", "hdrink": "고위험음주율", "aerobic": "유산소 신체활동 실천율"}
    with open(OUT / "day23_official_SYNTH.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["source", "indicator", "label", "value", "denominator"])
        for k in names:
            dn = "19세 이상 · 8시간 이상 공복자" if k == "hchol" else "19세 이상"
            w.writerow(["국민건강통계(대체본)", k, label[k], f"{100 * num[k] / den[k]:.1f}", dn])
        w.writerow(["지역건강통계(대체본)", "hdrink", "고위험음주율", f"{100 * drink_num / drink_den:.1f}", "19세 이상 · 최근 1년 음주자"])
    print(f"모집단 {sum(len(p) for _, _, p in pop):,}명 · 조사구 {len(pop)}곳 → 표본 {len(rows):,}명 · 조사구 {sum(CL_SAMPLE)}곳")


if __name__ == "__main__":
    main()
