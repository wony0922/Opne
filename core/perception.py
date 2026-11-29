"""
[Perception & System Control]
- 윈도우 UI 접근성(UI Automation) 기반 활성 입력창 텍스트 정밀 감지
- 백그라운드 키보드 모니터링 (pynput) + 타이핑 멈춤(Debounce) 감지
- 키보드 IME 조합 찌꺼기 대신 실제 화면/입력창의 완성된 텍스트 우선 추출
- 클립보드 복사(Ctrl+C) 자동 감시 연동
- 글로벌 단축키 토글 (ON / OFF 및 즉시 검사)
"""

import threading
import time
from typing import Callable, Optional
from pynput import keyboard
import config
from core.hangul import HangulAutomata

try:
    import uiautomation as auto
    HAS_UIAUTOMATION = True
except Exception:
    HAS_UIAUTOMATION = False


class WindowsUIAccessibility:
    """Windows UI Automation(접근성 API)을 활용한 현재 포커스 입력창 텍스트 추출기"""

    @classmethod
    def get_focused_input_text(cls) -> Optional[str]:
        """현재 사용자가 커서를 두고 타이핑 중인 창(메모장, 웹브라우저, 카카오톡 등)의 실제 텍스트 추출"""
        if not HAS_UIAUTOMATION:
            return None

        # 타이머/백그라운드 스레드에서 UIAutomation 호출 시 COM 초기화 컨텍스트 필수
        try:
            with auto.UIAutomationInitializerInThread():
                ctrl = auto.GetFocusedControl()
                if not ctrl:
                    return None

                # 1. Value Pattern 시도 (메모장, 일반 텍스트 박스, 카톡 등)
                val_pat = ctrl.GetPattern(auto.PatternId.ValuePattern)
                if val_pat and hasattr(val_pat, 'Value') and val_pat.Value:
                    return str(val_pat.Value).strip()

                # 2. Text Pattern 시도 (Word, Chrome, Edge, RichEdit 등)
                text_pat = ctrl.GetPattern(auto.PatternId.TextPattern)
                if text_pat and hasattr(text_pat, 'DocumentRange'):
                    doc_text = text_pat.DocumentRange.GetText(-1)
                    if doc_text and doc_text.strip():
                        return str(doc_text).strip()

                # 3. Property 직접 조회
                prop_val = ctrl.GetPropertyValue(auto.PropertyId.ValueValueProperty)
                if prop_val and str(prop_val).strip():
                    return str(prop_val).strip()
        except Exception:
            pass

        return None


class KeyboardPerceptionManager:
    """백그라운드 키보드 감시 및 Windows 접근성 API 통합 관리자"""
    def __init__(self, 
                 on_text_ready: Callable[[str, bool], None],
                 on_toggle_status: Callable[[bool], None], 
                 on_escape_pressed: Optional[Callable[[], None]] = None, 
                 on_tab_pressed: Optional[Callable[[], None]] = None):
        self.on_text_ready = on_text_ready
        self.on_toggle_status = on_toggle_status
        self.on_escape_pressed = on_escape_pressed
        self.on_tab_pressed = on_tab_pressed
        self.is_active = True  # 프로그램 활성화 여부
        
        self.buffer = ""
        self.lock = threading.Lock()
        self.debounce_timer: Optional[threading.Timer] = None
        self.listener: Optional[keyboard.Listener] = None
        self.last_inspected_text = ""
        self.last_inspected_final = False

    def start(self):
        """키보드 리스너 시작"""
        self.listener = keyboard.Listener(
            on_press=self._on_press
        )
        self.listener.daemon = True
        self.listener.start()

    def stop(self):
        if self.listener:
            self.listener.stop()

    def toggle_active(self):
        """프로그램 감지 ON / OFF 토글"""
        self.is_active = not self.is_active
        with self.lock:
            self.buffer = ""
        self.on_toggle_status(self.is_active)

    def _on_press(self, key):
        if not self.is_active:
            return

        try:
            # 1. 핫키 / 특수키 처리
            if key == keyboard.Key.esc:
                if self.on_escape_pressed:
                    self.on_escape_pressed()
                return
            elif key == keyboard.Key.tab:
                if self.on_tab_pressed:
                    self.on_tab_pressed()
                return

            # 2. 일반 문자 및 스페이스
            if hasattr(key, 'char') and key.char is not None:
                char = key.char
                with self.lock:
                    self.buffer += char
                    if len(self.buffer) > config.MAX_BUFFER_LENGTH:
                        self.buffer = self.buffer[-config.MAX_BUFFER_LENGTH:]
                self._reset_debounce_timer()
            elif key == keyboard.Key.space:
                with self.lock:
                    self.buffer += " "
                self._reset_debounce_timer()
            elif key == keyboard.Key.enter:
                # Enter 시 즉시 검사
                self._trigger_check(clear_after=True)
            elif key == keyboard.Key.backspace:
                with self.lock:
                    if self.buffer:
                        self.buffer = self.buffer[:-1]
        except Exception:
            pass

    def _reset_debounce_timer(self):
        """타이핑 멈춤 감지 시 UI 접근성 API 및 버퍼 확인"""
        if self.debounce_timer and self.debounce_timer.is_alive():
            self.debounce_timer.cancel()

        self.debounce_timer = threading.Timer(config.DEBOUNCE_SECONDS, lambda: self._trigger_check(clear_after=False))
        self.debounce_timer.daemon = True
        self.debounce_timer.start()

    def _trigger_check(self, clear_after: bool = False):
        """
        [지능형 하이브리드 인식]
        1순위: Windows UI Automation(접근성 API)으로 실제 화면/입력창의 완성된 글자 읽기
        2순위: 접근성 API를 지원하지 않는 창일 경우 키스트로크 버퍼의 한글 오토마타 조립문 활용
        """
        # 1. UI 접근성 API 시도 (화면의 진짜 완성된 텍스트)
        ui_text = WindowsUIAccessibility.get_focused_input_text()
        
        target_text = ""
        if ui_text and len(ui_text) >= config.MIN_TEXT_LENGTH:
            # 여러 줄일 경우 마지막 문장(커서가 있는 현재 줄) 추출
            lines = [line.strip() for line in ui_text.splitlines() if line.strip()]
            if lines:
                target_text = lines[-1]
            else:
                target_text = ui_text

        # 2. UI 접근성으로 가져오지 못한 경우 백업 키스트로크 버퍼 활용
        if not target_text:
            with self.lock:
                raw_text = self.buffer.strip()
                if clear_after:
                    self.buffer = ""
                elif len(self.buffer) > 120:
                    lines = self.buffer.split("\n")
                    self.buffer = lines[-1] if lines else ""

            if raw_text and len(raw_text) >= config.MIN_TEXT_LENGTH:
                target_text = HangulAutomata.convert_if_hangul_keystroke(raw_text)

        if not target_text or len(target_text) < config.MIN_TEXT_LENGTH:
            return

        # 중복 검사 방지 (단, 타이핑 중 가벼운 검사만 했던 문장은 Enter 시 LLM 포함 전체 검사 허용)
        is_final = clear_after
        if target_text == self.last_inspected_text and (self.last_inspected_final or not is_final):
            return
        self.last_inspected_text = target_text
        self.last_inspected_final = is_final

        self.on_text_ready(target_text, is_final)

    def clear_buffer(self):
        with self.lock:
            self.buffer = ""
        self.last_inspected_text = ""
        self.last_inspected_final = False
