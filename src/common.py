"""공통 유틸: 경로, 도표 로딩, 색인용 텍스트, 한국어 전처리."""
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CHARTS_PATH = DATA / "charts.jsonl"
TESTSET_PATH = DATA / "testset.csv"
RESULTS = ROOT / "results"
CACHE = ROOT / ".cache"

# Windows 콘솔에서 한글 출력 깨짐 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_charts(path: Path = CHARTS_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def chart_text(c: dict, mode: str = "base") -> str:
    """검색 색인에 넣을 도표 텍스트. 수정요소·법규는 노이즈가 커서 제외.
    mode
      base     : 분류 + 그룹 제목 + 제목 + 사고상황 + 역할
      short    : 제목 + 역할 + 사고상황 (그룹 제목 제외)
      enriched : base + 활용시 참고사항 (적용 범위에 일상 상황 예시가 많음)
    """
    roles = c.get("roles") or {}
    role_txt = " ".join(f"{k} {v}" for k, v in roles.items())
    if mode == "short":
        parts = [c.get("title", ""), role_txt, c.get("situation", "")]
    else:
        parts = [c.get("category", ""), c.get("group", ""), c.get("title", ""), c.get("situation", ""), role_txt]
        if mode == "enriched":
            parts.append(c.get("applicable", "")[:600])
    text = " ".join(p for p in parts if p).replace("⊙", " ")
    return re.sub(r"\s+", " ", text).strip()


def norm_chart_no(s: str) -> str:
    """'차 43-2', '차43－2' 같은 표기를 '차43-2'로 통일."""
    s = re.sub(r"\s+", "", str(s or ""))
    return s.replace("－", "-").replace("–", "-")


# ---------- 한국어 전처리 (kiwipiepy) ----------
@lru_cache(maxsize=1)
def kiwi():
    from kiwipiepy import Kiwi

    return Kiwi()


def fix_spacing(text: str) -> str:
    """띄어쓰기 교정. 원문 공백은 유지하고 붙어있는 곳만 띄움(reset_whitespace=False)."""
    return kiwi().space(text, reset_whitespace=False)


# 검색에 의미 있는 품사: 일반/고유명사, 동사·형용사 어근, 어근, 외래어, 숫자
_KEEP_TAGS = ("NNG", "NNP", "VV", "VA", "XR", "SL", "SN", "NR")


def tokenize(text: str) -> list[str]:
    """BM25용 형태소 토큰. 용언은 기본형(+다)으로 맞춰 '박았어요'·'박은' → '박다'."""
    toks = []
    for t in kiwi().tokenize(text):
        if t.tag.startswith(_KEEP_TAGS):
            # kiwi는 불규칙 용언을 'VV-I' 등으로 태깅하므로 startswith로 판별
            toks.append(t.form + "다" if t.tag.startswith(("VV", "VA")) else t.form)
    return toks


def tokenize_ws(text: str) -> list[str]:
    """어절(공백) 단위 토큰 — 포털처럼 띄어쓰기에 민감한 키워드 매칭 근사용.
    조사 차이를 조금 흡수하도록 문장부호만 제거."""
    return [w for w in re.split(r"\s+", re.sub(r"[^\w\s-]", " ", text)) if w]
