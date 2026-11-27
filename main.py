"""
====================================================================
AgenticLinter - 실시간 AI 맞춤법 & 오탈자 검사 에이전트
지능시스템 (01~11강) 핵심 기술 융합 프로그램
====================================================================
단축키 안내:
  - [Ctrl + Shift + S] : 실시간 감지 ON / OFF 토글
  - [Ctrl + Alt + C]   : 현재 복사된 클립보드 즉시 검사
  - [Tab]              : 검사 팝업에서 교정안 클립보드 복사 적용
  - [A]                : 신조어/전문용어 사용자 단어장에 등록 (재경고 방지)
  - [Esc]              : 팝업 닫기
"""

import sys
import threading
import time
from pynput import keyboard

import config
from core.memory import SpellingRulesRAG, LongTermMemory
from core.agents import MultiAgentOrchestrator
from core.perception import KeyboardPerceptionManager
from core.ui_overlay import FloatingLinterUI

class AgenticLinterApp:
    def __init__(self):
        print("="*64)
        print("  ⚡ AgenticLinter (실시간 맞춤법 린터) 초기화 중...")
        print("="*64)

        # 1. RAG & Long-term Memory 초기화 (06, 11강)
        self.rag = SpellingRulesRAG(config.RULES_DB_PATH)
        self.memory = LongTermMemory(config.USER_MEMORY_PATH)

        # 2. Multi-Agent Orchestrator 초기화 (07, 08, 10강)
        self.orchestrator = MultiAgentOrchestrator(self.rag, self.memory)

        # 3. UI Overlay 초기화
        self.ui = FloatingLinterUI(
            on_apply=self.apply_correction,
            on_add_vocab=self.add_to_user_vocab
        )

        # 4. Perception 키보드 매니저 초기화
        self.perception = KeyboardPerceptionManager(
            on_text_ready=self.on_text_detected,
            on_toggle_status=self.on_status_toggled
        )

        # 글로벌 핫키 리스너
        self.hotkeys = keyboard.GlobalHotKeys({
            config.HOTKEY_TOGGLE: self.perception.toggle_active,
            config.HOTKEY_INSPECT: self.inspect_clipboard
        })

        self.last_clipboard_text = ""

    def run(self):
        """프로그램 실행"""
        # 백그라운드 리스너 시작
        self.perception.start()
        self.hotkeys.start()

        # 클립보드 자동 감시 백그라운드 스레드 시작 (Ctrl+C 복사 시 자동 검사)
        threading.Thread(target=self._clipboard_watcher_loop, daemon=True).start()

        # 시작 1초 후 가동 확인용 토스트 팝업 자동 표시
        threading.Thread(target=self._startup_notification, daemon=True).start()

        print("\n[시스템 가동 완료]")
        print("  • 실시간 타이핑 감지 중 (단축키: Ctrl + Shift + S 로 On/Off)")
        print("  • 복사(Ctrl+C) 자동 감지 및 즉시 검사(Ctrl+Alt+C) 활성화")
        print("  • 글을 작성하다가 타이핑을 멈추거나 복사하면 우측 하단에 팝업이 뜹니다.\n")

        # UI 메인 루프 (Tkinter 메인 스레드)
        self.ui.init_ui()

    def _startup_notification(self):
        time.sleep(1.2)
        self.ui.show_toast("AgenticLinter 실시간 맞춤법 감지 시작됨!", is_active=True)

    def _clipboard_watcher_loop(self):
        """복사(Ctrl+C)한 텍스트가 있을 때 자동으로 오탈자 검사 연동"""
        while True:
            time.sleep(1.0)
            if not self.perception.is_active:
                continue
            try:
                if self.ui.root:
                    clip = self.ui.root.clipboard_get()
                    if clip and clip != self.last_clipboard_text and len(clip.strip()) >= config.MIN_TEXT_LENGTH:
                        self.last_clipboard_text = clip
                        # 클립보드 텍스트 검사
                        print(f"\n[클립보드 감지] \"{clip.strip()[:35]}...\"")
                        self.on_text_detected(clip.strip())
            except Exception:
                pass

    def on_text_detected(self, text: str):
        """타이핑 멈춤 또는 클립보드 감지 시 에이전트 분석 실행"""
        def _process():
            try:
                print(f"[검사 시작] 텍스트: \"{text}\"")
                result = self.orchestrator.process_text(text)
                if result and result.get("has_error", False):
                    errors = result.get('errors', [])
                    print(f"  👉 [오탈자 감지! {len(errors)}건]")
                    for err in errors:
                        print(f"     • {err.get('wrong')} ➔ {err.get('fixed')} ({err.get('reason')})")
                    print(f"     교정문: {result.get('corrected')}")
                    # 우측 하단 플로팅 린터 팝업 카드 표시
                    self.ui.show_linter_card(result)
                else:
                    print("  ✔ [검사 통과] 맞춤법 오류 없음")
            except Exception as e:
                print(f"[처리 오류] {e}")

        threading.Thread(target=_process, daemon=True).start()

    def on_status_toggled(self, is_active: bool):
        """프로그램 ON / OFF 토글 시 토스트 알림"""
        status_msg = "실시간 맞춤법 감지 활성화" if is_active else "실시간 맞춤법 감지 일시정지"
        print(f"\n[상태 변경] {status_msg}")
        self.ui.show_toast(status_msg, is_active=is_active)

    def inspect_clipboard(self):
        """Ctrl + Alt + C: 현재 클립보드 텍스트 강제 검사"""
        def _inspect():
            try:
                if self.ui.root:
                    clip_text = self.ui.root.clipboard_get()
                    if clip_text and clip_text.strip():
                        print(f"\n[수동 검사 요청] {clip_text[:40]}...")
                        self.on_text_detected(clip_text.strip())
            except Exception as e:
                print(f"[클립보드 읽기 실패] {e}")

        threading.Thread(target=_inspect, daemon=True).start()

    def apply_correction(self, corrected_text: str):
        """교정안 클립보드 복사"""
        try:
            if self.ui.root:
                self.ui.root.clipboard_clear()
                self.ui.root.clipboard_append(corrected_text)
                self.last_clipboard_text = corrected_text
                self.ui.root.update()
                self.ui.show_toast("교정안이 복사되었습니다! Ctrl+V로 붙여넣으세요.", is_active=True)
                print(f"[적용 완료] 클립보드 복사됨: {corrected_text}")
        except Exception as e:
            print(f"[클립보드 복사 실패] {e}")

    def add_to_user_vocab(self, word: str):
        """사용자 사전에 고유명사/전문용어 등록"""
        self.memory.add_user_word(word)
        self.ui.show_toast(f"'{word}' 사전 등록 완료! (앞으로 경고 제외)", is_active=True)
        print(f"[사전 등록] 사용자 단어 추가: {word}")

if __name__ == "__main__":
    app = AgenticLinterApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n프로그램을 종료합니다.")
        sys.exit(0)
