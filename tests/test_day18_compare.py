"""brief_compare — 숫자·단어·금지 표현의 차이를 빠짐없이 잡는지 확인한다."""
import os
import subprocess
import sys
import unicodedata

import pytest

from hc.brief_compare import clean, compare, main

BASE = "- 전년 같은 주(793명)보다 62.4% 증가했습니다 [E11·E12]\n"


def notes(original, sample):
    return [n for *_, ns in compare(original, sample)[0] for n in ns]


def test_same_is_clean():
    assert compare(BASE, BASE) == ([], BASE)


@pytest.mark.parametrize("old, new, label", [
    ("62.4%", "62.5%", "숫자"),
    ("62.4%", "-62.4%", "숫자"),
    ("793명", "793%", "숫자"),
    ("증가", "감소", "증감 방향"),
    ("E12", "E13", "근거 ID"),
    ("전년", "작년", "단어"),
    ("같은 주", "같은주", "단어"),
])
def test_each_difference_is_reported(old, new, label):
    found = notes(BASE, BASE.replace(old, new))
    assert len(found) == 1 and found[0].startswith(f"[{label}]")


@pytest.mark.parametrize("phrase", ["사상 최대", "사상최대", "역대 최고"])
def test_record_phrase_removed_with_comment(phrase):
    changes, revised = compare(BASE, BASE.replace("증가했습니다", f"증가해 {phrase} 수준입니다"))
    assert len(changes) == 1
    assert revised.splitlines()[0] == BASE.strip()
    assert "<!-- 변경사항(샘플 1줄): [금지 표현]" in revised


@pytest.mark.parametrize("word", ["처음으로", "반드시", "확실히"])
def test_adverb_removed(word):
    assert clean(f"- {word} 증가했습니다")[0] == "- 증가했습니다"


@pytest.mark.parametrize("text", ["증가할 것으로 전망됩니다", "증가가 예상됩니다", "불확실하게 증가", "역대 자료",
                                  "양성이 반드시 감염을 뜻하는 것은 아닙니다", "아직 확실히 밝혀지지 않았습니다",
                                  "사상 처음으로 1,000명을 넘었습니다", "사상 최고치를 기록했습니다"])
def test_meaning_changing_word_needs_manual_check(text):
    line, changed, left = clean(text)
    assert line == text and not changed and left
    assert any("수동 확인" in n for n in notes(text, text))


def test_missing_and_extra_lines():
    extra = "- 새로운 문장이 하나 더 있습니다\n"
    assert "추가" in notes(BASE + extra, BASE)[0]
    changes, revised = compare(BASE, BASE + extra)
    assert "삭제" in changes[0][3][0]
    assert extra.strip() not in revised.splitlines()


def test_output_never_overwrites_input(tmp_path):
    f = tmp_path / "a.md"
    f.write_text(BASE, encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        main([str(f), str(f), "-o", str(f)])
    assert e.value.code == 2 and f.read_text(encoding="utf-8") == BASE


def test_banned_word_only_on_one_side_is_reported():
    plain, strong = "- 의료기관은 신고합니다\n", "- 의료기관은 반드시 신고합니다\n"
    assert notes(plain, strong) == ["[금지 표현] '반드시' 삭제"]
    assert notes(strong, plain) == ["[금지 표현] '반드시' 추가", "[금지 표현] '반드시' 삭제 (원본에 있던 표현)"]
    assert notes(strong, strong) == ["[금지 표현] '반드시' 삭제 (원본에 있던 표현)"]


def test_spacing_reported_next_to_other_change():
    found = notes("- 환자 793명 (전주) 62.4% 증가\n", "- 환자 793명(전주) 62.5% 증가\n")
    assert [n.split("]")[0] for n in found] == ["[띄어쓰기", "[숫자"]


def test_table_rows_stay_adjacent():
    table = "| 항목 | 값 |\n|---|---|\n| 환자 | 793명 |\n| 입원 | 459명 |\n"
    assert compare(table, table) == ([], table)
    revised = compare(table, table.replace("793", "794"))[1]
    assert revised.startswith(table) and "변경사항" in revised[len(table):]


def test_decomposed_hangul_is_flagged():
    text = unicodedata.normalize("NFD", "- 반드시 증가 전망")
    assert notes(text, text)


def test_unreadable_input_is_usage_error(tmp_path):
    good, bad = tmp_path / "a.md", tmp_path / "b.md"
    good.write_text(BASE, encoding="utf-8")
    bad.write_bytes(BASE.encode("cp949"))
    for f in (bad, tmp_path / "none.md"):
        with pytest.raises(SystemExit) as e:
            main([str(good), str(f)])
        assert e.value.code == 2


def test_piped_output_in_cp949(tmp_path):
    f = tmp_path / "a.md"
    f.write_text(BASE, encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp949"}
    r = subprocess.run([sys.executable, "-m", "hc.brief_compare", str(f), str(f)], capture_output=True, env=env)
    assert r.returncode == 0 and "완전히 같음" in r.stdout.decode("utf-8")
