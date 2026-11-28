"""
[Perception & System Control]
- 백그라운드 키보드 모니터링 (pynput)
- 두벌식 영타 -> 한글 오토마타 실시간 합성 (01~02강 전처리 연계)
- 클립보드 복사(Ctrl+C) 자동 감시 연동
- 디바운스(Debounce) 타이핑 멈춤 감지
- 글로벌 단축키 토글 (ON / OFF 및 즉시 검사)
"""

import threading
import time
from typing import Callable, Optional
from pynput import keyboard
import config
from core.hangul import HangulAutomata

class KeyboardPerceptionManager:
    """백그라운드 키보드 감시 및 단축키 제어 관리자"""
    def __init__(self, on_text_ready: Callable[[str], None], on_toggle_status: Callable[[bool], None], on_escape_pressed: Optional[Callable[[], None]] = None, on_tab_pressed: Optional[Callable[[], None]] = None):
        self.on_text_ready = on_text_ready
        self.on_toggle_status = on_toggle_status
        self.on_escape_pressed = on_escape_pressed
        self.on_tab_pressed = on_tab_pressed
        self.is_active = True  # 프로그램 활성화 여부
        
        self.buffer = ""
        self.lock = threading.Lock()
        self.debounce_timer: Optional[threading.Timer] = None
        self.listener: Optional[keyboard.Listener] = None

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
            # 일반 문자 키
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
                # Enter 시 현재 줄 검사 실행 후 버퍼 초기화
                self._trigger_check(clear_after=True)
            elif key == keyboard.Key.backspace:
                with self.lock:
                    if self.buffer:
                        self.buffer = self.buffer[:-1]
            elif key == keyboard.Key.esc:
                # 사용자가 어떤 창에 있든 Esc를 누르면 플로팅 린터 팝업 즉시 닫기
                if self.on_escape_pressed:
                    self.on_escape_pressed()
            elif key == keyboard.Key.tab:
                # 린터 팝업이 떠 있는 상태에서 Tab을 누르면 직전 타이핑 문장을 교정안으로 자동 교체
                if self.on_tab_pressed:
                    self.on_tab_pressed()
        except Exception:
            pass

    def _reset_debounce_timer(self):
        """사용자가 타이핑을 멈추면 DEBOUNCE_SECONDS 후 검사 실행"""
        if self.debounce_timer and self.debounce_timer.is_alive():
            self.debounce_timer.cancel()

        self.debounce_timer = threading.Timer(config.DEBOUNCE_SECONDS, lambda: self._trigger_check(clear_after=False))
        self.debounce_timer.daemon = True
        self.debounce_timer.start()

    def _trigger_check(self, clear_after: bool = False):
        with self.lock:
            raw_text = self.buffer.strip()
            if clear_after:
                self.buffer = ""
            elif len(self.buffer) > 120:
                # 버퍼가 너무 길어지면 최근 마지막 줄/문맥만 남김
                lines = self.buffer.split("\n")
                self.buffer = lines[-1] if lines else ""

        if not raw_text or len(raw_text) < config.MIN_TEXT_LENGTH:
            return

        # 1. 영타 -> 한글 오토마타 지능형 변환 (순수 영어는 보존, 영타 한글은 자동 복원)
        target_text = HangulAutomata.convert_if_hangul_keystroke(raw_text)
        self.on_text_ready(target_text)

    def clear_buffer(self):
        with self.lock:
            self.buffer = ""
