"""
[설정 창]
- 검사 시점(타이핑 멈춤 / 문장 끝 / 단축키, 여러 개 동시 선택), 타이핑 멈춤 대기 시간, 재검사 최소 간격
- Gemini(LLM) 사용 시점, 복사 시 자동 검사
- [저장]하면 data/user_settings.json 에 기록되고 즉시 반영됨 (재시작 불필요)
"""

import tkinter as tk
from typing import Callable, Optional

from core import ui_theme as T
from core.settings import settings, DEFAULTS, TRIGGER_MODES, LLM_MODES, TRIGGER_PAUSE


class SettingsDialog:
    def __init__(self, parent: tk.Misc, on_saved: Optional[Callable[[], None]] = None):
        self.parent = parent
        self.on_saved = on_saved
        self.win: Optional[tk.Toplevel] = None

    def open(self):
        if self.win and self.win.winfo_exists():
            self.win.lift()
            self.win.focus_force()
            return

        cur = settings.all()
        self.win = tk.Toplevel(self.parent)
        self.win.title("설정")
        self.win.configure(bg=T.BG)
        self.win.resizable(False, False)
        self.win.transient(self.parent)

        body = tk.Frame(self.win, bg=T.BG, padx=20, pady=18)
        body.pack(fill="both", expand=True)

        # ── 1. 검사 시점 ──
        sec = self._section(body, "검사 시점", "언제 맞춤법 검사를 실행할지 고릅니다. 여러 개를 함께 켤 수 있습니다.")
        self.trigger_vars = {}
        for value, label in TRIGGER_MODES.items():
            var = tk.BooleanVar(value=value in cur["trigger_modes"])
            self.trigger_vars[value] = var
            self._check(sec, label, var, command=self._sync_enabled)
        # 아무것도 선택하지 않았을 때 안내
        # (필요할 때만 표시)
        self.trigger_hint = tk.Label(sec, text="모두 끄면 자동 검사와 단축키 검사가 모두 멈춥니다. "
                                               "(즉석 테스트와 복사 시 검사는 따로 동작)",
                                     font=(T.FONT, 8), fg=T.DANGER_TEXT, bg=T.CARD,
                                     wraplength=380, justify="left")

        delay_row = tk.Frame(sec, bg=T.CARD)
        delay_row.pack(fill="x", pady=(8, 0))
        self.delay_row = delay_row
        tk.Label(delay_row, text="타이핑 멈춤 대기 시간", font=(T.FONT, 9), fg=T.TEXT,
                 bg=T.CARD).pack(side="left")
        self.debounce_var = tk.DoubleVar(value=cur["debounce_seconds"])
        self.debounce_spin = self._spin(delay_row, self.debounce_var, 0.5, 10.0, 0.5)
        tk.Label(delay_row, text="초", font=(T.FONT, 9), fg=T.TEXT_MUTED, bg=T.CARD).pack(side="right", padx=(0, 4))
        self.debounce_spin.pack(side="right", padx=(0, 4))

        # ── 2. 재검사 간격 ──
        sec = self._section(body, "재검사 최소 간격",
                            "자동 검사 후 이 시간이 지나야 다음 자동 검사를 합니다. 단축키 검사는 바로 실행됩니다.")
        cd_row = tk.Frame(sec, bg=T.CARD)
        cd_row.pack(fill="x")
        tk.Label(cd_row, text="다음 검사까지", font=(T.FONT, 9), fg=T.TEXT, bg=T.CARD).pack(side="left")
        self.cooldown_var = tk.DoubleVar(value=cur["cooldown_seconds"])
        tk.Label(cd_row, text="초", font=(T.FONT, 9), fg=T.TEXT_MUTED, bg=T.CARD).pack(side="right", padx=(0, 4))
        self._spin(cd_row, self.cooldown_var, 0, 60, 1).pack(side="right", padx=(0, 4))

        # ── 3. Gemini 사용 시점 ──
        sec = self._section(body, "Gemini 문맥 검사", "API 토큰을 가장 많이 쓰는 단계입니다.")
        self.llm_var = tk.StringVar(value=cur["llm_mode"])
        for value, label in LLM_MODES.items():
            self._radio(sec, label, self.llm_var, value)

        # ── 4. 그 밖의 설정 ──
        sec = self._section(body, "그 밖의 설정", None)
        self.clip_var = tk.BooleanVar(value=cur["clipboard_auto_check"])
        self._check(sec, "복사(Ctrl+C)할 때 자동으로 검사", self.clip_var)
        self.punct_var = tk.BooleanVar(value=cur["ignore_end_punctuation"])
        self._check(sec, "문장 끝 마침표·물음표가 없는 것은 지적하지 않기 (카톡 등 대화용)", self.punct_var)
        self.chat_var = tk.BooleanVar(value=cur["ignore_chat_style"])
        self._check(sec, "채팅체는 고치지 않기 (어때여 → 어때요, 하구 → 하고 등)", self.chat_var)

        # ── 5. 테스트용 ──
        sec = self._section(body, "테스트용", "켜면 API 키가 있어도 바른·Gemini를 부르지 않습니다. 저장 즉시 적용됩니다.")
        self.local_var = tk.BooleanVar(value=cur["local_only"])
        self._check(sec, "로컬 전용 모드 (규칙 엔진 + Kiwi + 로컬 KoGrammar만 사용, API 비용 없음)", self.local_var)

        # ── 버튼 ──
        btns = tk.Frame(body, bg=T.BG)
        btns.pack(fill="x", pady=(14, 0))
        T.make_button(btns, text="기본값으로", command=self._reset, kind="ghost",
                      size=9, bold=False, padx=8, pady=5).pack(side="left")
        T.make_button(btns, text="저장", command=self._save, padx=18, pady=6).pack(side="right")
        T.make_button(btns, text="취소", command=self.win.destroy, kind="secondary",
                      padx=14, pady=6).pack(side="right", padx=(0, 8))

        self.win.bind("<Escape>", lambda e: self.win.destroy())
        self._sync_enabled()

        # 대시보드 창 가운데에 배치
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
        pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
        self.win.geometry(f"+{px + max((pw - w) // 2, 0)}+{py + max((ph - h) // 2, 0)}")
        self.win.grab_set()
        self.win.focus_force()

    # ── 위젯 헬퍼 ──
    @staticmethod
    def _section(parent, title: str, desc: Optional[str]) -> tk.Frame:
        box = T.card(parent, padx=14, pady=12)
        box.pack(fill="x", pady=(0, 10))
        tk.Label(box, text=title, font=(T.FONT, 10, "bold"), fg=T.TEXT, bg=T.CARD).pack(anchor="w")
        if desc:
            tk.Label(box, text=desc, font=(T.FONT, 8), fg=T.TEXT_MUTED, bg=T.CARD,
                     wraplength=380, justify="left").pack(anchor="w", pady=(2, 6))
        return box

    @staticmethod
    def _radio(parent, text, var, value, command=None):
        tk.Radiobutton(parent, text=text, variable=var, value=value, command=command,
                       font=(T.FONT, 9), fg=T.TEXT, bg=T.CARD, activebackground=T.CARD,
                       selectcolor=T.CARD, anchor="w", cursor="hand2").pack(fill="x")

    @staticmethod
    def _check(parent, text, var, command=None):
        tk.Checkbutton(parent, text=text, variable=var, command=command,
                       font=(T.FONT, 9), fg=T.TEXT, bg=T.CARD, activebackground=T.CARD,
                       selectcolor=T.CARD, anchor="w", cursor="hand2").pack(fill="x")

    @staticmethod
    def _spin(parent, var, lo, hi, step) -> tk.Spinbox:
        return tk.Spinbox(parent, from_=lo, to=hi, increment=step, textvariable=var, width=5,
                          font=(T.FONT, 9), justify="right", relief="flat",
                          bg=T.CARD, fg=T.TEXT, buttonbackground=T.NEUTRAL_BTN,
                          highlightbackground=T.BORDER_STRONG, highlightcolor=T.PRIMARY,
                          highlightthickness=1, disabledbackground=T.CARD_SUBTLE,
                          disabledforeground=T.TEXT_FAINT)

    def _sync_enabled(self):
        """'타이핑을 멈출 때' 모드에서만 멈춤 대기 시간을 바꿀 수 있음"""
        state = "normal" if self.trigger_vars[TRIGGER_PAUSE].get() else "disabled"
        self.debounce_spin.configure(state=state)
        if not self._selected_modes():
            self.trigger_hint.pack(anchor="w", pady=(4, 0), before=self.delay_row)
        else:
            self.trigger_hint.pack_forget()

    def _selected_modes(self):
        return [m for m, var in self.trigger_vars.items() if var.get()]

    @staticmethod
    def _num(var, fallback):
        try:
            return float(var.get())
        except (tk.TclError, ValueError):
            return fallback

    def _reset(self):
        for m, var in self.trigger_vars.items():
            var.set(m in DEFAULTS["trigger_modes"])
        self.debounce_var.set(DEFAULTS["debounce_seconds"])
        self.cooldown_var.set(DEFAULTS["cooldown_seconds"])
        self.llm_var.set(DEFAULTS["llm_mode"])
        self.clip_var.set(DEFAULTS["clipboard_auto_check"])
        self.punct_var.set(DEFAULTS["ignore_end_punctuation"])
        self.chat_var.set(DEFAULTS["ignore_chat_style"])
        self.local_var.set(DEFAULTS["local_only"])
        self._sync_enabled()

    def _save(self):
        settings.update(
            trigger_modes=self._selected_modes(),
            debounce_seconds=self._num(self.debounce_var, DEFAULTS["debounce_seconds"]),
            cooldown_seconds=self._num(self.cooldown_var, DEFAULTS["cooldown_seconds"]),
            llm_mode=self.llm_var.get(),
            clipboard_auto_check=self.clip_var.get(),
            ignore_end_punctuation=self.punct_var.get(),
            ignore_chat_style=self.chat_var.get(),
            local_only=self.local_var.get(),
        )
        print(f"[설정 저장] {settings.all()}")
        self.win.destroy()
        if self.on_saved:
            self.on_saved()
