"""
[01~02강: 텍스트 전처리 - 두벌식 한글 키스트로크 오토마타]
- Windows pynput에서 IME 조합 중 영문 자판으로 들어오는 키스트로크를
  완성형 한글 음절로 실시간 복원 및 조립
"""

CHOSUNG = ['ㄱ', 'ㄲ', 'ㄴ', 'ㄷ', 'ㄸ', 'ㄹ', 'ㅁ', 'ㅂ', 'ㅃ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅉ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
JUNGSUNG = ['ㅏ', 'ㅐ', 'ㅑ', 'ㅒ', 'ㅓ', 'ㅔ', 'ㅕ', 'ㅖ', 'ㅗ', 'ㅘ', 'ㅙ', 'ㅚ', 'ㅛ', 'ㅜ', 'ㅝ', 'ㅞ', 'ㅟ', 'ㅠ', 'ㅡ', 'ㅢ', 'ㅣ']
JONGSUNG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']

# 영문 자판 -> 한글 자모 매핑
ENG_KEY_MAP = {
    'q': 'ㅂ', 'Q': 'ㅃ', 'w': 'ㅈ', 'W': 'ㅉ', 'e': 'ㄷ', 'E': 'ㄸ',
    'r': 'ㄱ', 'R': 'ㄲ', 't': 'ㅅ', 'T': 'ㅆ', 'y': 'ㅛ', 'u': 'ㅕ',
    'i': 'ㅑ', 'o': 'ㅐ', 'O': 'ㅒ', 'p': 'ㅔ', 'P': 'ㅖ', 'a': 'ㅁ',
    's': 'ㄴ', 'd': 'ㅇ', 'f': 'ㄹ', 'g': 'ㅎ', 'h': 'ㅗ', 'j': 'ㅓ',
    'k': 'ㅏ', 'l': 'ㅣ', 'z': 'ㅋ', 'x': 'ㅌ', 'c': 'ㅊ', 'v': 'ㅍ',
    'b': 'ㅠ', 'n': 'ㅜ', 'm': 'ㅡ'
}

# 이중 모음 결합
COMPOUND_VOWEL = {
    ('ㅗ', 'ㅏ'): 'ㅘ', ('ㅗ', 'ㅐ'): 'ㅙ', ('ㅗ', 'ㅣ'): 'ㅚ',
    ('ㅜ', 'ㅓ'): 'ㅝ', ('ㅜ', 'ㅔ'): 'ㅞ', ('ㅜ', 'ㅣ'): 'ㅟ',
    ('ㅡ', 'ㅣ'): 'ㅢ'
}

# 이중 종성 결합
COMPOUND_CONSONANT = {
    ('ㄱ', 'ㅅ'): 'ㄳ', ('ㄴ', 'ㅈ'): 'ㄵ', ('ㄴ', 'ㅎ'): 'ㄶ',
    ('ㄹ', 'ㄱ'): 'ㄺ', ('ㄹ', 'ㅁ'): 'ㄻ', ('ㄹ', 'ㅂ'): 'ㄼ',
    ('ㄹ', 'ㅅ'): 'ㄽ', ('ㄹ', 'ㅌ'): 'ㄾ', ('ㄹ', 'ㅍ'): 'ㄿ',
    ('ㄹ', 'ㅎ'): 'ㅀ', ('ㅂ', 'ㅅ'): 'ㅄ'
}

class HangulAutomata:
    """영문 키스트로크 스트림을 한글로 합성하는 오토마타"""

    @classmethod
    def assemble(cls, keystrokes: str) -> str:
        """영문 키스트로크 문자열을 한글 음절 문자열로 변환"""
        jamo_list = []
        for ch in keystrokes:
            if ch in ENG_KEY_MAP:
                jamo_list.append(ENG_KEY_MAP[ch])
            else:
                jamo_list.append(ch)

        # 자모 리스트를 완성형 음절로 결합
        result = []
        i = 0
        n = len(jamo_list)

        while i < n:
            c = jamo_list[i]
            # 초성인지 확인
            if c in CHOSUNG:
                cho_idx = CHOSUNG.index(c)
                # 다음이 중성인지 확인
                if i + 1 < n and jamo_list[i+1] in JUNGSUNG:
                    jung = jamo_list[i+1]
                    i += 2
                    # 복합 모음 확인 (예: ㅗ + ㅏ = ㅘ)
                    if i < n and (jung, jamo_list[i]) in COMPOUND_VOWEL:
                        jung = COMPOUND_VOWEL[(jung, jamo_list[i])]
                        i += 1
                    
                    jung_idx = JUNGSUNG.index(jung)
                    jong_idx = 0

                    # 종성 후보 확인
                    if i < n and jamo_list[i] in JONGSUNG:
                        # 하지만 그 다음 글자가 모음이면, 이 자음은 다음 음절의 초성이 되어야 함
                        if i + 1 < n and jamo_list[i+1] in JUNGSUNG:
                            pass # 다음 음절로 넘김
                        else:
                            jong = jamo_list[i]
                            i += 1
                            # 복합 종성 확인 (예: ㄱ + ㅅ = ㄳ)
                            if i < n and (jong, jamo_list[i]) in COMPOUND_CONSONANT:
                                if i + 1 < n and jamo_list[i+1] in JUNGSUNG:
                                    # 복합 자음의 두 번째 자음이 다음 음절의 초성
                                    pass
                                else:
                                    jong = COMPOUND_CONSONANT[(jong, jamo_list[i])]
                                    i += 1
                            jong_idx = JONGSUNG.index(jong)

                    code = 0xAC00 + (cho_idx * 21 + jung_idx) * 28 + jong_idx
                    result.append(chr(code))
                else:
                    result.append(c)
                    i += 1
            else:
                result.append(c)
                i += 1

        return "".join(result)

    @classmethod
    def convert_if_hangul_keystroke(cls, raw_text: str) -> str:
        """
        문장 내 각 어절/단어를 정밀 분석하여:
        - 순수 영단어(tab, workflow, git, commit 등)는 영어 그대로 보존!
        - 한글을 영타로 잘못 친 것(wjgmlskfk, dkssyghktpdy 등)만 한글로 변환.
        """
        import re
        tokens = re.split(r'(\s+|[^\w\s])', raw_text)
        out = []
        for tok in tokens:
            if not tok or tok.isspace() or not tok.isalnum():
                out.append(tok)
                continue

            # 순수 영문 알파벳 토큰인 경우
            if tok.isascii() and any(c.isalpha() for c in tok):
                assembled = cls.assemble(tok)
                syllables = [c for c in assembled if 0xAC00 <= ord(c) <= 0xD7A3]
                isolated = [c for c in assembled if 0x3131 <= ord(c) <= 0x318E]
                total = len(syllables) + len(isolated)

                # 한글 영타의 명확한 조건:
                # 1. 3글자 이하(tab, git 등)이거나 불완전 자모(ㅅ, ㅠ 등)가 남으면 무조건 영어 유지!
                # 2. 완성된 음절이 2개 이상이고 불완전 자모가 없을 때만 한글 영타로 확정 (예: wjgmlskfk -> 저희나라)
                if total >= 2 and len(syllables) >= 2 and len(isolated) == 0:
                    out.append(assembled)
                else:
                    out.append(tok)
            else:
                out.append(tok)

        return "".join(out)
