"""
[01~02강: 텍스트 전처리와 토큰화]
- 한국어 텍스트 정규화
- 문장 분절 (Sentence Boundary Detection)
- 한글 자모 분해 및 형태 분석 기초
- 토큰화 유틸리티
"""

import re
from typing import List, Tuple

# 초성, 중성, 종성 정의 (유니코드 한글 자모)
CHOSUNG_LIST = ['ㄱ', 'ㄲ', 'ㄴ', 'ㄷ', 'ㄸ', 'ㄹ', 'ㅁ', 'ㅂ', 'ㅃ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅉ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
JUNGSUNG_LIST = ['ㅏ', 'ㅐ', 'ㅑ', 'ㅒ', 'ㅓ', 'ㅔ', 'ㅕ', 'ㅖ', 'ㅗ', 'ㅘ', 'ㅙ', 'ㅚ', 'ㅛ', 'ㅜ', 'ㅝ', 'ㅞ', 'ㅟ', 'ㅠ', 'ㅡ', 'ㅢ', 'ㅣ']
JONGSUNG_LIST = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']

class TextPreprocessor:
    """텍스트 전처리 및 분절 처리기"""

    @staticmethod
    def normalize_whitespace(text: str) -> str:
        """연속된 공백과 탭/개행 정규화 (원문의 오탈자는 검사기를 위해 보존)"""
        text = re.sub(r'[\r\t\f\v]', ' ', text)
        text = re.sub(r' +', ' ', text)
        return text.strip()

    @staticmethod
    def split_sentences(text: str) -> List[str]:
        """
        문장 경계 감지 (Sentence Boundary Detection)
        마침표, 물음표, 느낌표 및 줄바꿈 기준으로 문장 분절
        """
        raw_sentences = re.split(r'([.?!~]+|\n+)', text)
        sentences = []
        current = ""
        for part in raw_sentences:
            if not part:
                continue
            if re.match(r'^[.?!~]+$', part) or '\n' in part:
                current += part
                if current.strip():
                    sentences.append(current.strip())
                current = ""
            else:
                current += part
        if current.strip():
            sentences.append(current.strip())
        return sentences if sentences else [text.strip()]

    @staticmethod
    def decompose_hangul(char: str) -> Tuple[str, str, str]:
        """한글 한 음절을 초성, 중성, 종성으로 분해"""
        if '가' <= char <= '힣':
            code = ord(char) - 0xAC00
            cho = code // (21 * 28)
            jung = (code % (21 * 28)) // 28
            jong = code % 28
            return (CHOSUNG_LIST[cho], JUNGSUNG_LIST[jung], JONGSUNG_LIST[jong])
        return (char, '', '')

    @staticmethod
    def extract_tokens(text: str) -> List[str]:
        """기본 단어 단위 토큰화"""
        return re.findall(r'[\w가-힣]+', text)
