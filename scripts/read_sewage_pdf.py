"""하수 기반 감염병 감시 주간 분석보고(PDF)의 그림에서 값을 읽는다 — 보고서에 숫자표가 없기 때문.

실행: uv run --with pymupdf python scripts/read_sewage_pdf.py <보고서.pdf> --last-week 50
받는 곳: 감염병포털 › 간행물·소식지 › 하수감시 (BD_selectBbsList.do?q_bbsSn=1010&q_clsfNo=4)

- 전국 농도: 막대 높이 ÷ 눈금 간격. 화소 하나가 y축 최댓값의 약 1/440 이라 그만큼은 틀릴 수 있다(근삿값).
- 시·도 등급: 표 칸의 색(5단계)과 화살표 색(증가=빨강, 감소=파랑).
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import pymupdf

SIDO = "서울 부산 대구 인천 광주 대전 울산 세종 경기 강원 충북 충남 전북 전남 경북 경남 제주".split()
VIRUS = ["코로나19", "인플루엔자", "노로바이러스"]
Y_MAX = [10_000, 200_000, 2_000_000]          # 보고서 y축 최댓값(코로나19, 인플루엔자, 노로). 축이 바뀌면 고친다
LEVEL_RGB = {1: (0, 102, 255), 2: (77, 195, 255), 3: (46, 155, 110), 4: (255, 192, 0), 5: (192, 0, 0)}


def pixels(doc, xref: int) -> np.ndarray:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(doc, xref))
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(int)


def groups(mask: np.ndarray) -> list[tuple[int, int]]:
    """True 가 이어지는 구간들의 (시작, 끝)."""
    edge = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(edge[::2], edge[1::2] - 1))


def bar_values(img: np.ndarray, y_max: float) -> list[float]:
    dark = img.max(axis=2) < 90
    axis_x = int(np.argmax(dark[:, : img.shape[1] // 5].sum(axis=0)))       # y축: 가장 긴 세로줄
    ys = np.flatnonzero(dark[:, axis_x])
    top, base = ys.min(), ys.max()
    # x축 선 아래로 눈금이 조금 내려가므로, 가장 긴 가로줄을 0으로 잡는다
    base = int(np.argmax(dark.sum(axis=1)))
    color = (img.max(axis=2) - img.min(axis=2)) > 60
    area = color[:base, axis_x + 2:]
    row = area[base - 2]                                                    # 바닥 바로 위 — 모든 막대가 걸린다
    bars = [(a, b) for a, b in groups(row) if b - a > 10]
    return [(base - np.flatnonzero(area[:, (a + b) // 2]).min()) / (base - top) * y_max for a, b in bars]


def level_table(img: np.ndarray) -> pd.DataFrame:
    w = img.shape[1]
    centers = [(0.17, 0.33), (0.47, 0.63), (0.775, 0.935)]            # (등급 칸, 화살표 칸) 가로 위치 비율
    colored = (img.max(axis=2) - img.min(axis=2)) > 100
    rows = [g for g in groups(colored[:, int(w * centers[0][0])]) if g[1] - g[0] > 15]   # 칸 사이 검은 선이 행을 가른다
    if len(rows) != len(SIDO):
        raise SystemExit(f"시·도 표가 {len(SIDO)}행이어야 하는데 {len(rows)}행입니다(빈칸 지역이 있으면 직접 확인)")
    out = []
    for name, (y0, y1) in zip(SIDO, rows):
        for virus, (cx, ax) in zip(VIRUS, centers):
            rgb = np.median(img[y0 + 8:y1 - 8, int(w * cx) - 20:int(w * cx) + 20].reshape(-1, 3), axis=0)
            dist = {k: np.abs(rgb - v).sum() for k, v in LEVEL_RGB.items()}
            level = min(dist, key=dist.get)
            if dist[level] > 90:
                level = None                                                # 흰 칸 = 데이터 없음
            cell = img[y0 + 5:y1 - 5, int(w * ax) - 30:int(w * ax) + 30].reshape(-1, 3)
            strong = cell[(cell.max(axis=1) - cell.min(axis=1)) > 120]
            arrow = "변화 없음" if len(strong) < 20 else "증가" if strong[:, 0].mean() > strong[:, 2].mean() else "감소"
            out.append([name, virus, level, arrow])
    return pd.DataFrame(out, columns=["시도", "병원체", "농도등급", "전주대비"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pdf", type=Path)
    p.add_argument("--last-week", type=int, required=True, help="그래프 마지막 막대의 주차")
    p.add_argument("--out", type=Path, default=Path("data/processed"))
    args = p.parse_args()
    doc = pymupdf.open(args.pdf)

    charts = sorted(((doc[1].get_image_rects(x[0])[0].y0, x[0]) for x in doc[1].get_images(full=True)
                     if x[2] > 1000))
    if len(charts) != 3:
        raise SystemExit(f"2쪽 그래프가 3개여야 하는데 {len(charts)}개입니다. 보고서 형식을 확인하세요")
    values = {v: bar_values(pixels(doc, x), m) for v, (_, x), m in zip(VIRUS, charts, Y_MAX)}
    if len({len(v) for v in values.values()}) != 1:
        raise SystemExit(f"막대 수가 서로 다릅니다: { {k: len(v) for k, v in values.items()} }")
    n = len(values["인플루엔자"])
    nat = pd.DataFrame({"주": range(args.last_week - n + 1, args.last_week + 1)})
    for v, m in zip(VIRUS, Y_MAX):
        unit = m // 1000                                                    # 읽을 수 있는 정밀도만큼만 남긴다
        nat[v] = [int(round(x / unit) * unit) for x in values[v]]
    nat.to_csv(args.out / "day17_sewage_national.csv", index=False, encoding="utf-8-sig")

    table = max(doc[0].get_images(full=True), key=lambda x: x[2] * x[3])[0]
    sido = level_table(pixels(doc, table))
    sido.to_csv(args.out / "day17_sewage_sido.csv", index=False, encoding="utf-8-sig")
    print(nat.to_string(index=False))
    print(sido.pivot(index="시도", columns="병원체", values="농도등급").loc[SIDO].to_string())
    print(sido.pivot(index="시도", columns="병원체", values="전주대비").loc[SIDO].to_string())


if __name__ == "__main__":
    main()
