"""
[07·08강 Evals] Opne 맞춤법 교정 정확도 평가 스크립트

사용법 (Opne 폴더에서):
    python tests/eval_accuracy.py --mode local          # API 없이 (바른·Gemini 끔)
    python tests/eval_accuracy.py --mode api            # 지금 설정 그대로 (바른 + Gemini, 호출 비용 발생)
    python tests/eval_accuracy.py --mode local --tag after_kiwi --show-fail

판정 (문장 끝 . ? ! 와 여러 칸 공백은 무시하고 비교):
    - 정답:      교정 결과 == 기대 문장
    - 놓침:      고쳐야 하는데 그대로 둠
    - 틀린 교정: 고치긴 했는데 기대 문장과 다름
    - 오탐:      멀쩡한 문장(type=정상)을 바꿈
"""

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import config  # noqa: E402


IGNORE_PUNCT = False  # 말뭉치 평가 세트: 문장 부호(쉼표·말줄임표 등)는 맞춤법 대상이 아니라 빼고 비교
CHAT_FILTER = False   # '채팅체는 고치지 않기' 설정으로 평가: 채팅체 차이(어때여/어때요)는 같은 것으로 봄


def norm(s: str) -> str:
    if IGNORE_PUNCT:
        s = re.sub(r"[^\w\s]|_", " ", s)
    if CHAT_FILTER:
        from core.chat_style import to_standard
        s = to_standard(s)
    return re.sub(r"\s+", " ", s.strip()).rstrip(".?! ")


def build_orchestrator(mode: str):
    if mode == "local":
        # 클라우드 API를 모두 끈 상태 = API 키가 없는 PC와 같은 조건
        config.USE_BAREUN_FIRST = False
        config.HAS_CLOUD_LLM = False
    from core.memory import SpellingRulesRAG, LongTermMemory
    from core.agents import MultiAgentOrchestrator
    orch = MultiAgentOrchestrator(SpellingRulesRAG(config.RULES_DB_PATH), LongTermMemory(config.USER_MEMORY_PATH))
    if mode == "local":
        orch.llm.gemini_key = ""
        orch.llm.openai_key = ""
        checker = orch.llm.transformer_checker
        if checker is not None:
            t0 = time.time()
            while not checker.is_loaded and not checker.load_error and time.time() - t0 < 300:
                time.sleep(0.5)
    return orch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["local", "api"], default="local")
    ap.add_argument("--tag", default="")
    ap.add_argument("--show-fail", action="store_true")
    ap.add_argument("--set", default="eval_set", help="eval_set(튜닝용) 또는 eval_set_holdout(튜닝에 안 쓴 검증용)")
    ap.add_argument("--chat-filter", action="store_true", help="설정 '채팅체는 고치지 않기'를 켠 상태로 평가")
    args = ap.parse_args()

    global IGNORE_PUNCT, CHAT_FILTER
    if args.chat_filter:
        from core.settings import settings
        settings._values["ignore_chat_style"] = True  # 파일에 저장하지 않고 이번 실행에만 적용
        CHAT_FILTER = True
        args.tag = f"{args.tag}_chat" if args.tag else "chat"
    if args.set.startswith("corpus"):
        # 모두의 말뭉치로 만든 세트 (tools/build_corpus_evalset.py, 재배포 금지라 data/corpus/ 아래에 있음)
        set_path = BASE / "data" / "corpus" / "eval" / f"{args.set}.json"
        IGNORE_PUNCT = True
    else:
        set_path = BASE / "tests" / f"{args.set}.json"
    cases = json.loads(set_path.read_text(encoding="utf-8"))
    if args.set != "eval_set":
        args.tag = f"{args.set}_{args.tag}" if args.tag else args.set
    orch = build_orchestrator(args.mode)
    from core import api_usage

    rows, by_type = [], defaultdict(Counter)
    t0 = time.time()
    for c in cases:
        res = orch.process_text(c["input"], is_final=True)
        out = res["corrected"] if res and res.get("has_error") else c["input"]
        inp, exp, got = norm(c["input"]), norm(c["expected"]), norm(out)
        if c["type"] == "정상":
            verdict = "정답" if got == inp else "오탐"
        elif got == exp:
            verdict = "정답"
        elif got == inp:
            verdict = "놓침"
        else:
            verdict = "틀린 교정"
        by_type[c["type"]][verdict] += 1
        rows.append({**c, "output": out, "verdict": verdict})
    elapsed = time.time() - t0

    total = Counter(r["verdict"] for r in rows)
    err_cases = [r for r in rows if r["type"] != "정상"]
    ok_err = sum(r["verdict"] == "정답" for r in err_cases)
    normal = [r for r in rows if r["type"] == "정상"]
    fp = sum(r["verdict"] == "오탐" for r in normal)

    print(f"\n=== 평가 결과: {args.mode} 모드 {args.tag} ===")
    print(f"오류 문장 정확히 교정: {ok_err}/{len(err_cases)} ({ok_err / len(err_cases):.0%})")
    print(f"정상 문장 오탐: {fp}/{len(normal)} ({fp / len(normal):.0%})")
    print(f"전체 판정: {dict(total)}")
    print("유형별:")
    for t, cnt in by_type.items():
        n = sum(cnt.values())
        print(f"  {t:6} {cnt.get('정답', 0)}/{n}  " + ", ".join(f"{k} {v}" for k, v in cnt.items() if k != "정답"))
    print(f"API 사용량: {api_usage.summary()} | 소요 {elapsed:.1f}초")

    if args.show_fail:
        print("\n틀린 항목:")
        for r in rows:
            if r["verdict"] != "정답":
                print(f"  [{r['verdict']}] {r['input']}  →  {r['output']}   (기대: {r['expected']})")

    # 말뭉치 문장이 들어간 결과는 공개 저장소에 올리지 않도록 data/corpus/ 아래에 저장
    out_dir = BASE / "data" / "corpus" / "eval" / "results" if IGNORE_PUNCT else BASE / "tests" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{args.mode}{'_' + args.tag if args.tag else ''}.json"
    summary = {"mode": args.mode, "tag": args.tag, "error_fixed": ok_err, "error_total": len(err_cases),
               "false_positive": fp, "normal_total": len(normal), "by_type": {k: dict(v) for k, v in by_type.items()},
               "api_usage": api_usage.snapshot(), "seconds": round(elapsed, 1), "rows": rows}
    (out_dir / name).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {(out_dir / name).relative_to(BASE)}")


if __name__ == "__main__":
    main()
