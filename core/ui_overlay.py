"""
[Action & Presentation: UI Overlay]
- 코드 에디터(VS Code / Cursor) 스타일의 플로팅 린터 툴팁
- 다크 테마, 반투명 오버레이
- 오타 하이라이트 및 수정 사유, 교정안 즉시 적용
- HWP 스타일 빨간 밑줄 오류 표시
- Esc 무시 시 같은 문장 내 동일 오류 재표시 방지
"""

import tkinter as tk
from tkinter import ttk
import threading
from typing import Dict, Any, Callable, Optional

class FloatingLinterUI:
    """코드 에디터 스타일의 플로팅 린터 UI"""
    def __init__(self, on_apply: Callable[[str], None], on_add_vocab: Callable[[str], None]):
        self.on_apply = on_apply
        self.on_add_vocab = on_add_vocab
        self.root: Optional[tk.Tk] = None
        self.window: Optional[tk.Toplevel] = None
        self.toast: Optional[tk.Toplevel] = None
        self.current_result: Optional[Dict[str, Any]] = None
        self.is_ready = False
        # Esc 무시 플래그: True이면 동일 오류로 팝업을 다시 띄우지 않음
        self.popup_ignored: bool = False
        # 마지막 오류 목록 (변경 감지용)
        self.last_error_keys: Optional[list] = None
        # 같은 문장 내에서 무시된 오류 단어 집합
        self.ignored_errors: set = set()
        # 현재 문장(원문) 추적, 문장이 바뀔 때 무시 목록 초기화
        self.last_sentence: str = ""

    def init_ui(self):
        """메인 Tkinter 루프 초기화 (메인 스레드에서 실행)"""
        self.root = tk.Tk()
        self.root.withdraw()  # 메인 윈도우는 숨김
        self.is_ready = True
        self.root.mainloop()

    def show_toast(self, message: str, is_active: bool = True):
        """우측 하단 미니멀 토스트 알림 (프로그램 ON / OFF 상태 표시)"""
        if not self.root:
            return

        def _render_toast():
            if self.toast and self.toast.winfo_exists():
                self.toast.destroy()

            self.toast = tk.Toplevel(self.root)
            self.toast.overrideredirect(True)
            self.toast.attributes("-topmost", True)
            self.toast.attributes("-alpha", 0.92)

            bg_color = "#1e293b" if is_active else "#334155"
            border_color = "#3b82f6" if is_active else "#64748b"

            frame = tk.Frame(self.toast, bg=bg_color, highlightbackground=border_color, highlightthickness=1.5, padx=12, pady=8)
            frame.pack(fill="both", expand=True)

            status_icon = "🟢" if is_active else "⚪"
            lbl = tk.Label(frame, text=f"{status_icon} {message}", font=("Malgun Gothic", 10, "bold"), fg="#f8fafc", bg=bg_color)
            lbl.pack()

            # 화면 우측 하단 배치
            self.toast.update_idletasks()
            w = self.toast.winfo_reqwidth()
            h = self.toast.winfo_reqheight()
            screen_w = self.toast.winfo_screenwidth()
            screen_h = self.toast.winfo_screenheight()
            self.toast.geometry(f"{w}x{h}+{screen_w - w - 24}+{screen_h - h - 50}")
            self.toast.lift()
            self.toast.attributes("-topmost", True)

            # 2.2초 후 자동 닫기
            self.root.after(2200, lambda: self.toast.destroy() if self.toast and self.toast.winfo_exists() else None)

        self.root.after(0, _render_toast)

    def show_linter_card(self, result: Dict[str, Any]):
        """오타 및 교정 안내 카드 팝업 (VS Code Linter UI 스타일)"""
        # ── 기본 검증: has_error 가 False 이거나 errors 가 비어있으면 팝업 안 띄움 ──
        if not self.root:
            return
        if not result.get("has_error", False):
            return
        errors = result.get("errors", [])
        if not errors:
            return

        # ── 문장 변경 감지 → 무시 목록 초기화 ──
        sentence = result.get("original", "")
        if sentence != self.last_sentence:
            self.last_sentence = sentence
            self.ignored_errors.clear()
            self.popup_ignored = False
            self.last_error_keys = None

        # ── 같은 문장 내에서 Esc 로 무시된 오류 필터링 및 빈 오류(유령 오류) 제거 ──
        filtered_errors = []
        for e in errors:
            wrong = e.get("wrong", "").strip()
            fixed = e.get("fixed", e.get("correct", "")).strip()
            # 빈 단어이거나 변한 게 없는 유령 오류는 팝업 대상에서 제외
            if not wrong or not fixed or wrong == fixed:
                continue
            if wrong in self.ignored_errors:
                continue
            filtered_errors.append(e)

        if not filtered_errors:
            return  # 유효한 오류가 없거나 모두 무시됨

        # 새로운 오류인지 확인 (같은 오류 반복 팝업 방지)
        new_error_keys = sorted([e.get("wrong", "") for e in filtered_errors])
        if self.popup_ignored and self.last_error_keys == new_error_keys:
            return
        self.last_error_keys = new_error_keys

        # 필터링된 결과로 교체
        display_result = dict(result)
        display_result["errors"] = filtered_errors
        self.current_result = display_result

        def _render_card():
            if self.window and self.window.winfo_exists():
                self.window.destroy()

            self.window = tk.Toplevel(self.root)
            self.window.title("AgenticLinter - 실시간 맞춤법 안내")
            self.window.overrideredirect(True)
            self.window.attributes("-topmost", True)
            self.window.attributes("-alpha", 0.96)

            # 다크 테마 팔레트
            bg_main = "#0f172a"
            bg_card = "#1e293b"
            text_white = "#f8fafc"
            text_red = "#f87171"
            text_green = "#4ade80"
            text_gray = "#94a3b8"
            border_color = "#6366f1"

            main_frame = tk.Frame(
                self.window, bg=bg_main, highlightbackground=border_color, highlightthickness=2, padx=14, pady=12
            )
            main_frame.pack(fill="both", expand=True)

            # 헤더: 린터 타이틀 & 상태
            header_frame = tk.Frame(main_frame, bg=bg_main)
            header_frame.pack(fill="x", pady=(0, 8))

            title_lbl = tk.Label(
                header_frame, text="⚡ AI 에이전트 맞춤법 린터", font=("Malgun Gothic", 10, "bold"), fg="#818cf8", bg=bg_main
            )
            title_lbl.pack(side="left")

            close_btn = tk.Label(header_frame, text="✕", font=("Malgun Gothic", 10, "bold"), fg=text_gray, bg=bg_main, cursor="hand2")
            close_btn.pack(side="right")
            close_btn.bind("<Button-1>", lambda e: self.close_card())

            # ── 오류 항목 목록 (최대 5개) ──
            errs = display_result.get("errors", [])
            for err in errs[:5]:
                item_frame = tk.Frame(main_frame, bg=bg_card, padx=10, pady=8, highlightbackground="#334155", highlightthickness=1)
                item_frame.pack(fill="x", pady=4)

                line1 = tk.Frame(item_frame, bg=bg_card)
                line1.pack(fill="x")

                lbl_wrong = tk.Label(line1, text=f"• {err.get('wrong', '')}", font=("Malgun Gothic", 10, "bold"), fg=text_red, bg=bg_card)
                lbl_wrong.pack(side="left")

                lbl_arrow = tk.Label(line1, text=" ➔ ", font=("Malgun Gothic", 10), fg=text_gray, bg=bg_card)
                lbl_arrow.pack(side="left")

                lbl_fixed = tk.Label(line1, text=err.get('fixed', err.get('correct', '')), font=("Malgun Gothic", 10, "bold"), fg=text_green, bg=bg_card)
                lbl_fixed.pack(side="left")

                # 사유
                reason = err.get("reason", err.get("msg", ""))
                if reason:
                    lbl_reason = tk.Label(
                        item_frame, text=f"  사유: {reason}", font=("Malgun Gothic", 8), fg=text_gray, bg=bg_card, wraplength=380, justify="left"
                    )
                    lbl_reason.pack(anchor="w", pady=(2, 0))

            # ── 교정된 전체 문장 미리보기 (HWP 스타일 빨간 밑줄) ──
            preview_frame = tk.Frame(main_frame, bg=bg_main, pady=6)
            preview_frame.pack(fill="x")
            lbl_preview_title = tk.Label(preview_frame, text="교정된 전체 문장:", font=("Malgun Gothic", 8, "bold"), fg=text_gray, bg=bg_main)
            lbl_preview_title.pack(anchor="w")

            # 원문을 Text 위젯에 넣고, 오류 단어에 빨간 밑줄 태그 적용
            original_text = display_result.get("original", "")
            txt_widget = tk.Text(preview_frame, height=2, wrap="word", font=("Malgun Gothic", 10),
                                 bg="#1a1a2e", fg=text_white, relief="flat", borderwidth=0,
                                 insertbackground=text_white, padx=6, pady=4)
            txt_widget.pack(fill="x", padx=4, pady=(4, 0))
            txt_widget.insert("1.0", original_text)

            # 빨간 밑줄 태그 (HWP 스타일)
            txt_widget.tag_configure("spell_error", foreground="#ff6b6b", underline=True)
            for err in errs:
                wrong = err.get("wrong", "")
                if not wrong:
                    continue
                search_start = "1.0"
                while True:
                    idx = txt_widget.search(wrong, search_start, nocase=False, stopindex="end")
                    if not idx:
                        break
                    end_idx = f"{idx}+{len(wrong)}c"
                    txt_widget.tag_add("spell_error", idx, end_idx)
                    search_start = end_idx

            txt_widget.configure(state="disabled")

            # 교정안 미리보기 (밑에 작게)
            corrected_text = display_result.get("corrected", "")
            if corrected_text and corrected_text != original_text:
                lbl_corrected = tk.Label(
                    preview_frame, text=f'→ "{corrected_text}"', font=("Malgun Gothic", 9), fg=text_green, bg=bg_main, wraplength=380, justify="left"
                )
                lbl_corrected.pack(anchor="w", padx=4, pady=(4, 0))

            # ── 하단 액션 버튼 바 ──
            btn_frame = tk.Frame(main_frame, bg=bg_main, pady=4)
            btn_frame.pack(fill="x", pady=(8, 0))

            apply_btn = tk.Button(
                btn_frame, text="✔ 교정안 적용 (Tab)", font=("Malgun Gothic", 9, "bold"),
                bg="#4f46e5", fg="#ffffff", activebackground="#4338ca", activeforeground="#ffffff",
                relief="flat", padx=10, pady=4, cursor="hand2", command=self._apply_correction
            )
            apply_btn.pack(side="left", padx=(0, 6))

            # 첫 번째 오류 단어 사전에 추가 버튼
            first_wrong = errs[0].get("wrong") if errs else None
            if first_wrong:
                vocab_btn = tk.Button(
                    btn_frame, text=f"➕ '{first_wrong}' 사전등록 (A)", font=("Malgun Gothic", 8),
                    bg="#334155", fg="#f1f5f9", activebackground="#475569", activeforeground="#ffffff",
                    relief="flat", padx=8, pady=4, cursor="hand2",
                    command=lambda: self._add_vocabulary(first_wrong)
                )
                vocab_btn.pack(side="left")

            ignore_btn = tk.Button(
                btn_frame, text="무시 (Esc)", font=("Malgun Gothic", 8),
                bg=bg_main, fg=text_gray, activebackground=bg_main, activeforeground=text_white,
                relief="flat", cursor="hand2", command=self.close_card
            )
            ignore_btn.pack(side="right")

            # 키 바인딩
            self.window.bind("<Tab>", lambda e: self._apply_correction())
            self.window.bind("<Escape>", lambda e: self.close_card())
            if first_wrong:
                self.window.bind("<a>", lambda e: self._add_vocabulary(first_wrong))
                self.window.bind("<A>", lambda e: self._add_vocabulary(first_wrong))

            # 창 위치 (화면 우측 하단 작업표시줄 위)
            self.window.update_idletasks()
            w = max(440, self.window.winfo_reqwidth())
            h = self.window.winfo_reqheight()
            screen_w = self.window.winfo_screenwidth()
            screen_h = self.window.winfo_screenheight()
            self.window.geometry(f"{w}x{h}+{screen_w - w - 24}+{screen_h - h - 70}")
            self.window.lift()
            self.window.attributes("-topmost", True)

            # Windows API를 이용하여 창이 마우스/키보드 포커스를 가로채지 않도록 설정 (WS_EX_NOACTIVATE)
            try:
                import ctypes
                hwnd = self.window.winfo_id()
                GWL_EXSTYLE = -20
                WS_EX_NOACTIVATE = 0x08000000
                WS_EX_TOPMOST = 0x00000008
                ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
            except Exception:
                pass

        self.root.after(0, _render_card)

    def close_card(self):
        """팝업 닫기 + 현재 오류를 무시 목록에 추가"""
        def _do_close():
            # 현재 표시된 오류들을 무시 목록에 추가
            if self.current_result:
                for err in self.current_result.get("errors", []):
                    wrong = err.get("wrong", "")
                    if wrong:
                        self.ignored_errors.add(wrong)
            if self.window and self.window.winfo_exists():
                self.window.destroy()
            self.popup_ignored = True

        if self.root:
            self.root.after(0, _do_close)
        else:
            _do_close()

    def _apply_correction(self):
        if self.current_result:
            corrected = self.current_result.get("corrected", "")
            self.on_apply(corrected)
            # 적용 후에는 무시 목록 초기화 (새로운 교정 흐름)
            self.ignored_errors.clear()
            self.popup_ignored = False
            self.last_error_keys = None
            self.close_card()

    def _add_vocabulary(self, word: str):
        self.on_add_vocab(word)
        self.close_card()
