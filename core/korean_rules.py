"""
[01~02강 전처리 & 05강 규칙 기반 한국어 맞춤법 교정 엔진]
- 1. 단어 사이 또는 끝에 오타로 끼어든 단독 자모 교정 (예: 밥ㅂ을 -> 밥을, 에듀아이티ㅜ -> 에듀아이티)
- 2. ㅂ 불규칙 활용 오류 (반가어 -> 반가워, 고마어 -> 고마워 등)
- 3. 받침 탈락/소리나는 대로 표기 (업어 -> 없어, 잇어 -> 있어, 갓어 -> 갔어 등)
- 4. 비표준 어미 교정 (먹자구나 -> 먹자꾸나 등)
- 5. 되/돼, 안/않 혼동 표기 (안되 -> 안 돼, 되요 -> 돼요 등)
"""

import re
from typing import List, Dict, Tuple

# 1. ㅂ 불규칙 활용 오류 매핑 (원형 어간 + 어미)
B_IRREGULAR_PATTERNS = [
    (r'반가어(요)?', r'반가워\1', "'반갑다'의 활용형은 '반가워(요)'가 맞습니다. (ㅂ 불규칙)"),
    (r'고마어(요)?', r'고마워\1', "'고맙다'의 활용형은 '고마워(요)'가 맞습니다. (ㅂ 불규칙)"),
    (r'어려어(요)?', r'어려워\1', "'어렵다'의 활용형은 '어려워(요)'가 맞습니다."),
    (r'쉬어(요)?', r'쉬워\1', "'쉽다'의 활용형은 '쉬워(요)'가 맞습니다."),
    (r'귀여어(요)?', r'귀여워\1', "'귀엽다'의 활용형은 '귀여워(요)'가 맞습니다."),
    (r'더어(요)?', r'더워\1', "'덥다'의 활용형은 '더워(요)'가 맞습니다."),
    (r'추어(요)?', r'추워\1', "'춥다'의 활용형은 '추워(요)'가 맞습니다."),
    (r'아름다어(요)?', r'아름다워\1', "'아름답다'의 활용형은 '아름다워(요)'가 맞습니다."),
    (r'가까어(요)?', r'가까워\1', "'가깝다'의 활용형은 '가까워(요)'가 맞습니다."),
    (r'괴로어(요)?', r'괴로워\1', "'괴롭다'의 활용형은 '괴로워(요)'가 맞습니다."),
]

# 2. 받침 탈락 및 소리 표기 오류 (쌍받침, 복합받침)
BATCHIM_PATTERNS = [
    (r'\b업어(요|서|도|진|면)?', r'없어\1', "'없다'의 어간 '없-'에 어미가 붙을 때는 '없어'로 적습니다."),
    (r'\b업(다|네|고|지|죠|던|는)', r'없\1', "'없다'는 '없-'으로 적어야 표준어입니다."),
    (r'\b업엉\b', '없어', "'없어'의 변형 또는 오탈자입니다."),
    (r'\b잇어(요|서|도|면)?', r'있어\1', "'있다'의 어간 '있-'에 어미가 붙을 때는 '있어'로 적습니다."),
    (r'\b잇(다|네|고|지|죠|던|는)', r'있\1', "'있다'는 쌍시옷 받침 '있-'으로 적습니다."),
    (r'\b이써(요)?', r'있어\1', "소리 나는 대로 적은 표기입니다. '있어'가 바른 표기입니다."),
    (r'\b갓어(요)?', r'갔어\1', "'가다'의 과거형은 '갔어'입니다."),
    (r'\b가써(요)?', r'갔어\1', "소리 나는 대로 적은 표기입니다. '갔어'가 바른 표기입니다."),
    (r'\b왓어(요)?', r'왔어\1', "'오다'의 과거형은 '왔어'입니다."),
    (r'\b와써(요)?', r'왔어\1', "소리 나는 대로 적은 표기입니다. '왔어'가 바른 표기입니다."),
    (r'\b햇어(요)?', r'했어\1', "'하다'의 과거형은 '했어'입니다."),
    (r'\b해써(요)?', r'했어\1', "'했어'로 적어야 올바릅니다."),
    (r'\b햇(다|네|죠|던|음)', r'했\1', "'하다'의 과거형 어간은 '했-'입니다."),
    (r'\b됫어(요)?', r'됐어\1', "'되어'의 준말은 '됐'이므로 '됐어'로 적습니다."),
    (r'\b됫(다|네|죠|던|음)', r'됐\1', "'되어'의 준말은 '됐'입니다."),
    (r'\b조아(요)?', r'좋아\1', "'좋다'의 활용형은 '좋아'입니다."),
    (r'\b시러(요)?', r'싫어\1', "'싫다'의 활용형은 '싫어'입니다."),
    (r'\b마자(요)?', r'맞아\1', "'맞다'의 활용형은 '맞아'입니다."),
    (r'\b가타(요)?', r'같아\1', "'같다'의 활용형은 '같아'입니다."),
    (r'\b마싯(어|다|네|는|죠)', r'맛있\1', "'맛있다'는 '맛'과 '있다'가 결합된 말입니다."),
    (r'\b재밋(어|다|네|는|죠)', r'재밌\1', "'재미있다'의 준말은 '재밌다'입니다."),
    (r'\b어떠케\b', '어떡해', "'어떡해'가 바른 표기입니다."),
    (r'\b어뜨케\b', '어떡해', "'어떡해'가 바른 표기입니다."),
]

