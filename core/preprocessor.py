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


def keep_words(before: str, after: str, protected) -> str:
    """after에서 바뀐 부분 중, before의 보호 단어(조사 붙은 형태 포함)가 들어간 곳은 before대로 되돌림.
    (규칙이 고친 말을 다시 쪼개지 않게 하거나, 단어장·무시한 오류를 교정문에서 원래대로 돌릴 때 사용)"""
    import difflib
    protected = {p.strip() for p in protected if p and p.strip()}
    if not protected:
        return after
    a, b = before.split(), after.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        chunk = " ".join(a[i1:i2])  # 바뀐 원문 부분 (여러 어절일 수 있음: '아시는분' → '아시는 분' 등)
        hit = any(p in w for w in a[i1:i2] for p in protected) or \
            any(" " in p and chunk and chunk in p for p in protected)
        if op != "equal" and hit:
            out.extend(a[i1:i2])
        else:
            out.extend(b[j1:j2])
    return " ".join(out)
