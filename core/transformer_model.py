"""
[04강: Transformer와 대규모 언어모델 구조]
- Hugging Face 오픈소스 트랜스포머 맞춤법 교정 모델 (KoGrammar)
- Model: theSOL1/kogrammar-distil (Base: gogamza/kobart-base-v2, 국립국어원 말뭉치 파인튜닝)
  - 경량화(Distil) 버전: Decoder 3층, 실시간 추론에 최적화
  - Fallback: theSOL1/kogrammar-base (더 높은 정확도)
- License: Apache-2.0
- 외부 API 키 입력 없이 로컬 신경망 추론으로 맞춤법/오탈자 교정 수행
- 모델 로드 오류 시 캐시 삭제 후 자동 재다운로드 (최대 2회 재시도)
- 모든 재시도 실패 시 다음 후보 모델(kogrammar-base)로 자동 전환
"""

import difflib
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional
from core.korean_rules import KoreanRuleEngine

# Hugging Face 캐시 기본 경로
_HF_CACHE_DIR = Path.home() / ".cache" / "huggingface" / "hub"


def _get_model_cache_dir(model_name: str) -> Path:
    """theSOL1/kogrammar-distil → models--theSOL1--kogrammar-distil"""
    folder = "models--" + model_name.replace("/", "--")
    return _HF_CACHE_DIR / folder


def _delete_model_cache(model_name: str):
    """손상된 모델 캐시 폴더를 삭제한다."""
    cache_path = _get_model_cache_dir(model_name)
    if cache_path.exists():
        print(f"[*] [Transformer] 손상된 캐시 삭제 중: {cache_path}")
        shutil.rmtree(cache_path, ignore_errors=True)
        print("[*] [Transformer] 캐시 삭제 완료. 재다운로드를 시도합니다...")
    else:
        print("[*] [Transformer] 캐시 없음 — 신규 다운로드를 시도합니다...")


