"""역할 매핑: 사용자가 도표의 A/B 중 누구인지 추정해
"당신은 B 차량(선행 진로 변경), 기본과실 70%"처럼 보여준다.

규칙 (LLM 없이)
1) 문장을 절 단위로 나누고, '상대' 표지(뒤차, 옆차, 맞은편 차, ~던 차가 …)가 있는 절은 상대,
   나머지는 나의 행동으로 본다.
2) 각 절에서 행동 키워드(직진/좌회전/우회전/진로변경/정차/출차/추돌/합류/후진/유턴…)를 뽑는다.
3) 도표 역할 설명(roles.A/B + 제목)에 그 행동이 들어 있는 쪽과 매칭한다.
   - 내 행동이 맞는 역할이 하나면 그 역할
   - 아니면 상대 행동이 맞는 역할의 반대편
   - 둘 다 실패하면 None (UI에서 "A/B 중 어느 쪽인가요?"를 되묻는다)

평가: python src/role.py  → 테스트셋 user_role 대비 정확도 (정답 도표 기준)
"""
from __future__ import annotations

import re

import pandas as pd

from common import DATA, TESTSET_PATH, load_charts, norm_chart_no

# 행동 → (사용자 문장 패턴, 도표 역할 패턴)
ACTIONS: dict[str, tuple[str, str]] = {
    "진로변경": (r"끼어들|진로\s*변경|차선\s*(을\s*)?(바꾸|변경)|차로\s*(를\s*)?(바꾸|변경)|들어오|들어와|밀고\s*들어", r"진로\s*변경|차로\s*변경|끼어들"),
    "합류": (r"합류|들어오던|들어가", r"합류"),
    "본선": (r"본선|차로가\s*줄|차선이\s*(하나\s*)?없어", r"본선"),
    "좌회전": (r"좌회전|왼쪽으로\s*(꺾|돌)", r"좌회전|좌\(우\)회전"),
    "우회전": (r"우회전|오른쪽으로\s*(꺾|돌)|우측으로\s*회전", r"우회전|좌\(우\)회전"),
    "출차": (r"빠지|빠져|출차|나오|나와", r"출차|진입|도로가\s*아닌"),
    "통로주행": (r"통로|지나가|지나가는데", r"통로"),
    "추돌": (r"들이받았|들이박|박았|추돌했|받았", r"추돌|뒤차"),
    "정차": (r"멈춰|멈췄|정차|세워|서\s*있|신호\s*대기|주차해", r"정차|주·정차|주정차|앞차|선행\)?\s*직진|피추돌"),
    "후행직진": (r"뒤에서\s*(오|직진)|뒤차", r"후행"),
    "직진": (r"직진|쭉\s*(가|오)|달리|가고\s*있|가는데|주행", r"직진|주행|본선"),
}

# 상대를 가리키는 절 표지
OTHER = re.compile(r"(뒤\s*차|앞\s*차|옆\s*차|상대|맞은편|반대편|그\s*차|트럭|버스|택시|SUV|승용차|오토바이"
                   r"|(던|는|된|한|온|있던|오던)\s*(차|차량)\s*(가|이|와|랑|과))")
# '~하던 중', '~하던 중에'도 절 경계 (예: 직진하던 중 / 오른쪽에서 좌회전하며 진입한 차량과)
CLAUSE_SPLIT = re.compile(r"(?:는데|다가|면서|하며|해서|어서|아서|고서|길래|던\s*중에?|는\s*중에?|,|\.)\s*")


def clauses(text: str) -> list[tuple[str, bool]]:
    """[(절, 상대 절 여부)]."""
    out = []
    for c in CLAUSE_SPLIT.split(text):
        c = c.strip()
        if c:
            out.append((c, bool(OTHER.search(c))))
    return out


def actions_in(text: str) -> list[str]:
    """절 안의 행동을 문장에 나온 순서대로."""
    found = [(m.start(), a) for a, (upat, _) in ACTIONS.items() if (m := re.search(upat, text))]
    return [a for _, a in sorted(found)]


def role_matches(chart: dict, action: str) -> set[str]:
    rpat = ACTIONS[action][1]
    return {k for k, v in (chart.get("roles") or {}).items() if k in ("A", "B") and re.search(rpat, v)}


def infer_role(text: str, chart: dict) -> str | None:
    roles = chart.get("roles") or {}
    if not {"A", "B"} <= set(roles):
        return None
    mine, theirs = [], []
    for c, is_other in clauses(text):
        (theirs if is_other else mine).extend(actions_in(c))
    # 1) 내 행동이 한 역할에만 맞으면 그 역할 (구체적인 행동부터: ACTIONS 순서)
    for a in mine:
        m = role_matches(chart, a)
        if len(m) == 1:
            return m.pop()
    # 2) 상대 행동이 한 역할에만 맞으면 그 반대
    for a in theirs:
        m = role_matches(chart, a)
        if len(m) == 1:
            return "B" if m.pop() == "A" else "A"
    return None


def describe(text: str, chart: dict) -> str:
    """검색 결과 카드 문구."""
    r = infer_role(text, chart)
    roles, base = chart.get("roles") or {}, chart.get("base_fault") or {}
    head = f"[{chart['chart_no']}] {chart.get('title', '')}"
    if r is None:
        opts = " / ".join(f"{k}: {v}" for k, v in roles.items())
        return f"{head}\n  당신은 어느 쪽인가요? ({opts})  기본과실 " + " ".join(f"{k}{v}" for k, v in base.items())
    other = "B" if r == "A" else "A"
    return (f"{head}\n  당신은 {r} 차량({roles.get(r, '')}), 기본과실 {base.get(r, '?')}%"
            f"  · 상대 {other}({roles.get(other, '')}) {base.get(other, '?')}%")


def main():
    charts = {norm_chart_no(c["chart_no"]): c for c in load_charts()}
    rows = []
    for path in (TESTSET_PATH, DATA / "heldout.csv"):
        df = pd.read_csv(path, dtype=str).fillna("")
        for r in df.itertuples():
            c = charts.get(norm_chart_no(r.chart_no.split("|")[0]))
            pred = infer_role(r.text, c) if c else None
            rows.append(dict(set=path.stem, id=r.id, variant=r.variant, gold=r.user_role, pred=pred or "?",
                             ok=pred == r.user_role, text=r.text))
    out = pd.DataFrame(rows)
    print("역할 매핑 정확도 (정답 도표 기준; '?'=판단 보류 → 되묻기)")
    for s, d in out.groupby("set"):
        print(f"  {s:8s} 정답 {d.ok.mean() * 100:5.1f}%  보류 {(d.pred == '?').mean() * 100:5.1f}%  "
              f"오답 {((d.pred != '?') & ~d.ok).mean() * 100:5.1f}%  (n={len(d)})")
    wrong = out[(out.pred != "?") & ~out.ok]
    if len(wrong):
        print("\n오답:")
        for r in wrong.itertuples():
            print(f"  {r.id} gold={r.gold} pred={r.pred}  {r.text}")
    out.to_csv(DATA.parent / "results" / "role_eval.csv", index=False, encoding="utf-8-sig")
    print("\n예시:\n" + describe("교차로에서 좌회전하다가 맞은편에서 오던 직진 차랑 부딪혔어요", charts["차15-1"]))


if __name__ == "__main__":
    main()
