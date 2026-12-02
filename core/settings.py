"""
[사용자 설정 저장소]
- 검사 시점(트리거), 재검사 간격, LLM 사용 시점, 클립보드 자동 검사 등 실행 중 바꿀 수 있는 설정
- 기본값은 config.py(.env)에서, 사용자가 대시보드에서 바꾼 값은 data/user_settings.json에 저장
- 어느 스레드에서든 settings.get("키")로 최신 값을 읽음
"""

import json
import threading
from typing import Any, Dict, List

import config

# 검사 시점 (trigger_modes: 여러 개 동시 선택 가능)
TRIGGER_PAUSE = "pause"                # 타이핑을 잠시 멈추면 자동 검사 (실시간)
TRIGGER_SENTENCE_END = "sentence_end"  # . ? ! 또는 Enter 를 누를 때 검사
TRIGGER_HOTKEY = "hotkey"              # 단축키(Ctrl+Alt+Space)로 입력창 전체 검사

TRIGGER_MODES = {
    TRIGGER_PAUSE: "타이핑을 멈출 때 (실시간)",
    TRIGGER_SENTENCE_END: "문장을 끝낼 때 (. ? ! 또는 Enter)",
    TRIGGER_HOTKEY: "단축키를 누를 때 (Ctrl+Alt+Space, 입력창 전체)",
}

LLM_MODES = {
    "sentence_end": "문장이 끝났거나 직접 검사할 때만",
    "always": "매 검사마다",
    "off": "사용 안 함 (바른 + 규칙 엔진만)",
}

def _parse_modes(value: Any) -> List[str]:
    """'pause,hotkey' 문자열이나 리스트를 검사 시점 목록으로 변환 (알 수 없는 값은 제외)"""
    if isinstance(value, str):
        value = [v.strip() for v in value.split(",")]
    if not isinstance(value, (list, tuple)):
        return []
    return [m for m in TRIGGER_MODES if m in value]  # 순서 고정 + 중복 제거


DEFAULTS: Dict[str, Any] = {
    "trigger_modes": _parse_modes(config.TRIGGER_MODES) or list(TRIGGER_MODES),
    "debounce_seconds": config.DEBOUNCE_SECONDS,
    "cooldown_seconds": config.COOLDOWN_SECONDS,
    "llm_mode": config.LLM_MODE,
    "clipboard_auto_check": config.CLIPBOARD_AUTO_CHECK,
    # 카톡처럼 대화형 입력에서는 문장 끝 마침표를 잘 안 찍으므로, '끝 부호만 붙이는' 지적은 무시
    "ignore_end_punctuation": config.IGNORE_END_PUNCTUATION,
    # 채팅체(어때여 → 어때요, 하구 → 하고)만 고치는 지적은 무시
    "ignore_chat_style": config.IGNORE_CHAT_STYLE,
    # 테스트용: 바른·Gemini 없이 로컬 엔진만 사용
    # (python run.py --local 은 아래 '이번 실행에만' 값으로 켜지므로 저장된 설정을 바꾸지 않음)
    "local_only": False,
}


def _sanitize(key: str, value: Any) -> Any:
    """잘못된 값이 저장돼도 앱이 죽지 않도록 형식/범위 보정"""
    if key == "trigger_modes":
        # 빈 목록도 허용 (모두 끄면 자동 검사·단축키 검사가 모두 멈춤)
        return _parse_modes(value)
    if key == "llm_mode":
        return value if value in LLM_MODES else DEFAULTS[key]
    if key == "debounce_seconds":
        return min(max(float(value), 0.3), 10.0)
    if key == "cooldown_seconds":
        return min(max(float(value), 0.0), 60.0)
    if key in ("clipboard_auto_check", "ignore_end_punctuation", "ignore_chat_style", "local_only"):
        return bool(value)
    return value


class Settings:
    def __init__(self, path=None):
        self.path = path or (config.DATA_DIR / "user_settings.json")
        self._lock = threading.Lock()
        self._values: Dict[str, Any] = dict(DEFAULTS)  # 파일에 저장되는 값
        # 이번 실행에만 쓰는 값 (파일에 저장하지 않음). 예: python run.py --local
        self._session: Dict[str, Any] = {}
        self._load()
        if config.LOCAL_ONLY:
            self._session["local_only"] = True

    def _load(self):
        try:
            if self.path.exists():
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                # 예전 형식(단일 선택 trigger_mode) 저장값 이전
                if "trigger_mode" in saved and "trigger_modes" not in saved:
                    saved["trigger_modes"] = [saved.pop("trigger_mode")]
                for k, v in saved.items():
                    if k in DEFAULTS:
                        self._values[k] = _sanitize(k, v)
        except Exception as e:
            print(f"[설정] 저장된 설정을 읽지 못해 기본값을 사용합니다: {e}")

    def get(self, key: str) -> Any:
        with self._lock:
            value = self._session.get(key, self._values.get(key, DEFAULTS.get(key)))
            return list(value) if isinstance(value, list) else value

    def all(self) -> Dict[str, Any]:
        with self._lock:
            return {**self._values, **self._session}

    def update(self, **changes) -> None:
        with self._lock:
            for k, v in changes.items():
                if k not in DEFAULTS:
                    continue
                v = _sanitize(k, v)
                if k in self._session:
                    if v == self._session[k]:
                        continue  # 이번 실행에만 켠 값은 그대로 두고 저장하지 않음
                    del self._session[k]  # 사용자가 설정 창에서 직접 바꿈 → 저장값으로 반영
                self._values[k] = v
            data = dict(self._values)
        try:
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            print(f"[설정] 저장 실패: {e}")

    def reset(self) -> None:
        self.update(**DEFAULTS)


settings = Settings()
