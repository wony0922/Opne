"""
[07·08강 Evals] 모두의 말뭉치(맞춤법 교정 말뭉치)로 평가 세트 만들기

사용법 (Opne 폴더에서):
    python tools/build_corpus_evalset.py

- 입력: data/corpus/NIKL_EC_2021_v1.0_JSON.zip, NIKL_EC_2022_v1.0_JSON.zip (국립국어원, 각자 신청해 받음)
- 출력: data/corpus/eval/corpus_tune.json   ← 2021 말뭉치 (규칙을 고칠 때 보는 튜닝용)
        data/corpus/eval/corpus_holdout.json ← 2022 말뭉치 (튜닝에 쓰지 않는 검증용)
- 말뭉치 원문은 재배포 금지라 결과도 data/corpus/ 아래(.gitignore)에만 둠
- 말뭉치 교정에는 문장 부호(.. → …, 쉼표 추가)도 들어 있지만 Opne는 맞춤법·띄어쓰기가 목적이라
  문장 부호만 다른 문장은 '정상'으로 분류하고, 평가할 때도 문장 부호는 빼고 비교함
"""

import json
import random
import re
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CORPUS = BASE / "data" / "corpus"
OUT = CORPUS / "eval"

PAIR = re.compile(
    r'"original_form":\s*"((?:[^"\\]|\\.)*)",\s*"form":\s*"((?:[^"\\]|\\.)*)",\s*"corrected_form":\s*"((?:[^"\\]|\\.)*)"')
PUNCT = re.compile(r"[^\w\s]|_")
SKIP = re.compile(r"[#@&{}<>]|https?:|www\.|name\d|[ㄱ-ㅎㅏ-ㅣ]|\d{3,}")


def strip_punct(s: str) -> str:
    return re.sub(r"\s+", " ", PUNCT.sub(" ", s)).strip()


def pairs(zip_path: Path):
    """큰 JSON(500MB)을 통째로 파싱하지 않고 조각씩 읽으며 (form, corrected_form) 쌍만 뽑음"""
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if not name.endswith(".json"):
                continue
            buf = ""
            with z.open(name) as f:
                while True:
                    chunk = f.read(32 * 1024 * 1024)
                    buf += chunk.decode("utf-8", "ignore") if chunk else ""
                    last = 0
                    for m in PAIR.finditer(buf):
                        last = m.end()
                        try:
                            form, fixed = json.loads(f'"{m.group(2)}"'), json.loads(f'"{m.group(3)}"')
                        except Exception:
                            continue
                        yield form, fixed
                    buf = buf[last:] if chunk else ""
                    if not chunk:
                        break


def classify(form: str, fixed: str):
    a, b = strip_punct(form), strip_punct(fixed)
    if a == b:
        return "정상"
    if a.replace(" ", "") == b.replace(" ", ""):
        return "띄어쓰기"
    return "표기"


def build(zip_name: str, out_name: str, n_err: int, n_norm: int, seed: int):
    buckets = {"정상": [], "띄어쓰기": [], "표기": []}
    for form, fixed in pairs(CORPUS / zip_name):
        if not (8 <= len(form) <= 60) or SKIP.search(form) or not re.search(r"[가-힣]{2}", form):
            continue
        buckets[classify(form, fixed)].append({"input": form, "expected": fixed})
    rng = random.Random(seed)
    for v in buckets.values():
        rng.shuffle(v)
    # 오류 문장은 표기:띄어쓰기를 말뭉치 비율대로, 정상 문장은 따로 n_norm개
    total_err = len(buckets["띄어쓰기"]) + len(buckets["표기"])
    n_space = round(n_err * len(buckets["띄어쓰기"]) / total_err)
    cases = ([{"type": "띄어쓰기", **c} for c in buckets["띄어쓰기"][:n_space]]
             + [{"type": "표기", **c} for c in buckets["표기"][:n_err - n_space]]
             + [{"type": "정상", **c} for c in buckets["정상"][:n_norm]])
    rng.shuffle(cases)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / out_name).write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{zip_name}: 후보 정상 {len(buckets['정상'])} · 띄어쓰기 {len(buckets['띄어쓰기'])} · 표기 {len(buckets['표기'])}"
          f"  →  {out_name} {len(cases)}문장")


if __name__ == "__main__":
    build("NIKL_EC_2021_v1.0_JSON.zip", "corpus_tune.json", n_err=200, n_norm=100, seed=21)
    build("NIKL_EC_2022_v1.0_JSON.zip", "corpus_holdout.json", n_err=200, n_norm=100, seed=22)
