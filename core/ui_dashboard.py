"""
[Opne Control Dashboard GUI]
- 밝고 깔끔한 라이트 테마의 메인 제어 센터 GUI (core/ui_theme.py 팔레트 사용)
- 실시간 감지 ON / OFF 토글 스위치
- 단축키 안내 및 설정 표시
- 실제 사용 중인 교정 엔진(바른 / Gemini / 로컬 KoGrammar) 상태 표시
- 즉석 맞춤법 테스트 플레이그라운드
- 실시간 교정 히스토리 로그 뷰어
"""

import tkinter as tk
from tkinter import ttk
import threading
from typing import Callable, Dict, Any, Optional

from core import ui_theme as T
from core.ui_settings import SettingsDialog
from core.ui_vocab import VocabDialog

# AI 상태 점 색상 (main.py에서 넘기는 기존 색상을 밝은 배경에 맞게 보정)
_STATUS_DOT_COLORS = {
    "#22c55e": T.SUCCESS,   # 준비 완료
    "#38bdf8": "#0284c7",   # 하이브리드 엔진
    "#f59e0b": "#d97706",   # 준비 중
}


class LinterDashboardUI:
    """Opne 메인 제어 대시보드 창"""
    def __init__(self,
                 on_toggle_active: Callable[[bool], None],
                 on_test_inspect: Callable[[str], Dict[str, Any]],
                 is_active_init: bool = True):
        self.on_toggle_active = on_toggle_active
        self.on_test_inspect = on_test_inspect
        self.is_active = is_active_init

        self.root: Optional[tk.Tk] = None
        self.status_badge = None
        self.status_dot = None
        self.toggle_btn = None
        self.history_tree = None
        self.test_input = None
        self.test_output = None

        # 상태 메시지
        self.ai_status_text = "AI 모델 로딩 중..."
        self.ai_status_color = "#f59e0b"  # 주황

    # ──────────────────────────────────────────────
    # 레이아웃
    # ──────────────────────────────────────────────
    def build_gui(self, root: tk.Tk):
        """메인 Tkinter 창에 대시보드 위젯 배치"""
        self.root = root
        self.root.title("Opne - 실시간 AI 맞춤법 린터")
        self.root.geometry("900x700")
        self.root.minsize(820, 640)
        self.root.configure(bg=T.BG)

        self._build_header()

        main_container = tk.Frame(self.root, bg=T.BG, padx=20, pady=16)
        main_container.pack(fill="both", expand=True)

        self._build_left_panel(main_container)

        right_panel = tk.Frame(main_container, bg=T.BG)
        right_panel.pack(side="left", fill="both", expand=True)
        self._build_playground(right_panel)
        self._build_history(right_panel)

    def _build_header(self):
        header = tk.Frame(self.root, bg=T.CARD, padx=24, pady=16)
        header.pack(fill="x", side="top")
        # 하단 구분선
        tk.Frame(self.root, bg=T.BORDER, height=1).pack(fill="x", side="top")

        title_box = tk.Frame(header, bg=T.CARD)
        title_box.pack(side="left")

        title_row = tk.Frame(title_box, bg=T.CARD)
        title_row.pack(anchor="w")
        # 로고 마크 (인디고 사각 배지)
        tk.Label(title_row, text="O", font=(T.FONT, 11, "bold"), fg="#ffffff", bg=T.PRIMARY,
                 width=2, pady=1).pack(side="left", padx=(0, 10))
        tk.Label(title_row, text="Opne", font=(T.FONT, 16, "bold"),
                 fg=T.TEXT, bg=T.CARD).pack(side="left")

        tk.Label(title_box, text="실시간 AI 맞춤법 & 텍스트 교정 린터", font=(T.FONT, 9),
                 fg=T.TEXT_MUTED, bg=T.CARD).pack(anchor="w", pady=(4, 0))

        right_box = tk.Frame(header, bg=T.CARD)
        right_box.pack(side="right")

        # AI 엔진 상태 pill
        pill = tk.Frame(right_box, bg=T.CARD_SUBTLE, padx=10, pady=5,
                        highlightbackground=T.BORDER, highlightthickness=1)
        pill.pack(side="left", padx=(0, 12))
        self.status_dot = tk.Label(pill, text="●", font=(T.FONT, 9),
                                   fg=self._dot_color(self.ai_status_color), bg=T.CARD_SUBTLE)
        self.status_dot.pack(side="left")
        self.status_badge = tk.Label(pill, text=self.ai_status_text, font=(T.FONT, 9),
                                     fg=T.TEXT, bg=T.CARD_SUBTLE)
        self.status_badge.pack(side="left", padx=(4, 0))

        T.make_button(right_box, text="단어장", command=self.open_vocab, kind="secondary",
                      size=10, padx=14, pady=6).pack(side="left", padx=(0, 8))
        T.make_button(right_box, text="설정", command=self.open_settings, kind="secondary",
                      size=10, padx=14, pady=6).pack(side="left", padx=(0, 8))

        self.toggle_btn = T.make_button(right_box, text="", command=self._on_toggle_clicked,
                                        size=10, padx=16, pady=6)
        self.toggle_btn.pack(side="left")
        self._apply_toggle_style(self.is_active)

    def _build_left_panel(self, parent):
        # 고정 폭을 두지 않고 내용에 맞춰 늘어나게 함 (화면 배율이 커도 글자가 잘리지 않도록)
        left_panel = T.card(parent, padx=18, pady=16)
        left_panel.pack(side="left", fill="y", padx=(0, 16))

        self._section_title(left_panel, "단축키").pack(anchor="w")
        tk.Label(left_panel, text="어느 프로그램에서든 동작합니다", font=(T.FONT, 8),
                 fg=T.TEXT_MUTED, bg=T.CARD).pack(anchor="w", pady=(2, 10))

        shortcuts = [
            ("Ctrl + Shift + S", "실시간 감지 켜기 / 끄기"),
            ("Ctrl + Alt + Space", "지금 입력창 전체 검사"),
            ("Ctrl + Alt + C", "클립보드 텍스트 즉시 검사"),
            ("Tab", "팝업의 교정안 적용"),
            ("A", "팝업 단어를 사용자 사전에 등록"),
            ("Esc", "팝업 닫기 (무시)"),
        ]
        for key, desc in shortcuts:
            row = tk.Frame(left_panel, bg=T.CARD)
            row.pack(fill="x", pady=4)
            # 키캡 스타일 칩
            tk.Label(row, text=key, font=(T.FONT_MONO, 9, "bold"), fg=T.TEXT, bg=T.CARD_SUBTLE,
                     padx=7, pady=2, highlightbackground=T.BORDER_STRONG,
                     highlightthickness=1).pack(anchor="w")
            tk.Label(row, text=desc, font=(T.FONT, 9), fg=T.TEXT_MUTED,
                     bg=T.CARD).pack(anchor="w", pady=(3, 0))

        # 동작 방식 안내 박스
        info_box = tk.Frame(left_panel, bg=T.PRIMARY_SOFT, padx=12, pady=10,
                            highlightbackground=T.PRIMARY_SOFT_BORDER, highlightthickness=1)
        info_box.pack(fill="x", side="bottom")
        tk.Label(info_box, text="자동 감지 안내", font=(T.FONT, 9, "bold"),
                 fg=T.PRIMARY_TEXT, bg=T.PRIMARY_SOFT).pack(anchor="w")
        tk.Label(
            info_box,
            text="메모장, 웹 브라우저, 카톡 등 어디서든 검사되며, 오류가 있으면 "
                 "화면 오른쪽 아래에 교정 카드가 나타납니다. 검사 시점은 [설정]에서 바꿀 수 있습니다.",
            font=(T.FONT, 8), fg=T.PRIMARY_TEXT, bg=T.PRIMARY_SOFT, wraplength=220, justify="left"
        ).pack(anchor="w", pady=(4, 0))

    def _build_playground(self, parent):
        play_card = T.card(parent)
        play_card.pack(fill="x", pady=(0, 16))

        self._section_title(play_card, "즉석 테스트").pack(anchor="w")
        tk.Label(play_card, text="문장을 입력하고 Enter 또는 [검사]를 누르세요",
                 font=(T.FONT, 8), fg=T.TEXT_MUTED, bg=T.CARD).pack(anchor="w", pady=(2, 10))

        input_row = tk.Frame(play_card, bg=T.CARD)
        input_row.pack(fill="x")

        # 입력창: 포커스 시 테두리가 인디고로 바뀜
        self.test_input = tk.Entry(
            input_row, font=(T.FONT, 10), bg=T.CARD, fg=T.TEXT,
            insertbackground=T.TEXT, relief="flat",
            highlightbackground=T.BORDER_STRONG, highlightcolor=T.PRIMARY, highlightthickness=1
        )
        self.test_input.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        self.test_input.bind("<Return>", lambda e: self._run_playground_test())

        T.make_button(input_row, text="검사", command=self._run_playground_test,
                      padx=18, pady=6).pack(side="right")

        self.test_output = tk.Label(
            play_card, text="결과가 여기에 표시됩니다.",
            font=(T.FONT, 9), fg=T.TEXT_FAINT, bg=T.CARD, wraplength=460, justify="left",
            anchor="w", padx=10, pady=8
        )
        self.test_output.pack(fill="x", pady=(10, 0))

    def _build_history(self, parent):
        hist_card = T.card(parent)
        hist_card.pack(fill="both", expand=True)

        hist_header = tk.Frame(hist_card, bg=T.CARD)
        hist_header.pack(fill="x", pady=(0, 10))
        self._section_title(hist_header, "교정 내역").pack(side="left")
        T.make_button(hist_header, text="비우기", command=self.clear_history, kind="ghost",
                      size=8, bold=False, padx=8, pady=2).pack(side="right")

        # Treeview 라이트 스타일
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Linter.Treeview",
                        background=T.CARD, foreground=T.TEXT, fieldbackground=T.CARD,
                        rowheight=28, font=(T.FONT, 9), borderwidth=0, relief="flat")
        style.configure("Linter.Treeview.Heading",
                        background=T.CARD_SUBTLE, foreground=T.TEXT_MUTED,
                        font=(T.FONT, 9, "bold"), relief="flat", borderwidth=0, padding=(6, 6))
        style.map("Linter.Treeview.Heading", background=[("active", T.NEUTRAL_BTN)])
        style.map("Linter.Treeview",
                  background=[("selected", T.PRIMARY_SOFT)],
                  foreground=[("selected", T.PRIMARY_TEXT)])
        style.layout("Linter.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Linter.Vertical.TScrollbar", background=T.NEUTRAL_BTN,
                        troughcolor=T.CARD, bordercolor=T.CARD, arrowcolor=T.TEXT_MUTED,
                        lightcolor=T.NEUTRAL_BTN, darkcolor=T.NEUTRAL_BTN)

        table_wrap = tk.Frame(hist_card, bg=T.CARD, highlightbackground=T.BORDER, highlightthickness=1)
        table_wrap.pack(fill="both", expand=True)

        cols = ("time", "wrong", "fixed", "sentence")
        self.history_tree = ttk.Treeview(table_wrap, columns=cols, show="headings", height=8,
                                         style="Linter.Treeview")
        self.history_tree.heading("time", text="시간")
        self.history_tree.heading("wrong", text="감지된 오타")
        self.history_tree.heading("fixed", text="교정안")
        self.history_tree.heading("sentence", text="교정된 전체 문장")

        self.history_tree.column("time", width=70, anchor="center")
        self.history_tree.column("wrong", width=90, anchor="w")
        self.history_tree.column("fixed", width=90, anchor="w")
        self.history_tree.column("sentence", width=220, anchor="w")

        # 줄무늬 행
        self.history_tree.tag_configure("odd", background=T.CARD)
        self.history_tree.tag_configure("even", background=T.CARD_SUBTLE)

        scrollbar = ttk.Scrollbar(table_wrap, orient="vertical", command=self.history_tree.yview,
                                  style="Linter.Vertical.TScrollbar")
        self.history_tree.configure(yscrollcommand=scrollbar.set)

        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    @staticmethod
    def _section_title(parent, text: str) -> tk.Label:
        return tk.Label(parent, text=text, font=(T.FONT, 11, "bold"), fg=T.TEXT, bg=parent["bg"])

    @staticmethod
    def _dot_color(color: str) -> str:
        return _STATUS_DOT_COLORS.get(color.lower(), color)

    def _apply_toggle_style(self, is_active: bool):
        if not self.toggle_btn:
            return
        if is_active:
            self.toggle_btn.config(text="●  감지 켜짐")
            T.set_button_kind(self.toggle_btn, "primary")
        else:
            self.toggle_btn.config(text="○  감지 꺼짐")
            T.set_button_kind(self.toggle_btn, "secondary")

    # ──────────────────────────────────────────────
    # 외부에서 호출하는 상태 갱신 API
    # ──────────────────────────────────────────────
    def update_ai_status(self, status_text: str, color: str = "#22c55e"):
        """AI 엔진 상태 뱃지 업데이트"""
        self.ai_status_text = status_text
        self.ai_status_color = color
        if self.status_badge and self.root:
            def _apply():
                self.status_badge.config(text=self.ai_status_text)
                if self.status_dot:
                    self.status_dot.config(fg=self._dot_color(self.ai_status_color))
            self.root.after(0, _apply)

    def update_active_status(self, is_active: bool):
        """프로그램 활성화/비활성화 버튼 상태 업데이트"""
        self.is_active = is_active
        if self.toggle_btn and self.root:
            self.root.after(0, lambda: self._apply_toggle_style(is_active))

    def add_history_entry(self, wrong_word: str, fixed_word: str, full_sentence: str):
        """교정 내역 테이블에 새 항목 추가"""
        if not self.history_tree or not self.root:
            return
        import datetime
        now_time = datetime.datetime.now().strftime("%H:%M:%S")

        def _insert():
            self.history_tree.insert("", 0, values=(now_time, wrong_word, fixed_word, full_sentence))
            # 최대 50건 유지
            children = self.history_tree.get_children()
            if len(children) > 50:
                self.history_tree.delete(children[-1])
                children = self.history_tree.get_children()
            self._restripe(children)

        self.root.after(0, _insert)

    def _restripe(self, children=None):
        children = children if children is not None else self.history_tree.get_children()
        for i, item in enumerate(children):
            self.history_tree.item(item, tags=("even" if i % 2 else "odd",))

    def clear_history(self):
        if self.history_tree:
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)

    def open_vocab(self):
        """사용자 단어장 보기·삭제·추가 창 (main에서 self.memory를 넣어 줌)"""
        memory = getattr(self, "memory", None)
        if self.root and memory is not None:
            if not hasattr(self, "_vocab_dialog"):
                self._vocab_dialog = VocabDialog(self.root, memory)
            self._vocab_dialog.open()

    def open_settings(self):
        """검사 시점 / 재검사 간격 / Gemini 사용 시점 등 설정 창 열기"""
        if self.root:
            if not hasattr(self, "_settings_dialog"):
                self._settings_dialog = SettingsDialog(
                    self.root, on_saved=lambda: getattr(self, "on_settings_saved", None) and self.on_settings_saved())
            self._settings_dialog.open()

    def _on_toggle_clicked(self):
        new_state = not self.is_active
        self.update_active_status(new_state)
        self.on_toggle_active(new_state)

    def _run_playground_test(self):
        if not self.test_input:
            return
        query = self.test_input.get().strip()
        if not query:
            return

        self.test_output.config(text="검사 중...", fg=T.TEXT_MUTED, bg=T.CARD_SUBTLE)

        def _work():
            result = self.on_test_inspect(query)
            def _update_ui():
                if result and result.get("has_error", False):
                    errors = result.get("errors", [])
                    err_summary = ", ".join([f"{e.get('wrong')} → {e.get('fixed')}" for e in errors])
                    corrected = result.get("corrected", "")
                    self.test_output.config(
                        text=f"교정: \"{corrected}\"\n{err_summary}",
                        fg=T.SUCCESS_TEXT, bg=T.SUCCESS_SOFT
                    )
                    for e in errors:
                        self.add_history_entry(e.get("wrong", ""), e.get("fixed", ""), corrected)
                else:
                    self.test_output.config(
                        text=f"오류 없음: \"{query}\"",
                        fg=T.TEXT_MUTED, bg=T.CARD_SUBTLE
                    )
            if self.root:
                self.root.after(0, _update_ui)

        threading.Thread(target=_work, daemon=True).start()
