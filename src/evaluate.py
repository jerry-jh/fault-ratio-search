"""testset.csv로 방식별·변형별 Top-1 / Top-3 정확도 계산.

정답(chart_no)이 여러 개 허용될 때는 '차41-1|차41-2'처럼 | 로 구분.
portal_rank: 포털 결과 Top-5 안의 정답 순위(1~5), 없으면 0, 아직 미입력이면 빈칸.

출력:
  results/eval.md          방식×변형 정확도 표 (README에 붙여넣기용)
  results/per_query.csv    질의별 순위 (실패 분석용)

사용:
  python src/evaluate.py                 # ko-sroberta
  python src/evaluate.py --model bge-m3
"""
from __future__ import annotations

import argparse

import pandas as pd

from common import RESULTS, TESTSET_PATH, load_charts, norm_chart_no
from retriever import BM25Retriever, EmbedRetriever, Searcher
from common import tokenize, tokenize_ws

VARIANTS = ["standard", "colloquial", "nospace", "missing"]


def gold_set(s: str) -> set[str]:
    return {norm_chart_no(x) for x in str(s).split("|") if x.strip()}


def rank_of(results: list[tuple[dict, float]], gold: set[str]) -> int:
    for r, (c, _) in enumerate(results, 1):
        if norm_chart_no(c["chart_no"]) in gold:
            return r
    return 0


def build_configs(charts, model: str):
    bm25 = BM25Retriever(charts, tokenize)
    bm25_ws = BM25Retriever(charts, tokenize_ws)
    emb = EmbedRetriever(charts, model)
    shared = dict(_bm25=bm25, _bm25_ws=bm25_ws, _embed=emb, embed_model=model)
    cfg = {}
    for m in ["bm25_ws", "bm25", "embed", "hybrid"]:
        cfg[m] = Searcher(charts, m, spacing=False, **shared)
        cfg[m + "+spacing"] = Searcher(charts, m, spacing=True, **shared)
    return cfg


def summarize(df: pd.DataFrame, methods: list[str]) -> pd.DataFrame:
    rows = []
    for m in methods:
        r = df[f"rank_{m}"]
        valid = r.notna()
        row = {"method": m, "n": int(valid.sum())}
        for v in ["all"] + VARIANTS:
            mask = valid & ((df.variant == v) if v != "all" else True)
            rr = r[mask]
            if len(rr) == 0:
                row[f"{v}@1"] = row[f"{v}@3"] = None
                continue
            row[f"{v}@1"] = round(100 * (rr == 1).mean(), 1)
            row[f"{v}@3"] = round(100 * ((rr >= 1) & (rr <= 3)).mean(), 1)
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sroberta", help="sroberta | bge-m3 | HF 모델명")
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()

    charts = load_charts()
    df = pd.read_csv(TESTSET_PATH, dtype=str).fillna("")
    known = {norm_chart_no(c["chart_no"]) for c in charts}
    missing_gold = sorted({g for s in df.chart_no for g in gold_set(s)} - known)
    if missing_gold:
        print(f"[경고] charts.jsonl에 없는 정답 도표: {missing_gold}")

    methods = ["portal"]
    # '(결과없음)' = 포털이 결과를 하나도 반환하지 않음 → portal_rank 0, 오답으로 집계
    df["rank_portal"] = pd.to_numeric(df.portal_rank.replace("", None), errors="coerce")
    df["top1_portal"] = df.portal_top1
    no_result = df[df.portal_top1 == "(결과없음)"]

    for name, s in build_configs(charts, a.model).items():
        ranks, top1 = [], []
        for text, gold in zip(df.text, df.chart_no):
            res = s.search(text, a.k)
            ranks.append(rank_of(res, gold_set(gold)))
            top1.append(res[0][0]["chart_no"])
        df[f"rank_{name}"] = ranks
        df[f"top1_{name}"] = top1
        methods.append(name)

    table = summarize(df, methods)
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / "per_query.csv", index=False, encoding="utf-8-sig")
    md = f"### 정확도 (%) — embedding={a.model}, Top-{a.k} 검색\n\n" + table.to_markdown(index=False)
    if len(no_result):
        md += (f"\n\n포털 '결과없음'(0건 반환): {len(no_result)}건 — "
               + ", ".join(f"{r.id}" for r in no_result.itertuples()) + " (오답으로 집계)")
    (RESULTS / "eval.md").write_text(md + "\n", encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
