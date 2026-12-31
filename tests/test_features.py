"""tests/test_features.py — 조작적 정의의 경계값·모름 처리 테스트 (Day23)

기준값 바로 아래·같음을 한 쌍으로 시험한다. 결과 기대값: True(있음) · False(없음) · None(모름 = <NA>)
"""
import pandas as pd
import pytest

from hc import features as F

BASE = {"dm_sex": 1, "dm_age": 45, "ex_sbp": 120, "ex_dbp": 75, "dx_htn_med": 8,
        "ex_fast_hr": 10, "ex_glu": 95, "ex_hba1c": 5.4, "dx_dm": 2, "dx_dm_med": 8, "dx_dm_ins": 8,
        "ex_tchol": 180, "dx_dl_med": 8, "ex_bmi": 22.0, "ex_waist": 80.0,
        "bh_smk_life": 2, "bh_smk_now": 8, "bh_alc_freq": 1, "bh_alc_amt": 8, "bh_pa_mod": 0, "bh_pa_vig": 0}


def one(fn, **change):
    """기본 사람(모두 정상)에서 몇 칸만 바꿔 지표 하나를 판정한다"""
    row = dict(BASE, **change)
    v = fn(pd.DataFrame([row]))[0]
    return None if pd.isna(v) else bool(v)


@pytest.mark.parametrize("change, want", [
    ({"ex_sbp": 139}, False), ({"ex_sbp": 140}, True),
    ({"ex_dbp": 89}, False), ({"ex_dbp": 90}, True),
    ({"dx_htn_med": 1}, True), ({"dx_htn_med": 2}, False),
    ({"dx_htn_med": 9}, None), ({"dx_htn_med": 9, "ex_sbp": 150}, True),
    ({"ex_sbp": None, "ex_dbp": None, "dx_htn_med": 1}, None),
    ({"dm_age": 18, "ex_sbp": 150}, None),
])
def test_htn(change, want):
    assert one(F.htn, **change) is want


@pytest.mark.parametrize("change, want", [
    ({"ex_glu": 125}, False), ({"ex_glu": 126}, True),
    ({"ex_glu": 200, "ex_fast_hr": 7}, False),
    ({"ex_hba1c": 6.4}, False), ({"ex_hba1c": 6.5}, True),
    ({"dx_dm": 1}, True), ({"dx_dm_ins": 1}, True),
    ({"dx_dm": 9, "dx_dm_med": 9, "dx_dm_ins": 9}, None),
])
def test_dm(change, want):
    assert one(F.dm, **change) is want


@pytest.mark.parametrize("change, want", [
    ({"ex_tchol": 239}, False), ({"ex_tchol": 240}, True),
    ({"dx_dl_med": 1}, True), ({"ex_tchol": 260, "ex_fast_hr": 6}, None),
])
def test_hchol(change, want):
    assert one(F.hchol, **change) is want


@pytest.mark.parametrize("fn, change, want", [
    (F.obesity, {"ex_bmi": 24.9}, False), (F.obesity, {"ex_bmi": 25.0}, True),
    (F.abd_obesity, {"ex_waist": 89.9}, False), (F.abd_obesity, {"ex_waist": 90.0}, True),
    (F.abd_obesity, {"dm_sex": 2, "ex_waist": 84.9}, False), (F.abd_obesity, {"dm_sex": 2, "ex_waist": 85.0}, True),
    (F.obesity, {"ex_bmi": None}, None),
])
def test_body(fn, change, want):
    assert one(fn, **change) is want


@pytest.mark.parametrize("change, want", [
    ({"bh_smk_life": 1, "bh_smk_now": 1}, True), ({"bh_smk_life": 1, "bh_smk_now": 2}, True),
    ({"bh_smk_life": 1, "bh_smk_now": 3}, False), ({"bh_smk_life": 2, "bh_smk_now": 8}, False),
    ({"bh_smk_life": 9, "bh_smk_now": 9}, None),
])
def test_smoker(change, want):
    assert one(F.smoker, **change) is want


@pytest.mark.parametrize("change, want", [
    ({"bh_alc_freq": 5, "bh_alc_amt": 4}, True), ({"bh_alc_freq": 5, "bh_alc_amt": 3}, False),
    ({"bh_alc_freq": 4, "bh_alc_amt": 5}, False), ({"dm_sex": 2, "bh_alc_freq": 5, "bh_alc_amt": 3}, True),
    ({"dm_sex": 2, "bh_alc_freq": 6, "bh_alc_amt": 2}, False), ({"bh_alc_freq": 1, "bh_alc_amt": 8}, False),
    ({"bh_alc_freq": 9, "bh_alc_amt": 9}, None),
])
def test_hdrink(change, want):
    assert one(F.hdrink, **change) is want


@pytest.mark.parametrize("change, want", [
    ({"bh_pa_mod": 150}, True), ({"bh_pa_mod": 140}, False),
    ({"bh_pa_vig": 75}, True), ({"bh_pa_mod": 100, "bh_pa_vig": 20}, False),
    ({"bh_pa_mod": 9999}, None),
])
def test_aerobic(change, want):
    assert one(F.aerobic, **change) is want


def test_compare_gate():
    est = pd.DataFrame({"indicator": ["htn"], "weighted": [30.0], "se": [0.5]})
    off = pd.DataFrame({"source": ["가", "나"], "indicator": ["htn", "htn"], "value": [30.5, 35.0]})
    got = F.compare(est, off, {("나", "htn"): "분모 다름"})
    assert list(got["status"]) == ["✅", "❌(이유 있음)"]


def test_definitions_md_has_every_indicator():
    md = F.definitions_md()
    assert all(f"| {k} |" in md for k in F.FUNCS)
