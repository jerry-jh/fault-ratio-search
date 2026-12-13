"""검색기 3종 (+ 포털 근사 베이스라인).

- bm25_ws    : 어절 단위 BM25 — 띄어쓰기에 민감한 '포털식 키워드 매칭' 근사
- bm25       : 형태소(kiwi) BM25
- embed      : 문장 임베딩 코사인 유사도 (ko-sroberta / bge-m3)
- hybrid     : bm25 + embed 점수 min-max 정규화 후 가중합
각 검색기에 spacing=True를 주면 질의에 띄어쓰기 교정을 먼저 적용한다.

사용 예:
    python src/retriever.py "신호대기로멈춰있었는데뒤차가박았어요" --method hybrid --spacing
"""
from __future__ import annotations

import argparse
import hashlib

import numpy as np

from common import CACHE, chart_text, fix_spacing, load_charts, tokenize, tokenize_ws

EMBED_MODELS = {
    "sroberta": "jhgan/ko-sroberta-multitask",
    "bge-m3": "BAAI/bge-m3",
}


def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = float(x.min()), float(x.max())
    return np.zeros_like(x) if hi - lo < 1e-9 else (x - lo) / (hi - lo)


class BM25Retriever:
    def __init__(self, charts: list[dict], tokenizer=tokenize):
        from rank_bm25 import BM25Okapi

        self.charts = charts
        self.tok = tokenizer
        self.bm25 = BM25Okapi([tokenizer(chart_text(c)) or ["_"] for c in charts])

    def scores(self, query: str) -> np.ndarray:
        return np.asarray(self.bm25.get_scores(self.tok(query)), dtype=float)


class EmbedRetriever:
    def __init__(self, charts: list[dict], model: str = "sroberta"):
        from sentence_transformers import SentenceTransformer

        self.charts = charts
        name = EMBED_MODELS.get(model, model)
        self.model = SentenceTransformer(name, device="cpu")
        texts = [chart_text(c) for c in charts]
        # 도표 임베딩은 캐시 (모델명 + 텍스트 해시)
        key = hashlib.md5((name + "\n".join(texts)).encode()).hexdigest()[:12]
        CACHE.mkdir(exist_ok=True)
        path = CACHE / f"emb_{model}_{key}.npy"
        if path.exists():
            self.doc_emb = np.load(path)
        else:
            self.doc_emb = self.model.encode(texts, normalize_embeddings=True, batch_size=16, show_progress_bar=True)
            np.save(path, self.doc_emb)

    def scores(self, query: str) -> np.ndarray:
        q = self.model.encode([query], normalize_embeddings=True)[0]
        return self.doc_emb @ q


class Searcher:
    """method: bm25_ws | bm25 | embed | hybrid"""

    def __init__(self, charts, method="hybrid", spacing=False, embed_model="sroberta", alpha=0.5,
                 _bm25=None, _bm25_ws=None, _embed=None):
        self.charts = charts
        self.method = method
        self.spacing = spacing
        self.alpha = alpha  # hybrid에서 임베딩 가중치
        if method == "bm25_ws":
            self.bm25 = _bm25_ws or BM25Retriever(charts, tokenize_ws)
        if method in ("bm25", "hybrid"):
            self.bm25 = _bm25 or BM25Retriever(charts, tokenize)
        if method in ("embed", "hybrid"):
            self.embed = _embed or EmbedRetriever(charts, embed_model)

    def scores(self, query: str) -> np.ndarray:
        if self.spacing:
            query = fix_spacing(query)
        if self.method in ("bm25_ws", "bm25"):
            return self.bm25.scores(query)
        if self.method == "embed":
            return self.embed.scores(query)
        return (1 - self.alpha) * _minmax(self.bm25.scores(query)) + self.alpha * _minmax(self.embed.scores(query))

    def search(self, query: str, k: int = 5) -> list[tuple[dict, float]]:
        s = self.scores(query)
        idx = np.argsort(-s)[:k]
        return [(self.charts[i], float(s[i])) for i in idx]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--method", default="hybrid", choices=["bm25_ws", "bm25", "embed", "hybrid"])
    ap.add_argument("--spacing", action="store_true")
    ap.add_argument("--model", default="sroberta")
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()
    s = Searcher(load_charts(), a.method, a.spacing, a.model)
    for rank, (c, sc) in enumerate(s.search(a.query, a.k), 1):
        print(f"{rank}. {c['chart_no']:<8} {sc:.3f}  {c.get('title', '')}")
