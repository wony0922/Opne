"""
[04강: Transformer와 대규모 언어모델 구조]
- Hugging Face 오픈소스 트랜스포머 맞춤법 교정 모델 (KoBART Spell-Checker)
- Model: heewon/kobart-spell-checker (Base: SKT KoBART)
- License: Apache-2.0 / MIT
- 외부 API 키 입력 없이 로컬 신경망 추론으로 맞춤법/오탈자 교정 수행
"""

import difflib
import threading
from typing import Dict, List, Optional
from core.korean_rules import KoreanRuleEngine

class TransformerSpellChecker:
    """KoBART 기반 오픈소스 트랜스포머 맞춤법 교정기"""
    def __init__(self, model_name: str = "heewon/kobart-spell-checker"):
        self.model_name = model_name
        self.tokenizer = None
        self.model = None
        self.is_loaded = False
        self.load_error = None
        self._lock = threading.Lock()

        # 비동기로 모델 로딩 시작 (초기 실행 지연 방지)
        threading.Thread(target=self._load_model, daemon=True).start()

    def _load_model(self):
        try:
            print(f"[*] [Transformer] 오픈소스 모델 로딩 중: {self.model_name}")
            print("    (첫 실행 시 Hugging Face에서 모델 가중치를 자동으로 다운로드합니다)")
            from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
            import torch

            tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModelForSeq2SeqLM.from_pretrained(self.model_name)
            model.eval()

            with self._lock:
                self.tokenizer = tokenizer
                self.model = model
                self.is_loaded = True
            print("[*] [Transformer] KoBART 맞춤법 모델 로딩 완료! (Zero-API 딥러닝 추론 준비됨)")
        except Exception as e:
            self.load_error = str(e)
            print(f"[*] [Transformer] 모델 로드 대기/오류: {e}")
            print("    (내장 지능형 규칙 엔진으로 즉각 안전 대체 가동됩니다)")

    def proofread(self, text: str) -> Dict:
        """트랜스포머 모델 추론 실행 (미로딩 시 룰 엔진 Fallback)"""
        if not self.is_loaded or self.model is None or self.tokenizer is None:
            # 모델 로딩 전이거나 환경에 따라 즉각 규칙 엔진으로 처리
            return KoreanRuleEngine.proofread(text)

        try:
            import torch
            with self._lock:
                input_ids = self.tokenizer.encode(text, return_tensors="pt")
                with torch.no_grad():
                    output_ids = self.model.generate(
                        input_ids,
                        max_length=128,
                        num_beams=4,
                        early_stopping=True,
                        no_repeat_ngram_size=2
                    )
                corrected_text = self.tokenizer.decode(output_ids[0], skip_special_tokens=True).strip()

            # 원문과 동일하면 에러 없음
            if corrected_text == text.strip():
                return {
                    "has_error": False,
                    "original": text,
                    "corrected": text,
                    "errors": []
                }

            # 원문과 교정문 사이의 차이점(diff) 추출하여 에러 목록 생성
            errors = self._extract_diff_errors(text.strip(), corrected_text)

            return {
                "has_error": len(errors) > 0,
                "original": text,
                "corrected": corrected_text,
                "errors": errors
            }
        except Exception as e:
            print(f"[Transformer 추론 오류]: {e}")
            return KoreanRuleEngine.proofread(text)

    def _extract_diff_errors(self, original: str, corrected: str) -> List[Dict]:
        """원문과 교정문의 어절 단위 diff를 비교하여 오타 항목 도출"""
        orig_words = original.split()
        corr_words = corrected.split()
        matcher = difflib.SequenceMatcher(None, orig_words, corr_words)

        errors = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ('replace', 'delete', 'insert'):
                wrong_part = " ".join(orig_words[i1:i2])
                fixed_part = " ".join(corr_words[j1:j2])
                if wrong_part != fixed_part:
                    errors.append({
                        "wrong": wrong_part if wrong_part else "(누락)",
                        "fixed": fixed_part if fixed_part else "(삭제)",
                        "reason": "트랜스포머(KoBART) AI 모델이 추천하는 문맥 맞춤법 교정입니다."
                    })

        # 어절 단위로 잡지 못한 미세 차이는 전체 대체로 보완
        if not errors and original != corrected:
            errors.append({
                "wrong": original,
                "fixed": corrected,
                "reason": "트랜스포머 딥러닝 모델이 문맥상 적절하게 교정한 문장입니다."
            })

        return errors
