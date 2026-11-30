"""
[06강 RAG — 국립국어원 한글 맞춤법 조항 검색]
- 자료: data/kornorms/hangeul.json (tools/fetch_kornorms.py 로 내려받음. 없으면 기능만 꺼짐)
- 오류 하나에 맞는 '공식 근거 조항'을 찾는 순서
    1) 바른 API가 알려 준 근거 조항 이름 (예: "한글맞춤법, 제6장 …, 부록, 문장 부호, 마침표")
    2) 규칙 엔진의 교정 이유에 들어 있는 핵심어 → 조항 (예: '-ㄹ게' → 제53항, 의존명사 → 제42항)
    3) 고친 말·틀린 말이 조항 예시에 나오는지 검색 (예: '며칠' → 제27항)
- Gemini 프롬프트용: 문장 속 단어가 예시로 나오는 조항 상위 2개 (Fixed RAG)
"""

import json
import re
import threading
from pathlib import Path
from typing import Dict, List, Optional

import config

_PATH = config.DATA_DIR / "kornorms" / "hangeul.json"
_CONF_PATH = config.DATA_DIR / "kornorms" / "confusables.json"  # 우리말샘 뜻풀이 (tools/fetch_confusables.py)

# 규칙 엔진 이유 문구의 핵심어 → 한글 맞춤법 조항 번호
_REASON_TO_ARTICLE = [
    (r"된소리로 적지 않|-ㄹ게|-ㄹ께|ㄹ게", "제53항"),
    (r"의존\s*명사|띄어 써|띄어 쓰|띄어 씁", "제42항"),
    (r"며칠", "제27항"),
    (r"'-이'로|-이'로 적|부사화|'-이'가", "제51항"),
    (r"로서|로써|맞히다|마치다", "제57항"),
    (r"'돼'|되어'의 준말|돼요|돼서", "제35항"),
]


