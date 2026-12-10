"""make_er_data.py — 응급실 방문 기록 실습용 '합성 대체본' 생성기 (Day08 9장~, 수업용)

실행: uv run python days/day08/tools/make_er_data.py
결과: data/synthetic/day08_er_visits_synth.csv  응급실 방문 기록 1년치(2025-01-01 ~ 2025-12-31, UTF-8)

합성 대체본 — 실제 통계 아님. 환자·기관·숫자는 모두 가짜다. 같은 시드(20261209)라 누가 언제 실행해도 같은 파일이 나온다.
노트북 [셀 P9-00]이 하는 정제 4단계에 맞춰 문제를 일부러 심어 두었다:
  ① 통째로 같은 행(중복)  ② 성별 앞뒤 공백  ③ 성별 표기 섞임(M·F·남자·여자)  ④ 진료비가 '12,300' 같은 쉼표 든 글자
"""
import csv
import hashlib
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 20261209
N_BASE = 20000                                     # 방문 수(중복으로 심는 행 제외)
N_DUP = 40
START = datetime(2025, 1, 1)
DAYS = 365
OUT = Path("data/synthetic/day08_er_visits_synth.csv")

SIDO = ["서울", "부산", "인천", "대구", "광주", "대전", "울산", "경기", "강원", "충북", "충남", "전북", "전남",
        "경북", "경남", "제주", "세종"]
SIDO_W = [19, 7, 6, 5, 3, 3, 2, 26, 3, 3, 4, 3, 4, 5, 6, 1, 1]
ROUTE = {"직접내원": 62, "119구급차": 24, "타병원전원": 9, "기타": 5}
# 주증상: (이름, 가중치, 중증도(KTAS) 평균, 계절 — 'winter'·'summer'·None)
SYMPTOMS = [("복통", 16, 3.5, None), ("발열", 14, 3.6, "winter"), ("외상", 15, 3.6, "summer"),
            ("호흡곤란", 8, 2.7, "winter"), ("흉통", 7, 2.6, None), ("두통", 7, 3.7, None),
            ("어지러움", 6, 3.4, None), ("구토·설사", 9, 3.6, "summer"), ("의식저하", 3, 1.9, None),
            ("기타", 15, 3.9, None)]
HOUR_W = [3.5, 3.0, 2.4, 2.0, 1.7, 1.6, 1.8, 2.4, 3.6, 4.8, 5.4, 5.2, 4.9, 4.8, 4.7, 4.6,
          4.7, 5.0, 5.6, 6.0, 6.0, 5.6, 4.9, 4.1]   # 밤 늦게·오전에 많고 새벽에 적다
WEEKDAY_W = [1.10, 0.95, 0.93, 0.93, 0.97, 1.08, 1.22]   # 월~일: 주말·월요일이 붐빈다


def day_weight(d):
    """그날 방문이 뽑힐 무게: 요일 × 계절(겨울·여름 봉우리) × 설·추석 연휴."""
    day = START + timedelta(days=d)
    season = 1 + 0.12 * math.cos(2 * math.pi * (d - 15) / 365) + 0.06 * math.cos(4 * math.pi * (d - 200) / 365)
    holiday = 1.45 if day.strftime("%m-%d") in ("01-28", "01-29", "01-30", "10-05", "10-06", "10-07") else 1.0
    return WEEKDAY_W[day.weekday()] * season * holiday


def age(rng):
    """나이: 어린이와 노인이 많은 응급실 모양."""
    band = rng.choices(["child", "adult", "old"], weights=[22, 45, 33])[0]
    if band == "child":
        return rng.randint(0, 14)
    if band == "adult":
        return rng.randint(15, 64)
    return min(104, int(rng.triangular(65, 100, 72)))


def make_visits(rng):
    dw = [day_weight(d) for d in range(DAYS)]
    rows = []
    for _ in range(N_BASE):
        d = rng.choices(range(DAYS), weights=dw)[0]
        h = rng.choices(range(24), weights=HOUR_W)[0]
        t = START + timedelta(days=d, hours=h, minutes=rng.randrange(60))
        month = t.month
        sw = []
        for name, w, _, season in SYMPTOMS:
            if season == "winter" and month in (12, 1, 2):
                w *= 1.8
            elif season == "summer" and month in (6, 7, 8):
                w *= 1.6
            sw.append(w)
        sym = rng.choices(SYMPTOMS, weights=sw)[0]
        a = age(rng)
        ktas = int(min(5, max(1, round(rng.gauss(sym[2] + (-0.3 if a >= 75 else 0), 0.8)))))
        route = rng.choices(list(ROUTE), weights=list(ROUTE.values()))[0]
        if ktas <= 2:
            route = rng.choices(["119구급차", "타병원전원", "직접내원"], weights=[55, 20, 25])[0]
        p_admit = {1: 0.70, 2: 0.45, 3: 0.20, 4: 0.06, 5: 0.02}[ktas] + (0.10 if a >= 75 else 0)
        r = rng.random()
        if ktas == 1 and r < 0.04:
            result = "사망"
        elif r < p_admit:
            result = "입원"
        elif r < p_admit + 0.03:
            result = "전원"
        else:
            result = "귀가"
        stay = int(max(20, rng.lognormvariate(math.log({1: 300, 2: 260, 3: 200, 4: 130, 5: 90}[ktas]), 0.55)))
        fee = int(rng.lognormvariate(math.log({1: 420000, 2: 260000, 3: 140000, 4: 75000, 5: 45000}[ktas]), 0.45))
        fee = max(12000, fee // 100 * 100)
        rows.append({"방문ID": "", "내원일시": t, "성별": rng.choice(["남", "여"]), "나이": a,
                     "시도": rng.choices(SIDO, weights=SIDO_W)[0], "내원경로": route, "주증상": sym[0],
                     "KTAS": ktas, "체류시간_분": stay, "진료결과": result, "진료비": fee})
    rows.sort(key=lambda r: r["내원일시"])
    for i, r in enumerate(rows, start=1):
        r["방문ID"] = f"SYNER-{i:05d}"                   # 수업용 합성 번호
        r["내원일시"] = r["내원일시"].strftime("%Y-%m-%d %H:%M")
        r["진료비"] = f'{r["진료비"]:,}'                  # 문제 ④: 12,300 처럼 쉼표 든 글자(모든 행)
    return rows


def plant_problems(rows, rng):
    """문제 ②·③을 서로 다른 행에 심고, 끝으로 ① 통째 중복을 넣는다."""
    idx = rng.sample(range(len(rows)), 1400)
    variants = {"남": ["M", "남자", " 남", "남 ", " M"], "여": ["F", "여자", " 여", "여 ", "여자 "]}
    for i in idx:
        rows[i]["성별"] = rng.choice(variants[rows[i]["성별"]])
    for i in rng.sample(range(len(rows)), N_DUP):
        rows.insert(i + 1, dict(rows[i]))                # 바로 뒤에 같은 행 한 번 더(두 번 입력된 기록)
    return rows


def main():
    rng = random.Random(SEED)
    rows = plant_problems(make_visits(rng), rng)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    h = hashlib.sha256(OUT.read_bytes()).hexdigest()[:12]
    print("합성 대체본 — 실제 통계 아님")
    print(f"만든 파일: {OUT} · {len(rows):,}행 · 지문 {h}")


if __name__ == "__main__":
    main()
