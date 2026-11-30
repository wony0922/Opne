"""
[Bareun(바른) 맞춤법 교정 엔진 연동 모듈]
- 공식 라이브러리: bareunpy (api.bareun.ai gRPC/ConnectRPC)
- 1단계: 형태소 분석 기반 고품질 맞춤법, 띄어쓰기, 조사, 어미 교정 (0.1~0.2초 초고속)
- API 키 미발급/오류 시: 로컬 트랜스포머(KoGrammar) 및 규칙 엔진으로 자동 Fallback
- 반환 형식 통일:
  {"has_error": bool, "original": str, "corrected": str, "errors": [{"wrong", "fixed", "reason"}]}
"""

import os
from typing import Dict, Any, Optional

from core import api_usage

try:
    import bareunpy as br
    HAS_BAREUNPY = True
except Exception:
    HAS_BAREUNPY = False


class BareunSpeller:
    """바른(Bareun) 맞춤법 검사기 클라이언트 래퍼"""
    _instance: Optional['BareunSpeller'] = None
    _corrector = None

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("BAREUN_API_KEY", "")
        self.is_ready = False
        if HAS_BAREUNPY and self.api_key and not self.api_key.startswith("your_"):
            try:
                self._corrector = br.Corrector(apikey=self.api_key)
                self.is_ready = True
            except Exception as e:
                print(f"[Bareun] 초기화 오류: {e}")
                self.is_ready = False

    @classmethod
    def get_instance(cls, api_key: str = "") -> 'BareunSpeller':
        if cls._instance is None:
            cls._instance = BareunSpeller(api_key)
        elif api_key and cls._instance.api_key != api_key:
            cls._instance = BareunSpeller(api_key)
        return cls._instance

    def correct_text(self, text: str) -> Dict[str, Any]:
        """바른 API를 호출하여 구조화된 맞춤법 교정 데이터 반환"""
        no_error = {"has_error": False, "original": text, "corrected": text, "errors": []}
        if not self.is_ready or not self._corrector:
            return {**no_error, "_fallback": True}

        try:
            api_usage.record("bareun")
            res = self._corrector.correct_error(text)
            data = self._corrector.as_json(res)

            # 바른 공식 응답 구조:
            # - data["revised"]: 전체 교정된 문장
            # - data["revisedBlocks"]: 개별 수정 블록 리스트
            # - data["helps"]: 도움말 사전 {helpId: {comment: "..."}}
            corrected_text = data.get("revised", text) or text
            helps = data.get("helps", {}) or {}
            revised_blocks = data.get("revisedBlocks", []) or []

            errors = []
            for block in revised_blocks:
                orig_obj = block.get("origin", {})
                wrong = orig_obj.get("content", "") if isinstance(orig_obj, dict) else str(orig_obj)
                fixed = block.get("revised", "")

                # 도움말(사유) 추출
                reason, rule_ref = "", ""
                revisions = block.get("revisions", [])
                if revisions:
                    first_rev = revisions[0]
                    help_id = first_rev.get("helpId", "")
                    if help_id and help_id in helps:
                        reason = helps[help_id].get("comment", "")
                        # 바른이 알려 주는 근거 규정 (예: "한글맞춤법, 제6장 …, 부록, 문장 부호, 마침표")
                        rule_ref = helps[help_id].get("ruleArticle", "") or ""

                if not reason:
                    reason = "바른(Bareun) 한국어 맞춤법·문법 교정"

                if wrong and fixed and wrong != fixed:
                    errors.append({
                        "wrong": wrong,
                        "fixed": fixed,
                        "reason": reason,
                        "rule_ref": rule_ref,
                    })

            has_error = len(errors) > 0 and corrected_text != text
            return {
                "has_error": has_error,
                "original": text,
                "corrected": corrected_text,
                "errors": errors
            }

        except Exception as e:
            # API 키 만료나 네트워크 실패 시 fallback (원인 파악을 위해 로그는 남김)
            print(f"[Bareun] API 호출 실패 → 규칙 엔진/LLM으로 대체: {type(e).__name__}: {e}")
            return {**no_error, "_fallback": True}
