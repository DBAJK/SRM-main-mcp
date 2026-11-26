"""LLM 판단 한 번(=한 스텝)에 시간이 어디서 드는지 — emergency 10스텝 · seed 0~4 · proposed_p08.

    python results/emergency-10step-p08/llm_timing.py

입력은 같은 폴더의 runs/ (실행 기록 원본). 교수님 시뮬레이터 통합 설계에서 "LLM 은 1초 루프에 넣을 수 없다"
(판단을 두 시간 척도로 나눈다)의 근거로 쓴 수치를 다시 계산한다. 설명은 claude/team/handover-sim-merge.md §8.

값의 정의 — 스텝마다 채택된 시도(attempt)만 본다.
- 스텝 시간        steps.jsonl 의 elapsed (CLI 를 띄워 답을 받을 때까지)
- LLM 왕복         steps.jsonl 의 turns
- 도구 호출 · 실행  calls.jsonl 의 행 수 · elapsed 합
- 호출 구간        그 스텝의 첫 도구 호출 ts 부터 마지막 도구 호출 ts 까지
- 시작·마무리      스텝 시간 − 호출 구간 (CLI 기동 · 첫 응답 · 마지막 답 작성)
"""
import json
import statistics as st
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RUNS = Path(__file__).resolve().parent / "runs"
SEEDS = [0, 1, 2, 3, 4]


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def main():
    elapsed, turns, ncalls, tool_time, span = [], [], [], [], []
    tools = Counter()
    rating_after_step = rating_total = 0
    agree = total = 0
    id_rows = all_rows = 0

    for seed in SEEDS:
        run_id = f"proposed_p08-emergency-s{seed}"
        base = RUNS / run_id / "orchestrator"
        steps = load(base / "steps.jsonl")
        calls = load(base / "calls.jsonl")

        for c in calls:                       # 실행 ID 가 LLM 에게 돌아간 행 (설계 검토 11번)
            all_rows += 1
            id_rows += run_id in json.dumps(c.get("result"), ensure_ascii=False)

        for s in steps:
            cs = [c for c in calls if c["step"] == s["step"] and c["attempt"] == s["attempt"]]
            cs.sort(key=lambda c: c["seq"])
            elapsed.append(s["elapsed"])
            turns.append(s["turns"])
            ncalls.append(len(cs))
            tool_time.append(sum(c.get("elapsed") or 0.0 for c in cs))
            span.append(cs[-1]["ts"] - cs[0]["ts"])
            tools.update(c["tool"] for c in cs)

            order = [c["tool"] for c in cs]
            if "update_rating" in order:
                rating_total += 1
                rating_after_step += "step" in order and order.index("update_rating") > order.index("step")

            est = next((c["result"] for c in cs if c["tool"] == "estimate_situation" and c.get("ok")), None)
            if est:
                scores = next((v for v in est.values() if isinstance(v, dict) and "emergency" in v), None)
                if scores:
                    total += 1
                    agree += max(scores, key=scores.get) == s["answer"]["situation"]

    n = len(elapsed)
    edge = [e - sp for e, sp in zip(elapsed, span)]
    print(f"스텝 {n}개 (seed {SEEDS[0]}~{SEEDS[-1]})")
    print(f"스텝 시간        평균 {st.mean(elapsed):6.2f}초  (최소 {min(elapsed):.2f} · 최대 {max(elapsed):.2f})")
    print(f"LLM 왕복         평균 {st.mean(turns):6.2f}번  → 왕복 한 번에 약 {st.mean(elapsed) / st.mean(turns):.2f}초")
    print(f"도구 호출        평균 {st.mean(ncalls):6.2f}번")
    print(f"도구 실행        평균 {st.mean(tool_time):6.2f}초")
    print(f"호출 구간        평균 {st.mean(span):6.2f}초  (첫 도구 호출 ~ 마지막 도구 호출)")
    print(f"시작·마무리      평균 {st.mean(edge):6.2f}초")
    print()
    print("도구별 호출 수   " + " · ".join(f"{t} {k}" for t, k in tools.most_common()))
    print(f"update_rating 이 step 뒤에 온 스텝   {rating_after_step}/{rating_total}")
    print(f"LLM 이 고른 상황 = estimate_situation 최댓값   {agree}/{total}")
    print(f"실행 ID 가 도구 결과로 LLM 에 돌아간 행   {id_rows}/{all_rows}  (record_decision · record_escalation 의 반환값)")


if __name__ == "__main__":
    main()
