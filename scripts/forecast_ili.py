"""ILI 1~4주 예측(SARIMAX · LightGBM · 앙상블)과 롤링 검증. 결과를 CSV와 구글 시트에 쓴다.

실행
  uv run python scripts/forecast_ili.py            # 시트에서 읽어 예측·검증하고 시트에 쓴다(OAuth)
  uv run python scripts/forecast_ili.py --offline  # data/processed/day17_flu_weekly.csv 로 계산, CSV만 쓴다

인증(OAuth, 처음 한 번): Google Cloud 에서 '데스크톱 앱' OAuth 클라이언트를 만들어
  %APPDATA%/gspread/credentials.json 으로 저장한다. 첫 실행 때 브라우저에서 로그인하면 토큰이 같은 폴더에 남는다.
  두 파일 모두 저장소 밖이다. 권한은 스프레드시트만 요청한다.

누수를 막는 규칙
  - 예측 시점 t 의 모든 계산은 t 주까지의 값만 쓴다(학습 행은 대상주가 t 이하인 것만).
  - SARIMAX 차수와 앙상블 가중치도 t 까지 실제 값이 나온 과거 예측 오차로만 고른다.
"""
import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")                       # 프로세스로 나눠 돌리므로 스레드는 하나씩

import argparse
import itertools
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import lightgbm as lgb
import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

SHEET_ID = "1KGT4uGcrefqA_ZKb42UgFwYpxqSEn5zz_X_Ug2wFWVA"
INPUT_SHEET = "D17_독감신호_주별"
CSV = Path("data/processed/day17_flu_weekly.csv")
OUT = Path("data/processed")
HISTORY = OUT / "day17_예측이력.csv"
FIRST_SUNDAY = pd.Timestamp("2017-09-03")               # 2017-2018절기 36주의 시작일(일요일)
VALID_FROM = "2022-2023"
COVID = ("2020-2021", "2021-2022")
H = (1, 2, 3, 4)
Q = (0.1, 0.5, 0.9)
PERIOD = 365.25 / 7
SEED = 20261222
WARMUP = 52                                             # 첫 검증 절기의 차수를 고를 때 쓰는, 검증 시작 전 롤링 기간(주)
REFIT_EVERY = 4                                         # SARIMAX 계수는 4주마다 다시 추정(자료는 매주 갱신)
SIGNALS = ["ILI", "검출률_의원", "입원_ARI_인플", "응급실_인플"]
LGB = dict(objective="quantile", metric="quantile", num_leaves=7, min_data_in_leaf=15, learning_rate=0.05,
           feature_fraction=0.8, lambda_l2=1.0, seed=SEED, deterministic=True, force_col_wise=True,
           num_threads=1, verbose=-1)
MAX_ROUNDS, STOP_ROUNDS = 200, 20
MODELS = ["SARIMAX", "LightGBM", "앙상블"]
BASES = ["단순 기준", "계절 단순 기준"]


# ── 자료 ────────────────────────────────────────────────
def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """주가 하나도 빠지지 않았는지 확인하고 시작일을 붙인다. ILI 가 없는(집계 중) 주는 뺀다."""
    df = df.copy()
    for c in ["주", "유행기준", *SIGNALS]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[df["ILI"].notna()].reset_index(drop=True)
    if (df["절기"].iloc[0], df["주"].iloc[0]) != ("2017-2018", 36):
        raise ValueError("첫 줄이 2017-2018절기 36주가 아닙니다")
    for a, b in itertools.pairwise(df["주"].astype(int)):
        if b != a + 1 and not (b == 1 and a in (52, 53)):
            raise ValueError(f"주가 이어지지 않습니다: {a}주 다음이 {b}주")
    df["시작일"] = FIRST_SUNDAY + pd.to_timedelta(np.arange(len(df)) * 7, unit="D")
    # 주가 통째로 밀렸는지: 36주는 언제나 8월 말~9월 초에 시작한다
    if not df.loc[df["주"] == 36, "시작일"].dt.strftime("%m%d").between("0828", "0907").all():
        raise ValueError("시작일과 주차가 어긋납니다")
    df["코로나"] = df["절기"].isin(COVID).astype(float)
    return df


