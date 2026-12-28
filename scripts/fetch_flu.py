"""인플루엔자 감시 자료(FluON · 감염병포털)를 받아 data/raw/kdca/<오늘>/flu/ 에 그대로 저장한다.

실행: uv run python scripts/fetch_flu.py        (약 43번 호출, 바꾸지 않은 원본 JSON)
다음: uv run python -m hc.flu --raw data/raw/kdca/<오늘>/flu --seed

- FluON: 감염병포털 첫 화면이 '인플루엔자 대시보드'로 연결하는 주소. 주소가 바뀌면 포털 배너에서 다시 확인한다.
- 문서로 공개된 API가 아니라 화면이 부르는 주소다. 형식이 바뀌면 hc.flu 가 오류로 멈춘다.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import requests

FLUON = "https://fluon-web-ui-revision-v52-final-dat.vercel.app/api"
PORTAL = "https://dportal.kdca.go.kr/pot/is/st"


def jobs(seasons: list[str]) -> dict[str, tuple]:
    """저장 이름 → (방법, 주소, 매개변수)."""
    out = {f"cmp_{m}": ("GET", f"{FLUON}/comparison", {"metric": m}) for m in ("nedis",)}
    out["ili"] = ("GET", f"{FLUON}/ili-seasonal", {"seasons": ",".join(seasons)})
    first, last = 2000 + int(seasons[-1][:2]), 2000 + int(seasons[0][:2])
    for s in seasons:
        year = 2000 + int(s[:2])
        out[f"overview_{year}"] = ("GET", f"{FLUON}/overview", {"season": s})
        for m in ("kriss", "lab"):
            out[f"{m}_{year}"] = ("GET", f"{FLUON}/pathogen-seasonal", {"metric": m, "season": s})
        out[f"sari_{year}"] = ("POST", f"{PORTAL}/sariListAjax.do",
                               {"icdNm": "sari", "startYear": year, "infectiousGubun": "2"})
    out["ari"] = ("POST", f"{PORTAL}/ariListAjax.do", {
        "icdNm": "ari", "yearGap": last + 1 - first, "startYear": first, "startWeek": "36",
        "endYear": date.today().year, "endWeek": "53", "dayCheck": "1",
        "infectiousGubun": "", "subInfectious": "", "disNameArr": "", "age": ""})
    return out


def fetch(job: tuple) -> dict:
    method, url, params = job
    r = requests.request(method, url, timeout=40, **({"params": params} if method == "GET" else {"data": params}))
    r.raise_for_status()
    return r.json()          # 포털은 오류도 200 HTML로 준다 → 여기서 JSON 오류로 멈춘다


def main() -> None:
    folder = Path(f"data/raw/kdca/{date.today():%Y%m%d}/flu")
    folder.mkdir(parents=True, exist_ok=True)
    seasons = fetch(("GET", f"{FLUON}/overview", {}))["seasons"]
    todo = jobs(seasons)
    with ThreadPoolExecutor(4) as pool:      # 공공 서버라 4개씩만
        got = dict(zip(todo, pool.map(fetch, todo.values())))
    for name, body in got.items():           # 전부 성공한 뒤에만 쓴다
        (folder / f"{name}.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    print(f"{len(got)}개 저장 → {folder}")


if __name__ == "__main__":
    main()
