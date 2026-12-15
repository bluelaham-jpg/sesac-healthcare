"""우리 동네 병원 찾기 — 실행: uv run streamlit run app/hospital_finder.py"""
import pandas as pd
import streamlit as st

st.set_page_config(page_title="우리 동네 병원 찾기", page_icon="🏥")
st.title("🏥 우리 동네 병원 찾기")


@st.cache_data
def load() -> pd.DataFrame:
    return pd.read_csv("exports/day12/places.csv")


places = load()
gu_list = sorted(places["구"].dropna().unique())
gu = st.selectbox("어느 구인가요?", gu_list, index=gu_list.index("영등포구") if "영등포구" in gu_list else 0)
st.caption("출처: 건강보험심사평가원 「전국 병의원 및 약국 현황」(공공데이터포털, 2026-09-30 기준) · 등록 정보이므로 방문 전 전화 확인")

c1, c2, c3 = st.columns(3)
need_sun = c1.checkbox("일요일 진료")
need_er = c2.checkbox("야간 응급실")
need_peds = c3.checkbox("소아청소년과")
kinds = st.multiselect("종별", sorted(places["종별"].unique()), default=[])

view = places[places["구"] == gu]
if need_sun:
    view = view[view["일요일진료"]]
if need_er:
    view = view[view["야간응급실"]]
if need_peds:
    view = view[view["소아청소년과"]]
if kinds:
    view = view[view["종별"].isin(kinds)]

m1, m2, m3 = st.columns(3)
m1.metric(f"{gu} 전체 기관", f"{int((places['구'] == gu).sum()):,}곳")
m2.metric("조건에 맞는 기관", f"{len(view):,}곳")
m3.metric("그중 MRI 보유", f"{int((view['MRI대수'] > 0).sum())}곳")

pts = view.dropna(subset=["위도", "경도"]).rename(columns={"위도": "lat", "경도": "lon"})
if len(pts):
    st.map(pts, size=25)
st.dataframe(view[["이름", "종별", "주소", "전화"]], hide_index=True)

# ── 확장 C: 구 비교 차트 ────────────────────────────────────
st.subheader("📊 우리 구는 서울에서 어느 정도?")
gu_sum = pd.read_csv("exports/day12/gu_summary.csv")
col = st.radio("무엇을 비교할까요?", ["소아청소년과", "일요일진료", "야간응급실", "MRI대수"], horizontal=True)
st.bar_chart(gu_sum.set_index("구")[col].sort_values())
rank = int(gu_sum[col].rank(ascending=False, method="min")[gu_sum["구"] == gu].iloc[0])
st.write(f"**{gu}**의 {col}: {int(gu_sum.loc[gu_sum['구'] == gu, col].iloc[0])} — 서울 25개 구 중 {rank}위")