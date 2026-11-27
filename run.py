"""
AgenticLinter 원클릭 파이썬 런처
- 실행 시 의존성 패키지(transformers, torch, pynput 등)를 자동 검사하고 누락 시 자동 설치
- 허깅페이스 오픈소스 트랜스포머(KoBART) 모델을 탑재하여 외부 API 키 입력 없이 즉시 가동
"""

import sys
import os
import subprocess
from pathlib import Path

# 콘솔 한글 인코딩 안전화 (Windows CP949 / UTF-8 호환)
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 필수 의존성 패키지 목록 (허깅페이스 트랜스포머 포함)
REQUIRED_PACKAGES = {
    "pynput": "pynput>=1.8.0",
    "requests": "requests>=2.31.0",
    "dotenv": "python-dotenv>=1.0.0",
    "numpy": "numpy>=1.24.0",
    "torch": "torch>=2.0.0",
    "transformers": "transformers>=4.30.0"
}

def check_and_install_dependencies():
    print("====================================================================")
    print("  ⚡ AgenticLinter (오픈소스 트랜스포머 AI 맞춤법 린터) 가동 준비")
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
        print("[*] 필요한 패키지를 인터넷에서 자동으로 다운로드 및 설치합니다...")
        print("    (transformers, torch 등 최초 1회 자동 설치)")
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

def ensure_env_file():
    print("\n[2/3] AI 엔진 설정 확인 중...")
    base_dir = Path(__file__).resolve().parent
    env_file = base_dir / ".env"
    example_file = base_dir / ".env.example"

    if not env_file.exists() and example_file.exists():
        content = example_file.read_text(encoding="utf-8")
        env_file.write_text(content, encoding="utf-8")

    print("[*] 오픈소스 트랜스포머 AI (KoBART Spell-Checker) 기본 탑재 완료!")
    print("    >> 별도의 API 키 발급/입력 없이 즉시 무료로 동작합니다. <<")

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
    ensure_env_file()
    run_app()
