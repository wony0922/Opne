"""
====================================================================
Opne - 실시간 AI 맞춤법 & 오탈자 검사 에이전트
====================================================================
단축키:
  - [Ctrl + Shift + S] : 실시간 감지 ON / OFF 토글
  - [Ctrl + Alt + C]   : 현재 복사된 클립보드 즉시 검사
  - [Ctrl + Alt + Space]:  현재 입력창 전체 즉시 검사
  - [Tab]              : 검사 팝업에서 교정안 클립보드 복사 적용
  - [A]                : 신조어/전문용어 사용자 단어장에 등록 (재경고 방지)
  - [Esc]              : 팝업 닫기
"""

import sys
import threading
import time
from typing import Dict, Any, Optional
import tkinter as tk
from pynput import keyboard

import config
from core import api_usage
from core.settings import settings
from core.memory import SpellingRulesRAG, LongTermMemory
from core.agents import MultiAgentOrchestrator
from core.perception import KeyboardPerceptionManager
from core.ui_overlay import FloatingLinterUI
from core.ui_dashboard import LinterDashboardUI

class OpneApp:
    def __init__(self):
        print("="*64)
        print("  ⚡ Opne (실시간 맞춤법 린터) 초기화 중...")
        print("="*64)

        # 1. RAG & Long-term Memory 초기화 (06, 11강)
        self.rag = SpellingRulesRAG(config.RULES_DB_PATH)
        self.memory = LongTermMemory(config.USER_MEMORY_PATH)

        # 2. Multi-Agent Orchestrator 초기화 (07, 08, 10강)
        self.orchestrator = MultiAgentOrchestrator(self.rag, self.memory)

        # 3. Tkinter 루트 윈도우 생성
        self.root = tk.Tk()

        # 4. 메인 대시보드 GUI 생성
        self.dashboard = LinterDashboardUI(
            on_toggle_active=self.set_active_from_gui,
            on_test_inspect=self.test_inspect_text,
            is_active_init=True
        )
        self.dashboard.build_gui(self.root)

        # 5. 플로팅 린터 팝업 카드 UI 생성
        self.overlay_ui = FloatingLinterUI(
            on_apply=self.apply_correction,
            on_add_vocab=self.add_to_user_vocab
        )
        self.overlay_ui.root = self.root

        # 6. Perception 키보드 매니저 초기화
        self.perception = KeyboardPerceptionManager(
            on_text_ready=self.on_text_detected,
            on_toggle_status=self.on_status_toggled,
            on_escape_pressed=self.overlay_ui.close_card,
            on_tab_pressed=self.handle_tab_auto_replace
        )

        # 글로벌 핫키 리스너
        self.hotkeys = keyboard.GlobalHotKeys({
            config.HOTKEY_TOGGLE: self.perception.toggle_active,
            config.HOTKEY_INSPECT: self.inspect_clipboard,
            config.HOTKEY_INSPECT_FIELD: lambda: threading.Thread(
                target=self.perception.inspect_focused_field, daemon=True).start(),
        })

        # 클립보드 초기 텍스트를 현재 클립보드로 초기화하여 시작하자마자 자동 검사되는 것 방지
        try:
            self.last_clipboard_text = self.root.clipboard_get() or ""
        except Exception:
            self.last_clipboard_text = ""

    def run(self):
        """프로그램 실행"""
        # 백그라운드 리스너 시작
        self.perception.start()
        self.hotkeys.start()

        # 클립보드 자동 감시 백그라운드 스레드 (Ctrl+C 복사 시 자동 검사)
        threading.Thread(target=self._clipboard_watcher_loop, daemon=True).start()

        # AI 엔진 상태 업데이트 비동기 모니터링
        threading.Thread(target=self._monitor_ai_status, daemon=True).start()

        print("\n[시스템 가동 완료]")
        print("  • GUI 제어 대시보드 창이 열렸습니다.")
        print("  • 실시간 타이핑 감지 중 (단축키: Ctrl + Shift + S 로 On/Off)")
        print("  • 복사(Ctrl+C) 자동 감지 및 즉시 검사(Ctrl+Alt+C) 활성화\n")

        # Tkinter 메인 이벤트 루프
        self.root.mainloop()

    def _monitor_ai_status(self):
        """실제로 쓰이는 교정 엔진을 대시보드 뱃지에 표시 (예: '바른 + Gemini 사용 중')"""
        time.sleep(1.0)
        proofreader = self.orchestrator.proofreader
        engines = ["바른"] if proofreader.use_bareun and proofreader.bareun.is_ready else []

        if config.HAS_CLOUD_LLM:
            engines.append("Gemini" if config.LLM_PROVIDER == "gemini" else "OpenAI")
            self.dashboard.update_ai_status(" + ".join(engines) + " 사용 중", color="#22c55e")
            return

        # API 키가 없을 때만: 로컬 예비 모델(KoGrammar) 로딩 상태 표시
        checker = proofreader.llm.transformer_checker
        while True:
            if checker.is_loaded:
                label = " + ".join(engines + ["로컬 KoGrammar"]) + " 사용 중"
                self.dashboard.update_ai_status(label, color="#22c55e")
                break
            elif checker.load_error:
                label = " + ".join(engines + ["규칙 엔진"]) + " 사용 중 (로컬 모델 실패)"
                self.dashboard.update_ai_status(label, color="#f59e0b")
                break
            else:
                self.dashboard.update_ai_status("로컬 예비 모델 준비 중...", color="#f59e0b")
            time.sleep(1.5)

    def _clipboard_watcher_loop(self):
        """복사(Ctrl+C)한 텍스트가 있을 때 자동으로 오탈자 검사 연동"""
        while True:
            time.sleep(1.0)
            if not self.perception.is_active:
                continue
            try:
                clip = self.root.clipboard_get()
                if not settings.get("clipboard_auto_check"):
                    # 꺼져 있는 동안 복사한 내용은 다시 켰을 때 검사하지 않도록 기억만 해 둠
                    self.last_clipboard_text = clip
                    continue
                if clip and clip != self.last_clipboard_text and len(clip.strip()) >= config.MIN_TEXT_LENGTH:
                    self.last_clipboard_text = clip
                    print(f"\n[클립보드 감지] \"{clip.strip()[:35]}...\"")
                    self.on_text_detected(clip.strip(), is_final=True)
            except Exception:
                pass

    def on_text_detected(self, text: str, is_final: bool = False):
        """타이핑 멈춤 또는 클립보드 감지 시 에이전트 분석 실행
        is_final=False(타이핑 중)이면 LLM_MODE 설정에 따라 바른+규칙 엔진만 사용해 토큰 절약"""
        def _process():
            try:
                print(f"[검사 시작] 텍스트: \"{text}\"")
                result = self.orchestrator.process_text(text, is_final=is_final)
                print(f"  [API 사용량] {api_usage.summary()}")
                if result and result.get("has_error", False):
                    errors = result.get('errors', [])
                    corrected = result.get('corrected', text)
                    print(f"  👉 [오탈자 감지! {len(errors)}건]")
                    for err in errors:
                        w = err.get('wrong', '')
                        f = err.get('fixed', '')
                        print(f"     • {w} ➔ {f} ({err.get('reason')})")
                        # 대시보드 히스토리 테이블에 추가
                        self.dashboard.add_history_entry(w, f, corrected)

                    # 우측 하단 플로팅 린터 팝업 카드 표시
                    # 같은 오류 집합에 대해 사용자가 Esc로 무시한 경우 재출현 방지
                    new_keys = [(e.get('wrong'), e.get('fixed')) for e in errors]
                    if not self.overlay_ui.popup_ignored or self.overlay_ui.last_error_keys != new_keys:
                        self.overlay_ui.popup_ignored = False
                        self.overlay_ui.last_error_keys = new_keys
                        self.overlay_ui.show_linter_card(result)
                else:
                    print("  ✔ [검사 통과] 맞춤법 오류 없음")
            except Exception as e:
                print(f"[처리 오류] {e}")

        threading.Thread(target=_process, daemon=True).start()

    def on_status_toggled(self, is_active: bool):
        """단축키(Ctrl+Shift+S)로 ON/OFF 토글 시 대시보드 및 토스트 동기화"""
        status_msg = "실시간 맞춤법 감지 활성화" if is_active else "실시간 맞춤법 감지 일시정지"
        print(f"\n[상태 변경] {status_msg}")
        self.dashboard.update_active_status(is_active)
        self.overlay_ui.show_toast(status_msg, is_active=is_active)

    def set_active_from_gui(self, is_active: bool):
        """대시보드 버튼 클릭으로 활성화 토글 시 키보드 매니저 동기화"""
        self.perception.set_active(is_active)

    def test_inspect_text(self, text: str) -> Dict[str, Any]:
        """대시보드 Playground 즉석 검사 요청 처리"""
        return self.orchestrator.process_text(text, is_final=True)

    def handle_tab_auto_replace(self):
        """팝업이 떠 있을 때 Tab 키를 누르면 기존에 잘못 작성된 문장을 지우고 교정안으로 자동 치환"""
        if not self.overlay_ui.window or not self.overlay_ui.window.winfo_exists():
            return
        
        result = self.overlay_ui.current_result
        if not result:
            return

        original = result.get("original", "").strip()
        corrected = result.get("corrected", "").strip()
        if not corrected or original == corrected:
            return

        def _do_replace():
            try:
                # 1. 팝업 닫기
                self.overlay_ui.close_card()

                # 2. 클립보드에 교정안 복사
                self.root.clipboard_clear()
                self.root.clipboard_append(corrected)
                self.last_clipboard_text = corrected
                self.root.update()

                # 3. 방금 타이핑한 원래 글자 수만큼 Backspace 입력하여 삭제
                # 한글/공백 길이 고려 (원문 길이만큼 지우고 붙여넣기)
                kb_controller = keyboard.Controller()
                time.sleep(0.05)
                del_count = len(original)
                for _ in range(del_count):
                    kb_controller.tap(keyboard.Key.backspace)
                    time.sleep(0.005)

                time.sleep(0.05)
                # 4. Ctrl + V 로 교정안 즉시 자동 입력
                with kb_controller.pressed(keyboard.Key.ctrl):
                    kb_controller.tap('v')

                print(f"[자동 치환 완료] \"{original}\" ➔ \"{corrected}\"")
                self.overlay_ui.show_toast("교정안으로 자동 교체되었습니다!", is_active=True)
            except Exception as e:
                print(f"[자동 치환 오류] {e}")

        threading.Thread(target=_do_replace, daemon=True).start()

    def inspect_clipboard(self):
        """Ctrl + Alt + C: 현재 클립보드 텍스트 강제 검사"""
        if not self.perception.is_active:
            print("[클립보드 검사 무시] 감지가 꺼져 있습니다.")
            return

        def _inspect():
            try:
                clip_text = self.root.clipboard_get()
                if clip_text and clip_text.strip():
                    print(f"\n[수동 검사 요청] {clip_text[:40]}...")
                    self.on_text_detected(clip_text.strip(), is_final=True)
            except Exception as e:
                print(f"[클립보드 읽기 실패] {e}")

        threading.Thread(target=_inspect, daemon=True).start()

    def apply_correction(self, corrected_text: str):
        """교정안 클립보드 복사"""
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(corrected_text)
            self.last_clipboard_text = corrected_text
            self.root.update()
            self.overlay_ui.show_toast("교정안이 복사되었습니다! Ctrl+V로 붙여넣으세요.", is_active=True)
            print(f"[적용 완료] 클립보드 복사됨: {corrected_text}")
        except Exception as e:
            print(f"[클립보드 복사 실패] {e}")

    def add_to_user_vocab(self, word: str):
        """사용자 사전에 고유명사/전문용어 등록"""
        self.memory.add_user_word(word)
        self.overlay_ui.show_toast(f"'{word}' 사전 등록 완료! (앞으로 경고 제외)", is_active=True)
        print(f"[사전 등록] 사용자 단어 추가: {word}")

if __name__ == "__main__":
    app = OpneApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n프로그램을 종료합니다.")
        sys.exit(0)
