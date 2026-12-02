"""
[11강 Long-term Memory] 사용자 단어장 관리 창

- 팝업의 '단어장 등록' 버튼으로 등록한 단어(신조어·전문용어)를 목록으로 보여 줌
- 여러 개를 골라 삭제하거나, 직접 입력해 추가할 수 있음
- 바뀐 내용은 data/user_memory.json에 바로 저장되고, 다음 검사부터 곧바로 반영됨
"""

import tkinter as tk
from typing import Optional

from core import ui_theme as T


class VocabDialog:
    def __init__(self, parent: tk.Misc, memory):
        self.parent = parent
        self.memory = memory
        self.win: Optional[tk.Toplevel] = None

    def open(self):
        if self.win and self.win.winfo_exists():
            self._refresh()
            self.win.lift()
            self.win.focus_force()
            return

        self.win = tk.Toplevel(self.parent)
        self.win.title("단어장")
        self.win.configure(bg=T.BG)
        self.win.resizable(False, False)
        self.win.transient(self.parent)

        body = tk.Frame(self.win, bg=T.BG, padx=20, pady=18)
        body.pack(fill="both", expand=True)

        box = T.card(body, padx=14, pady=12)
        box.pack(fill="both", expand=True)
        tk.Label(box, text="내 단어장", font=(T.FONT, 10, "bold"), fg=T.TEXT, bg=T.CARD).pack(anchor="w")
        tk.Label(box, text="여기 있는 단어는 맞춤법 오류로 지적하지 않습니다. (팝업의 '단어장 등록' 버튼으로도 등록)",
                 font=(T.FONT, 8), fg=T.TEXT_MUTED, bg=T.CARD, wraplength=340,
                 justify="left").pack(anchor="w", pady=(2, 8))

        # 단어 목록
        list_frame = tk.Frame(box, bg=T.CARD, highlightbackground=T.BORDER, highlightthickness=1)
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode="extended", height=10, width=34,
                                  font=(T.FONT, 10), fg=T.TEXT, bg=T.CARD, bd=0,
                                  highlightthickness=0, activestyle="none",
                                  selectbackground=T.PRIMARY_SOFT, selectforeground=T.PRIMARY_TEXT)
        scroll = tk.Scrollbar(list_frame, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)
        scroll.pack(side="right", fill="y")
        self.listbox.bind("<Delete>", lambda e: self._delete())

        self.empty_label = tk.Label(box, text="", font=(T.FONT, 8), fg=T.TEXT_MUTED, bg=T.CARD)
        self.empty_label.pack(anchor="w", pady=(4, 0))

        # 추가 줄
        add_row = tk.Frame(box, bg=T.CARD)
        add_row.pack(fill="x", pady=(8, 0))
        self.entry = tk.Entry(add_row, font=(T.FONT, 10), fg=T.TEXT, bg=T.CARD_SUBTLE, relief="flat",
                              highlightbackground=T.BORDER, highlightcolor=T.PRIMARY, highlightthickness=1)
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self._add())
        T.make_button(add_row, text="추가", command=self._add, kind="secondary",
                      size=9, padx=12, pady=4).pack(side="left", padx=(8, 0))

        # 버튼
        btns = tk.Frame(body, bg=T.BG)
        btns.pack(fill="x", pady=(12, 0))
        T.make_button(btns, text="선택한 단어 삭제", command=self._delete, kind="ghost",
                      size=9, bold=False, padx=8, pady=5).pack(side="left")
        T.make_button(btns, text="닫기", command=self.win.destroy, padx=18, pady=6).pack(side="right")
        self.win.bind("<Escape>", lambda e: self.win.destroy())

        self._refresh()
        # 대시보드 창 가운데에 배치
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        px, py = self.parent.winfo_rootx(), self.parent.winfo_rooty()
        pw, ph = self.parent.winfo_width(), self.parent.winfo_height()
        self.win.geometry(f"+{px + max((pw - w) // 2, 0)}+{py + max((ph - h) // 2, 0)}")
        self.entry.focus_set()

    def _refresh(self):
        words = sorted(self.memory.user_words())
        self.listbox.delete(0, "end")
        for w in words:
            self.listbox.insert("end", w)
        self.empty_label.config(text=f"등록된 단어 {len(words)}개" if words else "아직 등록된 단어가 없습니다.")

    def _add(self):
        word = self.entry.get().strip()
        if word:
            self.memory.add_user_word(word)
            self.entry.delete(0, "end")
            self._refresh()

    def _delete(self):
        picked = [self.listbox.get(i) for i in self.listbox.curselection()]
        if picked:
            self.memory.remove_user_words(picked)
            self._refresh()
