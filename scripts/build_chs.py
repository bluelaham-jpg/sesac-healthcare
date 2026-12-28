"""지역사회건강조사 2025 엑셀 → 분석용 표(parquet)와 웹앱에 넣을 데이터 묶음을 만든다.

실행:  uv run python scripts/build_chs.py
결과:  data/processed/chs_2025_{지표,시군구,시도}.parquet
       apps_script/chs_data.html  (압축한 데이터. chs.gs 의 setupChs() 가 읽어 시트 탭 3개로 푼다)
"""
import base64
import gzip
import json
from pathlib import Path

import pandas as pd

from hc import chs_web as chs

OUT = Path("data/processed")
BUNDLE = Path("apps_script/chs_data.html")


def wide(long: pd.DataFrame) -> dict:
    """긴 표 → 한 지역·지표가 한 줄. 최근 연도를 앞에 두어 서버가 앞쪽 8열만 읽고 요약을 만들게 한다."""
    key = ["번호", "시도", "시군구"]
    order = long[key].drop_duplicates()
    value = long.pivot(index=key, columns="연도", values="값")
    error = long.pivot(index=key, columns="연도", values="표준오차")
    mark = long[long["연도"] == chs.YEARS[-1]].set_index(key)["표시"]
    index = pd.MultiIndex.from_frame(order)
    out = order.reset_index(drop=True)
    out[f"표시_{chs.YEARS[-1]}"] = mark.reindex(index).values
    cols = {}
    for y in reversed(chs.YEARS):
        cols[f"값_{y}"] = value[y].reindex(index).values
        cols[f"오차_{y}"] = error[y].reindex(index).values
    out = pd.concat([out, pd.DataFrame(cols)], axis=1).sort_values("번호", kind="stable")
    return table(out)


def table(df: pd.DataFrame) -> dict:
    body = df.astype(object).where(df.notna(), None)
    return {"columns": [str(c) for c in df.columns], "rows": body.values.tolist()}


def main() -> None:
    info, sgg, sido = chs.load()
    info = info.drop(columns="원래이름")
    for name, df in (("지표", info.rename(columns=str)), ("시군구", sgg), ("시도", sido)):
        df.to_parquet(OUT / f"chs_2025_{name}.parquet", index=False)
    head = info.rename(columns={y: f"중앙_{y}" for y in chs.YEARS})
    bundle = {"CHS_지표": table(head), "CHS_시군구": wide(sgg), "CHS_시도": wide(sido)}
    text = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    packed = base64.b64encode(gzip.compress(text.encode("utf-8"), 9, mtime=0)).decode()
    BUNDLE.write_text(packed, encoding="ascii")
    print({k: (len(v["rows"]), len(v["columns"])) for k, v in bundle.items()}, f"{len(packed) / 1024:.0f}KB")


if __name__ == "__main__":
    main()
