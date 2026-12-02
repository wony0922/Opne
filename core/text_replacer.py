"""
[08강 사용자 승인 후 실행] Tab으로 교정안 적용 — 입력창의 실제 글자를 읽어 '바뀐 단어만' 정확히 바꿈

예전 방식(원문 글자 수만큼 Backspace → 붙여넣기)의 문제
  - 검사한 문장이 커서 바로 앞에 있다고 가정해서, 앞부분까지 지우거나 줄바꿈을 망가뜨림
지금 방식
  1. Windows UI Automation으로 입력창 전체 글자를 읽음
  2. 검사한 원문을 그 안에서 찾음 (공백·줄바꿈 차이는 허용, 가장 최근 = 마지막 위치)
  3. 원문과 교정문을 단어 단위로 비교해 바뀐 부분만 계산 (나머지 글자·줄바꿈은 그대로)
  4. 바꾸기: TextPattern이 있으면 바뀐 부분만 선택해 붙여넣기(서식 유지),
             없으면 ValuePattern으로 값 설정, 둘 다 안 되면 클립보드에만 복사(글을 지우지 않음)
"""

import difflib
import re
import time
from typing import Callable, List, Optional, Tuple

try:
    import uiautomation as auto
    HAS_UIA = True
except Exception:
    HAS_UIA = False

Edit = Tuple[int, int, str]  # (시작, 끝, 새 글자) — 입력창 전체 글자 기준 위치


def plan_edits(field: str, original: str, corrected: str) -> Optional[List[Edit]]:
    """입력창 글자(field)에서 원문을 찾아, 바꿔야 할 부분 목록을 돌려줌. 못 찾으면 None"""
    words_o = original.split()
    words_c = corrected.split()
    if not words_o:
        return None
    pattern = r"\s+".join(re.escape(w) for w in words_o)
    matches = list(re.finditer(pattern, field))
    if not matches:
        return None
    m = matches[-1]  # 가장 최근에 쓴(뒤쪽) 위치

    # 원문 각 단어의 입력창 안 위치
    spans = [(w.start() + m.start(), w.end() + m.start())
             for w in re.finditer(r"\S+", field[m.start():m.end()])]
    if len(spans) != len(words_o):
        return None

    edits: List[Edit] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, words_o, words_c, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        new = " ".join(words_c[j1:j2])
        if i1 < i2:  # 바꾸기·지우기: 해당 단어들 자리(사이 공백 포함)를 새 글자로
            start, end = spans[i1][0], spans[i2 - 1][1]
            if not new and i2 < len(spans):  # 단어를 지울 때는 뒤 공백도 함께
                end = spans[i2][0]
            edits.append((start, end, new))
        else:  # 끼워 넣기: 다음 단어 앞에 '새 글자 + 공백'
            pos = spans[i1][0] if i1 < len(spans) else spans[-1][1]
            edits.append((pos, pos, new + " " if i1 < len(spans) else " " + new))
    return edits


def apply_edits_to_text(field: str, edits: List[Edit]) -> str:
    for start, end, new in sorted(edits, key=lambda e: e[0], reverse=True):
        field = field[:start] + new + field[end:]
    return field


def _read(ctrl):
    """(전체 글자, TextPattern 또는 None, ValuePattern 또는 None)"""
    text_pat = ctrl.GetPattern(auto.PatternId.TextPattern)
    if text_pat and hasattr(text_pat, "DocumentRange"):
        try:
            return text_pat.DocumentRange.GetText(-1) or "", text_pat, ctrl.GetPattern(auto.PatternId.ValuePattern)
        except Exception:
            pass
    val_pat = ctrl.GetPattern(auto.PatternId.ValuePattern)
    if val_pat and hasattr(val_pat, "Value"):
        return str(val_pat.Value or ""), None, val_pat
    return None, None, None


def _select_range(text_pat, start: int, end: int, expect: str):
    """문서 처음에서 글자 수로 이동해 [start, end) 범위를 선택. 읽은 글자가 기대와 다르면 None"""
    doc = text_pat.DocumentRange
    rng = doc.Clone()
    rng.MoveEndpointByRange(auto.TextPatternRangeEndpoint.End, doc, auto.TextPatternRangeEndpoint.Start)
    if start:
        rng.Move(auto.TextUnit.Character, start)
    if end > start:
        rng.MoveEndpointByUnit(auto.TextPatternRangeEndpoint.End, auto.TextUnit.Character, end - start)
    if (rng.GetText(-1) or "") != expect:
        return None
    rng.Select()
    return rng


def replace_in_focused_field(original: str, corrected: str, paste: Callable[[str], None]) -> str:
    """지금 포커스된 입력창에서 교정 적용. 결과: 'ok' | 'not_found' | 'unsupported' | 'error: …'"""
    if not HAS_UIA:
        return "unsupported"
    try:
        with auto.UIAutomationInitializerInThread():
            ctrl = auto.GetFocusedControl()
            if not ctrl:
                return "unsupported"
            field, text_pat, val_pat = _read(ctrl)
            if field is None:
                return "unsupported"
            edits = plan_edits(field, original, corrected)
            if edits is None:
                return "not_found"
            if not edits:
                return "ok"
            expected = apply_edits_to_text(field, edits)

            # 1) TextPattern: 바뀐 부분만 선택 → 붙여넣기 (뒤에서부터 해야 앞쪽 위치가 안 밀림)
            if text_pat is not None:
                done = True
                for start, end, new in sorted(edits, key=lambda e: e[0], reverse=True):
                    rng = _select_range(text_pat, start, end, field[start:end])
                    if rng is None:
                        done = False
                        break
                    if new:
                        paste(new)
                    else:
                        auto.SendKeys("{Delete}", waitTime=0.02)
                    time.sleep(0.08)
                if done:
                    after = _read(ctrl)[0]
                    if after is not None and after.replace("\r\n", "\n") != expected.replace("\r\n", "\n"):
                        print(f"[교정 적용 확인] 결과가 예상과 조금 다릅니다: {after!r}")
                    # 커서를 교정한 문장 끝으로
                    last_end = max(s + len(n) for s, _, n in edits)
                    try:
                        _select_range(text_pat, last_end, last_end, "")
                    except Exception:
                        pass
                    return "ok"

            # 2) ValuePattern: 전체 값을 교정된 값으로 설정
            if val_pat is not None and not getattr(val_pat, "IsReadOnly", True):
                val_pat.SetValue(expected)
                time.sleep(0.05)
                after = _read(ctrl)[0]
                if after is not None and after.replace("\r\n", "\n") == expected.replace("\r\n", "\n"):
                    return "ok"
            return "unsupported"
    except Exception as e:
        return f"error: {e}"
