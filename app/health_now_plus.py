"""오늘 뛰어도 될까 — 저녁 러닝 적합 점수. 실행: uv run streamlit run app/health_now_plus.py

한 장 문서: days/day11/service_plus.md
- 숫자 1개: 러닝 적합 점수 0~100 (공기 50 + 혼잡 30 + 날씨 20)
- 데이터: citydata(혼잡도·날씨·초미세먼지·따릉이) + RealtimeCityAir(구 단위 대기질)

[추가] 이 파일 전체가 health_now.py를 바탕으로 새로 만든 코드다.
       아래 각 구역 머리의 [추가] 주석에 무엇을 하는 코드인지 적었다.
"""
import json
import os
import urllib.parse                          # [추가] 공원 이름(한글)을 URL에 넣기 위한 인코딩
import urllib.request
from concurrent.futures import ThreadPoolExecutor   # [추가] 공원 14곳을 동시에 불러오기 위한 스레드 풀
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

API_HOST = os.environ.get("API_HOST", "http://openapi.seoul.go.kr:8088")

# [추가] 러닝하기 좋은 공원 14곳 → 대기질을 비교할 구
#        키는 citydata에서 실제로 조회되는 이름 그대로 써야 한다(14곳 모두 조회 확인함)
PARKS = {
    "여의도한강공원": "영등포구", "반포한강공원": "서초구", "뚝섬한강공원": "광진구",
    "망원한강공원": "마포구", "잠실한강공원": "송파구", "이촌한강공원": "용산구",
    "난지한강공원": "마포구", "서울숲공원": "성동구", "올림픽공원": "송파구",
    "보라매공원": "동작구", "북서울꿈의숲": "강북구", "월드컵공원": "마포구",
    "남산공원": "중구", "어린이대공원": "광진구",
}
# [추가] citydata의 혼잡도 4단계 → 혼잡 점수(30점 만점). 한산할수록 점수가 높다
CONGEST_SCORE = {"여유": 30, "보통": 20, "약간 붐빔": 10, "붐빔": 0}


# ── API 호출 도우미 (health_now.py와 같은 방식) ─────────────────
def seoul_key() -> str:
    """.env 의 SEOUL_KEY 를 읽는다."""
    for line in Path(".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SEOUL_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(".env에 SEOUL_KEY가 없습니다")


def get_json(path: str) -> dict:
    """서울 API를 불러 JSON으로 돌려준다. 오류는 XML로 올 때가 있어 앞부분만 RESULT에 담는다."""
    url = f"{API_HOST}/{seoul_key()}/json/{path}"
    with urllib.request.urlopen(url, timeout=30) as r:   # [추가] citydata는 응답이 커서 20초 → 30초로 늘림
        text = r.read().decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"RESULT": text[:200]}


# [추가] 공원 한 곳의 실시간 도시데이터(citydata).
#        한 번 호출로 혼잡도(LIVE_PPLTN_STTS)·날씨/초미세먼지(WEATHER_STTS)·주변 따릉이(SBIKE_STTS)를 모두 받는다.
@st.cache_data(ttl=600)                      # 10분 캐시: 같은 공원을 다시 골라도 API를 또 부르지 않음
def city(place: str) -> dict | None:
    """공원 한 곳의 실시간 도시데이터. 실패하면 None."""
    body = get_json(f"citydata/1/5/{urllib.parse.quote(place)}")
    return body.get("CITYDATA")              # [추가] 장소 이름이 틀리거나 오류면 CITYDATA가 없어 None


# [추가] 25개 구 실시간 대기질. 공원 주변 값과 구 측정소 값을 비교하는 데 쓴다.
@st.cache_data(ttl=600)
def live_air() -> pd.DataFrame:
    """25개 구 실시간 대기질(RealtimeCityAir)."""
    body = get_json("RealtimeCityAir/1/25/")
    return pd.DataFrame(body.get("RealtimeCityAir", {}).get("row", []))   # [추가] 오류면 빈 표


