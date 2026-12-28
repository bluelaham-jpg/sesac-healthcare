"""ILI 예측의 누수·합치기·지표 검사. 미래 값을 바꿔도 그 전 시점의 예측은 한 자리도 달라지면 안 된다."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forecast_ili", ROOT / "scripts/forecast_ili.py")
fc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fc)

T = 300


@pytest.fixture(scope="module")
def raw():
    return pd.read_csv(ROOT / "data/processed/day17_flu_weekly.csv")


@pytest.fixture(scope="module")
def df(raw):
    return fc.prepare(raw)


@pytest.fixture(scope="module")
def tampered(df):
    """T 주 다음부터 모든 신호를 엉뚱한 값으로 바꾼 자료."""
    out = df.copy()
    rng = np.random.default_rng(0)
    for c in fc.SIGNALS:
        out.loc[T + 1:, c] = rng.uniform(100, 500, len(out) - T - 1)
    return out


def test_dates_cover_the_53_week_season(df):
    at = df.set_index(["절기", "주"])["시작일"]
    assert at["2022-2023", 53] - at["2022-2023", 52] == pd.Timedelta(days=7)
    assert at["2026-2027", 50] == pd.Timestamp("2026-12-06")
    assert (df["시작일"].diff().dropna() == pd.Timedelta(days=7)).all()


def test_prepare_rejects_missing_week_and_drops_uncounted(raw):
    with pytest.raises(ValueError):
        fc.prepare(raw.drop(index=100))
    last = raw.copy()
    last["ILI"] = last["ILI"].astype(object)
    last.loc[len(last) - 1, "ILI"] = ""
    assert len(fc.prepare(last)) == len(raw) - 1


def test_features_do_not_see_the_future(df, tampered):
    a, b = fc.features(df), fc.features(tampered)
    pd.testing.assert_frame_equal(a.iloc[: T + 1], b.iloc[: T + 1])
    assert not a.iloc[T + 1:].equals(b.iloc[T + 1:])


def test_lightgbm_forecast_ignores_future_and_is_repeatable(df, tampered):
    def go(d):
        return fc.lgb_origin((fc.features(d).to_numpy(), np.log1p(d["ILI"].to_numpy()), T))
    first = go(df)
    assert first == go(tampered) == go(df)


def test_sarimax_forecast_ignores_future(df, tampered):
    def go(d):
        return fc.sarimax_block((d["ILI"].to_numpy(), d["코로나"].to_numpy(), ((1, 0, 1), 1), [T - 1, T]))
    assert go(df) == go(tampered)


def _fake(n, spec=None, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame([(t, h) for t in range(20, n) for h in fc.H], columns=["t", "h"])
    d["예측값"] = rng.uniform(5, 30, len(d))
    d["하한"], d["상한"] = d["예측값"] - 3, d["예측값"] + 3
    return d if spec is None else d.assign(spec=[spec] * len(d))


def test_weights_and_spec_choice_use_only_observed_targets():
    n, cut = 80, 60
    y = np.random.default_rng(1).uniform(5, 30, n)
    y2 = y.copy()
    y2[cut + 1:] = 999
    a, b = fc.ensemble(_fake(n), _fake(n, seed=2), y), fc.ensemble(_fake(n), _fake(n, seed=2), y2)
    pd.testing.assert_frame_equal(a[a["t"] <= cut], b[b["t"] <= cut])
    assert not a[a["t"] > cut].equals(b[b["t"] > cut])
    s1, s2 = ((1, 0, 1), 1), ((2, 0, 0), 2)
    sar = pd.concat([_fake(n, s1), _fake(n, s2, seed=3)], ignore_index=True)
    assert fc.pick_specs(sar, y, [40, cut]) == fc.pick_specs(sar, y2, [40, cut])


def test_ensemble_weight_is_inverse_mae():
    y = np.full(40, 10.0)
    d = pd.DataFrame([(t, 1) for t in range(20, 40)], columns=["t", "h"])
    a = d.assign(예측값=11.0, 하한=9.0, 상한=13.0)      # 오차 1
    b = d.assign(예측값=13.0, 하한=9.0, 상한=17.0)      # 오차 3 → 가중치 0.75 : 0.25
    out = fc.ensemble(a, b, y).set_index("t")
    assert out.loc[20, "w_sarimax"] == 0.5
    assert out.loc[39, "w_sarimax"] == pytest.approx(0.75)
    assert out.loc[39, "예측값"] == pytest.approx(11.5)
    assert out.loc[39, "상한"] == pytest.approx(14.0)


def test_wis_by_hand():
    assert fc.wis(10, 10, 8, 12) == pytest.approx(0.1 * 4 / 1.5)
    assert fc.wis(15, 10, 8, 12) == pytest.approx((0.5 * 5 + 0.1 * (4 + 10 * 3)) / 1.5)


def test_history_never_changes_a_live_forecast():
    cols = ["예측기준일", "모델", "h", "예측값", "생성시각", "구분"]
    old = pd.DataFrame([["2026-11-29", "앙상블", 1, 1.0, "2026-12-08", "실시간"], ["2026-11-22", "앙상블", 1, 2.0, "2026-12-08", "재현"],
                        ["2026-12-06", "앙상블", 1, 3.0, "2026-12-15", "실시간"]], columns=cols)
    new = pd.DataFrame([["2026-11-29", "앙상블", 1, 9.0, "2026-12-22", "재현"], ["2026-11-22", "앙상블", 1, 8.0, "2026-12-22", "재현"],
                        ["2026-12-06", "앙상블", 1, 7.0, "2026-12-22", "실시간"]], columns=cols)
    got = fc.merge_history(old, new).set_index("예측기준일")
    assert got["예측값"].to_dict() == {"2026-11-22": 8.0, "2026-11-29": 1.0, "2026-12-06": 3.0}
    assert got.loc["2026-11-29", "구분"] == "실시간"
    # 이미 지난 주를 뒤늦게 예측하면 실시간으로 적지 않는다
    late = pd.DataFrame([["2026-11-22", "앙상블", 1, 5.0, "2026-12-22", "실시간"]], columns=cols)
    assert fc.merge_history(old, late).set_index("예측기준일").loc["2026-11-22", "구분"] == "재현"


class FakeSheet:
    def __init__(self, rows, fail=False):
        self.rows, self.fail = rows, fail
        self.row_count, self.col_count = len(rows), len(rows[0])

    def update(self, values, _range, raw):
        if self.fail:
            raise ConnectionError
        self.rows = values + self.rows[len(values):]

    def resize(self, rows, cols):
        self.row_count, self.col_count = rows, cols
        self.rows = [r[:cols] for r in self.rows[:rows]]


@pytest.mark.parametrize("fail", [True, False])
def test_failed_write_leaves_the_old_sheet(fail):
    ws = FakeSheet([["a"], [1], [2], [3]], fail)
    book = type("Book", (), {"worksheet": lambda self, name: ws})()
    df = pd.DataFrame({"a": [9.5, np.nan]})
    if fail:
        with pytest.raises(ConnectionError):
            fc.write_sheet(book, {"D17_예측이력": df})
        assert ws.rows == [["a"], [1], [2], [3]]
    else:
        fc.write_sheet(book, {"D17_예측이력": df})
        assert ws.rows == [["a"], [9.5], [""]]


def test_main_merges_csv_and_sheet_history_and_saves_before_writing(tmp_path, monkeypatch):
    cols = ["예측기준일", "모델", "h", "예측값", "생성시각", "구분"]
    row = lambda day, v: [day, "앙상블", 1, v, day, "실시간"]
    monkeypatch.setattr(fc, "OUT", tmp_path)
    monkeypatch.setattr(fc, "HISTORY", tmp_path / "day17_예측이력.csv")
    pd.DataFrame([row("2026-11-22", 1.0)], columns=cols).to_csv(fc.HISTORY, index=False, encoding="utf-8-sig")
    ws = FakeSheet([cols, row("2026-11-29", 2.0)], fail=True)
    ws.get_all_values = lambda value_render_option: ws.rows
    book = type("Book", (), {"worksheet": lambda self, name: ws})()
    monkeypatch.setattr(fc, "open_sheet", lambda: book)
    monkeypatch.setattr(fc, "read_sheet", lambda b: None)
    monkeypatch.setattr(fc, "prepare", lambda d: d)
    monkeypatch.setattr(fc, "run", lambda d, w: {"D17_예측이력": pd.DataFrame([row("2026-12-06", 3.0)], columns=cols)})
    monkeypatch.setattr("sys.argv", ["forecast_ili.py"])
    with pytest.raises(ConnectionError):
        fc.main()
    saved = pd.read_csv(fc.HISTORY)
    assert dict(zip(saved["예측기준일"], saved["예측값"])) == {"2026-11-22": 1.0, "2026-11-29": 2.0, "2026-12-06": 3.0}
