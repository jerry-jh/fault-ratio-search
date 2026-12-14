"""동결된 최종 설정(config/final.json)으로 임의의 평가 CSV를 한 번 평가한다.

- 검색 Top-1/Top-3 (포털 결과 칸이 채워져 있으면 포털과 비교 + 부호 검정)
- 되묻기 1회 전후
- 역할 매핑

사용: python src/eval_final.py data/test2.csv
출력: results/final_<파일명>.md, results/final_<파일명>.csv
"""
from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

import pandas as pd

from clarify import evaluate_set
from common import RESULTS, ROOT, load_charts, norm_chart_no
from evaluate import gold_set, rank_of
from retriever import Searcher
from role import infer_role

CONFIG = json.loads((ROOT / "config" / "final.json").read_text(encoding="utf-8"))


def sign_p(b: int, c: int) -> float:
    """양측 정확 부호 검정 (짝지은 비교에서 한쪽만 맞힌 건수 b, c)."""
    n, k = b + c, min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def pct(s: pd.Series) -> str:
    return f"{100 * s.mean():.1f}"


def main():
    path = Path(sys.argv[1])
    charts = load_charts()
    by_no = {norm_chart_no(c["chart_no"]): c for c in charts}
    s = Searcher(charts, CONFIG["method"], CONFIG["spacing"], CONFIG["embed_model"], CONFIG["alpha"],
                 CONFIG["expand_q"], CONFIG["filt"], CONFIG["text"])
    df = pd.read_csv(path, dtype=str).fillna("")

    res = [s.search(t, CONFIG["k"]) for t in df.text]
    df["rank_final"] = [rank_of(r, gold_set(g)) for r, g in zip(res, df.chart_no)]
    df["top1_final"] = [r[0][0]["chart_no"] for r in res]
    df["role_pred"] = [infer_role(t, by_no.get(norm_chart_no(g.split("|")[0]), {})) or "?"
                       for t, g in zip(df.text, df.chart_no)]

    has_portal = "portal_rank" in df and (df.portal_rank != "").all()
    lines = [f"### 최종 설정 평가 — {path.name} ({len(df)}건)\n", f"설정: `{json.dumps(CONFIG, ensure_ascii=False)}`\n"]
    rows = []
    groups = [("전체", df.index == df.index)] + [(f"{c}={v}", df[c] == v) for c in ("seen", "variant") if c in df
                                                  for v in sorted(df[c].unique())]
    for name, m in groups:
        r = df.rank_final[m]
        row = {"구분": name, "n": int(m.sum()), "최종 Top-1": pct(r == 1), "최종 Top-3": pct(r.between(1, 3))}
        if has_portal:
            pr = pd.to_numeric(df.portal_rank[m])
            row["포털 Top-1"], row["포털 Top-3"] = pct(pr == 1), pct(pr.between(1, 3))
        rows.append(row)
    lines.append(pd.DataFrame(rows).to_markdown(index=False))

    if has_portal:
        pr = pd.to_numeric(df.portal_rank)
        for k in (1, 3):
            mine, port = df.rank_final.between(1, k), pr.between(1, k)
            b, c = int((mine & ~port).sum()), int((~mine & port).sum())
            lines.append(f"\nTop-{k} 짝 비교: 최종만 정답 {b}건, 포털만 정답 {c}건, 부호 검정 p = {sign_p(b, c):.3f}")
    else:
        lines.append("\n(포털 결과 미입력 — portal_rank 칸을 모두 채우면 포털 비교가 추가됨)")

    cl = evaluate_set(s, df, by_no, CONFIG["clarify_pool"])
    lines.append(f"\n되묻기 1회 (후보 {CONFIG['clarify_pool']}개): 질문 {int((cl.asked != '').sum())}/{len(cl)}건, "
                 f"Top-1 {pct(cl.before == 1)} → {pct(cl.after == 1)}, "
                 f"Top-3 {pct(cl.before.between(1, 3))} → {pct(cl.after.between(1, 3))}")
    if "user_role" in df:
        ok = df.role_pred == df.user_role
        lines.append(f"\n역할 매핑: 맞힘 {pct(ok)}%, 보류 {pct(df.role_pred == '?')}%, "
                     f"틀림 {pct((df.role_pred != '?') & ~ok)}%")

    md = "\n".join(lines) + "\n"
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"final_{path.stem}.md").write_text(md, encoding="utf-8")
    df.to_csv(RESULTS / f"final_{path.stem}.csv", index=False, encoding="utf-8-sig")
    print(md)


if __name__ == "__main__":
    main()
