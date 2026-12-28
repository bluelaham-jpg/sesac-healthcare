import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from hc.flu import COLUMNS, judge, to_long, to_number, weekly, write_seed

SEASON = "26/27절기"


@pytest.fixture
def raw(tmp_path):
    """포털·FluON 응답을 줄인 원본. 52주까지만 있는 절기에 FluON이 53주 값을 복사해 둔 상황."""
    def save(name, body):
        (tmp_path / f"{name}.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")

    def chart(key, values):
        return [{"week": w, key: v} for w, v in values.items()]

    save("ili", {"seasons": [SEASON], "thresholds": {SEASON: 12.9},
                 "chartData": chart(SEASON, {51: 13.0, 52: 20.5, 53: 20.5, 1: 9.0, 2: None})})
    save("cmp_nedis", {"chartData": chart(SEASON, {51: 100, 52: 200, 53: 200, 1: 50, 2: None})})
    for m, v in (("kriss", {51: 4.9, 52: 5, 53: 5, 1: 30.0, 2: None}), ("lab", {51: 0, 52: 3.3, 53: 3.3, 1: 1.0, 2: None})):
        save(f"{m}_2026", {"selectedSeason": SEASON, "chartData": chart("total_rate", v)})
    heads = [{"TITLE": y, "SUBTITLE": w} for y, w in (("2026", "51"), ("2026", "52"), ("2027", "01"), ("2027", "02"))]
    save("sari_2026", {"value": {"headerList": heads, "data": [
        {"TITLE": "전체", "COLUMN1": "1,234", "COLUMN2": "300", "COLUMN3": "200", "COLUMN4": "집계 중"},
        {"TITLE": "인플루엔자 환자수", "COLUMN1": "0", "COLUMN2": "90", "COLUMN3": "20", "COLUMN4": "집계 중"}]}})
    save("ari", {"value": {
        "headerList": [{"SUBTITLE": n} for n in ("계", "인플루엔자 바이러스", "코로나19 바이러스")],
        "data": [{"TITLE": y, "SUBTITLE": w, "COLUMN1": "9", "COLUMN2": f, "COLUMN3": c} for y, w, f, c in
                 (("2026", "51", "1,580", "171"), ("2026", "52", "700", "-1"), ("2027", "01", "10", "20"))]}})
    return tmp_path


def test_숫자로_바꾸기():
    assert to_number("1,580") == 1580
    assert to_number(0) == 0
    for missing in ("집계 중", "", None, "-1", float("nan")):
        assert to_number(missing) is None


@pytest.mark.parametrize("ili, limit, detect, want", [
    (12.9, 12.9, 40, "기준 미만"),        # 기준과 같으면 '초과'가 아니다
    (13.0, 12.9, 5.0, "기준 충족"),       # 검출률은 5% '이상'
    (13.0, 12.9, 4.9, "ILI만 초과"),
    (50.0, 12.9, None, "판정 보류"),
    (None, 12.9, 40, "판정 보류"),
])
def test_유행_판정_경계(ili, limit, detect, want):
    assert judge(ili, limit, detect) == want


def test_주별_표(raw):
    df = weekly(raw)
    assert list(df) == COLUMNS
    assert df["주"].tolist() == [51, 52, 1]          # 복사된 53주와 집계 중인 2주는 빠진다
    first = df.iloc[0]
    assert (first["절기"], first["입원_ARI_인플"], first["입원_SARI_전체"], first["입원_SARI_인플"]) == ("2026-2027", 1580, 1234, 0)
    assert pd.isna(df.iloc[1]["입원_ARI_코로나"])     # -1 = 자료 없음


def test_SARI_전체가_0이면_미신고로_비운다(raw):
    body = json.loads((raw / "sari_2026.json").read_text(encoding="utf-8"))
    body["value"]["data"][0]["COLUMN1"] = "0"
    (raw / "sari_2026.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    assert weekly(raw).iloc[0][["입원_SARI_전체", "입원_SARI_인플"]].isna().all()


def test_다른_절기가_오면_멈춘다(raw):
    body = json.loads((raw / "kriss_2026.json").read_text(encoding="utf-8")) | {"selectedSeason": "25/26절기"}
    (raw / "kriss_2026.json").write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError, match="25/26절기"):
        weekly(raw)


def test_긴_표는_빈_값을_뺀다(raw):
    long = to_long(weekly(raw))
    assert len(long) == 3 * 8 - 1
    assert list(long) == ["절기", "주", "절기주차", "지표", "값"]


def test_원본_표_넣기는_같은_id만_바꾼다(tmp_path):
    f = tmp_path / "Code.gs"
    f.write_text('a;\nconst SEED_DATASETS = [{"id":"old","v":1},{"id":"x","v":1}];\nb;\n', encoding="utf-8")
    for _ in range(2):                               # 두 번 돌려도 늘지 않는다
        write_seed([{"id": "x", "v": "2\\n"}], f)
    assert f.read_text(encoding="utf-8") == 'a;\nconst SEED_DATASETS = [{"id":"x","v":"2\\\\n"},{"id":"old","v":1}];\nb;\n'


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_웹앱_갱신이_파이썬과_같은_표를_만든다(raw):
    """Code.gs 의 refreshFluWeekly() 를 가짜 시트로 실행해 weekly() 와 대조한다."""
    r = subprocess.run(["node", "tests/flu_web_check.js", str(raw)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    want = [[None if pd.isna(v) else v for v in row] for row in weekly(raw).astype(object).itertuples(index=False)]
    assert got["season_rows"] == want
    assert got["other_rows_kept"]
    assert got["period"] == "2017년 36주 ~ 2026-2027절기 1주"
    assert got["portal_error_leaves_sheet"]
    assert got["fewer_weeks_leaves_sheet"]
    assert got["empty_signal_leaves_sheet"]
    assert got["new_season_without_data_keeps_going"]
    for ili, limit, detect, want_text in [(12.9, 12.9, 40, "기준 미만"), (13, 12.9, 5, "기준 충족"),
                                          (13, 12.9, 4.9, "ILI만 초과"), (50, 12.9, None, "판정 보류")]:
        assert got["judge"][f"{ili}|{limit}|{detect}"] == want_text == judge(ili, limit, detect)


def test_웹앱에_든_표와_정리본이_같다():
    line = re.search(r"^const SEED_DATASETS = (\[.*\]);$", Path("apps_script/Code.gs").read_text(encoding="utf-8"), flags=re.M)
    seed = {d["id"]: d for d in json.loads(line[1])}
    week = pd.read_csv("data/processed/day17_flu_weekly.csv")
    rows = pd.DataFrame(seed["d17_flu_weekly"]["rows"], columns=seed["d17_flu_weekly"]["columns"])
    pd.testing.assert_frame_equal(rows.astype({c: float for c in COLUMNS[1:]}), week.astype({c: float for c in COLUMNS[1:]}),
                                  check_dtype=False)
    assert {"d16_monthly", "d12_gu", "d11_air"} <= set(seed)     # 기존 표는 그대로
