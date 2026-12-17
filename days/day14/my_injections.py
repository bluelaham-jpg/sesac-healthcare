"""내가 넣는 오류 5개 — Day14 7교시 오류 주입 대결 (이 파일은 내가 고친다)

규칙: 함수 이름은 inject_ 로 시작, 깨끗한 표 d(12-10 파일 앞 200행 복사본, 대장 200행)를 받아 망가뜨린 표를 돌려준다.
      아래 5개는 견본이다. 하나씩 바꿔서 게이트가 '놓치는' 오류를 찾아보자. (d.loc[행, "열"] = 값)
"""
import math


def inject_1(d):
    """나이에 음수"""
    d.loc[7, "age"] = -3
    return d


def inject_2(d):
    """검사기관 코드 오타(L09 → L9)"""
    d.loc[7, "lab_code"] = "L9"
    return d


def inject_3(d):
    """보고일 날짜 형식이 다름(2026/12/10)"""
    d.loc[7, "report_date"] = "2026/12/10"
    return d


def inject_4(d):
    """행 3개가 전송 중에 사라짐"""
    return d.drop(index=[7, 8, 9])


def inject_5(d):
    """양성 한 명을 음성으로 바꿔 적음(Ct 값도 지움)"""
    i = d.index[d["result"] == "양성"][0]
    d.loc[i, "result"] = "음성"
    d.loc[i, "ct_value"] = math.nan
    return d
