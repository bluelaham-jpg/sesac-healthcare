"""지역사회건강조사 — 엑셀 정리(src/hc/chs_web.py)와 웹앱 계산(chs.gs·frontend.html)을 대조한다."""
import json
import shutil
import subprocess

import pytest

from hc import chs_web as chs

needs_raw = pytest.mark.skipif(not (chs.RAW / "sgg_behavior.xlsx").exists(), reason="원자료 엑셀 없음(저장소에 올리지 않음)")

# 공식 요약 PDF 의 258개 시군구 중앙값(2022~2025)
OFFICIAL = {1: [19.3, 20.3, 18.9, 17.9], 8: [12.6, 13.2, 12.6, 12.0], 11: [47.1, 47.9, 49.7, 49.2],
            12: [33.7, 34.2, 36.2, 36.1], 13: [32.5, 33.7, 34.4, 35.4], 14: [65.4, 66.9, 65.0, 68.5], 18: [6.8, 7.3, 6.2, 5.9],
            22: [49.7, 47.6, 48.2, 48.7], 29: [19.8, 20.6, 21.1, 21.2], 35: [9.1, 9.1, 9.4, 9.6], 43: [47.1, 52.9, 49.7, 51.5]}


@pytest.mark.parametrize("cell, want", [
    ("17.1(0.4)", (17.1, 0.4, "")), ("5.2(1.6)*", (5.2, 1.6, "*")), ("1.0(0.7)**", (1.0, 0.7, "**")),
    (".(0.0)", (None, None, "")), ("#N/A", (None, None, "")), (None, (None, None, "")), ("0.0(0.0)", (0.0, 0.0, "")),
])
def test_parse_value(cell, want):
    assert chs.parse_value(cell) == want


@pytest.fixture(scope="module")
def data():
    return chs.load()


@needs_raw
def test_medians_match_official_report(data):
    info = data[0].set_index("번호")
    for no, values in OFFICIAL.items():
        for year, want in zip(range(2022, 2026), values):
            assert info.loc[no, year] == pytest.approx(want, abs=0.0501), (no, year)


@needs_raw
def test_older_medians_keep_cities_before_split(data):
    """화성·천안·남양주는 2018~2021년까지 시 전체로 조사했다. 그 값을 빼면 공식 중앙값과 어긋난다."""
    info = data[0].set_index("번호")
    old = {8: [14.8, 15.3, 15.0, 14.1, 10.9, 11.0], 11: [38.7, 39.7, 42.9, 40.4, 37.4, 40.3],
           12: [27.0, 27.0, 30.7, 28.4, 26.4, 29.6], 34: [15.5, 16.7, 15.3, 18.6, 25.7, 26.3]}
    for no, values in old.items():
        for year, want in zip(range(2016, 2022), values):
            assert info.loc[no, year] == pytest.approx(want, abs=0.0501), (no, year)


@needs_raw
def test_unreleased_indicators_removed(data):
    assert len(data[0]) == 40
    for df in data:
        assert not set(df["번호"]) & {31, 32, 33, 39, 40, 41}


@needs_raw
def test_no_totals_left(data):
    names = set(data[1]["시도"] + " " + data[1]["시군구"])
    assert len(names) == 258
    assert not names & {"경기 수원시", "충북 청주시(통합 후)", "제주 제주시"}
    assert {"경기 수원시 권선구", "충북 청주시 상당구", "대구 군위군"} <= names


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_web_app():
    r = subprocess.run(["node", "tests/chs_web_check.js"], capture_output=True, text=True, encoding="utf-8", check=True)
    out = json.loads(r.stdout)
    assert out["before"] == {"needsSetup": True}
    assert (out["regions"], out["sidos"], out["indicators"]) == (258, 17, 40)
    value, error = out["trend"]
    assert len(value) == len(error) == 18 and value[-1] == 21.7 and value[11] is None   # 비만율은 2019년 조사가 없다
    smoke = out["haenam"]["smoke"]
    assert (smoke["v"], smoke["rank"], smoke["n"], smoke["pos"]) == (27.4, 258, 258, 0)  # 흡연율이 가장 높은 곳 = 꼴찌
    assert out["haenam"]["weak"][0] in (1, 2, 4) and not {29, 35, 14, 46} & set(out["haenam"]["weak"] + out["haenam"]["strong"])
    assert (out["moves"]["up"], out["moves"]["down"]) == (5, 34)
    assert out["edge"] == [None, "판단 불가", None, True, False, 0]
    assert out["zero"] == [None, None]                                                  # 100.0(0.0) 은 판단하지 않는다
