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

# LLM(Gemini/OpenAI) 호출 시점 (토큰 절약)
#  - "sentence_end": 실시간 타이핑 중에는 바른+규칙 엔진만, 문장이 끝났을 때(. ? ! 또는 Enter)·
#                    클립보드/단축키/Playground 검사 시에만 LLM 호출 (기본값)
#  - "always"      : 매 검사마다 LLM 호출
#  - "off"         : LLM 호출 안 함 (바른 + 규칙 엔진만)
LLM_MODE = os.getenv("LLM_MODE", "sentence_end").lower()
# 같은 문장 재검사 시 API를 다시 부르지 않도록 결과를 보관하는 개수
RESULT_CACHE_SIZE = int(os.getenv("RESULT_CACHE_SIZE", "256"))

def _usable_key(key: str) -> bool:
    return bool(key) and not key.startswith("your_")

# 클라우드 LLM(Gemini/OpenAI)을 쓸 수 있는지. False일 때만 로컬 KoGrammar 예비 모델을 불러옴
HAS_CLOUD_LLM = (
    (LLM_PROVIDER == "gemini" and _usable_key(GEMINI_API_KEY))
    or (LLM_PROVIDER == "openai" and _usable_key(OPENAI_API_KEY))
)

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# 단축키 설정
HOTKEY_TOGGLE = "<ctrl>+<shift>+s"       # 실시간 감지 ON / OFF 토글
HOTKEY_INSPECT = "<ctrl>+<alt>+c"       # 선택된 텍스트 즉시 검사
HOTKEY_INSPECT_FIELD = "<ctrl>+<alt>+<space>" # 현재 입력창 전체 즉시 검사
HOTKEY_APPLY = "Tab"                    # 교정안 즉시 적용 (팝업이 떠 있을 때만, 단어장 등록은 팝업 버튼 클릭)
HOTKEY_IGNORE = "Escape"                # 팝업 닫기 / 무시

# 타이핑 감지 설정
DEBOUNCE_SECONDS = float(os.getenv("DEBOUNCE_SECONDS", "1.5"))  # 타이핑 멈춤 감지 시간
MIN_TEXT_LENGTH = int(os.getenv("MIN_TEXT_LENGTH", "4"))         # 최소 검사 글자 수
MAX_BUFFER_LENGTH = 300                                         # 최근 타이핑 보관 최대 길이

# 아래 값들은 기본값이며, 대시보드 [설정]에서 바꾸면 data/user_settings.json 값이 우선합니다
# 검사 시점 (쉼표로 여러 개): pause(타이핑 멈출 때), sentence_end(. ? ! 또는 Enter), hotkey(Ctrl+Alt+Space)
TRIGGER_MODES = os.getenv("TRIGGER_MODES", "pause,sentence_end,hotkey").lower()
# 자동 검사 후 다음 자동 검사까지 최소 대기 시간(초). 단축키 검사는 대기 없이 바로 실행
COOLDOWN_SECONDS = float(os.getenv("COOLDOWN_SECONDS", "3"))
# 복사(Ctrl+C)할 때 자동 검사 여부
CLIPBOARD_AUTO_CHECK = os.getenv("CLIPBOARD_AUTO_CHECK", "true").lower() == "true"
# 문장 끝 마침표·물음표·느낌표가 빠진 것은 지적하지 않음 (카톡 등 대화형 입력용)
IGNORE_END_PUNCTUATION = os.getenv("IGNORE_END_PUNCTUATION", "true").lower() == "true"
# 로컬 전용 모드(테스트용): 바른·Gemini를 부르지 않고 규칙 엔진 + Kiwi + 로컬 KoGrammar만 사용
# (설정 창에서 바로 켜고 끌 수 있고, python run.py --local 로 실행하면 이번 실행에만 켜짐)
LOCAL_ONLY = os.getenv("OPNE_LOCAL_ONLY", "false").lower() == "true"
# 채팅체(어때여, 하구, 넘 좋아)를 표준어로만 바꾸는 교정은 지적하지 않음 (기본: 지적함)
IGNORE_CHAT_STYLE = os.getenv("IGNORE_CHAT_STYLE", "false").lower() == "true"

# RAG & Memory 파일 경로
RULES_DB_PATH = DATA_DIR / "spelling_rules.json"
USER_MEMORY_PATH = DATA_DIR / "user_memory.json"
