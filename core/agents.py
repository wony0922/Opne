"""
[07, 08, 10강: AI 에이전트 시스템 설계 & Multi-Agent Collaboration]
- Watcher Agent: 입력 텍스트 감시 및 문장 완성도 판단 (Perception)
- Proofreader Agent: Naver Speller + RAG + LLM + Transformer(KoGrammar) + 지능형 규칙 앙상블 교정 추론 (Reasoning)
- Validator Agent: 의미 보존 유사도 및 사용자 규칙 검증 (Validation & Guardrail)
- MultiAgentOrchestrator: 전체 에이전트 협업 파이프라인 제어
"""

from typing import Dict, Any, Optional
from core.preprocessor import TextPreprocessor
from core.embedding import SemanticValidator
from core.llm_client import LLMClient
from core.memory import SpellingRulesRAG, LongTermMemory
from core.naver_speller import correct_text as naver_correct_text
from core.tools import ToolRegistry
from core.korean_rules import KoreanRuleEngine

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
    """[교정관 에이전트] Naver Speller → 지능형 규칙 → RAG → Transformer/LLM 앙상블 교정"""
    def __init__(self, llm_client: LLMClient, rag: SpellingRulesRAG, memory: LongTermMemory, tools: ToolRegistry, use_naver_first: bool = True):
        self.llm = llm_client
        self.rag = rag
        self.memory = memory
        self.tools = tools
        self.use_naver_first = use_naver_first

    def proofread(self, sentence: str) -> Dict[str, Any]:
        # ── 0단계: Naver Speller 우선 호출 (빠른 네트워크 교정) ──
        if self.use_naver_first:
            naver_res = naver_correct_text(sentence)
            # Naver가 성공적으로 오류를 찾았으면 바로 반환
            if naver_res.get("has_error") and naver_res.get("errors"):
                return {
                    "has_error": True,
                    "original": sentence,
                    "corrected": naver_res.get("corrected", sentence),
                    "errors": naver_res.get("errors", []),
                }
            # Naver가 "오류 없음"이라고 판단했고, fallback이 아니면 → 오류 없음으로 반환
            if not naver_res.get("_fallback") and not naver_res.get("has_error"):
                return {
                    "has_error": False,
                    "original": sentence,
                    "corrected": sentence,
                    "errors": [],
                }
            # _fallback=True (네트워크 실패 등) → 아래 규칙엔진/LLM 으로 계속 진행

        # ── 1단계: 내장 지능형 규칙 엔진 선제 검사 ──
        rule_result = KoreanRuleEngine.proofread(sentence)
        current_text = rule_result.get("corrected", sentence)
        collected_errors = list(rule_result.get("errors", []))

        # ── 2단계: RAG 규정 검색 ──
        relevant_rules = self.rag.retrieve_relevant_rules(current_text)
        rag_context = "\n".join([f"- [{r.get('wrong')} -> {r.get('correct')}]: {r.get('rule')}" for r in relevant_rules])

        # ── 3단계: Memory 사용자 사전 목록 확보 ──
        user_vocab = self.memory.data.get("user_vocabulary", [])

        # ── 4단계: Transformer (KoGrammar) / LLM 딥러닝 추론 ──
        llm_result = self.llm.proofread(current_text, rag_context=rag_context, user_vocab=user_vocab)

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

        # 실제로 교정이 발생했는지 최종 확인
        has_error = len(collected_errors) > 0 and final_corrected != sentence

        return {
            "has_error": has_error,
            "original": sentence,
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
        self.proofreader = ProofreaderAgent(self.llm, self.rag, self.memory, self.tools)
        self.validator = ValidatorAgent(self.memory)

    def process_text(self, raw_text: str) -> Optional[Dict[str, Any]]:
        # 1. Watcher 관찰
        target = self.watcher.evaluate(raw_text)
        if not target:
            return None

        # 2. Proofreader 교정 (앙상블: Naver + 규칙 + RAG + Transformer)
        draft = self.proofreader.proofread(target)

        # 3. Validator 검증
        verified = self.validator.validate(target, draft)
        return verified