class TransformerSpellChecker:
    """KoGrammar(KoBART 기반) 오픈소스 트랜스포머 맞춤법 교정기"""

    # 1차: 경량 distil 버전 (빠름), 2차 fallback: base 버전 (정확)
    MODEL_CANDIDATES = [
        "theSOL1/kogrammar-distil",
        "theSOL1/kogrammar-base",
    ]
    MAX_RETRY = 2  # 모델 1개당 최대 재시도 횟수

    # 코랩에서 파인튜닝한 모델을 이 폴더에 넣으면 그 모델을 먼저 씀 (없으면 기존 모델)
    FINETUNED_DIR = Path(__file__).resolve().parent.parent / "models" / "opne-kogrammar-ft"

    def __init__(self, model_name: str = "theSOL1/kogrammar-distil"):
        if (self.FINETUNED_DIR / "config.json").exists():
            model_name = str(self.FINETUNED_DIR)
        self.model_name = model_name
        self.tokenizer = None
        self.model = None
        self.is_loaded = False
        self.load_error = None
        self._lock = threading.Lock()

        # 비동기로 모델 로딩 시작 (초기 실행 지연 방지)
        threading.Thread(target=self._load_model_with_retry, daemon=True).start()

    # ------------------------------------------------------------------
    # 내부 로딩 로직
    # ------------------------------------------------------------------
    def _load_model_with_retry(self):
        """오류 발생 시 캐시 삭제 → 재다운로드 (최대 MAX_RETRY회).
        모든 재시도 실패 시 다음 후보 모델로 전환."""
        candidates = [self.model_name] + [
            m for m in self.MODEL_CANDIDATES if m != self.model_name
        ]

        for candidate in candidates:
            for attempt in range(1, self.MAX_RETRY + 2):
                try:
                    if attempt > 1 and Path(candidate).exists():
                        break  # 내 컴퓨터의 파인튜닝 모델 폴더는 지우지 않고 다음 후보로
                    if attempt > 1:
                        print(
                            f"[*] [Transformer] 재시도 {attempt-1}/{self.MAX_RETRY}회 "
                            f"({candidate}) — 캐시 삭제 후 재다운로드..."
                        )
                        _delete_model_cache(candidate)
                    else:
                        print(f"[*] [Transformer] 모델 로딩 중: {candidate}")
                        print("    (첫 실행 시 Hugging Face에서 가중치를 자동으로 다운로드합니다)")

                    self._load_model(candidate)

                    if self.is_loaded:
                        return  # 성공

                except Exception as e:
                    self.load_error = str(e)
                    print(f"[*] [Transformer] 로드 오류 ({candidate}, 시도 {attempt}): {e}")
                    if attempt > self.MAX_RETRY:
                        print(
                            f"[*] [Transformer] {candidate} 재시도 한도 초과. "
                            "다음 후보로 전환합니다."
                        )

        print("[*] [Transformer] 모든 모델 후보 실패. 규칙 엔진으로 대체 가동됩니다.")

    def _load_model(self, model_name: str):
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

        tokenizer = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
        model.eval()

        with self._lock:
            self.tokenizer = tokenizer
            self.model = model
            self.model_name = model_name
            self.is_loaded = True
            self.load_error = None
        print(f"[*] [Transformer] ✅ {model_name} 로딩 완료! (Zero-API 딥러닝 추론 준비됨)")

    # ------------------------------------------------------------------
    # 추론
    # ------------------------------------------------------------------
    def proofread(self, text: str) -> Dict:
        """트랜스포머 모델 추론 실행 (미로딩 시 룰 엔진 Fallback)"""
        if not self.is_loaded or self.model is None or self.tokenizer is None:
            return KoreanRuleEngine.proofread(text)

        try:
            import torch
            with self._lock:
                # KoBART 토크나이저는 시작/끝 토큰을 자동으로 붙이지 않으므로 직접 붙임.
                # (빠뜨리면 모델이 문장 끝을 몰라 뒤에 의미 없는 글자를 계속 생성함)
                tok = self.tokenizer
                body_ids = tok.encode(text.strip())
                input_ids = torch.tensor([[tok.bos_token_id] + body_ids + [tok.eos_token_id]])
                with torch.no_grad():
                    output_ids = self.model.generate(
                        input_ids,
                        # 교정문은 원문과 길이가 비슷해야 하므로 생성 길이를 원문 기준으로 제한
                        max_new_tokens=len(body_ids) + 8,
                        num_beams=4,
                        early_stopping=True,
                        eos_token_id=tok.eos_token_id,
                    )
                corrected_text = tok.decode(output_ids[0], skip_special_tokens=True).strip()

            if corrected_text == text.strip():
                return {"has_error": False, "original": text, "corrected": text, "errors": []}

            # 모델이 원문에 없던 문장을 지어 붙이는 경우(환각)는 결과를 버림
            if len(corrected_text) > len(text.strip()) * 1.3 + 3:
                print(f"[Transformer] 원문보다 지나치게 긴 출력이라 무시: \"{corrected_text[:40]}...\"")
                return {"has_error": False, "original": text, "corrected": text, "errors": []}

            errors = self._extract_diff_errors(text.strip(), corrected_text)
            return {
                "has_error": len(errors) > 0,
                "original": text,
                "corrected": corrected_text,
                "errors": errors,
            }
        except Exception as e:
            print(f"[Transformer 추론 오류]: {e}")
            return KoreanRuleEngine.proofread(text)

    def generate_candidates(self, text: str, n: int = 4, num_beams: int = 4,
                            repetition_penalty: float = 1.0) -> List[str]:
        """교정 후보 문장 여러 개 생성 (로컬 Evaluator가 이 중에서 고름). 미로딩 시 빈 목록"""
        if not self.is_loaded or self.model is None or self.tokenizer is None:
            return []
        try:
            import torch
            with self._lock:
                tok = self.tokenizer
                body_ids = tok.encode(text.strip())
                input_ids = torch.tensor([[tok.bos_token_id] + body_ids + [tok.eos_token_id]])
                with torch.no_grad():
                    output_ids = self.model.generate(
                        input_ids,
                        max_new_tokens=len(body_ids) + 8,
                        num_beams=max(num_beams, n),
                        num_return_sequences=n,
                        early_stopping=True,
                        repetition_penalty=repetition_penalty,
                        eos_token_id=tok.eos_token_id,
                    )
                outs = [tok.decode(o, skip_special_tokens=True).strip() for o in output_ids]
            # 중복 제거 (순서 유지)
            return list(dict.fromkeys(o for o in outs if o))
        except Exception as e:
            print(f"[Transformer 후보 생성 오류]: {e}")
            return []

    def _extract_diff_errors(self, original: str, corrected: str) -> List[Dict]:
        """원문과 교정문의 어절 단위 diff를 비교하여 오타 항목 도출"""
        orig_words = original.split()
        corr_words = corrected.split()
        matcher = difflib.SequenceMatcher(None, orig_words, corr_words)

        errors = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ("replace", "delete", "insert"):
                wrong_part = " ".join(orig_words[i1:i2])
                fixed_part = " ".join(corr_words[j1:j2])
                if wrong_part != fixed_part:
                    errors.append({
                        "wrong": wrong_part if wrong_part else "(누락)",
                        "fixed": fixed_part if fixed_part else "(삭제)",
                        "reason": "트랜스포머(KoGrammar) AI 모델이 추천하는 문맥 맞춤법 교정입니다.",
                    })

        # 어절 단위로 잡지 못한 미세 차이는 전체 대체로 보완
        if not errors and original != corrected:
            errors.append({
                "wrong": original,
                "fixed": corrected,
                "reason": "트랜스포머 딥러닝 모델이 문맥상 적절하게 교정한 문장입니다.",
            })

        return errors
