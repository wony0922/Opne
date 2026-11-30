"""
[파인튜닝 준비] 모두의 말뭉치 → 코랩 학습용 파일 만들기

사용법 (Opne 폴더에서):
    python tools/export_finetune_data.py            # 기본 2만 쌍
    python tools/export_finetune_data.py --n 50000

- 학습: 2021 말뭉치 (평가용 corpus_tune 문장은 뺌)
- 검증: 2022 말뭉치에서 2천 쌍 (평가용 corpus_holdout 문장은 뺌 → 최종 평가 세트는 학습에 절대 안 들어감)
- 출력: data/corpus/finetune/train.jsonl, valid.jsonl  ({"src": 틀린 문장, "tgt": 고친 문장})
- 정답 문장은 '채팅체는 그대로' 원칙에 맞게 문장 부호 변화는 남기되, 오류 없는 문장도 일부(25%) 섞어
  모델이 멀쩡한 문장을 괜히 바꾸지 않도록(오탐 방지) 학습시킴
- 결과 파일은 재배포 금지 자료라 Git에 올리지 않음. 코랩에는 본인 구글 드라이브로만 올릴 것
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_corpus_evalset import CORPUS, SKIP, classify, pairs  # noqa: E402

OUT = CORPUS / "finetune"


def clean_target(src: str, tgt: str) -> str:
    """말뭉치 정답의 '문장 부호 다듬기'는 Opne 목표가 아니므로 원문 부호 습관에 맞춤
    (주석 표시 '(?)' 제거, 원문에 없던 쉼표·끝 부호 제거, 원문의 말줄임 '..' 유지)"""
    tgt = tgt.replace("(?)", "")
    if "," not in src:
        tgt = tgt.replace(",", "")
    s_end = re.search(r"[.?!~…]+$", src)
    tgt = re.sub(r"[.?!~…]+$", "", tgt.rstrip()) + (s_end.group(0) if s_end else "")
    return re.sub(r"\s+", " ", tgt).strip()


def collect(zip_name: str, exclude: set, n: int, seed: int):
    err, ok = [], []
    for form, fixed in pairs(CORPUS / zip_name):
        if form in exclude or not (5 <= len(form) <= 80) or SKIP.search(form) or not re.search(r"[가-힣]{2}", form):
            continue
        (ok if classify(form, fixed) == "정상" else err).append({"src": form, "tgt": clean_target(form, fixed)})
    rng = random.Random(seed)
    rng.shuffle(err)
    rng.shuffle(ok)
    n_ok = n // 4
    data = err[:n - n_ok] + [{"src": c["src"], "tgt": c["src"]} for c in ok[:n_ok]]
    rng.shuffle(data)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    args = ap.parse_args()
    ev = CORPUS / "eval"
    tune = {c["input"] for c in json.loads((ev / "corpus_tune.json").read_text(encoding="utf-8"))}
    hold = {c["input"] for c in json.loads((ev / "corpus_holdout.json").read_text(encoding="utf-8"))}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, zip_name, excl, n, seed in [("train", "NIKL_EC_2021_v1.0_JSON.zip", tune, args.n, 1),
                                          ("valid", "NIKL_EC_2022_v1.0_JSON.zip", hold, 2000, 2)]:
        data = collect(zip_name, excl, n, seed)
        with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for d in data:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(f"{name}.jsonl: {len(data)}쌍")
    print(f"저장 위치: {OUT.relative_to(CORPUS.parent.parent)}  → 이 폴더의 두 파일을 구글 드라이브 'Opne_finetune' 폴더에 올리세요")


if __name__ == "__main__":
    main()