# ── SARIMAX(동적 조화 회귀) ─────────────────────────────────
def fourier(index: np.ndarray, k: int) -> np.ndarray:
    ang = 2 * np.pi * index[:, None] * np.arange(1, k + 1) / PERIOD
    return np.hstack([np.sin(ang), np.cos(ang)])


def _sarimax(y: np.ndarray, covid: np.ndarray, spec: tuple):
    (p, d, q), k = spec
    exog = np.column_stack([fourier(np.arange(len(y)), k), covid[: len(y)]])
    if not exog[:, -1].any():                           # 방역기간 전에는 더미가 모두 0 → 추정할 수 없어 뺀다
        exog = exog[:, :-1]
    return SARIMAX(np.log1p(y), exog=exog, order=(p, d, q), trend="n" if d else "c")


def sarimax_aic(args) -> tuple:
    y, covid, spec = args
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            r = _sarimax(y, covid, spec).fit(disp=False, maxiter=200)
            return spec, (r.aic if r.mle_retvals["converged"] else np.inf)
        except (np.linalg.LinAlgError, ValueError):
            return spec, np.inf


def sarimax_block(args) -> list:
    """한 묶음(최대 4주)의 예측 시점: 계수는 첫 시점까지의 자료로 추정하고, 상태는 시점마다 갱신한다."""
    y, covid, spec, origins = args
    out = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        params = _sarimax(y[: origins[0] + 1], covid, spec).fit(disp=False, maxiter=200).params
        for t in origins:
            m = _sarimax(y[: t + 1], covid, spec)
            future = fourier(np.arange(t + 1, t + 1 + max(H)), spec[1])
            if m.exog.shape[1] > future.shape[1]:
                future = np.column_stack([future, np.full(max(H), covid[t])])   # 시점 t 의 상태가 이어진다고 본다
            fc = m.filter(params).get_forecast(max(H), exog=future)
            ci = fc.conf_int(alpha=0.2)
            for h in H:                                 # log 척도의 분위수는 그대로 되돌리면 원래 척도의 분위수다
                lo, mid, hi = np.expm1([ci[h - 1, 0], fc.predicted_mean[h - 1], ci[h - 1, 1]]).clip(0)
                out.append((spec, t, h, mid, lo, hi))
    return out


# ── LightGBM 직접 예측 ─────────────────────────────────────
def features(df: pd.DataFrame) -> pd.DataFrame:
    """한 줄 = 예측 시점 t. t 와 그 이전 값만 쓴다(shift 는 0 이상만)."""
    out = {}
    for c in SIGNALS:
        s = np.log1p(df[c])
        for lag in range(4):
            out[f"{c}_lag{lag}"] = s.shift(lag)
        out[f"{c}_변화"] = s - s.shift(1)
    ang = 2 * np.pi * np.arange(len(df)) / PERIOD
    out["주_sin"], out["주_cos"], out["코로나"] = np.sin(ang), np.cos(ang), df["코로나"]
    x = pd.DataFrame(out)
    x.columns = [f"f{i}" for i in range(x.shape[1])]    # LightGBM 은 한글 특성 이름을 경고 없이 다루지 못한다
    return x


def lgb_origin(args) -> list:
    """시점 t 에서 h·분위수마다 모델 하나. 목표는 log1p(ILI)의 t 대비 변화량."""
    x, logy, t = args
    out = []
    for h in H:
        rows = np.arange(3, t - h + 1)                  # 대상주 s+h 가 t 이하인 시점 s 만 학습에 쓴다
        target = logy[rows + h] - logy[rows]
        cut = int(len(rows) * 0.8)
        fit_rows = slice(0, cut - h)                    # 검증 구간의 값이 학습 목표에 섞이지 않게 h 주를 비운다
        preds = []
        for q in Q:
            params = LGB | {"alpha": q}
            train = lgb.Dataset(x[rows[fit_rows]], target[fit_rows], free_raw_data=False)
            valid = lgb.Dataset(x[rows[cut:]], target[cut:], reference=train)
            best = lgb.train(params, train, MAX_ROUNDS, valid_sets=[valid],
                             callbacks=[lgb.early_stopping(STOP_ROUNDS, verbose=False)]).best_iteration
            full = lgb.train(params, lgb.Dataset(x[rows], target), max(best, 1))
            preds.append(full.predict(x[[t]])[0])
        lo, mid, hi = np.expm1(logy[t] + np.sort(preds)).clip(0)   # 분위수가 엇갈리면 크기순으로 바로잡는다
        out.append((t, h, mid, lo, hi))
    return out


