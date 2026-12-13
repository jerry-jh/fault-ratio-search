"""과실비율 인정기준 PDF → data/charts.jsonl (도표 1개 = 1줄).

PDF 도표 페이지의 텍스트 순서가 일정해서 표 파싱 없이 줄 단위 상태기계로 처리한다.

    (3) 진로변경 사고 [차43]          ← 그룹 제목
    차43-2                            ← 도표번호 (제목이 같은 줄에 붙는 경우도 있음: '보35 고속도로...')
    후행 직진 대 선행 진로변경        ← 제목
    (A) 후행 직진 / (B) 선행 진로 변경 ← 역할
     기본 과실비율 A30 B70            ← 기본과실 (보행자 도표는 '보행자 기본 과실비율 70')
    과/실/비/율/…  A 현저한 과실 +10   ← 수정요소 (텍스트 덩어리로 보관)
    ※사고발생, …                      ← 수정요소 끝
    사고 상황 / 기본 과실비율 해설 / 수정요소… 해설 / 활용시 참고 사항 / 관련 법규 / 참고 판례

사용: python src/parse_pdf.py [data/raw/criteria_2023.pdf]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from common import CHARTS_PATH, DATA

PDF_DEFAULT = DATA / "raw" / "criteria_2023.pdf"

CHAPTER_CATEGORY = {"제1장": "차대보행자", "제2장": "차대차", "제3장": "차대자전거"}

RE_CHART = re.compile(r"^(보|차|거)(\d+(?:-\d+)?)(?:\s+(.+))?$")
RE_BASE = re.compile(r"기본\s*과실비율")
RE_CHAPTER = re.compile(r"^(제\d장)\.\s")
RE_PAGE_HEADER = re.compile(r"^자동차사고 과실비율 인정기준\s*│")
RE_H1 = re.compile(r"^[가-힣]\.\s+\S")          # 가. 교차로 사고
RE_H2 = re.compile(r"^\(\d+\)\s+\S")            # (1) 양쪽 신호등 있는 교차로
RE_H3 = re.compile(r"^\d+\)\s+\S")              # 1) 직진 대 직진 사고
RE_TAG = re.compile(r"\s*\[[^\]]*\]\s*$")       # 끝의 [차1] 태그
SECTIONS = {
    "사고 상황": "situation",
    "기본 과실비율 해설": "base_explain",
    "수정요소(인과관계를 감안한 과실비율 조정) 해설": "modifier_explain",
    "활용시 참고 사항": "applicable",
    "관련 법규": "laws",
    "참고 판례": "precedents",
}


def extract_lines(pdf_path: Path) -> list[str]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    lines = []
    for i in range(len(pdf)):
        text = pdf[i].get_textpage().get_text_range()
        for ln in text.replace("\r", "").split("\n"):
            ln = ln.strip()
            if ln:
                lines.append(ln)
    return lines


def parse_base(line: str) -> dict:
    """'기본 과실비율 A30 B70' / '보행자 기본 과실비율 70' / 'A100 B0' 형식."""
    pairs = re.findall(r"([AB])\s*(\d+)", line)
    if pairs:
        return {k: int(v) for k, v in pairs}
    m = re.search(r"^(\S+)\s*기본\s*과실비율\s*(\d+)", line)
    if m:  # 보행자 도표: '보행자 기본 과실비율 70' → 상대(차)는 나머지
        return {m.group(1): int(m.group(2)), "차": 100 - int(m.group(2))}
    return {}


def parse_modifiers(block: list[str]) -> list[dict]:
    """'A 현저한 과실 +10' 같은 줄을 최대한 구조화. 줄바꿈으로 쪼개진 항목은 이어 붙인다."""
    mods, buf = [], ""
    for ln in block:
        if len(ln) == 1:  # 세로쓰기 '과/실/비/율/…'
            continue
        buf = (buf + " " + ln).strip()
        m = re.search(r"([+\-–]\s*\d+(?:~\d+)?|비적용)\s*$", buf)
        if m:
            body = re.sub(r"^[①-⑳]\s*", "", buf[: m.start()].strip())
            who = re.match(r"^(A|B|보행자|차|보|자동차)\s+", body)
            mods.append({"party": who.group(1) if who else "", "name": body[who.end():] if who else body,
                         "value": m.group(1).replace(" ", "").replace("–", "-")})
            buf = ""
    return mods


TEXT_FIELDS = ["situation", "base_explain", "modifier_explain", "applicable", "laws", "precedents"]
RE_BULLET_IDS = re.compile(r"^((?:보|차|거)\d+(?:-\d+)?(?:\s*[,·]\s*(?:(?:보|차|거)?\d+(?:-\d+)?))*)\s*")


def _bullet_ids(bullet: str) -> tuple[list[str], str]:
    """'차16-1 신호기에…' → (['차16-1'], '신호기에…'),  '차3-5, 3-7 …' → (['차3-5','차3-7'], '…')."""
    m = RE_BULLET_IDS.match(bullet)
    if not m:
        return [], bullet
    ids, prefix = [], ""
    for tok in re.split(r"\s*[,·]\s*", m.group(1)):
        if tok[0] in "보차거":
            prefix = tok[0]
            ids.append(tok)
        else:
            ids.append(prefix + tok)
    return ids, bullet[m.end():]


def distribute_shared_sections(charts: list[dict]) -> None:
    """연속된 도표 여러 개가 해설 섹션을 공유하는 경우('⊙ 차16-1 …', '⊙ 차16-2 …'),
    섹션은 마지막 도표 뒤에만 붙어 파싱된다. 문단 앞 도표번호를 보고 각 도표에 나눠준다.
    번호가 없는 문단은 그룹 전체가 공유."""
    pending: list[dict] = []
    for c in charts:
        if not any(c[f] for f in TEXT_FIELDS):
            pending.append(c)
            continue
        group = pending + [c]
        pending = []
        nos = {g["chart_no"] for g in group}
        mentions_any = any(
            set(_bullet_ids(b.strip())[0]) & nos for f in TEXT_FIELDS for b in c[f].split("⊙") if b.strip()
        )
        if len(group) == 1 and not mentions_any:
            continue
        texts = {f: c[f] for f in TEXT_FIELDS}
        for g in group:
            for f in TEXT_FIELDS:
                g[f] = ""
        for f, text in texts.items():
            for b in (x.strip() for x in text.split("⊙")):
                if not b:
                    continue
                ids, body = _bullet_ids(b)
                targets = [g for g in group if g["chart_no"] in ids] if ids else group
                for g in targets or group:
                    g[f] = (g[f] + " ⊙ " + body).strip()


def _leads_to_tagged(lines: list[str], i: int) -> bool:
    for x in lines[i + 1: i + 4]:
        if RE_CHART.match(x) or ((RE_H1.match(x) or RE_H2.match(x) or RE_H3.match(x)) and "[" in x):
            return True
        if not (RE_H1.match(x) or RE_H2.match(x) or RE_H3.match(x)):
            return False
    return False


def parse(lines: list[str]) -> list[dict]:
    charts, cur = [], None
    chapter = h1 = h2 = h3 = ""
    state = None  # header | modifiers | <section key>
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("<<<") or RE_PAGE_HEADER.match(ln) or "....." in ln:
            i += 1
            continue
        if m := RE_CHAPTER.match(ln):
            chapter = m.group(1)
            i += 1
            continue

        # 도표 시작: 번호 줄 + 8줄 안에 '기본 과실비율'
        m = RE_CHART.match(ln)
        if m and any(RE_BASE.search(x) for x in lines[i + 1: i + 9]):
            if cur:
                charts.append(cur)
            prefix, num, title = m.groups()
            j = i + 1
            if not title:
                title, j = lines[j], j + 1
            cur = {
                "chart_no": f"{prefix}{num}",
                "category": CHAPTER_CATEGORY.get(chapter, ""),
                "group": " > ".join(RE_TAG.sub("", h) for h in (h1, h2, h3) if h),
                "title": title.strip(),
                "roles": {}, "base_fault": {}, "modifiers": [],
                "modifiers_raw": "", "situation": "", "base_explain": "", "modifier_explain": "",
                "applicable": "", "laws": "", "precedents": "",
            }
            role_extra, mod_block = [], []
            while j < len(lines) and not RE_BASE.search(lines[j]):
                r = re.match(r"^\((A|B|보|차)\)\s*(.+)$", lines[j])
                if r:
                    cur["roles"][r.group(1)] = r.group(2).strip()
                elif not lines[j].startswith("<<<") and not RE_PAGE_HEADER.match(lines[j]):
                    role_extra.append(lines[j])
                j += 1
            if role_extra and not cur["roles"]:
                cur["roles"]["A"] = " ".join(role_extra)
            cur["base_fault"] = parse_base(lines[j]) if j < len(lines) else {}
            # 케이스가 나뉜 도표: '기본 과실비율 (가)' 다음 줄에 '(나)', 'A40', 'A30', 'B60', 'B70' …
            labels = re.findall(r"\(([가-하])\)", lines[j]) if j < len(lines) else []
            a_vals, b_vals = [], []
            j += 1
            while j < len(lines) and (re.fullmatch(r"\(([가-하])\)", lines[j]) or re.fullmatch(r"[AB]\d+", lines[j])):
                if lines[j][0] == "(":
                    labels.append(lines[j][1])
                else:
                    (a_vals if lines[j][0] == "A" else b_vals).append(int(lines[j][1:]))
                j += 1
            if labels and a_vals:
                cur["base_cases"] = {lab: {"A": a, "B": b} for lab, a, b in zip(labels, a_vals, b_vals)}
                cur["base_fault"] = cur["base_cases"][labels[0]]  # 대표값 = (가)
            while j < len(lines) and not lines[j].startswith("※사고발생") and not RE_CHART.match(lines[j]) \
                    and lines[j] not in SECTIONS:
                mod_block.append(lines[j])
                j += 1
            cur["modifiers"] = parse_modifiers(mod_block)
            cur["modifiers_raw"] = " ".join(x for x in mod_block if len(x) > 1)
            state, i = None, j
            continue

        # 그룹 제목: '[차1]' 태그가 있거나, 바로 다음 줄들이 태그 달린 하위 제목/도표인 짧은 줄만 인정
        # (해설 본문의 '(1) …' 나열과 구분하기 위함)
        is_head = "[" in ln or (len(ln) < 45 and _leads_to_tagged(lines, i))
        if is_head and RE_H1.match(ln):
            h1, h2, h3 = ln, "", ""
        elif is_head and RE_H2.match(ln):
            h2, h3 = ln, ""
        elif is_head and RE_H3.match(ln):
            h3 = ln

        if ln in SECTIONS or ln.startswith("수정요소(인과관계"):
            state = SECTIONS.get(ln, "modifier_explain")
        elif cur and state and not ln.startswith("※舊"):
            # 다음 그룹 제목 줄은 본문에 넣지 않음
            if not ((RE_H1.match(ln) or RE_H2.match(ln) or RE_H3.match(ln)) and "[" in ln):
                cur[state] = (cur[state] + " " + ln).strip()
        i += 1
    if cur:
        charts.append(cur)

    distribute_shared_sections(charts)

    # 중복 번호(본문 내 목록이 도표로 오인된 경우 등): 사고상황이 가장 긴 것 유지
    best: dict[str, dict] = {}
    for c in charts:
        if c["title"].startswith("-"):  # '거43-1, 43-2' 같은 나열이 도표로 오인된 경우
            continue
        k = c["chart_no"]
        if k not in best or len(c["situation"]) > len(best[k]["situation"]):
            best[k] = c
    return list(best.values())


def main():
    pdf_path = Path(sys.argv[1]) if len(sys.argv) > 1 else PDF_DEFAULT
    charts = parse(extract_lines(pdf_path))
    with open(CHARTS_PATH, "w", encoding="utf-8") as f:
        for c in charts:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    by_cat = {}
    for c in charts:
        by_cat[c["category"]] = by_cat.get(c["category"], 0) + 1
    print(f"{len(charts)} charts → {CHARTS_PATH}  {by_cat}")
    bad = [c["chart_no"] for c in charts if not c["situation"] or not c["base_fault"]]
    print(f"사고상황/기본과실 누락: {len(bad)}건 {bad[:20]}")


if __name__ == "__main__":
    main()
