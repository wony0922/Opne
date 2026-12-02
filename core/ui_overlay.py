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
from core.preprocessor import keep_words

class FloatingLinterUI:
    """코드 에디터 스타일의 플로팅 린터 UI"""
    def __init__(self, on_apply: Callable[[], None], on_add_vocab: Callable[[str], None]):
        self.on_apply = on_apply
        self.on_add_vocab = on_add_vocab
        self.root: Optional[tk.Tk] = None
        self.window: Optional[tk.Toplevel] = None
        self.toast: Optional[tk.Toplevel] = None
        self.current_result: Optional[Dict[str, Any]] = None
        self.card_open = False
        self.is_ready = False
        # Esc로 무시한 오류들 (wrong, fixed). 새 검사 결과가 이 안에 다 들어 있으면 팝업을 다시 띄우지 않음
        self._dismissed_keys: set = set()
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
        if not result.get("errors"):
            return
        # 검사 스레드에서 불리므로, 팝업 상태(current_result·card_open 등)는 Tk 스레드에서만 읽고 바꿈
        self.root.after(0, lambda: self._show_card(result))

    def _show_card(self, result: Dict[str, Any]):
        """(Tk 스레드) 앞 팝업과 합치기 → 무시한 오류 거르기 → 카드 그리기"""
        # ── 앞 문장 팝업을 아직 적용(Tab)·무시(Esc)하지 않았다면 함께 보여 줌 ──
        # 짧은 문장을 연달아 쓰면 앞 팝업이 바로 덮여 사라지던 문제 → 문장별로 모아 두고 Tab 한 번에 모두 적용
        result = self._merge_with_open_card(result)
        errors = result["errors"]

        # ── 문장 변경 감지 → 무시 목록 초기화 ──
        sentence = result.get("original", "")
        if sentence != self.last_sentence:
            self.last_sentence = sentence
            self.ignored_errors.clear()

        # ── 같은 문장 내에서 Esc 로 무시된 오류 필터링 및 빈 오류(유령 오류) 제거 ──
        # 무시한 오류는 목록에서만 빼면 Tab으로 적용할 때 그대로 바뀌므로, 문장별 교정문에서도 원래대로 되돌림
        parts = []
        for part in result["parts"]:
            kept, dropped = [], set()
            for e in part["errors"]:
                wrong = e.get("wrong", "").strip()
                fixed = e.get("fixed", e.get("correct", "")).strip()
                # 빈 단어이거나 변한 게 없는 유령 오류는 팝업 대상에서 제외
                if not wrong or not fixed or wrong == fixed:
                    continue
                if wrong in self.ignored_errors:
                    dropped.add(wrong)
                    continue
                kept.append(e)
            corrected = part["corrected"]
            if not kept:
                corrected = part["original"]
            elif dropped:
                corrected = keep_words(part["original"], corrected, dropped)
            parts.append({**part, "errors": kept, "corrected": corrected})

        filtered_errors = [e for p in parts for e in p["errors"]]
        if not filtered_errors:
            return  # 유효한 오류가 없거나 모두 무시됨

        # Esc로 무시한 오류만 다시 나온 경우 팝업을 다시 띄우지 않음 (새 오류가 섞여 있으면 띄움)
        new_error_keys = {(e.get("wrong", "").strip(), e.get("fixed", e.get("correct", "")).strip())
                          for e in filtered_errors}
        if new_error_keys <= self._dismissed_keys:
            return
        self._dismissed_keys = set()

        # 필터링된 결과로 교체
        display_result = dict(result)
        display_result["parts"] = parts
        display_result["errors"] = filtered_errors
        display_result["corrected"] = " ".join(p["corrected"] for p in parts)
        self.current_result = display_result

        def _render_card():
            if self.window and self.window.winfo_exists():
                self.window.destroy()

            self.window = tk.Toplevel(self.root)
            self.card_open = True  # 팝업이 떠 있는 동안 Tab·Esc를 다른 프로그램에 넘기지 않음 (perception)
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
            # 팝업은 입력 중인 창의 포커스를 뺏지 않도록 키보드 포커스를 받지 않으므로, 단축키 없이 클릭으로만 등록
            first_wrong = errs[0].get("wrong") if errs else None
            if first_wrong:
                T.make_button(btn_frame, text=f"'{first_wrong}' 단어장 등록", kind="secondary",
                              size=8, bold=False, padx=10, pady=5, bg_override=T.CARD,
                              command=lambda: self._add_vocabulary(first_wrong)).pack(side="left")

            T.make_button(btn_frame, text="무시  Esc", command=self.close_card, kind="ghost",
                          size=8, bold=False, padx=8, pady=5, bg_override=T.POPUP_BG).pack(side="right")

            # Tab·Esc는 팝업이 포커스를 받지 않으므로 core/perception.py의 전역 키 훅에서 처리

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

        _render_card()

    def _merge_with_open_card(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """새 검사 결과에, 팝업에 떠 있지만 아직 처리하지 않은 앞 문장들을 합침.
        parts: [{'original', 'corrected', 'errors'}] — Tab을 누르면 문장마다 따로 찾아 교정"""
        new_part = {"original": result.get("original", "").strip(),
                    "corrected": result.get("corrected", "").strip(),
                    "errors": list(result.get("errors", []))}
        prev = self.current_result if self.card_open else None
        parts = []
        if prev:
            prev_parts = prev.get("parts") or [{"original": prev.get("original", "").strip(),
                                                "corrected": prev.get("corrected", "").strip(),
                                                "errors": prev.get("errors", [])}]
            # 같은 문장을 다시 검사했거나(새 결과에 앞 문장이 포함됨) 하면 새 결과로 대체
            parts = [p for p in prev_parts
                     if p["original"] and p["original"] != new_part["original"]
                     and p["original"] not in new_part["original"]]
        parts.append(new_part)
        merged = dict(result)
        merged["parts"] = parts
        merged["original"] = " ".join(p["original"] for p in parts)
        merged["corrected"] = " ".join(p["corrected"] for p in parts)
        merged["errors"] = [e for p in parts for e in p["errors"]]
        return merged

    def close_card(self, ignore: bool = True):
        """팝업 닫기. ignore=True(Esc·✕·무시)면 지금 오류를 무시 목록에 추가,
        False(교정 적용·단어장 등록)면 무시 목록을 비우고 새로 시작"""
        def _do_close():
            if not self.card_open:
                return  # 떠 있는 팝업이 없으면 아무 것도 하지 않음 (예전 팝업 오류가 무시되던 문제)
            if ignore and self.current_result:
                errs = self.current_result.get("errors", [])
                self.ignored_errors.update(e.get("wrong", "").strip() for e in errs if e.get("wrong"))
                self._dismissed_keys = {(e.get("wrong", "").strip(), e.get("fixed", e.get("correct", "")).strip())
                                        for e in errs}
            elif not ignore:
                self.ignored_errors.clear()
                self._dismissed_keys = set()
            if self.window and self.window.winfo_exists():
                self.window.destroy()
            self.card_open = False

        if self.root:
            self.root.after(0, _do_close)
        else:
            _do_close()

    def _apply_correction(self):
        """[적용] 버튼: Tab 키와 똑같이 입력창의 틀린 부분을 직접 바꿈 (팝업이 포커스를 뺏지 않아 가능)
        on_apply가 팝업을 닫고 무시 목록도 비움"""
        if self.current_result:
            self.on_apply()

    def _add_vocabulary(self, word: str):
        self.on_add_vocab(word)
        self.close_card(ignore=False)