# ── 고르기 · 합치기 ───────────────────────────────────────
def pick_specs(sar: pd.DataFrame, y: np.ndarray, starts: list[int]) -> dict[int, tuple]:
    """절기 시작 시점마다 그때까지 실제 값이 나온 예측의 평균 MAE 가 가장 작은 차수."""
    chosen = {}
    err = sar.assign(대상=sar["t"] + sar["h"])
    for s in starts:
        past = err[err["대상"] <= s]
        mae = (past["예측값"] - y[past["대상"]]).abs().groupby(past["spec"]).mean()
        chosen[s] = mae.idxmin()
    return chosen


def ensemble(sar: pd.DataFrame, gbm: pd.DataFrame, y: np.ndarray) -> pd.DataFrame:
    """h 별로 과거 MAE 의 역수를 가중치로 중앙값·하한·상한을 각각 가중 평균한다."""
    m = sar.merge(gbm, on=["t", "h"], suffixes=("_s", "_g")).sort_values(["h", "t"])
    rows = []
    for h, g in m.groupby("h"):
        target = g["t"].to_numpy() + h
        known = target < len(y)
        actual = np.where(known, y[np.minimum(target, len(y) - 1)], np.nan)
        es, eg = np.abs(g["예측값_s"] - actual).to_numpy(), np.abs(g["예측값_g"] - actual).to_numpy()
        for i, r in enumerate(g.itertuples()):
            past = target <= r.t
            w = 0.5
            if past.sum() >= 8:                         # 8주 미만이면 반반
                a, b = 1 / max(es[past].mean(), 1e-9), 1 / max(eg[past].mean(), 1e-9)
                w = a / (a + b)
            rows.append((r.t, h, *(w * getattr(r, f"{c}_s") + (1 - w) * getattr(r, f"{c}_g")
                                   for c in ("예측값", "하한", "상한")), w))
    return pd.DataFrame(rows, columns=["t", "h", "예측값", "하한", "상한", "w_sarimax"])


def baselines(y: np.ndarray, origins: list[int]) -> pd.DataFrame:
    rows = [("단순 기준", t, h, y[t]) for t in origins for h in H]
    rows += [("계절 단순 기준", t, h, y[t + h - 52]) for t in origins for h in H]   # 364일 전 = 작년 같은 주
    return pd.DataFrame(rows, columns=["모델", "t", "h", "예측값"]).assign(하한=np.nan, 상한=np.nan)


# ── 검증 지표 ────────────────────────────────────────────
def wis(y, mid, lo, hi, alpha=0.2):
    """중앙값과 80% 구간 하나로 계산한 가중 구간 점수(작을수록 좋음)."""
    interval = (hi - lo) + 2 / alpha * (np.maximum(lo - y, 0) + np.maximum(y - hi, 0))
    return (0.5 * np.abs(y - mid) + alpha / 2 * interval) / 1.5


