"""
[02강: 텍스트 전처리 · 토큰화 — 형태소 분석]
- 로컬 오픈소스 형태소 분석기 Kiwi(kiwipiepy) 래퍼. API 없이 동작
- space_insert_only(): 빠진 띄어쓰기만 채움 (있는 띄어쓰기는 지우지 않음 → 오탐 방지)
- negation_count(): 부정 표현(안·못 부사, 보조용언 않-) 개수. "안돼"와 "안 돼"를 같게 셈
- naturalness(): 문장이 얼마나 자연스러운지 점수 (로컬 Evaluator에서 후보 비교용)
- Kiwi가 설치돼 있지 않으면 모든 함수가 '판단 보류' 값을 돌려줘 기존 동작을 유지
"""

import threading
from typing import Optional

try:
    from kiwipiepy import Kiwi
    HAS_KIWI = True
except Exception:
    HAS_KIWI = False

_kiwi = None
_lock = threading.Lock()


def get_kiwi():
    global _kiwi
    if not HAS_KIWI:
        return None
    with _lock:
        if _kiwi is None:
            _kiwi = Kiwi()
        return _kiwi


def space_insert_only(text: str) -> str:
    """Kiwi 띄어쓰기 결과에서 '새로 띄운 곳'만 반영. 원래 있던 공백은 그대로 둠"""
    kiwi = get_kiwi()
    if kiwi is None or not text.strip():
        return text
    with _lock:
        spaced = kiwi.space(text, reset_whitespace=False)
    if spaced.replace(" ", "") != text.replace(" ", ""):
        return text  # 글자 자체가 바뀌면 신뢰하지 않음

    # 공백을 뺀 글자 기준으로, 각 글자 뒤에 공백이 있는지 원문·Kiwi 결과를 합침(합집합)
    def space_after(s: str):
        flags, chars = [], []
        for ch in s:
            if ch == " ":
                if flags:
                    flags[-1] = True
            else:
                chars.append(ch)
                flags.append(False)
        return chars, flags

    chars, orig_flags = space_after(text)
    _, kiwi_flags = space_after(spaced)

    # Kiwi가 새로 띄운 곳 중 '확실한 경우'만 채택:
    #  - 뒤가 의존명사(NNB: 수·것·거·분·지·데·적·리·만큼·주 …)  예) 할수 → 할 수, 그런것 → 그런 것
    #  - 앞이 관형사형 어미(ETM)·관형사(MM)·의존명사(NNB)         예) 이런일 → 이런 일, 수있어 → 수 있어
    # 일반 명사끼리 쪼개기(눈쌀 → 눈 쌀, 주야장천 → 주야 장천)나 부사 뒤 띄우기(다했어 → 다 했어)는 버림
    with _lock:
        tokens = kiwi.tokenize(spaced)

    def tags_around(pos: int):
        prev_tag = next_tag = None
        for t in tokens:
            if t.start + t.len <= pos:
                prev_tag = t.tag
            elif t.start > pos and next_tag is None:
                next_tag = t.tag
        return prev_tag, next_tag

    out, spaced_pos = [], 0
    for idx, (ch, a, b) in enumerate(zip(chars, orig_flags, kiwi_flags)):
        out.append(ch)
        spaced_pos = spaced.index(ch, spaced_pos) + 1
        if a:
            out.append(" ")
        elif b and idx < len(chars) - 1:
            prev_tag, next_tag = tags_around(spaced_pos)
            if next_tag == "NNB" or prev_tag in ("ETM", "MM", "NNB"):
                out.append(" ")
    result = "".join(out).rstrip()
    # 원문 앞뒤 공백 형태 유지
    lead = text[: len(text) - len(text.lstrip())]
    return lead + result


def negation_count(text: str) -> Optional[int]:
    """부정 부사 '안'·'못'(MAG)과 보조용언 '않-'(VX)의 개수. Kiwi가 없으면 None"""
    kiwi = get_kiwi()
    if kiwi is None:
        return None
    with _lock:
        tokens = kiwi.tokenize(text)
    return sum(1 for t in tokens
               if (t.form in ("안", "못") and t.tag == "MAG") or (t.form == "않" and t.tag.startswith("VX")))


def naturalness(text: str) -> Optional[float]:
    """형태소 분석 점수(로그 확률)를 형태소 수로 나눈 값. 클수록 자연스러운 문장"""
    kiwi = get_kiwi()
    if kiwi is None or not text.strip():
        return None
    with _lock:
        tokens, score = kiwi.analyze(text, top_n=1)[0]
    return score / max(len(tokens), 1)
