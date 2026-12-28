"""Day18 브리핑 비교기 — 원본(기준)과 샘플을 줄·단어·숫자 단위로 대조하고, 변경사항 주석이 달린 수정본을 만든다.

쓰는 법:  uv run python -m hc.brief_compare 원본.md 샘플.md [-o 수정본.md]
종료 코드: 0 = 완전히 같음 · 1 = 다른 점 또는 금지 표현 있음 · 2 = 사용법 오류

'의미가 같다'는 추측하지 않는다. 글자가 하나라도 다른 단어는 모두 다른 점으로 보고한다.
"""
import argparse
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from hc.brief_check import BANNED            # 금지 표현 목록은 검증기와 한곳에서 관리

# 문장이 깨지지 않게 자동으로 고칠 수 있는 표현만 둔다: (찾을 표현, 바꿀 표현)
# 전망·예상·때문·불확실 등은 지우면 뜻이 바뀌므로 여기 넣지 않고 '수동 확인'으로 남긴다.
RECORD = r"(?:사상|역대)\s*(?:최대|최고|최다|최저|최소)(?:치)?"
RULES = [
    (re.compile(rf"(증가|감소)(?:해|하여|하며)\s*{RECORD}\s*(?:수준|기록)?입니다"), r"\1했습니다"),
    (re.compile(r"(?<!사상 )처음으로\s+"), ""),
    (re.compile(r"반드시\s+"), ""),
    (re.compile(r"(?<!불)확실(?:히|하게)\s+"), ""),
]
# 부정문에서는 '반드시 ~는 아니다' → '~는 아니다'처럼 뜻이 뒤집히므로 자동으로 고치지 않는다
NEGATIVE = re.compile(r"않|아니|아닙|아닌|없|못|(?<![가-힣])안\s")
# 띄어쓰기를 바꿔 써도('사상최대') 찾는다
BANNED_RE = re.compile("|".join([RECORD] + [r"\s*".join(map(re.escape, w.split())) for w in BANNED]))
# 비교 단위: 근거 ID / 숫자+단위 / 낱말 / 빈칸 / 기호 한 글자 — 모든 글자가 어딘가에 속한다
TOKEN = re.compile(r"E\d{2}|[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|[가-힣]+)?|[^\W\d_]+|\s+|.")
MIN_SIMILAR = 0.5                            # 이보다 덜 비슷한 줄은 서로 다른 문장으로 본다


def clean(line: str) -> tuple[str, list[str], list[str]]:
    """금지 표현을 고친다 → (고친 줄, 변경 기록, 자동으로 못 고친 표현)"""
    notes = []
    for pattern, to in [] if NEGATIVE.search(line) else RULES:
        for m in pattern.finditer(line):
            after = m.expand(to)
            what = f"'{m[0].strip()}' → '{after}'" if after else f"'{m[0].strip()}' 삭제"
            notes.append(f"[금지 표현] {what}")
        line = pattern.sub(to, line)
    return line, notes, BANNED_RE.findall(line)


def kind(text: str) -> str:
    """다른 부분의 종류 이름"""
    if not text.strip():
        return "띄어쓰기"
    if BANNED_RE.search(text):
        return "금지 표현"
    if re.search(r"E\d{2}", text):
        return "근거 ID"
    if re.search(r"\d", text):
        return "숫자"
    if re.search(r"증가|감소", text):
        return "증감 방향"
    return "단어" if re.search(r"\w", text) else "기호"


def diff_words(sample: str, original: str) -> list[str]:
    """샘플 줄 → 원본 줄로 바꿔야 할 곳을 단어·숫자 단위로 적는다."""
    a, b = list(TOKEN.finditer(sample)), list(TOKEN.finditer(original))
    ops = SequenceMatcher(None, [m[0] for m in a], [m[0] for m in b], autojunk=False).get_opcodes()
    notes = []
    for op, i1, i2, j1, j2 in ops:
        if op == "equal":
            continue
        old = "".join(m[0] for m in a[i1:i2])
        new = "".join(m[0] for m in b[j1:j2])
        name = kind(old + " " + new)
        if name == "띄어쓰기":                # 빈칸만 다르면 앞뒤 낱말을 붙여 보여 준다
            left, right = (a[i1 - 1][0] if i1 else ""), (a[i2][0] if i2 < len(a) else "")
            old, new = left + old + right, left + new + right
        else:
            old, new = old.strip(), new.strip()
        what = f"'{old}' → '{new}'" if old and new else f"'{old}' 삭제" if old else f"'{new}' 추가"
        notes.append(f"[{name}] {what}")
    return notes


