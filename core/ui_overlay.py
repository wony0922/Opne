"""
[Action & Presentation: UI Overlay]
- 코드 에디터(VS Code / Cursor) 스타일의 플로팅 린터 툴팁
- 밝고 깔끔한 라이트 테마 카드 (core/ui_theme.py 팔레트 사용)
- 오타 하이라이트 및 수정 사유, 교정안 즉시 적용
- HWP 스타일 빨간 밑줄 오류 표시
- Esc 무시 시 같은 문장 내 동일 오류 재표시 방지
"""

import tkinter as tk
from typing import Dict, Any, Callable, Optional

from core import ui_theme as T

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
            self.toast.attributes("-alpha", 1.0)

            # 팝업과 같은 연한 하늘색 바탕 + 하늘색 테두리 (흰 화면 위에서도 잘 보이도록)
            frame = tk.Frame(self.toast, bg=T.POPUP_BG, highlightbackground=T.POPUP_BORDER,
                             highlightthickness=2, padx=14, pady=9)
            frame.pack(fill="both", expand=True)

            dot_color = T.SUCCESS if is_active else T.TEXT_FAINT
            tk.Label(frame, text="●", font=(T.FONT, 10), fg=dot_color, bg=T.POPUP_BG).pack(side="left")
            tk.Label(frame, text=message, font=(T.FONT, 10, "bold"), fg=T.TEXT,
                     bg=T.POPUP_BG).pack(side="left", padx=(6, 0))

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
            self.window.title("Opne - 실시간 맞춤법 안내")
            self.window.overrideredirect(True)
            self.window.attributes("-topmost", True)
            self.window.attributes("-alpha", 1.0)

            # 흰 웹페이지 위에서도 구분되도록: 진한 하늘색 테두리 + 하늘색 헤더 띠 + 연한 하늘색 본문
            outer = tk.Frame(self.window, bg=T.POPUP_BG, highlightbackground=T.POPUP_BORDER,
                             highlightcolor=T.POPUP_BORDER, highlightthickness=2)
            outer.pack(fill="both", expand=True)

            errs = display_result.get("errors", [])

            # 헤더 띠: 이름 + 오류 개수 배지 + 닫기
            header_frame = tk.Frame(outer, bg=T.PRIMARY, padx=16, pady=9)
            header_frame.pack(fill="x", side="top")

            tk.Label(header_frame, text="Opne", font=(T.FONT, 11, "bold"),
                     fg="#ffffff", bg=T.PRIMARY).pack(side="left")
            tk.Label(header_frame, text="맞춤법 검사", font=(T.FONT, 10),
                     fg=T.PRIMARY_SOFT, bg=T.PRIMARY).pack(side="left", padx=(8, 0))
            tk.Label(header_frame, text=f"{len(errs)}건", font=(T.FONT, 8, "bold"),
                     fg=T.DANGER_TEXT, bg=T.CARD, padx=7, pady=1).pack(side="left", padx=(10, 0))

            close_btn = tk.Label(header_frame, text="✕", font=(T.FONT, 11), fg=T.PRIMARY_SOFT,
                                 bg=T.PRIMARY, cursor="hand2", padx=4)
            close_btn.pack(side="right")
            close_btn.bind("<Button-1>", lambda e: self.close_card())
            close_btn.bind("<Enter>", lambda e: close_btn.config(fg="#ffffff"))
            close_btn.bind("<Leave>", lambda e: close_btn.config(fg=T.PRIMARY_SOFT))

            main_frame = tk.Frame(outer, bg=T.POPUP_BG, padx=16, pady=12)
            main_frame.pack(fill="both", expand=True)

            # ── 오류 항목 목록 (최대 5개): 하늘색 바탕 위 흰 카드 ──
            for err in errs[:5]:
                item_frame = tk.Frame(main_frame, bg=T.CARD, padx=10, pady=8,
                                      highlightbackground=T.BORDER_STRONG, highlightthickness=1)
                item_frame.pack(fill="x", pady=3)

                line1 = tk.Frame(item_frame, bg=T.CARD)
                line1.pack(fill="x")

                # 틀린 말(빨간 칩) → 고친 말(초록 칩)
                tk.Label(line1, text=err.get('wrong', ''), font=(T.FONT, 10, "bold", "overstrike"),
                         fg=T.DANGER_TEXT, bg=T.DANGER_SOFT, padx=6, pady=1).pack(side="left")
                tk.Label(line1, text="→", font=(T.FONT, 10), fg=T.TEXT_FAINT,
                         bg=T.CARD, padx=6).pack(side="left")
                tk.Label(line1, text=err.get('fixed', err.get('correct', '')), font=(T.FONT, 10, "bold"),
                         fg=T.SUCCESS_TEXT, bg=T.SUCCESS_SOFT, padx=6, pady=1).pack(side="left")

                # 사유
                reason = err.get("reason", err.get("msg", ""))
                if reason:
                    tk.Label(
                        item_frame, text=reason, font=(T.FONT, 8), fg=T.TEXT_MUTED, bg=T.CARD,
                        wraplength=400, justify="left"
                    ).pack(anchor="w", pady=(5, 0))

                # 국립국어원 한글 맞춤법 근거 조항 (찾은 경우만)
                norm = err.get("norm")
                if norm:
                    tk.Label(
                        item_frame, text=f"근거 · {norm}", font=(T.FONT, 8), fg=T.PRIMARY_TEXT,
                        bg=T.PRIMARY_SOFT, wraplength=400, justify="left", anchor="w", padx=6, pady=2
                    ).pack(fill="x", pady=(5, 0))

            # ── 원문 미리보기 (HWP 스타일 빨간 밑줄) ──
            preview_frame = tk.Frame(main_frame, bg=T.POPUP_BG, pady=6)
            preview_frame.pack(fill="x")
            tk.Label(preview_frame, text="원문", font=(T.FONT, 8, "bold"), fg=T.POPUP_HEADER_TEXT,
                     bg=T.POPUP_BG).pack(anchor="w")

            # 원문을 Text 위젯에 넣고, 오류 단어에 빨간 밑줄 태그 적용
            original_text = display_result.get("original", "")
            txt_widget = tk.Text(preview_frame, width=46, height=min(5, max(2, len(original_text) // 34 + 1)), wrap="word", font=(T.FONT, 10),
                                 bg=T.CARD, fg=T.TEXT, relief="flat", borderwidth=0,
                                 highlightbackground=T.BORDER_STRONG, highlightthickness=1,
                                 insertbackground=T.TEXT, padx=8, pady=5)
            txt_widget.pack(fill="x", pady=(4, 0))
            txt_widget.insert("1.0", original_text)

            # 빨간 밑줄 태그 (HWP 스타일)
            txt_widget.tag_configure("spell_error", foreground=T.DANGER, underline=True)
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
                tk.Label(preview_frame, text="교정안", font=(T.FONT, 8, "bold"), fg=T.POPUP_HEADER_TEXT,
                         bg=T.POPUP_BG).pack(anchor="w", pady=(8, 0))
                tk.Label(
                    preview_frame, text=corrected_text, font=(T.FONT, 10), fg=T.SUCCESS_TEXT,
                    bg=T.SUCCESS_SOFT, wraplength=400, justify="left", anchor="w", padx=8, pady=5
                ).pack(fill="x", pady=(4, 0))

            # ── 하단 액션 버튼 바 ──
            tk.Frame(main_frame, bg=T.BORDER_STRONG, height=1).pack(fill="x", pady=(10, 0))
            btn_frame = tk.Frame(main_frame, bg=T.POPUP_BG)
            btn_frame.pack(fill="x", pady=(10, 0))

            T.make_button(btn_frame, text="적용  Tab", command=self._apply_correction,
                          padx=12, pady=5).pack(side="left", padx=(0, 6))

            # 첫 번째 오류 단어 사전에 추가 버튼 (하늘색 바탕 위에서 보이도록 흰 버튼)
            first_wrong = errs[0].get("wrong") if errs else None
            if first_wrong:
                T.make_button(btn_frame, text=f"'{first_wrong}' 사전 등록  A", kind="secondary",
                              size=8, bold=False, padx=10, pady=5, bg_override=T.CARD,
                              command=lambda: self._add_vocabulary(first_wrong)).pack(side="left")

            T.make_button(btn_frame, text="무시  Esc", command=self.close_card, kind="ghost",
                          size=8, bold=False, padx=8, pady=5, bg_override=T.POPUP_BG).pack(side="right")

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
