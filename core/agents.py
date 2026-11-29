"""
[07, 08, 10강: AI 에이전트 시스템 설계 & Multi-Agent Collaboration]
- Watcher Agent: 입력 텍스트 감시 및 문장 완성도 판단 (Perception)
- Proofreader Agent: Bareun(바른) 맞춤법 API + RAG + LLM + Transformer(KoGrammar) + 지능형 규칙 앙상블 교정 추론 (Reasoning)
- Validator Agent: 의미 보존 유사도 및 사용자 규칙 검증 (Validation & Guardrail)
- MultiAgentOrchestrator: 전체 에이전트 협업 파이프라인 제어
"""

import copy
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
import config

# 문장 종결로 간주하는 끝 글자 (이 글자로 끝나면 LLM 문맥 검사까지 수행)
SENTENCE_END_CHARS = (".", "?", "!", "…", "~", "。")

class WatcherAgent:
    """[입력 감시 에이전트] 텍스트 스트림에서 유효한 문장을 선별"""
    def __init__(self, min_len: int = 2):
        self.min_len = min_len

    def evaluate(self, raw_buffer: str) -> Optional[str]:
        cleaned = TextPreprocessor.normalize_whitespace(raw_buffer)
        if len(cleaned) < self.min_len:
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

        # ── 0단계: Bareun(바른) 상용 형태소 맞춤법 검사기 1차 선제 검사 ──
        # 띄어쓰기, 표준어, 조사, 어미 오류를 0.1초 내외로 정밀 검출
        if self.use_bareun and self.bareun.is_ready:
            bareun_res = self.bareun.correct_text(original)
            if not bareun_res.get("_fallback") and bareun_res.get("has_error"):
                # 바른이 잡은 1차 교정 결과를 바탕으로 규칙 엔진 / LLM 문맥 보완 진행
                current_text = bareun_res.get("corrected", original)
                collected_errors = list(bareun_res.get("errors", []))

        # ── 1단계: 내장 지능형 규칙 엔진 선제 검사 ──
        rule_result = KoreanRuleEngine.proofread(current_text)
        current_text = rule_result.get("corrected", current_text)
        for r_err in rule_result.get("errors", []):
            if r_err.get("wrong") not in {e.get("wrong") for e in collected_errors}:
                collected_errors.append(r_err)

        # ── 2단계: RAG 규정 검색 ──
        relevant_rules = self.rag.retrieve_relevant_rules(current_text)
        rag_context = "\n".join([f"- [{r.get('wrong')} -> {r.get('correct')}]: {r.get('rule')}" for r in relevant_rules])

        # ── 3단계: Memory 사용자 사전 목록 확보 ──
        user_vocab = self.memory.data.get("user_vocabulary", [])

        # ── 4단계: Transformer (KoGrammar) / LLM (Gemini) 딥러닝 추론 (문맥/어조/동음이의어 보완) ──
        # (토큰 절약) 실시간 타이핑 중 미완성 문장은 LLM을 건너뛰고 바른 + 규칙 엔진 결과만 사용
        llm_result = (self.llm.proofread(current_text, rag_context=rag_context, user_vocab=user_vocab)
                      if use_llm else None)

        if llm_result and llm_result.get("has_error", False):
            llm_errors = llm_result.get("errors", [])
            seen_wrongs = {e.get("wrong", "") for e in collected_errors}
            for err in llm_errors:
                w = err.get("wrong", "")
                if w and w not in seen_wrongs:
                    collected_errors.append(err)
                    seen_wrongs.add(w)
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
    """[검증관 에이전트] 교정 결과가 원문 의미를 훼손하지 않는지 임베딩 유사도 검증"""
    def __init__(self, memory: LongTermMemory, similarity_threshold: float = 0.50):
        self.memory = memory
        self.similarity_threshold = similarity_threshold

    def validate(self, original: str, proofread_result: Dict[str, Any]) -> Dict[str, Any]:
        if not proofread_result.get("has_error", False):
            return proofread_result

        corrected = proofread_result.get("corrected", original)
        errors = proofread_result.get("errors", [])

        # 1. 사용자 단어장에 등록된 단어는 오류 목록에서 제거 (오탐 방지)
        filtered_errors = []
        for err in errors:
            wrong_word = err.get("wrong", "")
            if self.memory.is_known_user_word(wrong_word):
                continue
            filtered_errors.append(err)

        if not filtered_errors:
            return {"has_error": False, "original": original, "corrected": original, "errors": []}

        # 2. [03~04강] 의미 보존 코사인 유사도 검증
        is_valid, sim_score = SemanticValidator.verify_semantic_preservation(
            original, corrected, threshold=self.similarity_threshold
        )

        proofread_result["errors"] = filtered_errors
        proofread_result["semantic_similarity"] = round(sim_score, 3)
        proofread_result["is_semantically_safe"] = is_valid

        # 유사도가 기준치 미만이면 LLM 환각(Hallucination) 위험으로 간주하여 교정 보류
        if not is_valid:
            proofread_result["warning"] = "의미 왜곡 위험이 감지되어 원본을 유지합니다."
            proofread_result["has_error"] = False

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
        mode = config.LLM_MODE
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
        vocab_key = tuple(self.memory.data.get("user_vocabulary", []))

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
