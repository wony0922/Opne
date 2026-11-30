"""
[07, 08, 10강: AI 에이전트 시스템 설계 & Multi-Agent Collaboration]
- Watcher Agent: 입력 텍스트 감시 및 문장 완성도 판단 (Perception)
- Proofreader Agent: Bareun(바른) 맞춤법 API + RAG + LLM + Transformer(KoGrammar) + 지능형 규칙 앙상블 교정 추론 (Reasoning)
- Validator Agent: 의미 보존 유사도 및 사용자 규칙 검증 (Validation & Guardrail)
- MultiAgentOrchestrator: 전체 에이전트 협업 파이프라인 제어
"""

import copy
import re
import threading
from collections import OrderedDict
from typing import Dict, Any, Optional
from core import api_usage
from core.preprocessor import TextPreprocessor
from core.embedding import SemanticValidator
from core.llm_client import LLMClient
from core.memory import SpellingRulesRAG, LongTermMemory
from core.bareun_speller import BareunSpeller
from core.tools import ToolRegistry
from core.korean_rules import KoreanRuleEngine
from core import morph
from core.kornorms import KorNorms
from core.settings import settings
from core.chat_style import is_chat_style_fix
import config

# 문장 종결로 간주하는 끝 글자 (이 글자로 끝나면 LLM 문맥 검사까지 수행)
SENTENCE_END_CHARS = (".", "?", "!", "…", "~", "。")

# '문장 끝 부호 빠짐' 지적을 무시할 때 대상이 되는 부호
END_PUNCTUATION = (".", "?", "!")

# Opne가 콘솔에 출력하는 로그의 표시 (main.py·agents.py의 print 문구)
OPNE_LOG_PATTERN = re.compile(
    r"\[(적용 완료|자동 치환 완료|검사 시작|수동 검사 요청|클립보드 감지|사전 등록|API 사용량|Guardrail|건너뜀|"
    r"검사 통과|오탈자 감지|설정 저장|Transformer|Evaluator)[^\]]*\]|➔"
)

def _strip_end(s: str) -> str:
    return s.strip().rstrip("".join(END_PUNCTUATION))


def _word_diff_errors(before: str, after: str, reason: str) -> list:
    """두 문장을 어절 단위로 비교해 바뀐 부분을 오류 항목으로 만듦"""
    import difflib
    a, b = before.split(), after.split()
    errors = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op != "equal":
            wrong, fixed = " ".join(a[i1:i2]), " ".join(b[j1:j2])
            if wrong and fixed and wrong != fixed:
                errors.append({"wrong": wrong, "fixed": fixed, "reason": reason})
    return errors


def _keep_words(before: str, after: str, protected: set) -> str:
    """after에서 바뀐 부분 중, before의 보호 단어(조사 붙은 형태 포함)가 들어간 곳은 before대로 되돌림"""
    import difflib
    if not protected:
        return after
    a, b = before.split(), after.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op != "equal" and any(p and p in w for w in a[i1:i2] for p in protected):
            out.extend(a[i1:i2])
        else:
            out.extend(b[j1:j2])
    return " ".join(out)


def _merge_errors(collected: list, new_errors: list) -> None:
    """다음 단계에서 찾은 오류를 합침. 같은 단어는 한 번만 넣되,
    앞 단계가 '업어 → 업어.'처럼 끝 부호만 붙인 경우엔 뒤 단계의 실제 교정('업어 → 없어')으로 바꿈"""
    for err in new_errors:
        w = err.get("wrong", "")
        if not w:
            continue
        idx = next((i for i, e in enumerate(collected) if _strip_end(e.get("wrong", "")) == _strip_end(w)), None)
        if idx is None:
            collected.append(err)
            continue
        prev = collected[idx]
        prev_is_punct_only = _strip_end(prev.get("fixed", "")) == _strip_end(prev.get("wrong", ""))
        if prev_is_punct_only and _strip_end(err.get("fixed", "")) != _strip_end(w):
            collected[idx] = err


# 이 접두어로 시작하는 텍스트(URL)는 검사하지 않음
URL_PREFIXES = ("http:", "https:", "www.")

class WatcherAgent:
    """[입력 감시 에이전트] 텍스트 스트림에서 유효한 문장을 선별"""
    def __init__(self, min_len: int = 2):
        self.min_len = min_len

    def evaluate(self, raw_buffer: str) -> Optional[str]:
        cleaned = TextPreprocessor.normalize_whitespace(raw_buffer)
        if len(cleaned) < self.min_len:
            return None
        # 주소창/링크 등 URL로 시작하는 텍스트는 맞춤법 검사 대상이 아니므로 API 호출 전에 차단
        if cleaned.lower().startswith(URL_PREFIXES):
            print(f"  [건너뜀] URL로 시작하는 텍스트는 검사하지 않습니다: \"{cleaned[:40]}\"")
            return None
        # Opne가 콘솔에 찍은 로그(복사해 온 경우 포함)는 검사하지 않음 → 로그가 다시 검사되어 중첩되는 것 방지
        if OPNE_LOG_PATTERN.search(cleaned):
            print("  [건너뜀] Opne 로그 문구가 들어 있어 검사하지 않습니다.")
            return None
        return cleaned