# 3. 비표준 어미 및 표현 교정
EOMI_PATTERNS = [
    (r'([가-힣]+)자구나\b', r'\1자꾸나', "약속/권유를 나타내는 종결 어미는 '-자꾸나'가 표준어입니다."),
    (r'([가-힣]+)자나\b', r'\1잖아', "이유를 나타내는 종결 어미는 '-잖아'가 바른 표기입니다."),
    (r'하구\b', '하고', "'하고'의 구어적 비표준 표기입니다."),
    (r'어쩌자구\b', '어쩌자고', "'어쩌자고'가 표준어입니다."),
]

# 4. 고정 어휘 오류 사전
EXACT_WORD_MISTAKES = {
    "됄까요": ("될까요", "'되-' 뒤에 의문형 어미 '-ㄹ까요'가 결합한 형태입니다."),
    "되요": ("돼요", "'되어요'의 준말은 '돼요'입니다."),
    "안되": ("안 돼", "'되다'의 어간 '되-'는 단독 종결형으로 쓸 수 없으며 '안 돼'가 맞습니다."),
    "안되요": ("안 돼요", "'안 돼요'가 올바른 표기입니다."),
    "않되": ("안 돼", "'않-'은 '아니하-'의 준말이며, '안 돼'로 적어야 합니다."),
    "않돼": ("안 돼", "'안 돼'가 바른 표기입니다."),
    "않해": ("안 해", "'안 해'가 올바른 표기입니다."),
    "몇일": ("며칠", "'몇'과 '일'의 결합이 아니므로 '며칠'로 적습니다."),
    "어의없다": ("어이없다", "'어이(뜻밖의 일)'가 없다는 뜻입니다."),
    "어의없네": ("어이없네", "'어이없네'가 바른 표기입니다."),
    "어의없어": ("어이없어", "'어이없어'가 바른 표기입니다."),
    "어떻해": ("어떡해", "'어떻게 해'의 준말은 '어떡해'입니다."),
    "할수있다": ("할 수 있다", "'수'는 의존명사이므로 앞말과 띄어 씁니다."),
    "할수있어": ("할 수 있어", "'수'는 의존명사이므로 앞말과 띄어 씁니다."),
    "할수있어요": ("할 수 있어요", "'수'는 의존명사이므로 앞말과 띄어 씁니다."),
    "컨텐츠": ("콘텐츠", "Contents의 외래어 표준 표기는 '콘텐츠'입니다."),
    "바램": ("바람", "'바라다'의 명사형은 '바람'입니다."),
    "문안하다": ("무난하다", "별 어려움이나 흠이 없다는 뜻은 '무난하다'입니다."),
    "뵈요": ("봬요", "'보이어'의 준말인 '봬'에 '-요'가 붙어 '봬요'가 됩니다."),
    "봽겠습니다": ("뵙겠습니다", "'뵙다'의 어간 '뵙-'에 어미 '-겠습니다'가 결합한 형태입니다."),
    "금새": ("금세", "'금시에'의 준말은 '금세'입니다."),
    "어따대고": ("얻다 대고", "'어디에다'의 준말인 '얻다'에 '대고'가 붙은 형태입니다."),
    "일해라절해라": ("이래라저래라", "'이리 하여라 저리 하여라'의 준말입니다."),
    "골이따분": ("고리타분", "성미나 분위기가 낡고 답답하다는 뜻은 '고리타분'입니다."),
    "모해": ("뭐 해", "'뭐 해'가 바른 표기입니다."),
    "머해": ("뭐 해", "'뭐 해'가 바른 표기입니다."),
    "머야": ("뭐야", "'뭐야'가 바른 표기입니다."),
}

