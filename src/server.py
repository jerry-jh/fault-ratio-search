"""검색 엔진 서버 (내부용). Spring Boot API가 이 서버를 호출한다.

동결된 최종 설정(config/final.json)을 그대로 쓴다. 상태를 갖지 않는다:
같은 문장 + 같은 답이면 항상 같은 결과가 나오므로, 세션은 Spring 쪽이 관리한다.

    .venv/Scripts/python -m uvicorn server:app --app-dir src --port 8001
"""
from __future__ import annotations

import json

from fastapi import FastAPI
from pydantic import BaseModel, Field

from clarify import ATTRS, apply_answer, chart_attr, choose_question
from common import ROOT, load_charts
from retriever import Searcher
from role import infer_role

CFG = json.loads((ROOT / "config" / "final.json").read_text(encoding="utf-8"))
CHARTS = load_charts()
SEARCHER = Searcher(CHARTS, method=CFG["method"], spacing=CFG["spacing"], embed_model=CFG["embed_model"],
                    alpha=CFG["alpha"], expand_q=CFG["expand_q"], filt=CFG["filt"], text=CFG["text"])
SEARCHER.search("워밍업", 1)  # 임베딩 모델을 미리 올려 첫 요청 지연을 없앤다

app = FastAPI(title="fault-ratio search engine", version="1.0")


class SearchIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    answers: dict[str, str | None] = Field(default_factory=dict, description="되묻기 답 {속성: 값}. 값 null = 모름")
    k: int = Field(default=CFG["k"], ge=1, le=10)


class Hit(BaseModel):
    chart_no: str
    score: float
    role: str | None  # 사용자가 A/B 중 어느 쪽인지 (판단 보류면 null)


class Question(BaseModel):
    attr: str
    text: str
    options: list[str]  # 후보를 실제로 가르는 값만


class SearchOut(BaseModel):
    hits: list[Hit]
    question: Question | None
    config: dict


@app.get("/health")
def health():
    return {"status": "ok", "charts": len(CHARTS)}


@app.post("/search", response_model=SearchOut)
def search(q: SearchIn) -> SearchOut:
    pool = SEARCHER.search(q.text, CFG["clarify_pool"])
    score = {c["chart_no"]: s for c, s in pool}
    cands = [c for c, _ in pool]

    question = None
    if q.answers:
        # 평가와 같은 방식: 답에 맞는 후보를 위로 재정렬 (재검색은 하지 않음)
        for attr, val in q.answers.items():
            if attr in ATTRS:
                cands = apply_answer(cands, attr, val)
    else:
        # 질문은 1회만 (README 3.5에서 평가한 방식 그대로)
        chosen = choose_question(q.text, cands)
        if chosen:
            attr, text, vals = chosen
            order = list(ATTRS[attr][1])  # 도표 패턴에 정의된 값 순서
            present = {v for v in vals.values() if v}
            question = Question(attr=attr, text=text.split(" (")[0],
                                options=[v for v in order if v in present] + sorted(present - set(order)))

    hits = [Hit(chart_no=c["chart_no"], score=round(score[c["chart_no"]], 4), role=infer_role(q.text, c))
            for c in cands[: q.k]]
    return SearchOut(hits=hits, question=question,
                     config={k: v for k, v in CFG.items() if not k.startswith("_")})


@app.get("/charts/{chart_no}/attrs")
def attrs(chart_no: str):
    """디버깅용: 되묻기에 쓰는 도표 속성값."""
    c = next((c for c in CHARTS if c["chart_no"] == chart_no), None)
    return {a: chart_attr(c, a) for a in ATTRS} if c else {}
