"""지금 우리 동네 건강 알리미 — 실행: uv run streamlit run app/health_now.py"""
import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from hc.seoul import DAY_NAMES, check_result, load_rows, tidy_places, to_hhmm  # [추가] 퇴근길 약국: 요일 이름·시각 변환

API_HOST = os.environ.get("API_HOST", "http://openapi.seoul.go.kr:8088")


def seoul_key() -> str:
    for line in Path(".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SEOUL_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(".env에 SEOUL_KEY가 없습니다")


def get_json(path: str) -> dict:
    """서울 API를 불러 JSON으로 돌려준다. path 예: 'RealtimeCityAir/1/25/'"""
    url = f"{API_HOST}/{seoul_key()}/json/{path}"
    with urllib.request.urlopen(url, timeout=20) as r:
        text = r.read().decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:              # 오류는 JSON이 아니라 XML로 올 때가 있다
        return {"RESULT": text[:200]}


@st.cache_data(ttl=600)                      # 10분 동안은 다시 부르지 않음(호출 아끼기)
def live_air() -> pd.DataFrame:
    body = get_json("RealtimeCityAir/1/25/")
    check_result(body, "RealtimeCityAir")
    return pd.DataFrame(body["RealtimeCityAir"]["row"])


@st.cache_data
def places(service: str) -> pd.DataFrame:
    return load_rows(service)


st.set_page_config(page_title="우리 동네 건강 알리미", page_icon="🏥")
st.title("🏥 지금 우리 동네 건강 알리미")

now = datetime.now()
day = now.isoweekday()                      # 1=월 … 7=일
hhmm = now.hour * 100 + now.minute

# [추가] 퇴근길 약국: 사이드바에서 요일(공휴일 포함)·시각을 바꿔 "그 시간에 열린 약국"을 미리 볼 수 있게 함
#        기본값은 지금 요일·시각. 끝에 붙어 있던 조각을 이 자리로 옮겼다.
day = st.sidebar.selectbox("요일", list(DAY_NAMES), index=now.isoweekday() - 1, format_func=DAY_NAMES.get)
hhmm = st.sidebar.slider("시각", 0, 23, now.hour) * 100 + (now.minute if day == now.isoweekday() else 0)

pharm_raw = places("TbPharmacyOperateInfo")
gu_list = sorted(pharm_raw["DUTYADDR"].str.split().str[1].dropna().unique())
gu = st.selectbox("어느 구인가요?", gu_list, index=gu_list.index("영등포구") if "영등포구" in gu_list else 0)
st.caption(f"기준: {now:%Y-%m-%d %H:%M} · 출처: 서울 열린데이터광장(실시간 대기환경 · 약국 운영시간 · 병의원 정보)")

# ① 실시간 대기질 (지금 API를 부른다)
air = live_air()
mine = air[air["MSRSTN_NM"] == gu]
st.subheader("① 지금 공기")
if mine.empty:
    st.warning(f"{gu} 측정값이 지금 응답에 없습니다(점검 중일 수 있음).")
else:
    row = mine.iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("미세먼지 PM10", f"{row['PM']} ㎍/㎥" if pd.notna(row["PM"]) else "점검중")
    c2.metric("초미세먼지 PM2.5", f"{row['FPM']} ㎍/㎥" if pd.notna(row["FPM"]) else "점검중")
    c3.metric("통합대기등급", row["CAI_GRD"])
    # [추가] 퇴근길 약국: 초미세먼지 '나쁨'(35㎍/㎥ 초과)이면 문 연 약국에서 마스크를 사라고 안내
    #        → 대기질 API(RealtimeCityAir)가 이 서비스에서 맡는 역할. 끝에 붙어 있던 조각을 이 자리로 옮겼다.
    if pd.notna(row["FPM"]) and row["FPM"] > 35:
        st.error("초미세먼지 '나쁨' — 외출 때 보건용 마스크(KF80 이상)를 권합니다. 아래 지금 문 연 약국에서 살 수 있어요.")

    # ② 지금 문 연 약국 (오늘 받아 둔 원본으로 계산)
st.subheader("② 지금 문 연 약국")
pharm = tidy_places(pharm_raw, day, hhmm)
open_now = pharm[(pharm["구"] == gu) & pharm["지금영업"]].dropna(subset=["위도", "경도"])
st.write(f"{gu} 약국 {int((pharm['구'] == gu).sum())}곳 중 **지금 영업 {len(open_now)}곳**")
if len(open_now):
    st.map(open_now.rename(columns={"위도": "lat", "경도": "lon"}), size=30)
    st.dataframe(open_now[["이름", "주소", "전화", "영업시간"]], hide_index=True)

# ── [추가] 퇴근길 약국 찾기 (service.md 기능) ─────────────────────────────
# 대상: 밤 10시 넘어 퇴근하는 직장인. 화면 숫자 1개 = "가장 늦게까지 여는 약국의 마감 시각"
def minutes_left(hours: str, now_hhmm: int) -> int | None:
    """[추가] '0900~2200' 같은 영업시간 문자열에서 마감까지 남은 분을 계산. 자정 넘는 영업(1800~0200)도 처리."""
    if "~" not in hours:
        return None
    start, close = (to_hhmm(t) for t in hours.split("~"))
    if start is None or close is None:
        return None
    now_min = now_hhmm // 100 * 60 + now_hhmm % 100
    close_min = close // 100 * 60 + close % 100
    if close_min <= now_min:                 # 마감 시각이 지금보다 작으면 자정 너머 → 하루(1440분) 더함
        close_min += 24 * 60
    return close_min - now_min


st.subheader("🌙 퇴근길 약국 찾기")
if len(open_now):
    late = open_now.copy()
    late["남은분"] = [minutes_left(h, hhmm) for h in late["영업시간"]]     # [추가] 약국별 마감까지 남은 분
    late = late.dropna(subset=["남은분"]).sort_values("남은분", ascending=False)   # [추가] 늦게 닫는 순 정렬
    best = late.iloc[0]
    # [추가] 핵심 숫자 1개: 가장 늦게까지 여는 약국의 마감 시각
    # [추가] 원본은 새벽 1시를 '2500'처럼 24시 넘겨 적으므로, 24시 이상이면 '새벽 01:00'으로 바꿔 표시
    close = to_hhmm(best["영업시간"].split("~")[1])
    close_text = f"{'새벽 ' if close >= 2400 else ''}{close % 2400 // 100:02d}:{close % 100:02d}"
    st.metric("가장 늦게까지 여는 약국 마감", close_text,
              f"{best['이름']} · {int(best['남은분'])}분 남음", delta_color="off")
    # [추가] 한계 대응: 마감 30분 이내 약국은 도착 전에 닫을 수 있으므로 경고 표시
    late["상태"] = ["⚠️ 30분 안에 마감" if m <= 30 else "✅ 여유" for m in late["남은분"]]
    st.dataframe(late[["이름", "영업시간", "남은분", "상태", "전화", "주소"]], hide_index=True)
    if (late["남은분"] <= 30).all():
        st.warning("열린 약국이 모두 30분 안에 닫습니다. 출발 전에 전화로 확인하세요.")
else:
    st.warning(f"{gu}에 지금 문 연 약국이 없습니다. 아래 야간 진료 병원이나 응급실을 확인하세요.")

# [추가] 한계 대응: 약국은 진단을 못 하므로, 증상이 심할 때 지금 진료 중인 병의원(TbHospitalInfo)을 안내
hosp_now = tidy_places(places("TbHospitalInfo"), day, hhmm)
night = hosp_now[(hosp_now["구"] == gu) & hosp_now["지금영업"]]
with st.expander(f"증상이 심하다면 — 지금 진료 중인 {gu} 병의원 {len(night)}곳"):
    st.dataframe(night[["이름", "영업시간", "전화", "주소"]], hide_index=True)
# [추가] 한계 대응: 운영시간 변경·임시휴업·공휴일 차이는 API에 늦게 반영될 수 있음을 알림
st.caption("⚠️ 등록된 운영시간 기준이라 임시휴업·시간 변경은 반영이 늦을 수 있습니다. 공휴일은 사이드바에서 '공휴일'을 고르세요.")
# ── [추가] 퇴근길 약국 찾기 끝 ───────────────────────────────────────────

    # ③ 응급실 운영 병원
st.subheader("③ 응급실 운영 병원")
hosp_raw = places("TbHospitalInfo")
er = hosp_raw[(hosp_raw["DUTYERYN"].astype(str) == "1") & (hosp_raw["DUTYADDR"].str.split().str[1] == gu)]
st.dataframe(er[["DUTYNAME", "DUTYDIVNAM", "DUTYADDR", "DUTYTEL1"]]
             .rename(columns={"DUTYNAME": "병원", "DUTYDIVNAM": "종별", "DUTYADDR": "주소", "DUTYTEL1": "전화"}),
             hide_index=True)
st.caption("⚠️ 등록된 운영시간 기준입니다. 방문 전 전화로 확인하세요. 응급 상황은 119.")

# ── 확장 A: 따릉이 ─────────────────────────────
@st.cache_data(ttl=300)
def live_bikes() -> pd.DataFrame:
    rows = []
    for start in range(1, 5001, 1000):                 # 1000건씩, 빈 쪽이 나오면 멈춤
        body = get_json(f"bikeList/{start}/{start + 999}/")
        if "rentBikeStatus" not in body:
            break
        rows += body["rentBikeStatus"]["row"]
    df = pd.DataFrame(rows)
    df["lat"] = pd.to_numeric(df["stationLatitude"])
    df["lon"] = pd.to_numeric(df["stationLongitude"])
    df["자전거"] = pd.to_numeric(df["parkingBikeTotCnt"])
    return df

st.subheader("④ 약국 근처 따릉이")
if len(open_now):
    target = st.selectbox("어느 약국 근처?", open_now["이름"])
    p = open_now[open_now["이름"] == target].iloc[0]
    bikes = live_bikes()
    bikes["거리m"] = (((bikes["lat"] - p["위도"]) * 111000) ** 2 + ((bikes["lon"] - p["경도"]) * 88000) ** 2) ** 0.5
    near = bikes.nsmallest(5, "거리m")[["stationName", "자전거", "거리m"]].round({"거리m": 0})
    st.dataframe(near, hide_index=True)

    # ── 확장 B: 혼잡도 ─────────────────────────────
import urllib.parse
st.subheader("⑤ 가볼 곳 혼잡도")
place = st.text_input("장소 이름(서울 주요 장소 120곳 중)", "여의도")
city = get_json(f"citydata/1/5/{urllib.parse.quote(place)}")
if "CITYDATA" in city:
    live = city["CITYDATA"]["LIVE_PPLTN_STTS"][0]
    st.metric(f"{live['AREA_NM']} 지금", live["AREA_CONGEST_LVL"], f"{live['AREA_PPLTN_MIN']}~{live['AREA_PPLTN_MAX']}명", delta_color="off")
    fc = pd.DataFrame(live["FCST_PPLTN"])
    fc["예상인구"] = pd.to_numeric(fc["FCST_PPLTN_MAX"])
    st.line_chart(fc, x="FCST_TIME", y="예상인구")
else:
    st.warning(f"장소를 찾지 못했습니다: {city.get('RESULT')}")

