"""
[Opne 공용 UI 테마]
- 흰색 + 하늘색 조합의 라이트 테마 팔레트 (대시보드 / 플로팅 린터 / 토스트 공통)
- 팝업은 흰 웹페이지 위에서도 구분되도록 연한 하늘색 바탕 + 진한 하늘색 테두리
- 평평한(flat) 버튼 + 호버 효과 헬퍼
"""

import tkinter as tk

FONT = "Malgun Gothic"
FONT_MONO = "Consolas"

# ── 색상 팔레트 (흰색 + 하늘색) ──
BG = "#eef7fd"            # 창 배경 (아주 연한 하늘색)
CARD = "#ffffff"          # 카드 배경 (흰색)
CARD_SUBTLE = "#f5fafe"   # 카드 안쪽 보조 배경 (거의 흰 하늘색)
BORDER = "#d4e8f6"        # 기본 테두리 (옅은 하늘색)
BORDER_STRONG = "#a9d4f2"

TEXT = "#0f2537"          # 본문 (푸른 기가 도는 진한 남색)
TEXT_MUTED = "#5b7085"    # 보조 텍스트
TEXT_FAINT = "#94a7b8"

PRIMARY = "#0284c7"       # 하늘색 포인트 (흰 글씨가 잘 읽히는 진한 하늘색)
PRIMARY_HOVER = "#0369a1"
PRIMARY_SOFT = "#e0f2fe"
PRIMARY_SOFT_BORDER = "#bae6fd"
PRIMARY_TEXT = "#075985"

# 플로팅 팝업 · 토스트 전용: 흰 사이트와 섞이지 않도록 연한 하늘색 바탕
POPUP_BG = "#e3f3fd"
POPUP_BORDER = "#38bdf8"
POPUP_HEADER_TEXT = "#075985"

SUCCESS = "#16a34a"
SUCCESS_HOVER = "#15803d"
SUCCESS_SOFT = "#dcfce7"
SUCCESS_TEXT = "#166534"

DANGER = "#dc2626"
DANGER_SOFT = "#fee2e2"
DANGER_TEXT = "#b91c1c"

NEUTRAL_BTN = "#eaf4fb"
NEUTRAL_BTN_HOVER = "#d6eaf8"

# 버튼 종류별 (배경, 호버 배경, 글자색)
_BUTTON_KINDS = {
    "primary": (PRIMARY, PRIMARY_HOVER, "#ffffff"),
    "success": (SUCCESS, SUCCESS_HOVER, "#ffffff"),
    "secondary": (NEUTRAL_BTN, NEUTRAL_BTN_HOVER, TEXT),
    "ghost": (CARD, NEUTRAL_BTN, TEXT_MUTED),
}


def make_button(parent, text: str, command=None, kind: str = "primary",
                size: int = 9, bold: bool = True, padx: int = 12, pady: int = 5,
                bg_override: str = None) -> tk.Button:
    """평평한 버튼 + 마우스 호버 시 색상 변화"""
    bg, hover, fg = _BUTTON_KINDS.get(kind, _BUTTON_KINDS["primary"])
    if bg_override:
        bg = bg_override
    btn = tk.Button(
        parent, text=text, command=command,
        font=(FONT, size, "bold" if bold else "normal"),
        bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
        relief="flat", bd=0, padx=padx, pady=pady, cursor="hand2",
        highlightthickness=0,
    )
    btn._base_bg = bg
    btn._hover_bg = hover
    btn.bind("<Enter>", lambda e: btn.config(bg=btn._hover_bg))
    btn.bind("<Leave>", lambda e: btn.config(bg=btn._base_bg))
    return btn


def set_button_kind(btn: tk.Button, kind: str):
    """기존 버튼의 색상 종류 변경 (ON/OFF 토글 등)"""
    bg, hover, fg = _BUTTON_KINDS.get(kind, _BUTTON_KINDS["primary"])
    btn._base_bg = bg
    btn._hover_bg = hover
    btn.config(bg=bg, fg=fg, activebackground=hover, activeforeground=fg)


def card(parent, padx: int = 16, pady: int = 14, bg: str = CARD, border: str = BORDER) -> tk.Frame:
    """1px 테두리의 흰색 카드 프레임"""
    return tk.Frame(parent, bg=bg, padx=padx, pady=pady,
                    highlightbackground=border, highlightcolor=border, highlightthickness=1)
