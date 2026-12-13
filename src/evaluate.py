"""README용 최종 평가표: 대표 설정만 이름 붙여 비교.

- testset.csv (개발 세트 40건, 포털 결과 포함)
- heldout.csv (사전 동결 후 새로 쓴 30건, 포털 결과 없음)

정답(chart_no)이 여러 개 허용될 때는 '차41-1|차41-2'처럼 | 로 구분.
portal_rank: 포털 Top-5 안의 정답 순위(1~5), 없으면 0. '(결과없음)'도 0 → 오답으로 집계.

출력: results/eval.md, results/per_query.csv, results/per_query_heldout.csv
사용: python src/evaluate.py [--model bge-m3]
"""
from __future__ import annotations

import argparse

import pandas as pd

from common import DATA, RESULTS, TESTSET_PATH, load_charts, norm_chart_no, tokenize, tokenize_ws
from retriever import BM25Retriever, EmbedRetriever, Searcher

VARIANTS = ["standard", "colloquial", "nospace", "missing"]
HELDOUT_PATH = DATA / "heldout.csv"


def gold_set(s: str) -> set[str]:
    return {norm_chart_no(x) for x in str(s).split("|") if x.strip()}


def rank_of(results: list[tuple[dict, float]], gold: set[str]) -> int:
    for r, (c, _) in enumerate(results, 1):
        if norm_chart_no(c["chart_no"]) in gold:
            return r
    return 0


def build_configs(charts, model: str) -> dict[str, Searcher]:
    bm25 = BM25Retriever(charts, tokenize)
    bm25_ws = BM25Retriever(charts, tokenize_ws)
    emb = EmbedRetriever(charts, model)
    return {
        "키워드-어절 (bm25_ws)": Searcher(charts, "bm25_ws", _bm25=bm25_ws),
        "키워드-형태소 (bm25)": Searcher(charts, "bm25", _bm25=bm25),
        f"임베딩 ({model})": Searcher(charts, "embed", embed_model=model, _embed=emb),
        "하이브리드": Searcher(charts, "hybrid", embed_model=model, _bm25=bm25, _embed=emb),
        "하이브리드+필터": Searcher(charts, "hybrid", embed_model=model, filt=True, _bm25=bm25, _embed=emb),
        "하이브리드+사전+필터 (최종)": Searcher(charts, "hybrid", embed_model=model, expand_q=True, filt=True,
                                        _bm25=bm25, _embed=emb),
    }


def evaluate(df: pd.DataFrame, configs: dict[str, Searcher], k: int) -> pd.DataFrame:
    for name, s in configs.items():
        ranks, top1 = [], []
        for text, gold in zip(df.text, df.chart_no):
            res = s.search(text, k)
            ranks.append(rank_of(res, gold_set(gold)))
            top1.append(res[0][0]["chart_no"])
        df[f"rank_{name}"] = ranks
        df[f"top1_{name}"] = top1
    return df


def summarize(df: pd.DataFrame, methods: list[str], groups: list[tuple[str, str]]) -> pd.DataFrame:
    rows = []
    for m in methods:
        r = pd.to_numeric(df[f"rank_{m}"], errors="coerce")
        row = {"method": m, "전체": f"{100 * (r == 1).mean():.1f} / {100 * r.between(1, 3).mean():.1f}"}
        for col, v in groups:
            rr = r[df[col] == v]
            row[v] = f"{100 * (rr == 1).mean():.0f} / {100 * rr.between(1, 3).mean():.0f}" if len(rr) else ""
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sroberta", help="sroberta | bge-m3 | HF 모델명")
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()

    charts = load_charts()
    configs = build_configs(charts, a.model)
    names = list(configs)
    RESULTS.mkdir(exist_ok=True)

    # 개발 세트 (포털 포함)
    dev = pd.read_csv(TESTSET_PATH, dtype=str).fillna("")
    dev["rank_포털"] = pd.to_numeric(dev.portal_rank.replace("", None), errors="coerce")
    dev["top1_포털"] = dev.portal_top1
    dev = evaluate(dev, configs, a.k)
    dev.to_csv(RESULTS / "per_query.csv", index=False, encoding="utf-8-sig")
    t_dev = summarize(dev, ["포털"] + names, [("variant", v) for v in VARIANTS])
    no_result = dev[dev.portal_top1 == "(결과없음)"].id.tolist()

    # held-out (포털 미측정)
    ho = pd.read_csv(HELDOUT_PATH, dtype=str).fillna("")
    ho = evaluate(ho, configs, a.k)
    ho_methods = names
    if "portal_rank" in ho and (ho.portal_rank != "").any():  # 포털 결과를 입력했으면 포털 줄 추가
        ho["rank_포털"] = pd.to_numeric(ho.portal_rank.replace("", None), errors="coerce")
        ho_methods = ["포털"] + names
    ho.to_csv(RESULTS / "per_query_heldout.csv", index=False, encoding="utf-8-sig")
    t_ho = summarize(ho, ho_methods, [("seen", "seen"), ("seen", "unseen")] +
                     [("variant", v) for v in ("standard", "colloquial", "nospace")])

    md = (f"### 개발 세트 (testset.csv, 40건) — Top-1 / Top-3 (%), embedding={a.model}\n\n"
          + t_dev.to_markdown(index=False)
          + (f"\n\n포털 '결과없음'(0건 반환) {len(no_result)}건: {', '.join(no_result)} — 오답으로 집계" if no_result else "")
          + f"\n\n### Held-out (heldout.csv, 30건; seen=기존 10개 유형 13건, unseen=신규 유형 17건)\n\n"
          + t_ho.to_markdown(index=False) + "\n")
    (RESULTS / f"eval{'' if a.model == 'sroberta' else '_' + a.model}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
