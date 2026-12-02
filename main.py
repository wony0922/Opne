"""
====================================================================
Opne - 실시간 AI 맞춤법 & 오탈자 검사 에이전트
====================================================================
단축키:
  - [Ctrl + Shift + S] : 실시간 감지 ON / OFF 토글
  - [Ctrl + Alt + C]   : 현재 복사된 클립보드 즉시 검사
  - [Ctrl + Alt + Space]:  현재 입력창 전체 즉시 검사
  - [Tab]              : 검사 팝업이 떠 있을 때 입력창의 틀린 부분을 교정안으로 바꿈
  - [Esc]              : 팝업 닫기 (무시)
  (단어장 등록은 팝업의 '단어장 등록' 버튼을 클릭)
"""

import sys
import threading
import time
from typing import Dict, Any, Optional
import tkinter as tk
from pynput import keyboard

import config
from core import api_usage, text_replacer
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
        if config.LOCAL_ONLY:
            # python run.py --local : 이번 실행에만 로컬 전용 모드 (core/settings.py가 저장하지 않는 값으로 켬)
            print("  [로컬 전용 모드] 바른·Gemini를 부르지 않습니다.")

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
        self.dashboard.memory = self.memory  # 단어장 창에서 보기·삭제·추가
        # 설정을 저장하면(예: 로컬 전용 모드 켜기) 엔진 표시를 다시 확인
        self.dashboard.on_settings_saved = lambda: threading.Thread(
            target=self._monitor_ai_status, daemon=True).start()

        # 5. 플로팅 린터 팝업 카드 UI 생성
        self.overlay_ui = FloatingLinterUI(
            on_apply=self.handle_tab_auto_replace,  # [적용] 버튼도 Tab과 똑같이 입력창을 직접 고침
            on_add_vocab=self.add_to_user_vocab
        )
        self.overlay_ui.root = self.root

        # 6. Perception 키보드 매니저 초기화
        self.perception = KeyboardPerceptionManager(
            on_text_ready=self.on_text_detected,
            on_toggle_status=self.on_status_toggled,
            on_escape_pressed=self.overlay_ui.close_card,
            on_tab_pressed=self.handle_tab_auto_replace,
            is_card_open=lambda: self.overlay_ui.card_open,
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

    # ──────────────────────────────────────────────
    # Tk는 여러 스레드에서 동시에 쓰면 멈추거나 오류가 날 수 있으므로,
    # 다른 스레드에서 클립보드를 다룰 때는 Tk(메인) 스레드에 맡기고 끝날 때까지 기다림
    # ──────────────────────────────────────────────
    def _on_tk(self, fn, timeout: float = 2.0):
        if threading.current_thread() is threading.main_thread():
            return fn()
        done = threading.Event()
        box = {}

        def _run():
            try:
                box["value"] = fn()
            except Exception as e:
                box["error"] = e
            finally:
                done.set()

        self.root.after(0, _run)
        if not done.wait(timeout):
            raise TimeoutError("Tk 스레드 응답 없음")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def _clipboard_get(self) -> str:
        return self._on_tk(self.root.clipboard_get)

    def _clipboard_set(self, text: str):
        """클립보드에 넣고, 자동 검사가 이 복사를 다시 검사하지 않도록 기억"""
        def _set():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        self.last_clipboard_text = text
        self._on_tk(_set)

    def _monitor_ai_status(self):
        """실제로 쓰이는 교정 엔진을 대시보드 뱃지에 표시 (예: '바른 + Gemini 사용 중')"""
        time.sleep(1.0)
        proofreader = self.orchestrator.proofreader
        local_only = settings.get("local_only")
        engines = ["바른"] if proofreader.use_bareun and proofreader.bareun.is_ready and not local_only else []

        if config.HAS_CLOUD_LLM and not local_only:
            engines.append("Gemini" if config.LLM_PROVIDER == "gemini" else "OpenAI")
            self.dashboard.update_ai_status(" + ".join(engines) + " 사용 중", color="#22c55e")
            return

        # API 키가 없거나 로컬 전용 모드: 로컬 KoGrammar 로딩 상태 표시
        checker = proofreader.llm.local_checker()
        prefix = "[로컬 전용] " if local_only else ""
        while True:
            if settings.get("local_only") != local_only:
                return  # 그 사이 설정이 바뀌면 새로 시작한 모니터에 맡김
            if checker.is_loaded:
                tuned = " (파인튜닝)" if "opne-kogrammar-ft" in str(checker.model_name) else ""
                label = prefix + " + ".join(engines + ["규칙 + 로컬 KoGrammar" + tuned]) + " 사용 중"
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
                clip = self._clipboard_get()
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
                    # (Esc로 무시한 오류만 다시 나온 경우 팝업이 다시 뜨지 않게 하는 처리는 ui_overlay가 담당)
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
        if not self.overlay_ui.card_open:  # (다른 스레드에서 Tk 위젯을 건드리지 않도록 플래그로 확인)
            return

        result = self.overlay_ui.current_result
        if not result:
            return

        original = result.get("original", "").strip()
        corrected = result.get("corrected", "").strip()
        if not corrected or original == corrected:
            return
        # 팝업에 여러 문장이 모여 있으면 문장마다 따로 찾아 교정
        parts = [p for p in (result.get("parts") or [{"original": original, "corrected": corrected}])
                 if p["corrected"] and p["original"] != p["corrected"]]

        kb_controller = keyboard.Controller()

        def _paste(text: str):
            """바뀐 부분 하나를 클립보드로 붙여넣기"""
            self._clipboard_set(text)
            time.sleep(0.03)
            with kb_controller.pressed(keyboard.Key.ctrl):
                kb_controller.tap('v')

        def _do_replace():
            try:
                self.overlay_ui.close_card(ignore=False)  # 적용했으므로 무시 목록에 넣지 않음
                time.sleep(0.05)
                # 입력창의 실제 글자를 읽어, 검사한 문장 안에서 바뀐 단어만 정확히 교체
                statuses = []
                for p in parts:
                    statuses.append(text_replacer.replace_in_focused_field(p["original"], p["corrected"], _paste))
                    time.sleep(0.05)
                status = "ok" if all(s == "ok" for s in statuses) else ", ".join(statuses)
                if status != "ok" and any(s == "ok" for s in statuses):
                    # 일부 문장만 바뀜 → 못 바꾼 문장의 교정안만 복사
                    left = [p["corrected"] for p, s in zip(parts, statuses) if s != "ok"]
                    self._clipboard_set(" ".join(left))
                    self.perception.mark_field_checked()
                    self.overlay_ui.show_toast("일부 문장은 직접 바꾸지 못해 교정안을 복사했어요. Ctrl+V로 붙여넣으세요.",
                                               is_active=True)
                    print(f"[자동 치환 일부 완료] {statuses}")
                    return
                if status == "ok":
                    # 교정한 글은 다시 검사하지 않도록 '검사 완료'로 기록
                    self.perception.mark_field_checked()
                    print(f"[자동 치환 완료] \"{original}\" ➔ \"{corrected}\"")
                    self.overlay_ui.show_toast("교정안으로 바꿨습니다!", is_active=True)
                    return
                # 원문을 못 찾았거나 이 입력창은 직접 바꿀 수 없음 → 글을 지우지 않고 복사만
                print(f"[자동 치환 생략] {status} → 교정안을 클립보드에 복사")
                self._clipboard_set(corrected)
                self.overlay_ui.show_toast("이 입력창은 직접 바꿀 수 없어 교정안을 복사했어요. Ctrl+V로 붙여넣으세요.",
                                           is_active=True)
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
                clip_text = self._clipboard_get()
                if clip_text and clip_text.strip():
                    print(f"\n[수동 검사 요청] {clip_text[:40]}...")
                    self.on_text_detected(clip_text.strip(), is_final=True)
            except Exception as e:
                print(f"[클립보드 읽기 실패] {e}")

        threading.Thread(target=_inspect, daemon=True).start()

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
