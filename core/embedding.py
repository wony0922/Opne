"""
[03강: 텍스트의 벡터 표현과 코사인 유사도 — 출력 Guardrail]
- 자모 단위 n-gram 빈도 벡터(희소 표현, sparse vector)로 원문과 교정문을 표현
  ※ Word2Vec·문장 임베딩 같은 '학습된 의미 임베딩'이 아니라 글자 모양 기반 벡터임
- 코사인 유사도가 기준 미만이면 '엉뚱한 문장으로 바뀐 것'(LLM 환각)으로 보고 교정 보류
- 글자 유사도로는 뜻이 뒤집힌 경우(안 갈게요, 3시→5시)를 못 잡으므로
  숫자·부정어(안/못/않)가 바뀌었는지 따로 검사 (핵심 정보 보존 검사)
"""

import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple
from core.preprocessor import TextPreprocessor
from core import morph

# 띄어 쓴 부정 부사 (예: "안 갈게요", "못 가요")
_NEGATION_WORDS = {"안", "못"}
# 붙여 쓰는 부정 표현 (예: "가지 않아요"). "않되 → 안 돼"처럼 표기만 바뀌는 교정은
# 부정 표현 '개수'가 그대로라 통과함
_NEGATION_MORPHEMES = ("않",)


class SemanticValidator:
    """글자 n-gram 벡터의 코사인 유사도 + 핵심 정보(숫자·부정어) 보존 검사기"""

    @classmethod
    def _negation_changed(cls, original: str, corrected: str) -> bool:
        """부정 표현 개수가 바뀌었는지. 두 방법(글자 규칙, 형태소 분석)이 모두 '바뀜'이라 할 때만 True.
        - 글자 규칙은 '안되요→안 돼요'처럼 띄어쓰기만 바뀐 경우를 잘못 셈
        - 형태소 분석(Kiwi)은 '희안하네'(희+안하네), '않돼'처럼 맞춤법이 틀린 원문을 잘못 셈
        → 둘 다 동의할 때만 뜻이 뒤집힌 것으로 판단"""
        simple_changed = cls._negation_count(original) != cls._negation_count(corrected)
        k_orig, k_corr = morph.negation_count(original), morph.negation_count(corrected)
        if k_orig is None:
            return simple_changed
        return simple_changed and k_orig != k_corr

    @staticmethod
    def _negation_count(text: str) -> int:
        words = re.findall(r"[가-힣]+", text)
        count = sum(1 for w in words if w in _NEGATION_WORDS)
        count += sum(text.count(m) for m in _NEGATION_MORPHEMES)
        return count

    @classmethod
    def find_critical_change(cls, original: str, corrected: str) -> Optional[str]:
        """교정 과정에서 숫자나 부정 표현이 바뀌었으면 그 이유를, 아니면 None을 반환"""
        if Counter(re.findall(r"\d+", original)) != Counter(re.findall(r"\d+", corrected)):
            return "숫자가 바뀌었습니다"
        if cls._negation_changed(original, corrected):
            return "부정 표현(안·못·않)이 더해지거나 빠졌습니다"
        return None

    @staticmethod
    def text_to_jamo_string(text: str) -> str:
        """한글 음절을 자모 스트림으로 분해 (01~02강 자모 전처리 결합)"""
        jamo_chars = []
        for ch in text.replace(" ", ""):
            cho, jung, jong = TextPreprocessor.decompose_hangul(ch)
            jamo_chars.append(cho + jung + jong)
        return "".join(jamo_chars)

    @classmethod
    def text_to_char_ngram_vector(cls, text: str, n: int = 3) -> Dict[str, float]:
        """자모 단위 N-gram 빈도 벡터 생성 (한국어 음절 및 오탈자 변화에 정밀한 임베딩)"""
        jamo_text = cls.text_to_jamo_string(text)
        if len(jamo_text) < n:
            ngrams = [jamo_text] if jamo_text else ["_"]
        else:
            ngrams = [jamo_text[i:i+n] for i in range(len(jamo_text) - n + 1)]
        
        counts = Counter(ngrams)
        # L2 정규화
        total_sq = sum(v * v for v in counts.values())
        norm = math.sqrt(total_sq) if total_sq > 0 else 1.0
        return {k: v / norm for k, v in counts.items()}

    @staticmethod
    def cosine_similarity(vec1: Dict[str, float], vec2: Dict[str, float]) -> float:
        """두 희소 벡터 간 코사인 유사도 계산"""
        common_keys = set(vec1.keys()) & set(vec2.keys())
        dot_product = sum(vec1[k] * vec2[k] for k in common_keys)
        return float(dot_product)

    @classmethod
    def verify_semantic_preservation(cls, original: str, corrected: str, threshold: float = 0.30) -> Tuple[bool, float]:
        """
        맞춤법 교정문이 원문의 핵심 의미를 보존하는지 검증
        (환각이나 엉뚱한 문장 생성 방지)
        """
        if not original or not corrected:
            return False, 0.0
        
        # 짧은 단어나 어절(자모 12자 미만)은 2-gram, 긴 문장은 3-gram 적용
        orig_jamo = cls.text_to_jamo_string(original)
        n = 2 if len(orig_jamo) < 12 else 3

        vec_orig = cls.text_to_char_ngram_vector(original, n=n)
        vec_corr = cls.text_to_char_ngram_vector(corrected, n=n)
        sim = cls.cosine_similarity(vec_orig, vec_corr)
        is_valid = sim >= threshold
        return is_valid, sim
