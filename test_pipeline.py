"""
[AgenticLinter 단위 및 통합 파이프라인 검증 테스트]
01~11강 모듈 전체 테스트:
  1. 전처리 & 토큰화 (01~02강)
  2. 임베딩 및 의미 유사도 검증 (03~04강)
  3. 프롬프트 & LLM 추론 (05강)
  4. RAG 및 Long-term Memory (06, 11강)
  5. Tool Calling (09강)
  6. Multi-Agent 파이프라인 (07, 08, 10강)
"""

import sys
from pathlib import Path

# 경로 설정
sys.path.append(str(Path(__file__).resolve().parent))

import config
from core.preprocessor import TextPreprocessor
from core.embedding import SemanticValidator
from core.memory import SpellingRulesRAG, LongTermMemory
from core.tools import ToolRegistry
from core.agents import MultiAgentOrchestrator

def test_all():
    print("▶ 1. [01~02강] 전처리 & 토큰화 테스트...")
    sample = "오늘 회의가 몇일인지   궁금해요! 내일 됄까요?\n"
    normalized = TextPreprocessor.normalize_whitespace(sample)
    sentences = TextPreprocessor.split_sentences(normalized)
    print(f"   정규화 결과: {normalized}")
    print(f"   문장 분절: {sentences}")
    assert len(sentences) >= 2, "문장 분절 실패"

    print("\n▶ 2. [03~04강] 임베딩 및 코사인 유사도 검증 테스트...")
    orig = "내일 됄까요?"
    corr = "내일 될까요?"
    is_valid, sim = SemanticValidator.verify_semantic_preservation(orig, corr)
    print(f"   원문: '{orig}' vs 교정문: '{corr}' | 의미 유사도: {sim:.3f} (안전 여부: {is_valid})")
    assert is_valid, "유사도 검증 실패"

    print("\n▶ 3. [06 & 11강] RAG & Long-term Memory 테스트...")
    rag = SpellingRulesRAG(config.RULES_DB_PATH)
    rules = rag.retrieve_relevant_rules("내일 회의 됄까요?")
    print(f"   검색된 맞춤법 규정 수: {len(rules)}개")
    if rules:
        print(f"   첫 번째 규정: [{rules[0]['wrong']} -> {rules[0]['correct']}] {rules[0]['rule']}")
    assert len(rules) > 0, "RAG 검색 실패"

    memory = LongTermMemory(config.USER_MEMORY_PATH)
    memory.add_user_word("쿠버네티스")
    assert memory.is_known_user_word("쿠버네티스"), "사용자 기억 저장 실패"
    print(f"   사용자 사전 조회: '쿠버네티스' 등록 여부 = {memory.is_known_user_word('쿠버네티스')}")

    print("\n▶ 4. [09강] Tool Calling 테스트...")
    tools = ToolRegistry(rag, memory)
    res = tools.execute_tool("search_spelling_rule", {"query": "며칠"})
    print(f"   도구 호출 결과: {res[:50]}...")

    print("\n▶ 5. [07, 08, 10강] Multi-Agent Orchestrator 통합 테스트...")
    orchestrator = MultiAgentOrchestrator(rag, memory)
    test_text = "교수님 내일 면담 됄까요? 몇일인지 확인 부탁드립니다."
    result = orchestrator.process_text(test_text)
    print(f"   [분석 결과]")
    print(f"   - 오류 감지: {result.get('has_error')}")
    print(f"   - 원문: {result.get('original')}")
    print(f"   - 교정문: {result.get('corrected')}")
    print(f"   - 오류 항목: {result.get('errors')}")
    print(f"   - 의미 보존 유사도: {result.get('semantic_similarity')}")
    assert result.get("has_error") is True, "오류 탐지 실패"

    print("\n" + "="*50)
    print("✅ 모든 모듈 및 01~11강 연계 기능 테스트 통과!")
    print("="*50)

if __name__ == "__main__":
    test_all()
