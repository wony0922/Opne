"""
[Perception & System Control]
- 윈도우 UI 접근성(UI Automation) 기반 활성 입력창 텍스트 정밀 감지
- 백그라운드 키보드 모니터링 (pynput) + 타이핑 멈춤(Debounce) 감지
- 키보드 IME 조합 찌꺼기 대신 실제 화면/입력창의 완성된 텍스트 우선 추출
- 클립보드 복사(Ctrl+C) 자동 감시 연동
- 글로벌 단축키 토글 (ON / OFF 및 즉시 검사)
"""

import ctypes
import os
import threading
import time
from typing import Callable, Optional
from pynput import keyboard
import config
from core.hangul import HangulAutomata
from core.settings import settings, TRIGGER_PAUSE, TRIGGER_SENTENCE_END, TRIGGER_HOTKEY

# 이 키를 누르면 문장이 끝난 것으로 보고 검사 (실시간 / 문장 끝 모드)
SENTENCE_END_KEYS = (".", "?", "!")
# 검사 완료 범위를 자를 때 쓰는 문장 경계 문자
SENTENCE_BOUNDARY_CHARS = (".", "?", "!", "…", "。", "\n")
# 문장 부호 입력 후 입력창에 반영될 때까지 기다리는 시간(초)
SENTENCE_END_READ_DELAY = 0.25

try:
    import uiautomation as auto
    HAS_UIAUTOMATION = True
except Exception:
    HAS_UIAUTOMATION = False


# 검사하지 않을 프로그램: Opne 자신과 터미널(콘솔).
# Opne의 로그가 찍히는 콘솔을 읽으면 로그 → 검사 → 새 로그 → 다시 검사로 내용이 계속 중첩됨
EXCLUDED_PROCESSES = {
    "windowsterminal.exe", "conhost.exe", "openconsole.exe", "cmd.exe",
    "powershell.exe", "pwsh.exe", "powershell_ise.exe", "python.exe", "pythonw.exe", "py.exe",
}


def _process_name(pid: int) -> str:
    """프로세스 ID → 실행 파일 이름 (소문자). 실패하면 빈 문자열"""
    try:
        import ctypes
        from ctypes import wintypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            k32.CloseHandle(h)
    except Exception:
        pass
    return ""


def is_excluded_window(ctrl) -> bool:
    """포커스된 창이 Opne 자신이거나 터미널이면 True"""
    try:
        pid = ctrl.ProcessId
    except Exception:
        return False
    if pid == os.getpid():
        return True
    return _process_name(pid) in EXCLUDED_PROCESSES


