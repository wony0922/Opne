"""
[외부 API 호출량 계측]
- Bareun / Gemini / OpenAI 실제 네트워크 호출 횟수와 캐시 적중 횟수를 집계
- 콘솔 로그로 사용량을 확인해 토큰/요금 낭비를 추적
"""

import threading
from collections import Counter

_lock = threading.Lock()
_counts: Counter = Counter()


def record(name: str, n: int = 1) -> None:
    with _lock:
        _counts[name] += n


def snapshot() -> dict:
    with _lock:
        return dict(_counts)


def summary() -> str:
    c = snapshot()
    return (f"Bareun {c.get('bareun', 0)}회 · Gemini {c.get('gemini', 0)}회 · "
            f"OpenAI {c.get('openai', 0)}회 · 캐시 적중 {c.get('cache_hit', 0)}회")