class KorNorms:
    _inst = None
    _lock = threading.Lock()

    def __init__(self):
        self.items: List[Dict] = []
        try:
            if _PATH.exists():
                items = json.loads(_PATH.read_text(encoding="utf-8"))["items"]
                # 표준어 규정 제2부는 '표준 발음법'(소리 내는 법)이라 맞춤법 근거로 쓰지 않음
                self.items = [it for it in items
                              if not (it["doc"] == "표준어 규정" and it["path"].startswith("제2부"))]
        except Exception as e:
            print(f"[국립국어원 자료] 불러오기 실패: {e}")
        # 두 규범 모두 제1항부터 번호를 매기므로 '규범|제N항'으로 구분
        # 헷갈리는 말 뜻풀이: 단어 → (묶음 안의 다른 단어들 포함) 뜻풀이 목록
        self.confusables: Dict[str, List[Dict]] = {}
        try:
            if _CONF_PATH.exists():
                for g in json.loads(_CONF_PATH.read_text(encoding="utf-8"))["groups"]:
                    for w in g["words"]:
                        self.confusables[w["word"]] = g["words"]
        except Exception as e:
            print(f"[우리말샘 뜻풀이] 불러오기 실패: {e}")
        self.by_no = {f"{it['doc']}|{it['article_no']}": it for it in self.items if it.get("article_no")}

    @classmethod
    def get(cls) -> "KorNorms":
        with cls._lock:
            if cls._inst is None:
                cls._inst = KorNorms()
            return cls._inst

    @property
    def ready(self) -> bool:
        return bool(self.items)

    # ── 조항 찾기 ──
    def by_ref(self, ref: str) -> Optional[Dict]:
        """바른의 근거 문자열("한글맞춤법, 제6장 …, 제53항" 등) → 조항"""
        if not ref:
            return None
        m = re.search(r"제\s*(\d+)\s*항", ref)
        if m:
            doc = "표준어 규정" if "표준어" in ref else "한글 맞춤법"
            return self.by_no.get(f"{doc}|제{m.group(1)}항")
        if "부록" in ref or "문장 부호" in ref:
            name = ref.split(",")[-1].strip()  # 예: '마침표'
            for it in self.items:
                if it["path"].startswith("부록") and name and name in it["body"][:30]:
                    return it
        return None

    def search_words(self, words: List[str], top_k: int = 1) -> List[Dict]:
        """단어가 조항 본문(예시)이나 해설에 나오는 횟수로 점수를 매김"""
        words = [w for w in {w.strip(" .,?!") for w in words} if len(w) >= 2]
        if not words:
            return []
        scored = []
        for it in self.items:
            if not it.get("article_no"):
                continue
            s = sum(2 * it["body"].count(w) + 0.5 * it["explanation"].count(w) for w in words)
            if s > 0:
                scored.append((s, it))
        scored.sort(key=lambda x: -x[0])
        return [it for _, it in scored[:top_k]]

    def for_error(self, err: Dict) -> Optional[Dict]:
        """오류 항목 하나에 맞는 근거 조항"""
        if not self.ready:
            return None
        found = self.by_ref(err.get("rule_ref", ""))
        if found:
            return found
        reason = err.get("reason", "")
        if "자모" in reason or "오타" in reason:
            return None  # 단순 오타는 규정 조항 대상이 아님
        for pattern, no in _REASON_TO_ARTICLE:
            key = f"한글 맞춤법|{no}"
            if re.search(pattern, reason) and key in self.by_no:
                return self.by_no[key]

        wrong = err.get("wrong", "").strip(" .,?!")
        fixed = err.get("fixed", "").strip(" .,?!")
        # 표준어 규정은 '버린 말(ㄴ) ↔ 표준어(ㄱ)'를 나란히 싣고 있으므로, 틀린 말과 고친 말의 앞부분이
        # 같은 조항 본문에 '둘 다' 나올 때만 근거로 삼음 (한 단어만 겹치는 우연한 일치 방지)
        def stem(w: str) -> str:
            return w[:-1] if len(w) >= 3 else w
        ws, fs = stem(wrong), stem(fixed)
        if len(ws) >= 2 and len(fs) >= 2 and ws != fs:
            for it in self.items:
                if it.get("article_no") and ws in it["body"] and fs in it["body"]:
                    return it
        # 마지막 수단(한글 맞춤법만): 고친 말이 본문 예시에 그대로 나올 때 (해설에만 나오면 틀린 근거가 되기 쉬움)
        if len(fixed) >= 2:
            for it in self.items:
                if (it["doc"] == "한글 맞춤법" and it.get("article_no")
                        and re.search(rf"(?<![가-힣]){re.escape(fixed)}(?![가-힣])", it["body"])):
                    return it
        return None

    def meaning_label(self, err: Dict) -> Optional[str]:
        """뜻이 헷갈리는 말(결재/결제 등)이면 두 단어의 우리말샘 뜻풀이를 근거로 돌려줌"""
        if not self.confusables:
            return None
        wrong, fixed = err.get("wrong", ""), err.get("fixed", "")

        def find(text):
            # 활용형(맞췄다, 달라요)은 형태소 분석으로 기본형(맞추다, 다르다)을 먼저 찾아봄
            try:
                from core.morph import get_kiwi
                kiwi = get_kiwi()
                if kiwi:
                    for t in kiwi.tokenize(text):
                        if t.tag in ("VV", "VA", "VX") and t.form + "다" in self.confusables:
                            return t.form + "다"
            except Exception:
                pass
            # 어절 앞부분이 표제어(용언은 '-다'를 뺀 줄기)와 같으면 그 단어로 봄
            for word in sorted(self.confusables, key=len, reverse=True):
                stem = word[:-1] if word.endswith("다") and len(word) >= 3 else word
                if text.startswith(stem):
                    return word
            return None
        a, b = find(wrong.strip()), find(fixed.strip())
        if not a or not b or a == b or self.confusables[a] is not self.confusables[b]:
            return None
        defs = {w["word"]: w["definition"] for w in self.confusables[b]}

        def short(d):
            d = re.sub(r"【[^】]*】|\(\([^)]*\)\)", "", d).strip()
            d = re.split(r"(?<=[.])\s", d)[0]
            return d if len(d) <= 40 else d[:38] + "…"
        return f"{b}: {short(defs[b])} / {a}: {short(defs[a])} (우리말샘)"

    @staticmethod
    def label(it: Dict) -> str:
        """팝업에 보여 줄 한 줄 근거: '한글 맞춤법 제53항 — 다음과 같은 어미는 예사소리로 적는다.'"""
        if it["path"].startswith("부록"):  # 문장 부호: '부록 문장 부호 — 1. 마침표( . )'
            head = it["body"].split("\n")[0].replace(" 연", "").replace(" 북", "").strip()
            return f"{it['doc']} 부록 문장 부호 — {head}"
        title = it.get("article_no") or it["path"].split(">")[-1]
        first = it["body"].replace(title, "", 1).strip().split("\n")[0]
        first = re.split(r"(?<=다\.)", first)[0].strip()
        if len(first) > 60:
            first = first[:58] + "…"
        return f"{it['doc']} {title} — {first}"

    def context_for(self, text: str, top_k: int = 2) -> str:
        """Gemini 프롬프트에 넣을 관련 조항 (문장의 어절과 그 앞부분으로 검색)"""
        if not self.ready:
            return ""
        words = []
        for w in text.split():
            w = w.strip(" .,?!")
            words.append(w)
            if len(w) >= 3:
                words.append(w[:-1])
        hits = self.search_words(words, top_k=top_k)
        return "\n".join(f"- {self.label(it)}" for it in hits)