class ProofreaderAgent:
    """[교정관 에이전트] Bareun(바른) 형태소 맞춤법 → 내장 지능형 규칙 → RAG → Gemini/KoGrammar 앙상블 교정"""
    def __init__(self, llm_client: LLMClient, rag: SpellingRulesRAG, memory: LongTermMemory, tools: ToolRegistry, use_bareun: bool = True):
        self.llm = llm_client
        self.rag = rag
        self.memory = memory
        self.tools = tools
        self.use_bareun = use_bareun
        self.bareun = BareunSpeller.get_instance(config.BAREUN_API_KEY)

    def proofread(self, sentence: str, use_llm: bool = True) -> Dict[str, Any]:
        # 사용자가 실제로 입력한 원문 (UI 밑줄 표기 / 자동 치환 시 삭제 길이 계산에 사용되므로 절대 덮어쓰지 않음)
        original = sentence
        current_text = sentence
        collected_errors = []

        # ── 0단계: 규칙 엔진 (확실한 오류는 원문에서 먼저 고침 → 바른이 엉뚱하게 바꾸기 전에 처리) ──
        rule_result = KoreanRuleEngine.proofread(current_text)
        current_text = rule_result.get("corrected", current_text)
        _merge_errors(collected_errors, rule_result.get("errors", []))

        # ── 1단계: Bareun(바른) 형태소 맞춤법 API ──
        # 띄어쓰기, 표준어, 조사, 어미 오류를 0.1초 내외로 정밀 검출
        bareun_used = False
        if self.use_bareun and self.bareun.is_ready:
            bareun_res = self.bareun.correct_text(current_text)
            if not bareun_res.get("_fallback"):
                bareun_used = True
                if bareun_res.get("has_error"):
                    current_text = bareun_res.get("corrected", current_text)
                    _merge_errors(collected_errors, bareun_res.get("errors", []))
                    # 바른 결과에 남은 오류를 규칙으로 한 번 더 확인
                    rule_result = KoreanRuleEngine.proofread(current_text)
                    current_text = rule_result.get("corrected", current_text)
                    _merge_errors(collected_errors, rule_result.get("errors", []))

        # ── 1-1단계: (바른을 못 쓸 때) 로컬 형태소 분석기로 빠진 띄어쓰기 채우기 ──
        if not bareun_used:
            spaced = morph.space_insert_only(current_text)
            # 규칙이 이미 고친 말은 쪼개지 않음 (예: 볼께→볼게를 '볼 게'로 다시 띄우는 것 방지)
            fixed_words = {w for e in collected_errors for w in str(e.get("fixed", "")).split()}
            spaced = _keep_words(current_text, spaced, fixed_words)
            if spaced != current_text:
                _merge_errors(collected_errors, _word_diff_errors(
                    current_text, spaced, "띄어 써야 하는 말입니다. (형태소 분석 기반 띄어쓰기)"))
                current_text = spaced

        # ── 2단계: RAG 규정 검색 ──
        relevant_rules = self.rag.retrieve_relevant_rules(current_text)
        rag_context = "\n".join([f"- [{r.get('wrong')} -> {r.get('correct')}]: {r.get('rule')}" for r in relevant_rules])
        # 국립국어원 한글 맞춤법 조항 중 문장 속 단어가 예시로 나오는 것 (Gemini를 부를 때만 사용됨)
        if use_llm:
            norms_context = KorNorms.get().context_for(current_text)
            if norms_context:
                rag_context = "\n".join(x for x in (rag_context, "[국립국어원 한글 맞춤법]", norms_context) if x)

        # ── 3단계: Memory 사용자 사전 목록 확보 ──
        user_vocab = self.memory.data.get("user_vocabulary", [])

        # ── 4단계: Transformer (KoGrammar) / LLM (Gemini) 딥러닝 추론 (문맥/어조/동음이의어 보완) ──
        # (토큰 절약) 실시간 타이핑 중 미완성 문장은 LLM을 건너뛰고 바른 + 규칙 엔진 결과만 사용
        # 앞 단계(규칙·바른·띄어쓰기)가 이미 고친 단어는 로컬 모델이 다시 건드리지 못하게 보호
        protected = {w for e in collected_errors for w in str(e.get("fixed", "")).split()}
        llm_result = (self.llm.proofread(current_text, rag_context=rag_context, user_vocab=user_vocab,
                                         protected=protected)
                      if use_llm else None)

        if llm_result and llm_result.get("has_error", False):
            _merge_errors(collected_errors, llm_result.get("errors", []))
            final_corrected = llm_result.get("corrected", current_text)
        else:
            final_corrected = current_text

        # 실제로 교정이 발생했는지 최종 확인 (반드시 사용자 원문과 비교)
        has_error = len(collected_errors) > 0 and final_corrected != original

        return {
            "has_error": has_error,
            "original": original,
            "corrected": final_corrected,
            "errors": collected_errors if has_error else [],
        }


