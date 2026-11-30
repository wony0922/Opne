"""
[06강 RAG 자료 수집] 자주 헷갈리는 일상어 뜻풀이만 우리말샘에서 골라 저장

사용법 (Opne 폴더에서, 한 번만 실행):
    python tools/fetch_confusables.py

- 출처: 국립국어원 우리말샘 (https://opendict.korean.go.kr) — 뜻풀이를 쓸 때 출처를 함께 표시함
- 사전 전체가 아니라 아래 CONFUSABLES에 적은 단어만, 단어마다 한 번씩(1초 간격) 검색함
- 결과: data/kornorms/confusables.json (Git에 올리지 않음. 각자 이 스크립트로 받음)
- 같은 글자라도 뜻이 여러 개이므로 (한자, 뜻풀이 핵심어)로 원하는 뜻을 골라 냄
"""

import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "kornorms" / "confusables.json"

# (헷갈리는 묶음, [(단어, 한자 또는 None, 뜻풀이에 들어 있어야 하는 핵심어(정규식) 또는 None)])
CONFUSABLES = [
    ("결재/결제", [("결재", "決裁", "승인|허가"), ("결제", "決濟", "돈|대금|증권")]),
    ("금세/금새", [("금세", None, "얼마 지나지"), ("금새", None, "값")]),
    ("맞히다/맞추다/마치다", [("맞히다", None, "답"), ("맞추다", None, "맞게|대어|대다"), ("마치다", None, "끝")]),
    ("다르다/틀리다", [("다르다", None, "같지"), ("틀리다", None, "그르|어긋|맞지")]),
    ("낫다/낳다", [("낫다", None, "병|상처"), ("낳다", None, "배 속|아이|알")]),
    ("가르치다/가리키다", [("가르치다", None, "지식|기능"), ("가리키다", None, "방향|대상")]),
    ("붙이다/부치다", [("붙이다", None, "맞닿|떨어지지"), ("부치다", None, "편지|물건|보내")]),
    ("반드시/반듯이", [("반드시", None, "틀림없이"), ("반듯이", None, "기울|비뚤|굽")]),
    ("바라다/바래다", [("바라다", None, "생각|바람|이루어지"), ("바래다", None, "볕|빛깔|색")]),
    ("일절/일체", [("일절", "一切", "아주|전혀|절대"), ("일체", "一切", "모든|온갖|전부")]),
    ("곤욕/곤혹", [("곤욕", "困辱", "모욕|참기"), ("곤혹", "困惑", "곤란|당혹")]),
    ("드러내다/들어내다", [("드러내다", None, "보이|알게"), ("들어내다", None, "물건|자리|옮기")]),
    ("들르다/들리다", [("들르다", None, "머무르|거쳐"), ("들리다", None, "소리")]),
    ("띠다/띄다", [("띠다", None, "빛깔|성질|용무|감정"), ("띄다", None, "뜨이다")]),
    ("매다/메다", [("매다", None, "끈|풀어지지"), ("메다", None, "어깨")]),
    ("벌리다/벌이다", [("벌리다", None, "사이|넓히"), ("벌이다", None, "일을|계획|시작")]),
    ("잃다/잊다", [("잃다", None, "가졌던|없어"), ("잊다", None, "기억|생각")]),
    ("조리다/졸이다", [("조리다", None, "양념|간"), ("졸이다", None, "마음|국물|분량")]),
    ("지그시/지긋이", [("지그시", None, "슬며시|힘을"), ("지긋이", None, "나이")]),
    ("한참/한창", [("한참", None, "시간"), ("한창", None, "활기|무르익")]),
    ("햇볕/햇빛", [("햇볕", None, "기운|따뜻"), ("햇빛", None, "빛")]),
    ("늘리다/늘이다", [("늘리다", None, "많게|크게|넓게|수"), ("늘이다", None, "길게")]),
    ("비치다/비추다", [("비치다", None, "환하게|드러나|어리"), ("비추다", None, "빛을 내는|빛을 보내")]),
    ("갱신/경신", [("갱신", "更新", "기간|연장"), ("경신", "更新", "기록")]),
    ("개발/계발", [("개발", "開發", "토지|산업|제품|만듦"), ("계발", "啓發", "슬기|재능|사상")]),
    ("재고/제고", [("재고", "再考", "생각"), ("제고", "提高", "높임|끌어올")]),
    ("작다/적다", [("작다", None, "길이|넓이|부피|크기"), ("적다", None, "수효|분량|정도")]),
    ("왠지/웬", [("왠지", None, "까닭|이유"), ("웬", None, "어찌 된|어떠한")]),
]


def parse_entries(page: str):
    """검색 결과 → [(표제어, 한자, [뜻풀이…])]"""
    out = []
    for dl in re.findall(r"<dl>(.*?)</dl>", page, flags=re.S):
        dt = re.search(r'<span class="search_word_type1_\d+">(.*?)</dt>', dl, flags=re.S)
        if not dt:
            continue
        head = dt.group(1)
        word = html.unescape(re.sub(r"<[^>]+>", "", head.split('<span class="search_sub')[0])).strip()
        hanja_m = re.search(r'hanja_font">\(([^)]*)\)', head)
        senses = [html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
                  for s in re.findall(r'<span class="word_dis[^"]*">(.*?)</span>', dl, flags=re.S)]
        out.append((word, hanja_m.group(1) if hanja_m else None, senses))
    return out


def pick(entries, word, hanja, hint):
    for w, h, senses in entries:
        if re.sub(r"[\^\-\d]", "", w) != word:
            continue
        if hanja and h != hanja:
            continue
        for s in senses:
            if not hint or re.search(hint, s):
                return s
    return None


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; Opne-study-project)"}
    groups, missing = [], []
    for name, words in CONFUSABLES:
        defs = []
        for word, hanja, hint in words:
            url = f"https://opendict.korean.go.kr/search/searchResult?query={quote(word)}"
            r = requests.get(url, headers=headers, timeout=30)
            sense = pick(parse_entries(r.text), word, hanja, hint) if r.ok else None
            if sense:
                defs.append({"word": word, "hanja": hanja, "definition": sense})
            else:
                missing.append(word)
            time.sleep(1.0)
        if len(defs) >= 2:
            groups.append({"group": name, "words": defs})
        print(f"  {name}: {len(defs)}/{len(words)}")
    OUT.write_text(json.dumps({"source": "국립국어원 우리말샘 (opendict.korean.go.kr)", "groups": groups},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[저장] {OUT.relative_to(BASE)}  묶음 {len(groups)}개 ({OUT.stat().st_size // 1024} KB)")
    if missing:
        print("[뜻을 못 고른 단어]", ", ".join(missing))


if __name__ == "__main__":
    sys.exit(main())