def pair_lines(original: list[str], sample: list[str]) -> list[tuple]:
    """순서를 지키며 가장 비슷한 줄끼리 짝짓는다 → [(원본 번호|None, 샘플 번호|None)]"""
    n, m = len(original), len(sample)
    sim = [[SequenceMatcher(None, o, s, autojunk=False).ratio() for s in sample] for o in original]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1])
            if sim[i][j] >= MIN_SIMILAR:
                best[i][j] = max(best[i][j], sim[i][j] + best[i + 1][j + 1])
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        if sim[i][j] >= MIN_SIMILAR and best[i][j] == sim[i][j] + best[i + 1][j + 1]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            pairs.append((i, None))
            i += 1
        else:
            pairs.append((None, j))
            j += 1
    return pairs + [(k, None) for k in range(i, n)] + [(None, k) for k in range(j, m)]


def numbered(text: str) -> list[tuple]:
    """→ [(줄 번호, 줄, 바로 앞이 빈 줄인가)] (빈 줄은 뺀다)"""
    lines = [""] + [s.rstrip() for s in unicodedata.normalize("NFC", text).splitlines()]
    return [(i, s, not lines[i - 1]) for i, s in enumerate(lines) if s]


def compare(original: str, sample: str) -> tuple[list[tuple], str]:
    """→ ([(위치, 샘플 줄, 수정 줄, 변경 기록)], 주석이 달린 수정본)"""
    o_lines, s_lines = numbered(original), numbered(sample)
    changes, out, waiting = [], [], []       # waiting: 표 중간에 넣으면 표가 깨지는 주석
    for oi, si in pair_lines([x[1] for x in o_lines], [x[1] for x in s_lines]):
        before = s_lines[si][1] if si is not None else ""
        where = f"샘플 {s_lines[si][0]}줄" if si is not None else f"원본 {o_lines[oi][0]}줄"
        if oi is None:                       # 원본에 없는 문장 → 뺀다
            after, notes = "", ["[문장] 원본에 없는 문장 삭제: " + before]
        else:
            _, base, gap = o_lines[oi]
            notes = ["[문장] 샘플에 빠진 문장 추가"] if si is None else diff_words(before, base)
            after, fixed, left = clean(base)  # 원본 자체에 있는 금지 표현도 고친다
            notes += [f"{n} (원본에 있던 표현)" for n in fixed]
            notes += [f"[수동 확인] '{w}' — 자동으로 고치면 뜻이 바뀔 수 있음" for w in left]
            if not after.startswith("|"):
                out += waiting
                waiting = []
            if out and gap:
                out.append("")
            out.append(after)
        if notes:
            changes.append((where, before, after, notes))
            indent = "  " if (after or before).startswith("- ") else ""
            comments = [f"{indent}<!-- 변경사항({where}): {n.replace('--', '—')} -->" for n in notes]
            in_table = bool(out) and out[-1].startswith("|")
            (waiting if in_table else out).extend(comments)
    return changes, "\n".join(out + waiting) + "\n"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="원본과 샘플 브리핑을 비교한다")
    ap.add_argument("original", type=Path, help="기준이 되는 원본")
    ap.add_argument("sample", type=Path, help="검사할 샘플")
    ap.add_argument("-o", "--output", type=Path, help="변경사항 주석이 달린 수정본을 저장할 파일")
    args = ap.parse_args(argv)
    if args.output and args.output.resolve() in (args.original.resolve(), args.sample.resolve()):
        ap.error("수정본은 원본·샘플과 다른 파일 이름이어야 합니다")
    try:
        original, sample = read(args.original), read(args.sample)
    except (OSError, UnicodeDecodeError) as e:
        ap.error(f"파일을 읽을 수 없습니다(경로와 UTF-8 저장 여부 확인): {e}")
    changes, revised = compare(original, sample)
    for where, before, after, notes in changes:
        print(f"❌ {where}\n   샘플: {before or '(없음)'}\n   수정: {after or '(삭제)'}")
        for n in notes:
            print(f"   · {n}")
    print(f"다른 곳 {len(changes)}줄" if changes else "✅ 완전히 같음 — 다른 곳 0줄")
    if args.output:
        args.output.write_text(revised, encoding="utf-8")
        print(f"수정본 저장: {args.output}")
    return 1 if changes else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # 파이프로 넘길 때도 ✅·❌ 출력
    sys.exit(main())