# ── [추가] 점수 계산 ─────────────────────────────────────────
def num(value) -> float | None:
    """[추가] citydata는 숫자를 문자열로 준다. '5.9' → 5.9, '-'나 빈 값 → None"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def run_score(data: dict) -> dict:
    """[추가] 도시데이터 한 건으로 러닝 적합 점수(0~100)와 항목별 점수를 계산한다."""
    live = data["LIVE_PPLTN_STTS"][0]        # 실시간 인구·혼잡도
    w = data["WEATHER_STTS"][0]              # 날씨·대기질
    pm25, temp = num(w.get("PM25")), num(w.get("TEMP"))

    # 공기 50점: 초미세먼지 환경부 기준(좋음 ≤15 · 보통 ≤35 · 나쁨 ≤75 · 매우나쁨)
    if pm25 is None:
        air = 25                              # 측정값이 없으면 중간 점수
    else:
        air = 50 if pm25 <= 15 else 30 if pm25 <= 35 else 10 if pm25 <= 75 else 0

    # 혼잡 30점: 여유 30 · 보통 20 · 약간 붐빔 10 · 붐빔 0 (모르는 단계면 중간 15)
    crowd = CONGEST_SCORE.get(live["AREA_CONGEST_LVL"], 15)

    # 날씨 20점: 비·눈이 오면 0, 5~25℃ 20, -5~30℃ 10, 그 밖(너무 춥거나 더움) 0
    raining = w.get("PRECPT_TYPE") not in (None, "", "없음")
    if raining or temp is None:
        weather = 0 if raining else 10        # 기온 측정이 없으면 중간 점수
    elif 5 <= temp <= 25:
        weather = 20
    elif -5 <= temp <= 30:
        weather = 10
    else:
        weather = 0

    # 화면과 비교표에서 쓸 값을 한 번에 돌려준다
    return {
        "점수": air + crowd + weather, "공기": air, "혼잡": crowd, "날씨": weather,
        "PM25": pm25, "기온": temp, "강수": w.get("PRECPT_TYPE", ""), "혼잡도": live["AREA_CONGEST_LVL"],
        "인구": f"{live['AREA_PPLTN_MIN']}~{live['AREA_PPLTN_MAX']}명",
    }


def verdict(score: int) -> tuple[str, str]:
    """[추가] 점수 → (한 줄 판정, 표시 방식). 표시 방식은 st.success / st.warning / st.error 이름."""
    if score >= 70:
        return "🏃 뛰기 좋아요! 나가세요.", "success"
    if score >= 40:
        return "🚶 가볍게 걷거나 짧게 뛰세요.", "warning"
    return "🏠 오늘은 실내 운동을 추천해요.", "error"


# ── 화면 ────────────────────────────────────────────────
st.set_page_config(page_title="오늘 뛰어도 될까", page_icon="🏃")
st.title("🏃 오늘 뛰어도 될까")
st.caption(f"기준: {datetime.now():%Y-%m-%d %H:%M} · 출처: 서울 열린데이터광장(서울시 실시간 도시데이터 · 실시간 대기환경)")

# [추가] 공원 선택 → 그 공원의 도시데이터 1건 호출. 실패하면 안내 후 여기서 멈춤
park = st.selectbox("어디서 뛰나요?", list(PARKS))
data = city(park)
if not data:
    st.error(f"{park} 데이터를 지금 받지 못했습니다. 잠시 후 다시 시도하세요.")
    st.stop()

s = run_score(data)

# ① [추가] 핵심 숫자 1개: 러닝 적합 점수 + 한 줄 판정(초록·노랑·빨강)
st.subheader("① 러닝 적합 점수")
st.metric(f"{park} 지금", f"{s['점수']} / 100")
text, kind = verdict(s["점수"])
getattr(st, kind)(text)                      # kind 문자열로 st.success / st.warning / st.error 중 하나를 호출

# ② [추가] 점수 근거: 공기·혼잡·날씨 항목별 점수와 실제 측정값을 나란히 표시
st.subheader("② 점수 근거")
c1, c2, c3 = st.columns(3)
c1.metric("공기 (50)", s["공기"], f"초미세먼지 {s['PM25']:.0f}㎍/㎥" if s["PM25"] is not None else "측정 없음", delta_color="off")
c2.metric("혼잡 (30)", s["혼잡"], f"{s['혼잡도']} · {s['인구']}", delta_color="off")
c3.metric("날씨 (20)", s["날씨"], f"{s['기온']:.1f}℃ · 강수 {s['강수']}" if s["기온"] is not None else "측정 없음", delta_color="off")

# [추가] 구 단위 대기질(RealtimeCityAir)과 비교: 공원 측정값과 구 측정소 값이 15㎍/㎥ 이상 다르면 알려 줌
air = live_air()
gu = PARKS[park]
gu_row = air[air["MSRSTN_NM"] == gu] if len(air) else air   # 대기질 응답이 비었으면 비교를 건너뜀
if len(gu_row) and pd.notna(gu_row.iloc[0]["FPM"]):
    gu_fpm = float(gu_row.iloc[0]["FPM"])
    st.caption(f"참고: {gu} 측정소 초미세먼지 {gu_fpm:.0f}㎍/㎥ · 통합대기등급 {gu_row.iloc[0]['CAI_GRD']}")
    if s["PM25"] is not None and abs(gu_fpm - s["PM25"]) >= 15:
        st.info("공원 주변 값과 구 측정소 값의 차이가 큽니다. 측정 시각이 다를 수 있어요.")

# ③ [추가] 주변 따릉이: citydata에 들어 있는 대여소를 자전거 많은 순으로 지도·표에 표시
st.subheader("③ 주변 따릉이")
bikes = pd.DataFrame(data.get("SBIKE_STTS") or [])
if len(bikes):
    bikes["자전거"] = pd.to_numeric(bikes["SBIKE_PARKING_CNT"], errors="coerce")   # 문자열 → 숫자
    bikes = bikes.sort_values("자전거", ascending=False)
    st.map(bikes.rename(columns={"SBIKE_Y": "lat", "SBIKE_X": "lon"}), size=20)   # Y=위도, X=경도
    st.dataframe(bikes[["SBIKE_SPOT_NM", "자전거"]].rename(columns={"SBIKE_SPOT_NM": "대여소"}).head(10), hide_index=True)
else:
    st.write("주변 따릉이 정보가 없습니다.")

# ④ [추가] 확장: 공원 14곳 점수 비교. 버튼을 눌렀을 때만 14번 호출해 API 사용량을 아낌
st.subheader("④ 다른 공원과 비교")
if st.button("14곳 한꺼번에 비교하기"):
    with st.spinner("공원 데이터를 불러오는 중…"):
        with ThreadPoolExecutor(max_workers=7) as pool:           # 7개씩 동시에 불러 기다리는 시간을 줄임
            results = dict(zip(PARKS, pool.map(city, PARKS)))
    rows = [{"공원": p, **run_score(d)} for p, d in results.items() if d]   # 실패한 공원은 빼고 점수 계산
    table = pd.DataFrame(rows).sort_values("점수", ascending=False)        # 점수 높은 순
    st.bar_chart(table, x="공원", y="점수", horizontal=True)
    st.dataframe(table[["공원", "점수", "공기", "혼잡", "날씨", "혼잡도", "PM25", "기온"]], hide_index=True)

# [추가] 한계 안내(service_plus.md의 '틀릴 수 있는 경우'를 화면에도 표시)
st.caption(
    "⚠️ 혼잡도는 공원 전체 추정이라 내가 뛰는 코스와 다를 수 있고, 날씨·대기질은 측정 시각과 최대 1시간 차이가 납니다. "
    "점수 가중치는 임의 기준이므로 천식 등 호흡기 질환이 있다면 초미세먼지 수치를 직접 확인하세요."
)
