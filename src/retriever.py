"""도표 검색기.

method
- bm25_ws : 어절(공백) 단위 BM25 — 단순 키워드 매칭 하한선 (띄어쓰기에 민감)
- bm25    : 형태소(kiwi) BM25
- embed   : 문장 임베딩 코사인 유사도 (ko-sroberta / bge-m3)
- hybrid  : bm25 + embed 점수를 min-max 정규화 후 가중합 (alpha = 임베딩 비중)

옵션
- spacing : 질의 띄어쓰기 교정 (kiwi)
- expand  : 구어체 → 도표 용어 확장 (query_rules.expand)
- filt    : 상대 대상(차/보행자/자전거)에 맞는 도표만 후보로 (query_rules.counterpart)
- text    : 색인 텍스트 구성 (common.chart_text mode)

사용 예:
    python src/retriever.py "신호없는사거리에서 쭉 가는데 오른쪽 골목에서 좌회전하던 차랑 박았어요" --expand --filt
"""
from __future__ import annotations

import argparse
import hashlib

import numpy as np

from common import CACHE, chart_text, fix_spacing, load_charts, tokenize, tokenize_ws
from query_rules import counterpart, expand

EMBED_MODELS = {
    "sroberta": "jhgan/ko-sroberta-multitask",
    "bge-m3": "BAAI/bge-m3",
}


def _minmax(x: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    ref = x[mask] if mask is not None and mask.any() else x
    lo, hi = float(ref.min()), float(ref.max())
    return np.zeros_like(x) if hi - lo < 1e-9 else (x - lo) / (hi - lo)


class BM25Retriever:
    def __init__(self, charts: list[dict], tokenizer=tokenize, text: str = "base"):
        from rank_bm25 import BM25Okapi

        self.tok = tokenizer
        self.bm25 = BM25Okapi([tokenizer(chart_text(c, text)) or ["_"] for c in charts])

    def scores(self, query: str) -> np.ndarray:
        return np.asarray(self.bm25.get_scores(self.tok(query)), dtype=float)


_MODEL_CACHE: dict[str, object] = {}


class EmbedRetriever:
    def __init__(self, charts: list[dict], model: str = "sroberta", text: str = "base"):
        from sentence_transformers import SentenceTransformer

        name = EMBED_MODELS.get(model, model)
        if name not in _MODEL_CACHE:
            _MODEL_CACHE[name] = SentenceTransformer(name, device="cpu")
        self.model = _MODEL_CACHE[name]
        texts = [chart_text(c, text) for c in charts]
        key = hashlib.md5((name + "\n".join(texts)).encode()).hexdigest()[:12]
        CACHE.mkdir(exist_ok=True)
        path = CACHE / f"emb_{model.replace('/', '_')}_{key}.npy"
        if path.exists():
            self.doc_emb = np.load(path)
        else:
            self.doc_emb = self.model.encode(texts, normalize_embeddings=True, batch_size=8, show_progress_bar=False)
            np.save(path, self.doc_emb)
        self._qcache: dict[str, np.ndarray] = {}

    def scores(self, query: str) -> np.ndarray:
        if query not in self._qcache:
            self._qcache[query] = self.model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return self.doc_emb @ self._qcache[query]


class Searcher:
    def __init__(self, charts, method="hybrid", spacing=False, embed_model="sroberta", alpha=0.5,
                 expand_q=False, filt=False, text="base", _bm25=None, _embed=None):
        self.charts = charts
        self.method = method
        self.spacing, self.expand_q, self.filt = spacing, expand_q, filt
        self.alpha = alpha
        self.prefix = np.array([c["chart_no"][0] for c in charts])
        if method == "bm25_ws":
            self.bm25 = _bm25 or BM25Retriever(charts, tokenize_ws, text)
        if method in ("bm25", "hybrid"):
            self.bm25 = _bm25 or BM25Retriever(charts, tokenize, text)
        if method in ("embed", "hybrid"):
            self.embed = _embed or EmbedRetriever(charts, embed_model, text)

    def prepare(self, query: str) -> str:
        if self.spacing:
            query = fix_spacing(query)
        if self.expand_q:
            query = expand(query)
        return query

    def scores(self, query: str) -> np.ndarray:
        q = self.prepare(query)
        mask = self.prefix == counterpart(query) if self.filt else None
        if self.method in ("bm25_ws", "bm25"):
            s = self.bm25.scores(q)
        elif self.method == "embed":
            s = self.embed.scores(q)
        else:
            s = (1 - self.alpha) * _minmax(self.bm25.scores(q), mask) + self.alpha * _minmax(self.embed.scores(q), mask)
        if mask is not None and mask.any():
            s = np.where(mask, s, -1e9)
        return s

    def search(self, query: str, k: int = 5) -> list[tuple[dict, float]]:
        s = self.scores(query)
        idx = np.argsort(-s, kind="stable")[:k]
        return [(self.charts[i], float(s[i])) for i in idx]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--method", default="hybrid", choices=["bm25_ws", "bm25", "embed", "hybrid"])
    ap.add_argument("--spacing", action="store_true")
    ap.add_argument("--expand", action="store_true")
    ap.add_argument("--filt", action="store_true")
    ap.add_argument("--model", default="sroberta")
    ap.add_argument("--text", default="base")
    ap.add_argument("--alpha", type=float, default=0.5)
    ap.add_argument("-k", type=int, default=5)
    a = ap.parse_args()
    s = Searcher(load_charts(), a.method, a.spacing, a.model, a.alpha, a.expand, a.filt, a.text)
    print("질의:", s.prepare(a.query))
    for rank, (c, sc) in enumerate(s.search(a.query, a.k), 1):
        print(f"{rank}. {c['chart_no']:<8} {sc:.3f}  {c.get('title', '')}")
