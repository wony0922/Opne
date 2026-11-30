"""
[06강 RAG 자료 수집] 국립국어원 한국어 어문 규범(한글 맞춤법·표준어 규정)을 조항 단위로 내려받아 저장

사용법 (Opne 폴더에서, 한 번만 실행):
    python tools/fetch_kornorms.py

- 출처: 국립국어원 한국어 어문 규범 (한글 맞춤법, 표준어 규정)
- 결과: data/kornorms/hangeul.json  (조항별 경로·번호·본문·해설)
- 원문 저작권·이용 조건이 확인되지 않아 결과 파일은 Git에 올리지 않음(.gitignore). 각자 이 스크립트로 받아 쓸 것
- 사이트에 부담을 주지 않도록 규범당 페이지 1개만 한 번 요청함
"""

import html
import json
import re
import sys
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent.parent
OUT_DIR = BASE / "data" / "kornorms"
SOURCES = {
    "한글 맞춤법": "https://www.korean.go.kr/kornorms/regltn/regltnView.do?regltn_code=0001&regltn_no=178",
    "표준어 규정": "https://www.korean.go.kr/kornorms/regltn/regltnView.do?regltn_code=0002",
}


def _text(fragment: str) -> str:
    fragment = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S)
    fragment = re.sub(r"<br\s*/?>|</(p|li|tr|div)>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    fragment = html.unescape(fragment)
    lines = [re.sub(r"[ \t ]+", " ", l).strip() for l in fragment.splitlines()]
    return "\n".join(l for l in lines if l)


def parse(page: str, doc_name: str):
    """각 조항의 체크박스(regltn_path)를 경계로 잘라 본문·해설을 분리"""
    anchors = list(re.finditer(r'<input type="checkbox" id="b(\d+)"[^>]*regltn_path="([^"]*)"', page))
    items = []
    for i, m in enumerate(anchors):
        start = m.end()
        end = anchors[i + 1].start() if i + 1 < len(anchors) else len(page)
        block = page[start:end]
        path = m.group(2).strip(">")
        title = path.split(">")[-1]
        # 해설은 explnaArea 안에 있음
        k = block.find("explnaArea")
        body_html, expl_html = (block[:k], block[k:]) if k >= 0 else (block, "")
        body = re.sub(r"^\s*/?>", "", _text(body_html)).strip()
        expl = _text(expl_html)
        expl = re.sub(r"^(해설\s*)+", "", expl).strip()
        if not body and not expl:
            continue
        items.append({
            "doc": doc_name, "id": m.group(1), "path": path, "title": title,
            "article_no": (re.search(r"제\d+항", title) or [None])[0] if re.search(r"제\d+항", title) else None,
            "body": body[:3000], "explanation": expl[:6000],
        })
    return items


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; Opne-study-project)"}
    all_items = []
    for name, url in SOURCES.items():
        print(f"[내려받기] {name} ...")
        r = requests.get(url, headers=headers, timeout=60)
        r.raise_for_status()
        items = parse(r.text, name)
        print(f"  조항 {len(items)}개")
        all_items.extend(items)
    out = OUT_DIR / "hangeul.json"
    out.write_text(json.dumps({"source": SOURCES, "items": all_items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[저장] {out.relative_to(BASE)}  ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    sys.exit(main())