class ValidatorAgent:
    """[검증 단계 · 출력 Guardrail] 단어장 오탐 제거 → 글자 유사도 → 숫자·부정어 보존 검사"""
    # 0.30: 엉뚱한 답(유사도 0.05~0.24)은 막고, 짧은 단어 교정(몇일→며칠 등)은 통과시키는 값.
    # 뜻 뒤집힘은 유사도가 아니라 숫자·부정어 검사가 담당
    def __init__(self, memory: LongTermMemory, similarity_threshold: float = 0.30):
        self.memory = memory
        self.similarity_threshold = similarity_threshold

    @staticmethod
    def _drop_end_punctuation(original: str, errors: list, corrected: str):
        """'줘 → 줘.'처럼 끝에 . ? ! 만 붙이는 지적은 빼고, 다른 교정에 붙은 끝 부호도 떼어 냄.
        원문이 이미 부호로 끝나면 건드리지 않음."""
        if original.rstrip().endswith(END_PUNCTUATION):
            return errors, corrected

        kept = []
        for err in errors:
            wrong = err.get("wrong", "").strip()
            fixed = err.get("fixed", err.get("correct", "")).strip()
            if fixed.endswith(END_PUNCTUATION) and not wrong.endswith(END_PUNCTUATION):
                fixed = fixed.rstrip("".join(END_PUNCTUATION))
                if fixed == wrong:
                    continue  # 마침표만 붙이는 지적 → 무시
                err = {**err, "fixed": fixed}  # 예: '업어 → 없어.' 는 '업어 → 없어'로
            kept.append(err)

        stripped = corrected.rstrip()
        if stripped.endswith(END_PUNCTUATION):
            corrected = stripped.rstrip("".join(END_PUNCTUATION))
        return kept, corrected

    def validate(self, original: str, proofread_result: Dict[str, Any]) -> Dict[str, Any]:
        if not proofread_result.get("has_error", False):
            return proofread_result

        corrected = proofread_result.get("corrected", original)
        errors = proofread_result.get("errors", [])

        # 0. (설정) 문장 끝 부호만 붙이는 지적은 무시 — 카톡처럼 대화형 입력에서는 마침표를 잘 안 찍음
        if settings.get("ignore_end_punctuation"):
            errors, corrected = self._drop_end_punctuation(original, errors, corrected)
            proofread_result["corrected"] = corrected

        # 0-2. (설정) 채팅체를 표준어로만 바꾸는 지적은 무시하고, 교정문에서도 원래 말로 되돌림
        if settings.get("ignore_chat_style"):
            kept = []
            for err in errors:
                wrong, fixed = err.get("wrong", ""), err.get("fixed", err.get("correct", ""))
                if wrong and fixed and is_chat_style_fix(wrong, fixed):
                    corrected = corrected.replace(fixed.strip(), wrong.strip(), 1)
                    continue
                kept.append(err)
            errors = kept
            proofread_result["corrected"] = corrected

        # 1. 사용자 단어장에 등록된 단어는 오류 목록에서 제거 (오탐 방지)
        filtered_errors = []
        for err in errors:
            wrong_word = err.get("wrong", "")
            if self.memory.is_known_user_word(wrong_word):
                continue
            filtered_errors.append(err)

        if not filtered_errors or corrected.strip() == original.strip():
            return {"has_error": False, "original": original, "corrected": original, "errors": []}

        # 2. [03강] 글자 n-gram 벡터 코사인 유사도: 엉뚱한 문장으로 바뀌었는지 검사
        is_valid, sim_score = SemanticValidator.verify_semantic_preservation(
            original, corrected, threshold=self.similarity_threshold
        )

        proofread_result["errors"] = filtered_errors
        proofread_result["semantic_similarity"] = round(sim_score, 3)
        proofread_result["is_semantically_safe"] = is_valid

        # 유사도가 기준치 미만이면 LLM 환각(Hallucination) 위험으로 간주하여 교정 보류
        if not is_valid:
            proofread_result["warning"] = "원문과 너무 다른 문장이 나와 원본을 유지합니다."
            proofread_result["has_error"] = False
            print(f"  [Guardrail] 교정 보류: 유사도 {sim_score:.2f} < {self.similarity_threshold}")
            return proofread_result

        # 3. 핵심 정보 보존 검사: 글자 유사도로는 못 잡는 '뜻 뒤집힘'(숫자·부정어 변경) 차단
        critical = SemanticValidator.find_critical_change(original, corrected)
        if critical:
            proofread_result["warning"] = f"{critical}. 뜻이 바뀔 수 있어 원본을 유지합니다."
            proofread_result["is_semantically_safe"] = False
            proofread_result["has_error"] = False
            print(f"  [Guardrail] 교정 보류: {critical}")
            return proofread_result

        # 4. [06강 RAG] 오류마다 국립국어원 한글 맞춤법 근거 조항을 찾아 붙임 (팝업 '근거' 줄에 표시)
        norms = KorNorms.get()
        #    뜻이 헷갈리는 말(결재/결제 등)은 조항보다 우리말샘 뜻풀이가 더 직접적인 근거라 먼저 씀
        for err in proofread_result["errors"]:
            meaning = norms.meaning_label(err)
            if meaning:
                err["norm"] = meaning
            elif norms.ready:
                article = norms.for_error(err)
                if article:
                    err["norm"] = norms.label(article)
        return proofread_result


