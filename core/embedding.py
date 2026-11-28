"""
[03~04강: 워드 임베딩과 문장 임베딩 & Transformer 구조]
- N-gram 및 문자 기반 벡터 표현
- 코사인 유사도(Cosine Similarity) 계산
- 원문-교정문 간 의미 왜곡 방지 검증 (Semantic Preservation Verification)
"""

import math
from collections import Counter
from typing import Dict, List, Tuple
from core.preprocessor import TextPreprocessor

class SemanticValidator:
    """임베딩 및 코사인 유사도 기반 의미 검증기"""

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
    def verify_semantic_preservation(cls, original: str, corrected: str, threshold: float = 0.50) -> Tuple[bool, float]:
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