class WindowsUIAccessibility:
    """Windows UI Automation(접근성 API)을 활용한 현재 포커스 입력창 텍스트 추출기"""

    @classmethod
    def get_focused_input_text(cls) -> Optional[str]:
        """현재 사용자가 커서를 두고 타이핑 중인 창(메모장, 웹브라우저, 카카오톡 등)의 실제 텍스트 추출.
        - 읽을 수 없으면 None (키 입력 버퍼로 대체)
        - Opne 자신·터미널 창이면 "" (검사하지 않음, 키 입력 버퍼도 쓰지 않음)"""
        if not HAS_UIAUTOMATION:
            return None

        # 타이머/백그라운드 스레드에서 UIAutomation 호출 시 COM 초기화 컨텍스트 필수
        try:
            with auto.UIAutomationInitializerInThread():
                ctrl = auto.GetFocusedControl()
                if not ctrl:
                    return None
                if is_excluded_window(ctrl):
                    return ""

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
                 on_tab_pressed: Optional[Callable[[], None]] = None,
                 is_card_open: Optional[Callable[[], bool]] = None):
        self.on_text_ready = on_text_ready
        # 교정 팝업이 떠 있는지 (떠 있는 동안 Tab·Esc는 Opne만 받고 다른 프로그램엔 넘기지 않음)
        self.is_card_open = is_card_open or (lambda: False)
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

        # 문장 끝까지 검사를 마친 입력창 앞부분 (다음 검사에서 제외해 재검사 방지)
        self.checked_prefix = ""
        # 재검사 최소 간격 계산용
        self.last_check_time = 0.0
        self._pending_sentence_end = False
        self._deferred_enter_text: Optional[str] = None

    def start(self):
        """키보드 리스너 시작"""
        self.listener = keyboard.Listener(
            on_press=self._on_press,
            win32_event_filter=self._win32_filter,
        )
        self.listener.daemon = True
        self.listener.start()

    _VK_TAB, _VK_ESC = 0x09, 0x1B
    _WM_KEYDOWN, _WM_KEYUP = 0x0100, 0x0101

    def _win32_filter(self, msg, data):
        """팝업이 떠 있을 때 Tab·Esc를 가로챔.
        예전에는 Tab이 메모장엔 탭 문자로 들어가고 카톡에선 포커스를 옮겨, 교정 적용 위치가 어긋났음"""
        if not self.is_active or data.vkCode not in (self._VK_TAB, self._VK_ESC):
            return True
        if msg not in (self._WM_KEYDOWN, self._WM_KEYUP) or not self.is_card_open():
            return True  # Alt+Tab(WM_SYSKEYDOWN) 등은 그대로 통과
        # 아무 수식키 없이 누른 Tab·Esc만 (Ctrl+Tab, Shift+Tab, Win+Tab은 그대로 통과)
        if any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            return True
        if msg == self._WM_KEYDOWN:
            handler = self.on_tab_pressed if data.vkCode == self._VK_TAB else self.on_escape_pressed
            if handler:
                threading.Thread(target=handler, daemon=True).start()  # 훅 안에서는 오래 걸리는 일을 하지 않음
        self.listener.suppress_event()

    def stop(self):
        if self.listener:
            self.listener.stop()

    def toggle_active(self):
        """[단축키] 프로그램 감지 ON / OFF 토글"""
        self.set_active(not self.is_active)

    def set_active(self, is_active: bool):
        """감지 ON / OFF (대시보드 버튼·단축키 공용).
        끌 때는 이미 예약된 검사 타이머도 취소해서, 끈 뒤에 검사가 실행되지 않도록 함"""
        self.is_active = is_active
        self._cancel_timer()
        self._pending_sentence_end = False
        self._deferred_enter_text = None
        with self.lock:
            self.buffer = ""
        self.on_toggle_status(self.is_active)


    # ──────────────────────────────────────────────
    # 키 입력 감시
    # ──────────────────────────────────────────────
    def _on_press(self, key):
        if not self.is_active:
            return

        try:
            # 1. 핫키 / 특수키 처리
            # (팝업이 떠 있을 때의 Tab·Esc는 _win32_filter가 먼저 가로채 처리하므로 여기까지 오지 않음.
            #  팝업이 없을 때 다른 프로그램에서 누른 Tab·Esc는 Opne와 상관없으므로 무시)
            if key in (keyboard.Key.esc, keyboard.Key.tab):
                if self.is_card_open():
                    handler = self.on_escape_pressed if key == keyboard.Key.esc else self.on_tab_pressed
                    if handler:
                        handler()
                return

            # 검사 시점은 여러 개를 함께 켤 수 있음 (설정 창 체크박스)
            modes = settings.get("trigger_modes")
            on_pause = TRIGGER_PAUSE in modes
            # 문장 끝 감지(검사 범위 초기화 포함)는 '타이핑 멈출 때' 모드에서도 함께 동작
            on_sentence_end = TRIGGER_SENTENCE_END in modes or on_pause

            # 2. 일반 문자 (Ctrl 조합 등 제어 문자는 무시)
            if hasattr(key, 'char') and key.char is not None:
                char = key.char
                if len(char) != 1 or ord(char) < 32:
                    return
                with self.lock:
                    self.buffer += char
                    if len(self.buffer) > config.MAX_BUFFER_LENGTH:
                        self.buffer = self.buffer[-config.MAX_BUFFER_LENGTH:]

                if char in SENTENCE_END_KEYS and on_sentence_end:
                    # 문장 부호는 키 입력 직후 아직 입력창에 반영되지 않았으므로 잠시 뒤 읽음
                    self._schedule_check(SENTENCE_END_READ_DELAY, sentence_end=True)
                elif on_pause:
                    self._schedule_check(settings.get("debounce_seconds"), sentence_end=False)
            elif key == keyboard.Key.space:
                with self.lock:
                    self.buffer += " "
                if on_pause:
                    self._schedule_check(settings.get("debounce_seconds"), sentence_end=False)
            elif key == keyboard.Key.enter:
                # Enter: 키가 입력창에 반영되기 전(메신저 전송·줄바꿈 전)에 바로 읽어서 검사
                if on_sentence_end:
                    self._cancel_timer()
                    self._trigger_check(sentence_end=True, is_enter=True)
            elif key == keyboard.Key.backspace:
                with self.lock:
                    if self.buffer:
                        self.buffer = self.buffer[:-1]
        except Exception:
            pass

    def _cancel_timer(self):
        if self.debounce_timer and self.debounce_timer.is_alive():
            self.debounce_timer.cancel()

    def _schedule_check(self, delay: float, sentence_end: bool):
        """delay초 뒤 검사 예약 (새 입력이 오면 다시 예약). 문장 끝 예약은 이후 일반 예약에 덮이지 않도록 유지"""
        if self.debounce_timer and self.debounce_timer.is_alive():
            self.debounce_timer.cancel()
            sentence_end = sentence_end or self._pending_sentence_end
        self._pending_sentence_end = sentence_end
        self.debounce_timer = threading.Timer(delay, lambda: self._trigger_check(sentence_end=sentence_end))
        self.debounce_timer.daemon = True
        self.debounce_timer.start()

    # ──────────────────────────────────────────────
    # 이미 검사한 부분 추적
    # ──────────────────────────────────────────────
    def _unchecked_part(self, full: str) -> str:
        """입력창 전체 텍스트 중 아직 검사하지 않은 뒷부분만 반환"""
        prefix = self.checked_prefix
        if prefix and full.startswith(prefix):
            return full[len(prefix):]
        if prefix:
            # 사용자가 앞부분을 고쳤거나 다른 입력창으로 이동함 → 바뀐 지점이 속한 문장부터 다시 검사
            common = 0
            for a, b in zip(prefix, full):
                if a != b:
                    break
                common += 1
            cut = _last_boundary_end(full[:common])
            self.checked_prefix = full[:cut]
            return full[cut:]
        return full

    def _mark_checked(self, full: str, is_enter: bool):
        """문장 끝이 감지된 시점까지의 내용을 '검사 완료'로 기록 → 다음 검사부터 제외"""
        if is_enter:
            # Enter는 아직 줄바꿈이 입력창에 반영되기 전이므로 현재 텍스트 전체가 끝난 문장
            self.checked_prefix = full
        else:
            self.checked_prefix = full[:_last_boundary_end(full)]

    # ──────────────────────────────────────────────
    # 검사 실행
    # ──────────────────────────────────────────────
    def _trigger_check(self, sentence_end: bool = False, is_enter: bool = False):
        """
        [지능형 하이브리드 인식] 자동 검사 (타이핑 멈춤 / 문장 끝)
        1순위: Windows UI Automation(접근성 API)으로 실제 입력창의 완성된 글자 읽기
        2순위: 접근성 API를 지원하지 않는 창일 경우 키스트로크 버퍼의 한글 오토마타 조립문 활용
        """
        self._pending_sentence_end = False
        if not self.is_active:
            return

        # 재검사 최소 간격: 너무 자주 검사하지 않도록 남은 시간 뒤로 미룸 (문장 끝 여부는 유지)
        cooldown = settings.get("cooldown_seconds")
        elapsed = time.time() - self.last_check_time
        if cooldown > 0 and elapsed < cooldown:
            if is_enter:
                # Enter 뒤에는 입력창이 비거나 줄이 바뀌므로 미루면 내용을 잃음 → 바로 읽되 검사만 미룸
                self._deferred_enter_text = WindowsUIAccessibility.get_focused_input_text()
            self._schedule_check(cooldown - elapsed + 0.05, sentence_end=sentence_end)
            return

        ui_text = self._deferred_enter_text or WindowsUIAccessibility.get_focused_input_text()
        if self._deferred_enter_text:
            is_enter = True
            self._deferred_enter_text = None

        target_text = ""
        if ui_text == "":
            # Opne 자신·터미널 창: 검사하지 않고, 그 창에서 친 키 입력도 버림
            with self.lock:
                self.buffer = ""
            return
        if ui_text:
            new_part = self._unchecked_part(ui_text)
            # 새로 쓴 부분이 여러 줄이면 마지막 줄(커서가 있는 줄)만 검사
            lines = [line.strip() for line in new_part.splitlines() if line.strip()]
            target_text = lines[-1] if lines else ""
            if sentence_end:
                self._mark_checked(ui_text, is_enter)

        # UI 접근성으로 가져오지 못한 경우 백업 키스트로크 버퍼 활용
        if ui_text is None:
            with self.lock:
                raw_text = self.buffer.strip()
                if sentence_end:
                    self.buffer = ""  # 문장이 끝났으면 검사할 내용 초기화
                elif len(self.buffer) > 120:
                    lines = self.buffer.split("\n")
                    self.buffer = lines[-1] if lines else ""
            if raw_text and len(raw_text) >= config.MIN_TEXT_LENGTH:
                target_text = HangulAutomata.convert_if_hangul_keystroke(raw_text)

        self._dispatch(target_text, is_final=sentence_end)

    def inspect_focused_field(self):
        """[단축키] 현재 입력창 전체를 즉시 검사 (재검사 대기 시간 무시)"""
        if not self.is_active:
            print("[단축키 검사 무시] 감지가 꺼져 있습니다.")
            return
        if TRIGGER_HOTKEY not in settings.get("trigger_modes"):
            print("[단축키 검사 무시] 설정에서 '단축키를 누를 때'가 꺼져 있습니다.")
            return
        self._cancel_timer()
        ui_text = WindowsUIAccessibility.get_focused_input_text()
        if ui_text == "":
            print("[단축키 검사 무시] Opne·터미널 창은 검사하지 않습니다.")
            return
        if ui_text is None:
            with self.lock:
                ui_text = HangulAutomata.convert_if_hangul_keystroke(self.buffer.strip())
                self.buffer = ""
        else:
            self.checked_prefix = ui_text
        print("\n[입력창 전체 검사 요청]")
        # 단축키는 사용자가 명시적으로 요청한 것이므로 중복 검사 방지도 건너뜀
        self.last_inspected_text = ""
        self._dispatch(ui_text or "", is_final=True)

    def _dispatch(self, target_text: str, is_final: bool):
        target_text = target_text.strip()
        if not target_text or len(target_text) < config.MIN_TEXT_LENGTH:
            return

        # 중복 검사 방지 (단, 타이핑 중 가벼운 검사만 했던 문장은 문장 끝에서 LLM 포함 전체 검사 허용)
        if target_text == self.last_inspected_text and (self.last_inspected_final or not is_final):
            return
        self.last_inspected_text = target_text
        self.last_inspected_final = is_final
        self.last_check_time = time.time()

        self.on_text_ready(target_text, is_final)

    def mark_field_checked(self):
        """Tab으로 교정을 적용한 뒤: 지금 입력창 내용 전체를 '검사 완료'로 기록해 다시 검사하지 않음"""
        self.clear_buffer()
        text = WindowsUIAccessibility.get_focused_input_text()
        if text:
            self.checked_prefix = text
            self.last_inspected_text = text

    def clear_buffer(self):
        with self.lock:
            self.buffer = ""
        self.last_inspected_text = ""
        self.last_inspected_final = False


def _last_boundary_end(text: str) -> int:
    """text 안에서 마지막 문장 경계(. ? ! … 줄바꿈) 바로 뒤의 위치. 없으면 0"""
    for i in range(len(text) - 1, -1, -1):
        if text[i] in SENTENCE_BOUNDARY_CHARS:
            return i + 1
    return 0
