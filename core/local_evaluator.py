"""
[07강 Evaluator–Optimizer (로컬 변형) — API 없이 KoGrammar 후보 고르기]
- Optimizer: KoGrammar가 교정 후보를 여러 개 만든다 (생성 설정을 바꿔 최대 2회 = Hard Stop)
- Evaluator: 코드로 각 후보를 검사해 통과한 것만 남긴다
    1) 옛 한글 자모(ᄏ 등)가 새로 생기지 않았는가
    2) 원문보다 지나치게 길지 않은가, 같은 단어를 반복하지 않는가
    3) 단어를 통째로 넣거나 빼거나 다른 단어로 바꾸지 않았는가 (오타 수준의 작은 수정·띄어쓰기만 허용)
    4) 앞 단계(규칙·띄어쓰기)가 이미 고친 단어를 다시 건드리지 않았는가
    5) 출력 Guardrail: 글자 유사도 ≥ 0.3, 숫자·부정어 보존
  통과한 후보 중 형태소 분석상 가장 자연스러운 것을 고르고, 원래 문장보다 자연스럽지 않으면 쓰지 않음
- KoGrammar는 피드백 글을 읽지 못하므로 '피드백으로 다시 쓰기' 대신 '평가 기준으로 후보 고르기'
"""

import difflib
from typing import Dict, Iterable, List, Optional, Tuple

from core import morph
from core.embedding import SemanticValidator
from core.preprocessor import TextPreprocessor

# 최적화 라운드별 생성 설정 (Hard Stop: 최대 2회)
_ROUNDS = [
    {"n": 4, "num_beams": 4, "repetition_penalty": 1.0},
    {"n": 4, "num_beams": 8, "repetition_penalty": 1.3},
]
_END_PUNCT = ".?!,"


def _jamo(s: str) -> str:
    return "".join("".join(TextPreprocessor.decompose_hangul(c)) for c in s)


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _has_old_jamo(s: str) -> bool:
    return any(0x1100 <= ord(c) <= 0x11FF for c in s)


def _has_adjacent_repeat(words: List[str]) -> bool:
    return any(words[i] == words[i + 1] for i in range(len(words) - 1))


def check_candidate(current: str, cand: str, protected: Iterable[str] = ()) -> Tuple[bool, str]:
    """후보 하나를 검사. (통과 여부, 탈락 이유)"""
    protected = set(protected)
    if _has_old_jamo(cand) and not _has_old_jamo(current):
        return False, "옛 자모 생성"
    if len(cand) > len(current) * 1.3 + 3:
        return False, "지나치게 긴 출력"

    a = current.split()
    b = cand.split()
    if b:  # 문장 끝 부호 차이는 무시
        b[-1] = b[-1].rstrip(_END_PUNCT) or b[-1]
    if _has_adjacent_repeat(b) and not _has_adjacent_repeat(a):
        return False, "단어 반복"

    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op == "equal":
            continue
        sa, sb = a[i1:i2], b[j1:j2]
        # 이미 고친 말(조사가 붙은 형태 포함)은 다시 건드리지 않음
        if any(p and p in w for w in sa for p in protected):
            return False, "이미 고친 단어를 다시 바꿈"
        if "".join(sa) == "".join(sb):
            continue  # 띄어쓰기만 바뀜
        if op != "replace" or len(sa) != len(sb):
            return False, "단어를 넣거나 뺌"
        for wa, wb in zip(sa, sb):
            if any(ch in _END_PUNCT for ch in wb.rstrip(_END_PUNCT)):
                return False, "단어 안에 부호 삽입"
            if wa != wb and (wb.startswith(wa) or wa.startswith(wb)):
                return False, "단어 끝에 글자를 덧붙이거나 뺌"  # 만나자→만나자자, 해→해줘
            if abs(len(wa) - len(wb)) > 1 or _edit_distance(_jamo(wa), _jamo(wb)) > 3:
                return False, "다른 단어로 바꿈"

    if not SemanticValidator.verify_semantic_preservation(current, cand)[0]:
        return False, "유사도 낮음"
    if SemanticValidator.find_critical_change(current, cand):
        return False, "숫자·부정어 변경"
    return True, ""


def proofread(checker, text: str, protected: Iterable[str] = (), verbose: bool = False) -> Dict:
    """KoGrammar 후보 생성 → 평가 → 선택. 통과 후보가 없으면 원문 유지"""
    text = text.strip()
    no_change = {"has_error": False, "original": text, "corrected": text, "errors": []}
    base_score = morph.naturalness(text)

    for round_no, cfg in enumerate(_ROUNDS, 1):
        candidates = [c for c in checker.generate_candidates(text, **cfg) if c.rstrip(_END_PUNCT) != text.rstrip(_END_PUNCT)]
        passed = []
        for cand in candidates:
            ok, why = check_candidate(text, cand, protected)
            if verbose:
                print(f"    [Evaluator {round_no}차] {'통과' if ok else '탈락(' + why + ')'}: {cand}")
            if ok:
                passed.append(cand)
        if not passed:
            continue
        # 통과 후보 중 가장 자연스러운 문장 선택 (형태소 분석 점수)
        best = max(passed, key=lambda c: morph.naturalness(c) or float("-inf"))
        best_score = morph.naturalness(best)
        if base_score is not None and best_score is not None and best_score < base_score:
            if verbose:
                print(f"    [Evaluator] 원래 문장이 더 자연스러워 교정하지 않음")
            return no_change
        errors = _diff_errors(text, best)
        return {"has_error": bool(errors), "original": text, "corrected": best, "errors": errors}

    return no_change


def _diff_errors(before: str, after: str) -> List[Dict]:
    a, b = before.split(), after.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op != "equal":
            wrong, fixed = " ".join(a[i1:i2]), " ".join(b[j1:j2])
            if wrong and fixed and wrong.rstrip(_END_PUNCT) != fixed.rstrip(_END_PUNCT):
                out.append({"wrong": wrong, "fixed": fixed.rstrip(_END_PUNCT) if j2 == len(b) else fixed,
                            "reason": "로컬 교정 모델(KoGrammar)이 제안하고 검사를 통과한 교정입니다."})
    return out