class MultiAgentOrchestrator:
    """[에이전트 총괄 오케스트레이터] 멀티 에이전트 파이프라인 조율"""
    def __init__(self, rag_engine, memory_engine):
        self.rag = rag_engine
        self.memory = memory_engine
        self.tools = ToolRegistry(self.rag, self.memory)
        self.llm = LLMClient()

        # 서브 에이전트 인스턴스화
        self.watcher = WatcherAgent()
        self.proofreader = ProofreaderAgent(self.llm, self.rag, self.memory, self.tools,
                                            use_bareun=config.USE_BAREUN_FIRST)
        self.validator = ValidatorAgent(self.memory)

        # 같은 문장 재검사 시 Bareun/Gemini를 다시 호출하지 않도록 결과 보관 (LRU)
        self._cache: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()
        self._cache_lock = threading.Lock()

    @staticmethod
    def is_sentence_complete(text: str) -> bool:
        """문장 종결 부호로 끝나면 완성된 문장으로 간주"""
        return text.rstrip().endswith(SENTENCE_END_CHARS)

    def _should_use_llm(self, target: str, is_final: bool) -> bool:
        mode = settings.get("llm_mode")
        if mode == "off":
            return False
        if mode == "always":
            return True
        return is_final or self.is_sentence_complete(target)

    def _cache_get(self, key: tuple) -> Optional[Dict[str, Any]]:
        with self._cache_lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return copy.deepcopy(self._cache[key])
        return None

    def _cache_put(self, key: tuple, value: Dict[str, Any]) -> None:
        with self._cache_lock:
            self._cache[key] = copy.deepcopy(value)
            self._cache.move_to_end(key)
            while len(self._cache) > max(config.RESULT_CACHE_SIZE, 0):
                self._cache.popitem(last=False)

    def process_text(self, raw_text: str, is_final: bool = False) -> Optional[Dict[str, Any]]:
        """
        is_final=True: 사용자가 명시적으로 검사를 요청했거나(클립보드/단축키/Playground/Enter)
                       문장 입력이 끝난 경우 → LLM까지 포함한 전체 검사
        """
        # 1. Watcher 관찰
        target = self.watcher.evaluate(raw_text)
        if not target:
            return None

        use_llm = self._should_use_llm(target, is_final)
        # 사용자 단어장이 바뀌면 결과도 달라지므로 캐시 키에 포함
        # 사용자 단어장·'끝 부호 무시' 설정이 바뀌면 결과도 달라지므로 캐시 키에 포함
        vocab_key = (tuple(self.memory.data.get("user_vocabulary", [])),
                     settings.get("ignore_end_punctuation"), settings.get("ignore_chat_style"))

        # LLM까지 돌린 결과가 있으면 그게 더 정확하므로 우선 재사용
        for key in ((target, True, vocab_key), (target, use_llm, vocab_key)):
            cached = self._cache_get(key)
            if cached is not None:
                api_usage.record("cache_hit")
                return cached

        # 2. Proofreader 교정 (앙상블: Bareun + 규칙 + RAG + Transformer/LLM)
        draft = self.proofreader.proofread(target, use_llm=use_llm)

        # 3. Validator 검증
        verified = self.validator.validate(target, draft)
        self._cache_put((target, use_llm, vocab_key), verified)
        return verified
