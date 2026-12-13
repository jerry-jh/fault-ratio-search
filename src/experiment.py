"""검색 설정 그리드 실험 → results/grid.csv, results/grid.md

조합: 색인 텍스트 × 임베딩 모델 × 방식 × 질의 확장 × 대상 필터 × (hybrid) alpha
※ 40건 테스트셋 위에서 고르는 것이므로 최적 조합의 수치는 낙관적이다(과적합 위험).

사용: python src/experiment.py --models sroberta bge-m3
"""
from __future__ import annotations

import argparse
import itertools

import pandas as pd

from common import RESULTS, TESTSET_PATH, load_charts, tokenize
from evaluate import VARIANTS, gold_set, rank_of
from retriever import BM25Retriever, EmbedRetriever, Searcher


def run(searcher: Searcher, df: pd.DataFrame, k: int = 5) -> list[int]:
    return [rank_of(searcher.search(t, k), gold_set(g)) for t, g in zip(df.text, df.chart_no)]


def score_row(ranks: list[int], variants: pd.Series) -> dict:
    r = pd.Series(ranks, index=variants.index)
    row = {"all@1": 100 * (r == 1).mean(), "all@3": 100 * r.between(1, 3).mean()}
    for v in VARIANTS:
        rv = r[variants == v]
        row[f"{v}@1"] = 100 * (rv == 1).mean()
        row[f"{v}@3"] = 100 * rv.between(1, 3).mean()
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["sroberta"])
    ap.add_argument("--texts", nargs="+", default=["base", "short", "enriched"])
    a = ap.parse_args()

    charts = load_charts()
    df = pd.read_csv(TESTSET_PATH, dtype=str).fillna("")
    rows = []
    for text in a.texts:
        bm25 = BM25Retriever(charts, tokenize, text)
        for ex, filt in itertools.product([False, True], [False, True]):
            s = Searcher(charts, "bm25", expand_q=ex, filt=filt, text=text, _bm25=bm25)
            rows.append(dict(text=text, model="-", method="bm25", expand=ex, filt=filt, alpha=None,
                             **score_row(run(s, df), df.variant)))
        for model in a.models:
            emb = EmbedRetriever(charts, model, text)
            for ex, filt in itertools.product([False, True], [False, True]):
                s = Searcher(charts, "embed", embed_model=model, expand_q=ex, filt=filt, text=text, _embed=emb)
                rows.append(dict(text=text, model=model, method="embed", expand=ex, filt=filt, alpha=None,
                                 **score_row(run(s, df), df.variant)))
                for alpha in (0.3, 0.5, 0.7):
                    s = Searcher(charts, "hybrid", embed_model=model, alpha=alpha, expand_q=ex, filt=filt,
                                 text=text, _bm25=bm25, _embed=emb)
                    rows.append(dict(text=text, model=model, method="hybrid", expand=ex, filt=filt, alpha=alpha,
                                     **score_row(run(s, df), df.variant)))
            print(f"done: text={text} model={model}", flush=True)

    out = pd.DataFrame(rows).round(1).sort_values(["all@1", "all@3"], ascending=False)
    RESULTS.mkdir(exist_ok=True)
    out.to_csv(RESULTS / "grid.csv", index=False, encoding="utf-8-sig")
    (RESULTS / "grid.md").write_text(out.head(25).to_markdown(index=False) + "\n", encoding="utf-8")
    print(out.head(25).to_markdown(index=False))


if __name__ == "__main__":
    main()
