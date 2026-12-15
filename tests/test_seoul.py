import pytest

from hc.seoul import check_result, gu_of, is_open


def test_구_이름_뽑기():
    assert gu_of("서울특별시 영등포구 선유로 1 (문래동)") == "영등포구"
    assert gu_of(None) is None


def test_영업시간_안이면_열림():
    assert is_open("0900", "2200", 2100) is True


def test_닫는_시각_정각은_닫힘():
    assert is_open("0900", "2100", 2100) is False


def test_시간이_비어_있으면_닫힘():
    assert is_open(None, None, 2100) is False


def test_자정을_넘기는_영업():
    assert is_open("1800", "0200", 100) is True
    assert is_open("1800", "0200", 1200) is False


def test_오류_응답이면_멈춤():
    with pytest.raises(ValueError):
        check_result({"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}}, "TbPharmacyOperateInfo")

def build(day: int, hhmm: int, outdir: Path) -> dict:
    pharm_raw = load_rows("TbPharmacyOperateInfo")
    hosp_raw = load_rows("TbHospitalInfo")

    pharm = tidy_places(pharm_raw, day, hhmm)
    hosp = tidy_places(hosp_raw, day, hhmm)
    hosp["종별"] = hosp_raw["DUTYDIVNAM"]
    hosp["응급실운영"] = hosp_raw["DUTYERYN"].astype(str).eq("1")

    gu = (
        pharm.groupby("구").agg(약국수=("이름", "size"), 지금영업약국=("지금영업", "sum"))
        .join(hosp.groupby("구").agg(병의원수=("이름", "size"), 응급실운영=("응급실운영", "sum")), how="outer")
        .fillna(0).astype(int)
    )
    gu = gu.join(pharm.groupby("구")[["위도", "경도"]].mean().round(6))   # 구 중심점(약국 좌표 평균) — 지도용

    air_csv = Path("data/interim/air_timeseries.csv")
    if air_csv.exists():
        air = pd.read_csv(air_csv, dtype={"측정시각": str})
        air["측정일시"] = pd.to_datetime(air["측정시각"], format="%Y%m%d%H%M")   # Tableau가 날짜로 읽도록
        latest = air[air["측정시각"] == air["측정시각"].max()].set_index("구")[["PM10", "PM25", "등급"]]
        gu = gu.join(latest, how="left")

    gu = gu.reset_index().rename(columns={"index": "구"})
    label = f"{DAY_NAMES[day]} {hhmm:04d}"
    for frame in (pharm, hosp, gu):
        frame["기준"] = label

    outdir.mkdir(parents=True, exist_ok=True)
    pharm.to_csv(outdir / "day11_pharmacies.csv", index=False, encoding="utf-8-sig")
    hosp.to_csv(outdir / "day11_hospitals.csv", index=False, encoding="utf-8-sig")
    gu.to_csv(outdir / "day11_gu_summary.csv", index=False, encoding="utf-8-sig")
    if air_csv.exists():
        air.to_csv(outdir / "day11_air_timeseries.csv", index=False, encoding="utf-8-sig")

    return {
        "약국": len(pharm), "지금영업약국": int(pharm["지금영업"].sum()),
        "병의원": len(hosp), "응급실운영": int(hosp["응급실운영"].sum()),
        "구 없음(주소 확인)": int(pharm["구"].isna().sum() + hosp["구"].isna().sum()),
        "좌표 없음": int(pharm["위도"].isna().sum() + hosp["위도"].isna().sum()),
        "구": len(gu),
    }


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="hc.seoul", description="서울 약국·병의원·대기질 원본을 Tableau용 CSV로 만든다")
    p.add_argument("--day", type=int, default=7, choices=range(1, 9), help="요일 번호 1=월 … 7=일, 8=공휴일 (기본 7)")
    p.add_argument("--time", type=int, default=2100, help="기준 시각 HHMM (기본 2100)")
    p.add_argument("--outdir", type=Path, default=Path("exports/tableau"), help="CSV 저장 폴더")
    a = p.parse_args(argv)
    result = build(a.day, a.time, a.outdir)
    print(f"📍 기준: {DAY_NAMES[a.day]} {a.time:04d}")
    for k, v in result.items():
        print(f"  {k}: {v}")
    print(f"💾 저장: {a.outdir}/day11_*.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())        