"""
[Naver SpellerProxy 연동 모듈]
- 네이버 맞춤법 검사기를 활용한 빠른 로컬 교정
- passportKey 를 동적으로 추출하여 세션 캐싱 (유효 ~25분)
- 반환 형식을 KoreanRuleEngine/LLMClient 와 동일하게 통일
  → {"has_error": bool, "original": str, "corrected": str, "errors": [{"wrong", "fixed", "reason"}]}
"""

import re
import time
import json
from typing import Dict, Any, Optional

import requests

# ── 모듈 레벨 캐시 ──
_last_key: str = ""
_last_fetched: float = 0.0
_session: Optional[requests.Session] = None


def _get_session() -> requests.Session:
    """세션 싱글턴 (User-Agent 설정 포함)"""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            )
        })
    return _session


def fetch_passport_key() -> str:
    """네이버 검색 페이지에서 passportKey 를 추출하고 캐싱한다."""
    global _last_key, _last_fetched
    if _last_key and (time.time() - _last_fetched) < 25 * 60:
        return _last_key

    sess = _get_session()
    # 검색어를 포함해야 passportKey가 포함된 전체 페이지가 반환됨
    resp = sess.get(
        "https://search.naver.com/search.naver",
        params={"query": "맞춤법검사"},
        timeout=10,
    )
    resp.raise_for_status()

    m = re.search(r"passportKey=([a-zA-Z0-9]+)", resp.text)
    if not m:
        raise RuntimeError("Unable to locate passportKey in Naver page")

    _last_key = m.group(1)
    _last_fetched = time.time()
    return _last_key


def correct_text(text: str) -> Dict[str, Any]:
    """Naver SpellerProxy 를 호출하여 맞춤법 교정 결과를 반환한다.
    네트워크 장애나 서버 차단 시 1.5초 내에 즉시 로컬 엔진으로 fallback 처리.
    """
    no_error = {"has_error": False, "original": text, "corrected": text, "errors": []}

    sess = _get_session()
    try:
        key = fetch_passport_key()
    except Exception as e:
        # 네이버 키 획득 실패 시 빠르게 fallback (콘솔 도배 방지)
        return {**no_error, "_fallback": True}

    url = "https://speller.cs.naver.com/speller/check.json"
    params = {
        "_callback": "_spellerCheck",
        "q": text,
        "color_blind": 0,
        "_": int(time.time() * 1000),
        "passportKey": key,
    }
    try:
        resp = sess.get(url, params=params, timeout=1.5)
        resp.raise_for_status()
    except Exception as e:
        return {**no_error, "_fallback": True}

    # 응답: _spellerCheck({ ... });  →  JSON 추출
    try:
        raw = resp.text
        payload_str = raw[raw.find('{') : raw.rfind('}') + 1]
        data = json.loads(payload_str)
    except Exception as e:
        print(f"[Naver] JSON 파싱 실패 → fallback: {e}")
        return {**no_error, "_fallback": True}

    # ── Naver SpellerProxy 응답 구조 ──
    # data["message"]  → 교정된 문장 (string, HTML 태그 포함 가능)
    # data["errInfo"]  → 오류 목록 [{orgStr, candWord, info}, ...]
    corrected_raw = data.get("message", text)

    # HTML 태그 제거 (Naver는 <span> 등으로 감싸는 경우가 있음)
    corrected = re.sub(r'<[^>]+>', '', str(corrected_raw)) if corrected_raw else text

    err_infos = data.get("errInfo", [])
    errors = []
    for ei in err_infos:
        org_str = ei.get("orgStr", "")
        cand_word = ei.get("candWord", "")
        help_str = ei.get("info", ei.get("help", ""))
        if org_str and cand_word and org_str != cand_word:
            errors.append({
                "wrong": org_str,
                "fixed": cand_word,
                "reason": help_str,
            })

    has_error = len(errors) > 0 and corrected != text
    return {
        "has_error": has_error,
        "original": text,
        "corrected": corrected,
        "errors": errors,
    }