class KoreanRuleEngine:
    """광범위한 한국어 오탈자 및 맞춤법 교정 엔진"""

    @classmethod
    def proofread(cls, text: str) -> Dict:
        errors = []
        corrected_text = text

        # 0. 단어 내부 또는 끝에 끼어든 단독 자모 오탈자 탐지 (예: 밥ㅂ을 -> 밥을, 에듀아이티ㅜ -> 에듀아이티)
        # 단, 'ㅋㅋㅋ', 'ㅎㅎㅎ' 등 순수 자음/모음 나열은 의도된 감정 표현이므로 단어에 결합된 것만 탐지
        jamo_pattern = r'([가-힣]+)([ㄱ-ㅎㅏ-ㅣ]+)([가-힣]*)'
        for m in list(re.finditer(jamo_pattern, corrected_text)):
            wrong_word = m.group(0)
            prefix = m.group(1)
            jamo = m.group(2)
            suffix = m.group(3)
            # 2글자 이상의 순수 ㅋㅋㅋ, ㅎㅎㅎ 등 웃음소리가 단어 끝에 붙은 게 아니면 오타로 교정
            if jamo in ('ㅋ', 'ㅎ', 'ㅠ', 'ㅜ') and len(jamo) >= 2:
                continue
            fixed_word = prefix + suffix
            if wrong_word != fixed_word and fixed_word:
                errors.append({
                    "wrong": wrong_word,
                    "fixed": fixed_word,
                    "reason": f"단어에 오타로 입력된 자모 '{jamo}'가 포함되어 있습니다."
                })
                corrected_text = corrected_text.replace(wrong_word, fixed_word)

        # 1. ㅂ 불규칙 활용 정규식 검사
        for pattern, repl, reason in B_IRREGULAR_PATTERNS:
            matches = list(re.finditer(pattern, corrected_text))
            for m in matches:
                wrong_str = m.group(0)
                fixed_str = re.sub(pattern, repl, wrong_str)
                if wrong_str != fixed_str:
                    errors.append({
                        "wrong": wrong_str,
                        "fixed": fixed_str,
                        "reason": reason
                    })
                    corrected_text = corrected_text.replace(wrong_str, fixed_str)

        # 2. 받침 탈락 및 소리 표기 정규식 검사
        for pattern, repl, reason in BATCHIM_PATTERNS:
            matches = list(re.finditer(pattern, corrected_text))
            for m in matches:
                wrong_str = m.group(0)
                fixed_str = re.sub(pattern, repl, wrong_str)
                if wrong_str != fixed_str:
                    errors.append({
                        "wrong": wrong_str,
                        "fixed": fixed_str,
                        "reason": reason
                    })
                    corrected_text = corrected_text.replace(wrong_str, fixed_str)

        # 3. 비표준 어미 교정 검사
        for pattern, repl, reason in EOMI_PATTERNS:
            matches = list(re.finditer(pattern, corrected_text))
            for m in matches:
                wrong_str = m.group(0)
                fixed_str = re.sub(pattern, repl, wrong_str)
                if wrong_str != fixed_str:
                    errors.append({
                        "wrong": wrong_str,
                        "fixed": fixed_str,
                        "reason": reason
                    })
                    corrected_text = corrected_text.replace(wrong_str, fixed_str)

        # 4. 고정 단어 매핑 검사
        for wrong, (fixed, reason) in EXACT_WORD_MISTAKES.items():
            if wrong in corrected_text:
                corrected_text = corrected_text.replace(wrong, fixed)
                errors.append({
                    "wrong": wrong,
                    "fixed": fixed,
                    "reason": reason
                })

        # 중복 에러 제거 (wrong 기준)
        unique_errors = []
        seen = set()
        for e in errors:
            if e["wrong"] not in seen:
                seen.add(e["wrong"])
                unique_errors.append(e)

        return {
            "has_error": len(unique_errors) > 0,
            "original": text,
            "corrected": corrected_text,
            "errors": unique_errors
        }
