"""
[AgenticLinter Control Dashboard GUI]
- 모던 다크 테마의 메인 제어 센터 GUI
- 실시간 감지 ON / OFF 토글 스위치
- 단축키 안내 및 설정 표시
- AI 엔진(KoBART Transformer / Hybrid) 상태 모니터
- 즉석 맞춤법 테스트 플레이그라운드
- 실시간 교정 히스토리 로그 뷰어
"""

import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
from typing import Callable, Dict, Any, List, Optional

class LinterDashboardUI:
    """AgenticLinter 메인 제어 대시보드 창"""
    def __init__(self, 
                 on_toggle_active: Callable[[bool], None],
                 on_test_inspect: Callable[[str], Dict[str, Any]],
                 is_active_init: bool = True):
        self.on_toggle_active = on_toggle_active
        self.on_test_inspect = on_test_inspect
        self.is_active = is_active_init

        self.root: Optional[tk.Tk] = None
        self.status_badge = None
        self.toggle_btn = None
        self.history_tree = None
        self.test_input = None
        self.test_output = None

        # 상태 메시지
        self.ai_status_text = "AI 모델 로딩 중..."
        self.ai_status_color = "#f59e0b"  # 주황

    def build_gui(self, root: tk.Tk):
        """메인 Tkinter 창에 대시보드 위젯 배치"""
        self.root = root
        self.root.title("⚡ AgenticLinter - 실시간 AI 맞춤법 린터 제어 센터")
        self.root.geometry("820x640")
        self.root.minsize(760, 580)
        self.root.configure(bg="#0f172a")

        # 다크 테마 색상 팔레트
        bg_dark = "#0f172a"
        bg_card = "#1e293b"
        bg_card_inner = "#0f172a"
        fg_white = "#f8fafc"
        fg_muted = "#94a3b8"
        accent_blue = "#6366f1"
        accent_green = "#22c55e"
        accent_red = "#ef4444"

        # 1. 상단 헤더 프레임
        header = tk.Frame(self.root, bg=bg_card, padx=20, pady=16)
        header.pack(fill="x", side="top", pady=(0, 10))

        title_box = tk.Frame(header, bg=bg_card)
        title_box.pack(side="left")

        title_lbl = tk.Label(
            title_box, text="⚡ AgenticLinter", font=("Malgun Gothic", 16, "bold"), fg="#818cf8", bg=bg_card
        )
        title_lbl.pack(anchor="w")

        sub_lbl = tk.Label(
            title_box, text="지능시스템 (01~11강) 융합 실시간 AI 맞춤법 린터", font=("Malgun Gothic", 9), fg=fg_muted, bg=bg_card
        )
        sub_lbl.pack(anchor="w")

        # 상단 우측: AI 엔진 상태 & ON/OFF 토글 버튼
        right_box = tk.Frame(header, bg=bg_card)
        right_box.pack(side="right")

        self.status_badge = tk.Label(
            right_box, text=f"● {self.ai_status_text}", font=("Malgun Gothic", 9, "bold"),
            fg=self.ai_status_color, bg="#334155", padx=10, pady=4
        )
        self.status_badge.pack(side="left", padx=10)

        self.toggle_btn = tk.Button(
            right_box, 
            text="🟢 감지 켜짐" if self.is_active else "⚪ 감지 꺼짐",
            font=("Malgun Gothic", 10, "bold"),
            bg="#16a34a" if self.is_active else "#475569",
            fg=fg_white,
            activebackground="#15803d",
            activeforeground=fg_white,
            relief="flat", padx=14, pady=5, cursor="hand2",
            command=self._on_toggle_clicked
        )
        self.toggle_btn.pack(side="left")

        # 메인 컨테이너 (좌우 2단 분할)
        main_container = tk.Frame(self.root, bg=bg_dark, padx=16, pady=4)
        main_container.pack(fill="both", expand=True)

        # 2. 좌측 패널: 단축키 안내 & 설정 정보
        left_panel = tk.Frame(main_container, bg=bg_card, padx=14, pady=14, width=320)
        left_panel.pack(side="left", fill="y", padx=(0, 10))
        left_panel.pack_propagate(False)

        tk.Label(left_panel, text="⌨️ 단축키 안내 및 제어", font=("Malgun Gothic", 11, "bold"), fg=fg_white, bg=bg_card).pack(anchor="w", pady=(0, 10))

        shortcuts = [
            ("Ctrl + Shift + S", "실시간 감지 ON / OFF 토글"),
            ("Ctrl + Alt + C", "클립보드 텍스트 즉시 검사"),
            ("Tab (팝업 뜰 때)", "추천 교정안 클립보드 복사"),
            ("A (팝업 뜰 때)", "신조어/단어 사용자 사전 등록"),
            ("Esc (팝업 뜰 때)", "린터 팝업 창 닫기 (무시)"),
        ]

        for key, desc in shortcuts:
            box = tk.Frame(left_panel, bg=bg_card_inner, padx=8, pady=6, highlightbackground="#334155", highlightthickness=1)
            box.pack(fill="x", pady=4)
            tk.Label(box, text=key, font=("Consolas", 9, "bold"), fg="#a5b4fc", bg=bg_card_inner).pack(anchor="w")
            tk.Label(box, text=desc, font=("Malgun Gothic", 8), fg=fg_muted, bg=bg_card_inner).pack(anchor="w")

        # 동작 방식 안내 박스
        info_box = tk.Frame(left_panel, bg="#1e1b4b", padx=10, pady=10, highlightbackground="#4338ca", highlightthickness=1)
        info_box.pack(fill="x", side="bottom", pady=(10, 0))
        tk.Label(info_box, text="💡 실시간 자동 감지 안내", font=("Malgun Gothic", 9, "bold"), fg="#c7d2fe", bg="#1e1b4b").pack(anchor="w")
        tk.Label(
            info_box, 
            text="메모장, 웹 브라우저, 카톡 등 어디서든 타이핑을 멈추거나(1.5초) 복사(Ctrl+C)하면 화면 우측 하단에 플로팅 린터 카드가 자동으로 나타납니다.",
            font=("Malgun Gothic", 8), fg="#e0e7ff", bg="#1e1b4b", wraplength=270, justify="left"
        ).pack(anchor="w", pady=(4, 0))

        # 3. 우측 패널: 상단(즉석 테스트 Playground) + 하단(교정 히스토리)
        right_panel = tk.Frame(main_container, bg=bg_dark)
        right_panel.pack(side="left", fill="both", expand=True)

        # 3-1. 테스트 플레이그라운드
        play_card = tk.Frame(right_panel, bg=bg_card, padx=14, pady=12)
        play_card.pack(fill="x", pady=(0, 10))

        play_header = tk.Frame(play_card, bg=bg_card)
        play_header.pack(fill="x", pady=(0, 6))
        tk.Label(play_header, text="🧪 맞춤법 즉석 테스트 (Playground)", font=("Malgun Gothic", 11, "bold"), fg=fg_white, bg=bg_card).pack(side="left")

        test_btn = tk.Button(
            play_header, text="🔍 즉시 검사", font=("Malgun Gothic", 9, "bold"),
            bg=accent_blue, fg=fg_white, activebackground="#4f46e5", activeforeground=fg_white,
            relief="flat", padx=10, pady=3, cursor="hand2", command=self._run_playground_test
        )
        test_btn.pack(side="right")

        self.test_input = tk.Entry(
            play_card, font=("Malgun Gothic", 10), bg="#0f172a", fg=fg_white,
            insertbackground="white", highlightbackground="#334155", highlightthickness=1, relief="flat"
        )
        self.test_input.insert(0, "밥ㅂ을 먹자구나! 오늘 수업은 아무 문제 업어")
        self.test_input.pack(fill="x", ipady=6, pady=(0, 6))
        self.test_input.bind("<Return>", lambda e: self._run_playground_test())

        self.test_output = tk.Label(
            play_card, text="문장을 입력하고 [즉시 검사]를 누르면 AI 교정 결과를 확인할 수 있습니다.",
            font=("Malgun Gothic", 8), fg=fg_muted, bg=bg_card, wraplength=420, justify="left"
        )
        self.test_output.pack(anchor="w")

        # 3-2. 교정 히스토리 로그 테이블
        hist_card = tk.Frame(right_panel, bg=bg_card, padx=14, pady=12)
        hist_card.pack(fill="both", expand=True)

        hist_header = tk.Frame(hist_card, bg=bg_card)
        hist_header.pack(fill="x", pady=(0, 8))
        tk.Label(hist_header, text="📋 실시간 교정 내역 (Live History)", font=("Malgun Gothic", 11, "bold"), fg=fg_white, bg=bg_card).pack(side="left")

        clear_btn = tk.Button(
            hist_header, text="비우기", font=("Malgun Gothic", 8),
            bg=bg_card, fg=fg_muted, activebackground=bg_card, activeforeground=fg_white,
            relief="flat", cursor="hand2", command=self.clear_history
        )
        clear_btn.pack(side="right")

        # Treeview 스타일 설정
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", 
                        background="#0f172a", foreground="#f8fafc", 
                        fieldbackground="#0f172a", rowheight=24, font=("Malgun Gothic", 9))
        style.configure("Treeview.Heading", 
                        background="#334155", foreground="#f8fafc", 
                        font=("Malgun Gothic", 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#4f46e5")])

        cols = ("time", "wrong", "fixed", "sentence")
        self.history_tree = ttk.Treeview(hist_card, columns=cols, show="headings", height=8)
        self.history_tree.heading("time", text="시간")
        self.history_tree.heading("wrong", text="감지된 오타")
        self.history_tree.heading("fixed", text="AI 교정안")
        self.history_tree.heading("sentence", text="교정된 전체 문장")

        self.history_tree.column("time", width=70, anchor="center")
        self.history_tree.column("wrong", width=90, anchor="w")
        self.history_tree.column("fixed", width=90, anchor="w")
        self.history_tree.column("sentence", width=200, anchor="w")

        scrollbar = ttk.Scrollbar(hist_card, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)

        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def update_ai_status(self, status_text: str, color: str = "#22c55e"):
        """AI 엔진 상태 뱃지 업데이트"""
        self.ai_status_text = status_text
        self.ai_status_color = color
        if self.status_badge and self.root:
            self.root.after(0, lambda: self.status_badge.config(
                text=f"● {self.ai_status_text}", fg=self.ai_status_color
            ))

    def update_active_status(self, is_active: bool):
        """프로그램 활성화/비활성화 버튼 상태 업데이트"""
        self.is_active = is_active
        if self.toggle_btn and self.root:
            text = "🟢 감지 켜짐" if is_active else "⚪ 감지 꺼짐"
            color = "#16a34a" if is_active else "#475569"
            self.root.after(0, lambda: self.toggle_btn.config(text=text, bg=color))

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

        self.root.after(0, _insert)

    def clear_history(self):
        if self.history_tree:
            for item in self.history_tree.get_children():
                self.history_tree.delete(item)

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

        def _work():
            result = self.on_test_inspect(query)
            def _update_ui():
                if result and result.get("has_error", False):
                    errors = result.get("errors", [])
                    err_summary = ", ".join([f"{e.get('wrong')}➔{e.get('fixed')}" for e in errors])
                    corrected = result.get("corrected", "")
                    self.test_output.config(
                        text=f"👉 교정: \"{corrected}\"  ({err_summary})",
                        fg="#4ade80"
                    )
                    for e in errors:
                        self.add_history_entry(e.get("wrong", ""), e.get("fixed", ""), corrected)
                else:
                    self.test_output.config(
                        text=f"✔ 오류 없음: \"{query}\"",
                        fg="#94a3b8"
                    )
            if self.root:
                self.root.after(0, _update_ui)

        threading.Thread(target=_work, daemon=True).start()
