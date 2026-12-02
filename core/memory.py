"""
[06 & 11강: RAG(Retrieval-Augmented Generation) & Long-term Memory]
- 맞춤법 규정집 기반 검색(RAG)
- 사용자 개인화 장기 기억(Long-term Memory): 고유명사, 개발 용어, 무시된 룰 저장 및 관리
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from core.embedding import SemanticValidator

class SpellingRulesRAG:
    """맞춤법 규정 데이터베이스 RAG 검색기"""
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.rules: List[Dict[str, Any]] = []
        self.load_rules()

    def load_rules(self):
        if self.db_path.exists():
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    self.rules = json.load(f)
            except Exception as e:
                print(f"[RAG] 규정집 로드 오류: {e}")
                self.rules = []

    def retrieve_relevant_rules(self, text: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """입력 텍스트와 관련된 맞춤법 규정 검색 (Keyword + N-gram 유사도 매칭)"""
        matched = []
        text_lower = text.lower()
        
        for rule in self.rules:
            score = 0.0
            # 키워드 직접 매칭
            for kw in rule.get("keywords", []):
                if kw in text:
                    score += 2.0
            # 오답 패턴 매칭
            if rule.get("wrong") and rule["wrong"] in text:
                score += 3.0
            # 유사도 가산
            vec_rule = SemanticValidator.text_to_char_ngram_vector(rule.get("rule", ""), n=2)
            vec_text = SemanticValidator.text_to_char_ngram_vector(text, n=2)
            score += SemanticValidator.cosine_similarity(vec_rule, vec_text)

            if score > 0.3:
                matched.append((score, rule))

        matched.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in matched[:top_k]]


class LongTermMemory:
    """사용자 개인화 장기 기억 (고유명사, 개발용어, 무시한 규칙)"""
    def __init__(self, memory_path: Path):
        self.memory_path = memory_path
        self.data: Dict[str, Any] = {
            "user_vocabulary": [],
            "ignored_rules": [],
            "history": []
        }
        self.load_memory()

    def load_memory(self):
        if self.memory_path.exists():
            try:
                with open(self.memory_path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except Exception as e:
                print(f"[Memory] 사용자 기억 로드 오류: {e}")

    def save_memory(self):
        try:
            with open(self.memory_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[Memory] 사용자 기억 저장 오류: {e}")

    def add_user_word(self, word: str):
        """사용자 사전에 단어 추가 (오탈자 오탐 방지)"""
        word = word.strip()
        if word and word not in self.data["user_vocabulary"]:
            self.data["user_vocabulary"].append(word)
            self.save_memory()

    def remove_user_words(self, words) -> int:
        """[11강 Long-term Memory] 사용자가 단어장 화면에서 고른 단어 삭제. 지운 개수를 돌려줌"""
        targets = {w.strip() for w in words}
        vocab = self.data.setdefault("user_vocabulary", [])
        kept = [w for w in vocab if w not in targets]
        removed = len(vocab) - len(kept)
        if removed:
            self.data["user_vocabulary"] = kept
            self.save_memory()
        return removed

    def user_words(self) -> list:
        return list(self.data.get("user_vocabulary", []))

    def is_known_user_word(self, word: str) -> bool:
        """사용자 등록 단어인지 확인"""
        return word.strip() in self.data.get("user_vocabulary", [])

    def record_history(self, original: str, corrected: str, accepted: bool):
        """교정 수락/거절 히스토리 기록"""
        self.data.setdefault("history", []).append({
            "original": original,
            "corrected": corrected,
            "accepted": accepted
        })
        if len(self.data["history"]) > 100:
            self.data["history"] = self.data["history"][-100:]
        self.save_memory()
