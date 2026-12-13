"""되묻기(규칙 기반): Top-K 후보를 가장 잘 가르는 질문 1개를 고른다.

흐름
  1) 질의 Top-K 후보 각각에서 속성값(신호/장소/상대 대상/상대 방향)을 키워드로 추출
  2) 질의에 이미 드러난 속성은 제외
  3) 남은 속성 중 후보 분포의 엔트로피가 가장 큰 것 = '가장 많이 가르는 질문'
  4) 답을 받으면 일치 후보 → 미상 후보 → 불일치 후보 순으로 재정렬

평가(python src/clarify.py): 정답 도표의 속성값을 '사용자 답변'으로 시뮬레이션해
되묻기 1회 전후 Top-1/Top-3를 비교한다.
"""
from __future__ import annotations

import argparse
import math
import re
from collections import Counter

import pandas as pd

from common import RESULTS, TESTSET_PATH, chart_text, load_charts, norm_chart_no

# 속성: (질문, 도표 텍스트 패턴 {값: regex}, 질의 패턴 {값: regex})
# dict 순서 = 우선순위 (먼저 매칭되는 값 채택)
ATTRS = {
    "signal": (
        "사고 장소에 신호등이 있었나요?",
        {"없음": r"교통정리가\s*(이루어지지|행하여지지)\s*않|신호기가?\s*(없|설치되지)",
         "있음": r"신호기에\s*의해|신호기가?\s*설치된|(녹색|적색|황색|녹색화살표)\s*신호"},
        {"없음": r"신호등?\s*(이|은|도)?\s*없|신호\s*없|비보호",
         "있음": r"신호|파란\s*불|초록\s*불|빨간\s*불|노란\s*불"},
    ),
    "place": (
        "사고가 난 장소는 어디인가요? (교차로 / 주차장 / 고속도로 / 일반 도로)",
        {"주차장": r"주차장|도로\s*외의?\s*곳|도로가\s*아닌",
         "고속도로": r"고속도로|자동차\s*전용\s*도로",
         "교차로": r"교차로"},
        {"주차장": r"주차장|아파트\s*단지|단지\s*내",
         "고속도로": r"고속도로|자동차\s*전용|톨게이트",
         "교차로": r"교차로|사거리|삼거리|네거리|오거리"},
    ),
    "counterpart": (
        "상대방은 무엇이었나요? (자동차 / 오토바이 / 자전거 / 보행자)",
        {"보행자": r"보행자", "이륜차": r"이륜차|오토바이", "자전거": r"자전거", "자동차": r"차대차|자동차"},
        {"보행자": r"보행자|사람|행인|아이|어린이", "이륜차": r"오토바이|이륜|스쿠터|배달\s*바이크",
         "자전거": r"자전거", "자동차": r"차\s*(가|랑|와|하고)|차량|택시|버스|트럭"},
    ),
    "direction": (
        "상대방은 어느 쪽에서 왔나요? (맞은편 / 옆(측면) 도로 / 같은 방향)",
        {"맞은편": r"맞은편|대향", "측면": r"측면|좌측\s*도로|우측\s*도로|직각",
         "같은방향": r"동일\s*방향|같은\s*방향|선행|후행|추돌"},
        {"맞은편": r"맞은편|반대편|반대\s*차선|마주\s*오", "측면": r"옆\s*길|측면|오른쪽\s*에서|왼쪽\s*에서|골목",
         "같은방향": r"뒤\s*차|뒤에서|앞\s*차|같은\s*방향|옆\s*차선|끼어"},
    ),
}


def _match(text: str, patterns: dict[str, str]) -> str | None:
    for val, pat in patterns.items():
        if re.search(pat, text):
            return val
    return None


def chart_attr(c: dict, attr: str) -> str | None:
    text = c.get("category", "") + " " + chart_text(c) + " " + c.get("applicable", "")
    return _match(text, ATTRS[attr][1])


def query_attr(q: str, attr: str) -> str | None:
    return _match(q, ATTRS[attr][2])


def _entropy(vals: list[str]) -> float:
    cnt = Counter(vals)
    n = sum(cnt.values())
    return -sum(v / n * math.log2(v / n) for v in cnt.values())


def choose_question(query: str, candidates: list[dict]) -> tuple[str, str, dict] | None:
    """반환: (속성, 질문문장, {후보 chart_no: 값}) 또는 None(되물을 필요 없음)."""
    best, best_h = None, 0.0
    for attr, (question, _, _) in ATTRS.items():
        if query_attr(query, attr):
            continue  # 이미 말한 정보는 묻지 않음
        vals = {c["chart_no"]: chart_attr(c, attr) for c in candidates}
        known = [v for v in vals.values() if v]
        if len(set(known)) < 2:
            continue  # 후보를 가르지 못하는 질문
        # 값을 알 수 있는 후보 비율로 가중 (미상이 많으면 덜 유용)
        h = _entropy(known) * len(known) / len(candidates)
        if h > best_h:
            best, best_h = (attr, question, vals), h
    return best


def apply_answer(candidates: list[dict], attr: str, answer: str | None) -> list[dict]:
    if not answer:
        return candidates
    vals = [chart_attr(c, attr) for c in candidates]
    order = sorted(range(len(candidates)), key=lambda i: (0 if vals[i] == answer else 1 if vals[i] is None else 2, i))
    return [candidates[i] for i in order]


# ---------------- 평가 ----------------
def main():
    from retriever import Searcher

    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="hybrid")
    ap.add_argument("--spacing", action="store_true")
    ap.add_argument("--model", default="sroberta")
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()

    charts = load_charts()
    by_no = {norm_chart_no(c["chart_no"]): c for c in charts}
    s = Searcher(charts, a.method, a.spacing, a.model)
    df = pd.read_csv(TESTSET_PATH, dtype=str).fillna("")

    rows = []
    for _, r in df.iterrows():
        golds = {norm_chart_no(x) for x in r.chart_no.split("|")}
        cands = [c for c, _ in s.search(r.text, a.k)]
        before = next((i for i, c in enumerate(cands, 1) if norm_chart_no(c["chart_no"]) in golds), 0)
        q = choose_question(r.text, cands)
        after, asked, ans = before, "", ""
        if q:
            attr, question, _ = q
            gold_chart = by_no.get(next(iter(golds)))
            ans = chart_attr(gold_chart, attr) if gold_chart else None  # 사용자가 정답대로 답했다고 가정
            new = apply_answer(cands, attr, ans)
            after = next((i for i, c in enumerate(new, 1) if norm_chart_no(c["chart_no"]) in golds), 0)
            asked = question
        rows.append(dict(id=r.id, variant=r.variant, asked=asked, answer=ans or "", before=before, after=after))

    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "clarify_per_query.csv", index=False, encoding="utf-8-sig")
    summ = []
    for v in ["all"] + sorted(out.variant.unique()):
        d = out if v == "all" else out[out.variant == v]
        summ.append(dict(variant=v, n=len(d), asked=int((d.asked != "").sum()),
                         before_at1=round(100 * (d.before == 1).mean(), 1),
                         after_at1=round(100 * (d.after == 1).mean(), 1),
                         before_at3=round(100 * d.before.between(1, 3).mean(), 1),
                         after_at3=round(100 * d.after.between(1, 3).mean(), 1)))
    md = f"### 되묻기 1회 전후 (%) — {a.method}{'+spacing' if a.spacing else ''}\n\n" + pd.DataFrame(summ).to_markdown(index=False)
    (RESULTS / "clarify.md").write_text(md + "\n", encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
