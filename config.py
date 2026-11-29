import os
from pathlib import Path
from dotenv import load_dotenv

# 기본 경로
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# .env 로드
load_dotenv(BASE_DIR / ".env")

# LLM 및 외부 맞춤법 엔진 설정
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
BAREUN_API_KEY = os.getenv("BAREUN_API_KEY", "")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
USE_BAREUN_FIRST = os.getenv("USE_BAREUN_FIRST", "true").lower() == "true"

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# 단축키 설정
HOTKEY_TOGGLE = "<ctrl>+<shift>+s"       # 실시간 감지 ON / OFF 토글
HOTKEY_INSPECT = "<ctrl>+<alt>+c"       # 선택된 텍스트 즉시 검사
HOTKEY_APPLY = "Tab"                    # 교정안 즉시 적용
HOTKEY_IGNORE = "Escape"                # 팝업 닫기 / 무시
HOTKEY_ADD_DICT = "a"                   # 사용자 사전에 추가

# 타이핑 감지 설정
DEBOUNCE_SECONDS = float(os.getenv("DEBOUNCE_SECONDS", "1.5"))  # 타이핑 멈춤 감지 시간
MIN_TEXT_LENGTH = int(os.getenv("MIN_TEXT_LENGTH", "4"))         # 최소 검사 글자 수
MAX_BUFFER_LENGTH = 300                                         # 최근 타이핑 보관 최대 길이

# RAG & Memory 파일 경로
RULES_DB_PATH = DATA_DIR / "spelling_rules.json"
USER_MEMORY_PATH = DATA_DIR / "user_memory.json"