def evaluate(pred: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    e = pred.assign(대상=pred["t"] + pred["h"])
    e = e[e["대상"] < len(df)].copy()
    at = df.iloc[e["대상"]]
    e["실제"], e["절기"] = at["ILI"].to_numpy(), at["절기"].to_numpy()
    e["유행기"] = (at["ILI"] > at["유행기준"]).to_numpy()
    e["오차"] = (e["예측값"] - e["실제"]).abs()
    e["WIS"] = wis(e["실제"], e["예측값"], e["하한"], e["상한"])
    e["적중"] = e["실제"].between(e["하한"], e["상한"]).where(e["하한"].notna())
    whole = f"{VALID_FROM} ~ {df['절기'].iloc[-1]} {int(df['주'].iloc[-1])}주"
    rows = []
    for period, part in [(whole, e), *e.groupby("절기")]:
        base = part[part["모델"] == "단순 기준"].groupby("h")["오차"].mean()
        for model in MODELS + BASES:
            for h, g in part[part["모델"] == model].groupby("h"):
                rows.append([model, h, period, g["오차"].mean(), g["WIS"].mean(), g["적중"].astype(float).mean(),
                             g.loc[g["유행기"], "오차"].mean(), g.loc[~g["유행기"], "오차"].mean(), base[h], len(g)])
    return pd.DataFrame(rows, columns=["모델", "h", "검증기간", "MAE", "WIS", "구간적중률", "유행기MAE", "비유행기MAE",
                                       "기준모델MAE", "대상주수"]).round(3)


# ── 전체 실행 ─────────────────────────────────────────────
def run(df: pd.DataFrame, workers: int) -> dict[str, pd.DataFrame]:
    y, covid = df["ILI"].to_numpy(), df["코로나"].to_numpy()
    n = len(df)
    first = int(df.index[df["절기"] == VALID_FROM][0])
    origins = list(range(first, n))                     # 마지막 시점 n-1 이 이번 예측
    starts = [int(i) for i in df.groupby("절기", sort=False).head(1).index if i >= first]

    with ProcessPoolExecutor(workers) as pool:
        # 1) AIC 로 후보 줄이기 — 검증이 시작되기 전 자료만. d 가 다르면 AIC 를 직접 비교할 수 없어 d 마다 2개
        grid = [((p, d, q), k) for p, d, q, k in itertools.product(range(3), (0, 1), range(3), range(1, 5)) if p + q]
        aic = dict(pool.map(sarimax_aic, [(y[:first], covid, s) for s in grid], chunksize=4))
        cand = [s for d in (0, 1) for s in sorted((g for g in grid if g[0][1] == d), key=aic.get)[:2]]
        # 2) 롤링 예측
        past = list(range(first - WARMUP, n - 1))
        blocks = [past[i: i + REFIT_EVERY] for i in range(0, len(past), REFIT_EVERY)]
        blocks.append([n - 1])                          # 이번 예측은 최신 자료로 다시 추정
        jobs = [(y, covid, s, b) for s in cand for b in blocks]
        cols = ["예측값", "하한", "상한"]
        sar_all = pd.DataFrame(itertools.chain(*pool.map(sarimax_block, jobs)), columns=["spec", "t", "h", *cols])
        x, logy = features(df).to_numpy(), np.log1p(y)
        gbm = pd.DataFrame(itertools.chain(*pool.map(lgb_origin, [(x, logy, t) for t in origins], chunksize=4)),
                           columns=["t", "h", *cols])

    # 3) 차수 고르기: 검증은 절기마다 그 전 성적으로, 이번 예측은 전체 롤링 성적으로
    chosen = pick_specs(sar_all, y, starts)
    done = sar_all[sar_all["t"] + sar_all["h"] < n]
    cand_mae = (done["예측값"] - y[done["t"] + done["h"]]).abs().groupby(done["spec"]).mean()
    final = cand_mae.idxmin()
    use = {t: chosen[max(s for s in starts if s <= t)] for t in origins} | {n - 1: final}
    sar = sar_all[(sar_all["t"] >= first) & (sar_all["spec"] == sar_all["t"].map(use))].drop(columns="spec")
    ens = ensemble(sar, gbm, y)

    pred = pd.concat([sar.assign(모델="SARIMAX"), gbm.assign(모델="LightGBM"),
                      ens.drop(columns="w_sarimax").assign(모델="앙상블"), baselines(y, origins)], ignore_index=True)
    now = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M")
    valid = evaluate(pred, df).assign(생성시각=now)     # 화면이 예측과 검증이 같은 실행인지 확인한다
    table = pred[pred["모델"].isin(MODELS)].copy()
    base = df.iloc[table["t"]]
    table = pd.DataFrame({
        "예측기준일": base["시작일"].dt.strftime("%Y-%m-%d").to_numpy(),
        "기준주": [f"{s} {int(w)}주" for s, w in zip(base["절기"], base["주"])],
        "모델": table["모델"].to_numpy(), "h": table["h"].to_numpy(),
        "대상주 시작일": (base["시작일"].reset_index(drop=True)
                    + pd.to_timedelta(table["h"].to_numpy() * 7, unit="D")).dt.strftime("%Y-%m-%d").to_numpy(),
        **{c: table[c].round(2).to_numpy() for c in cols}, "생성시각": now, "t": table["t"].to_numpy()})
    table = table.sort_values(["t", "모델", "h"], key=lambda s: s.map(MODELS.index) if s.name == "모델" else s)
    current = table[table["t"] == n - 1].drop(columns="t")
    replay = table[table["t"].between(n - 27, n - 2)].drop(columns="t").assign(구분="재현")
    history = pd.concat([replay, current.assign(구분="실시간")])

    name = lambda s: f"ARIMA{s[0]}, K={s[1]}".replace(" ", "")
    w = ens[ens["t"] == n - 1].set_index("h")["w_sarimax"]
    season_of = {s: df["절기"].iloc[s] for s in starts}
    method = pd.DataFrame([
        ("마지막 학습일", now),
        ("자료 범위", f"{df['절기'].iloc[0]} 36주 ~ {df['절기'].iloc[-1]} {int(df['주'].iloc[-1])}주 ({n}주)"),
        ("SARIMAX", f"log1p(ILI) = 푸리에 항(주기 365.25/7) + 코로나 더미 + ARIMA 오차. 이번 예측: {name(final)}"),
        ("SARIMAX 후보", " / ".join(f"{name(s)} AIC {aic[s]:.1f} 롤링 MAE {cand_mae[s]:.2f}" for s in cand)
         + f" (이 MAE는 검증 시작 전 {WARMUP}주를 포함해 검증 표와 다름)"),
        ("SARIMAX 검증 때 쓴 차수", " / ".join(f"{season_of[s]} {name(c)}" for s, c in chosen.items())),
        ("LightGBM", f"h·분위수(0.1/0.5/0.9)마다 모델 하나. num_leaves={LGB['num_leaves']}, "
                     f"min_data_in_leaf={LGB['min_data_in_leaf']}, learning_rate={LGB['learning_rate']}, "
                     f"최대 {MAX_ROUNDS}회·조기 종료 {STOP_ROUNDS}회(뒤쪽 20% 기간으로 검증)"),
        ("LightGBM 특성", "ILI·의원 검출률·ARI 인플루엔자 입원·응급실의 지연값(0~3주)과 1주 변화, 주차 sin/cos, 코로나 더미"),
        ("앙상블", "두 모델의 중앙값·하한·상한을 h별 과거 MAE의 역수로 가중 평균. SARIMAX 가중치 "
                + ", ".join(f"h{h} {w[h]:.2f}" for h in H)),
        ("검증", f"{VALID_FROM}절기부터 매주 시점을 옮기는 롤링 검증 {n - 1 - first}회. 차수와 가중치도 그 시점까지의 오차로만 고름"
                f"(첫 절기 차수는 검증 시작 전 {WARMUP}주의 롤링 오차)"),
        ("코로나 처리", "2020-2021·2021-2022절기는 방역기간이라 더미 변수로 처리"),
        ("한계", "검증에 쓴 과거 값은 나중에 정정된 값이라 실제 운영 때보다 성적이 좋게 나올 수 있음. "
               "2026-2027절기에 감시 의원이 300→800곳으로 늘어 과거와 수준이 다를 수 있음"),
    ], columns=["항목", "내용"])
    return {"D17_예측": current, "D17_예측검증": valid, "D17_예측이력": history, "D17_예측방법": method}


# ── 구글 시트 ─────────────────────────────────────────────
def open_sheet():
    import gspread
    return gspread.oauth(scopes=["https://www.googleapis.com/auth/spreadsheets"]).open_by_key(SHEET_ID)


def read_sheet(book) -> pd.DataFrame:
    rows = book.worksheet(INPUT_SHEET).get_all_values(value_render_option="UNFORMATTED_VALUE")
    return pd.DataFrame(rows[1:], columns=rows[0])


def merge_history(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """처음 남긴 '실시간' 예측은 다시 돌려도 바꾸지 않는다. '재현'은 매번 새로 쓴다."""
    if old.empty:
        return new
    kept = old[old["구분"] == "실시간"].astype({"h": int}).sort_values("생성시각", kind="stable")
    kept = kept.drop_duplicates(["예측기준일", "모델", "h"])
    new = new[~new["예측기준일"].isin(kept["예측기준일"])].copy()
    if len(kept):                                       # 이미 지난 주를 뒤늦게 예측한 것은 실시간이 아니다
        new.loc[new["예측기준일"] < kept["예측기준일"].max(), "구분"] = "재현"
    return pd.concat([new, kept], ignore_index=True).sort_values("예측기준일", kind="stable")


def read_history(book) -> pd.DataFrame:
    """로컬 CSV 와 시트에 남은 이력을 합친다. 한쪽이 지워져도 실시간 기록이 남는다."""
    parts = [pd.read_csv(HISTORY)] if HISTORY.exists() else []
    if book:
        import gspread
        try:
            rows = book.worksheet("D17_예측이력").get_all_values(value_render_option="UNFORMATTED_VALUE")
        except gspread.WorksheetNotFound:
            rows = []
        if len(rows) > 1:
            parts.append(pd.DataFrame(rows[1:], columns=rows[0]))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def write_sheet(book, tables: dict[str, pd.DataFrame]) -> None:
    """먼저 지우지 않고 덮어쓴 뒤 남는 줄만 잘라낸다(중간에 끊겨도 빈 시트가 되지 않는다). 예측 시트는 맨 나중."""
    import gspread
    for name, df in sorted(tables.items(), key=lambda kv: kv[0] == "D17_예측"):
        try:
            ws = book.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = book.add_worksheet(name, rows=len(df) + 10, cols=len(df.columns))
        body = df.astype(object).where(df.notna(), "").values.tolist()
        rows, cols = len(body) + 1, len(df.columns)
        if ws.row_count < rows or ws.col_count < cols:
            ws.resize(rows=max(ws.row_count, rows), cols=max(ws.col_count, cols))
        ws.update([list(df.columns), *body], "A1", raw=True)   # raw: 날짜가 다른 형식으로 바뀌지 않는다
        ws.resize(rows=rows, cols=cols)
        print(f"시트 {name}: {len(body)}줄")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--offline", action="store_true", help="시트 대신 CSV로 계산하고 CSV만 쓴다")
    p.add_argument("--workers", type=int, default=max((os.cpu_count() or 2) // 2, 1))
    args = p.parse_args()
    began = time.time()
    book = None if args.offline else open_sheet()        # 인증 문제는 계산 전에 드러나게
    df = prepare(pd.read_csv(CSV) if args.offline else read_sheet(book))
    old = read_history(book)
    tables = run(df, args.workers)
    tables["D17_예측이력"] = merge_history(old, tables["D17_예측이력"])
    for name, t in tables.items():
        t.to_csv(OUT / f"day17_{name.removeprefix('D17_')}.csv", index=False, encoding="utf-8-sig")
    if book:
        write_sheet(book, tables)
    v = tables["D17_예측검증"]
    print(v[v["검증기간"].str.contains("~")].drop(columns=["검증기간", "생성시각"]).to_string(index=False))
    print(tables["D17_예측"].drop(columns=["생성시각"]).to_string(index=False))
    print(f"{'시트에서 읽고 씀' if book else 'CSV만 씀(시트 미실행)'} · {time.time() - began:.0f}초")


if __name__ == "__main__":
    main()
