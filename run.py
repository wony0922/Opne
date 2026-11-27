"""
AgenticLinter 원클릭 파이썬 런처
- 1. 필수 의존성 패키지(transformers, torch 등) 검사 및 자동 설치
- 2. 허깅페이스 오픈소스 AI 맞춤법 모델(KoBART) 가중치 파일 검사 및 확실한 다운로드 보장
     - 로드 오류 발생 시 손상된 캐시 삭제 → 최대 2회 자동 재다운로드
- 3. 에이전트 워크플로우 기반 실시간 린터 프로그램 실행
"""

import sys
import os
import shutil
import subprocess
from pathlib import Path

# 콘솔 한글 인코딩 안전화 (Windows CP949 / UTF-8 호환)
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 필수 의존성 패키지 목록
REQUIRED_PACKAGES = {
    "pynput": "pynput>=1.8.0",
    "requests": "requests>=2.31.0",
    "dotenv": "python-dotenv>=1.0.0",
    "numpy": "numpy>=1.24.0",
    "torch": "torch>=2.0.0",
    "transformers": "transformers>=4.30.0"
}

MODEL_NAME = "heewon/kobart-spell-checker"
_HF_CACHE_DIR = Path.home() / ".cache" / "huggingface" / "hub"

def _model_cache_path() -> Path:
    folder = "models--" + MODEL_NAME.replace("/", "--")
    return _HF_CACHE_DIR / folder

def _delete_model_cache():
    """손상된 모델 캐시를 삭제한다."""
    cache_path = _model_cache_path()
    if cache_path.exists():
        print(f"[*] 손상된 캐시 폴더 삭제 중: {cache_path}")
        shutil.rmtree(cache_path, ignore_errors=True)
        print("[*] 캐시 삭제 완료.")
    else:
        print("[*] 캐시 폴더가 없습니다. 신규 다운로드를 진행합니다.")

def check_and_install_dependencies():
    print("====================================================================")
    print("  ⚡ AgenticLinter (오픈소스 AI 맞춤법 린터) 가동 준비")
    print("====================================================================")
    print("\n[1/3] 필수 의존성 및 AI 딥러닝 패키지 검사 중...")
    missing_packages = []
    for import_name, pip_spec in REQUIRED_PACKAGES.items():
        try:
            __import__(import_name)
        except ImportError:
            missing_packages.append(pip_spec)

    if missing_packages:
        print(f"[*] 누락된 패키지 감지: {missing_packages}")
        print("[*] 필요한 패키지를 자동으로 설치합니다...")
        req_file = Path(__file__).resolve().parent / "requirements.txt"
        if req_file.exists():
            cmd = [sys.executable, "-m", "pip", "install", "-r", str(req_file)]
        else:
            cmd = [sys.executable, "-m", "pip", "install"] + missing_packages
        
        try:
            subprocess.check_call(cmd)
            print("[*] 모든 AI 필수 패키지 설치 완료!")
        except Exception as e:
            print(f"[오류] 패키지 설치 실패: {e}")
            print("인터넷 연결을 확인하고 다시 실행해 주세요.")
            input("엔터 키를 누르면 종료합니다...")
            sys.exit(1)
    else:
        print("[*] 모든 필수 의존성 패키지가 정상적으로 준비되어 있습니다.")

def _try_load_model():
    """모델을 한 번 로드 시도. 성공이면 True, 실패이면 오류 메시지 반환."""
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME)
    _ = model.eval()
    return True

def ensure_model_downloaded():
    """트랜스포머 모델 가중치가 완전히 다운로드되어 있는지 검사.
    오류 발생 시 캐시 삭제 후 최대 2회 재다운로드 시도."""
    print(f"\n[2/3] AI 트랜스포머 모델({MODEL_NAME}) 가중치 검사 중...")
    print("    (최초 1회만 약 495MB를 다운로드하며, 이후에는 캐시에서 즉시 로드됩니다)")

    MAX_RETRY = 2
    for attempt in range(1, MAX_RETRY + 2):
        try:
            if attempt > 1:
                print(f"\n[*] 재시도 {attempt - 1}/{MAX_RETRY}회 — 손상된 캐시를 삭제하고 재다운로드합니다...")
                _delete_model_cache()
            else:
                print(f"[*] 모델 가중치 파일 확인 및 로딩 시작...")

            _try_load_model()
            print("[*] ✅ KoBART 맞춤법 AI 모델(신경망 두뇌) 준비 완료!")
            return True

        except Exception as e:
            err_msg = str(e)
            print(f"\n[주의] AI 모델 로드/다운로드 오류 (시도 {attempt}): {err_msg}")
            if attempt > MAX_RETRY:
                print("      -> 재시도 한도 초과.")
                print("      -> 안전을 위해 내장 지능형 규칙/RAG 엔진으로 백업 구동됩니다.")
                return False

    return False

def ensure_env_file():
    base_dir = Path(__file__).resolve().parent
    env_file = base_dir / ".env"
    example_file = base_dir / ".env.example"

    if not env_file.exists() and example_file.exists():
        content = example_file.read_text(encoding="utf-8")
        env_file.write_text(content, encoding="utf-8")

def run_app():
    print("\n[3/3] 프로그램을 실행합니다!")
    print("="*68)
    print("  [단축키 안내]")
    print("  • [Ctrl + Shift + S] : 실시간 감지 ON / OFF 토글")
    print("  • [Ctrl + Alt + C]   : 클립보드 텍스트 즉시 검사")
    print("  • [Tab]              : 검사 팝업에서 교정안 클립보드 복사")
    print("  • [A]                : 신조어/전문용어 사용자 사전 등록")
    print("  • [Esc]              : 팝업 닫기")
    print("="*68)
    print("\n  >> 실시간 모니터링이 시작되었습니다. 글을 작성해 보세요! <<\n")

    from main import AgenticLinterApp
    app = AgenticLinterApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n프로그램을 종료합니다.")
        sys.exit(0)

if __name__ == "__main__":
    check_and_install_dependencies()
    ensure_model_downloaded()
    ensure_env_file()
    run_app()
