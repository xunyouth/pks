"""예전 8장 발표자료(reports/presentations/presentation_midterm_legacy.pptx)의 주간 수치를 바꾼다.

실행:
    python scripts/update_presentation_week.py --week 2026-12-13
    python scripts/update_presentation_week.py --week 2026-12-20 --out temp.pptx

바꾸는 곳: 슬라이드 2 예시 문장, 슬라이드 5 제목·주간 요약·예시 3개.
예시 작품은 기본으로 1위 대표(안정), 최상위 경계 후보, 최저 확률(위험)을 고른다.
--stable/--border/--risk로 작품명을 직접 지정할 수 있다.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "data" / "processed"


def load_scores(week: str) -> list[dict]:
    path = SCORES / f"stay_scores_{week}.csv"
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["rank"] = int(r["weekly_rank"])
        r["prob"] = float(r["prob"])
        r["views"] = float(r["weekly_views"] or 0)
        r["n"] = int(float(r["n_countries"] or 0))
    return rows


def pick(rows: list[dict], title: str | None, role: str) -> dict:
    if title:
        for r in rows:
            if r["show_title"] == title:
                return r
        raise SystemExit(f"{role} 작품을 찾을 수 없음: {title}")
    if role == "stable":
        return max((r for r in rows if r["rank"] == 1), key=lambda r: r["views"])
    if role == "border":
        return max((r for r in rows if r["band"] == "경계"),
                   key=lambda r: (-r["rank"], r["views"]))
    return min(rows, key=lambda r: r["prob"])  # risk


def set_run(shape, text: str, para: int = 0) -> None:
    runs = shape.text_frame.paragraphs[para].runs
    assert len(runs) == 1, f"런이 1개가 아님: {shape.text!r}"
    runs[0].text = text


def main() -> None:
    parser = argparse.ArgumentParser(description="발표자료 주간 수치 갱신")
    parser.add_argument("--week", required=True)
    parser.add_argument("--pptx", default=str(ROOT / "reports" / "presentations" / "presentation_midterm_legacy.pptx"))
    parser.add_argument("--out", default=None, help="저장 경로 (기본: --pptx 덮어쓰기)")
    parser.add_argument("--stable", default=None)
    parser.add_argument("--border", default=None)
    parser.add_argument("--risk", default=None)
    args = parser.parse_args()

    rows = load_scores(args.week)
    stable = pick(rows, args.stable, "stable")
    border = pick(rows, args.border, "border")
    risk = pick(rows, args.risk, "risk")
    labels = {r["band"] for r in rows}
    counts = {b: sum(r["band"] == b for r in rows) for b in ("안정", "경계", "위험")}
    n_candidates = counts["경계"]
    assert labels == {"안정", "경계", "위험"}, labels

    d = date.fromisoformat(args.week)
    md = f"{d.month}월 {d.day}일"

    def prob_txt(r: dict) -> str:
        return f"{r['prob'] * 100:.0f}%"

    def views_txt(r: dict) -> str:
        return f"{r['views'] / 10000:,.0f}만"

    prs = Presentation(args.pptx)
    s2, s5 = prs.slides[1], prs.slides[4]

    exam = s2.shapes[18]
    set_run(exam, f"예: {md} 1위 {stable['show_title']} {prob_txt(stable)}, "
                  f"{border['rank']}위 {border['show_title']} {prob_txt(border)}. "
                  f"순위만으로는 알 수 없다")

    title = s5.shapes[0]
    assert title.text_frame.text.startswith("프로모션은 경계부터"), title.text
    set_run(title, f"프로모션은 경계부터, 이번 주 후보 {n_candidates}개")

    line = s5.shapes[25]
    assert "40작품" in line.text_frame.text, line.text
    set_run(line, f"{md} 40작품: 안정 {counts['안정']}, 경계 {counts['경계']}, "
                  f"위험 {counts['위험']}. 아래는 예시.")

    for idx, row in ((29, stable), (31, border), (33, risk)):
        sh = s5.shapes[idx]
        set_run(sh, row["show_title"], para=0)
        set_run(sh, f"{row['rank']}위 · {prob_txt(row)} · {views_txt(row)} 조회", para=1)

    out = args.out or args.pptx
    prs.save(out)
    print("저장:", out)
    print(f"안정 {counts['안정']} / 경계 {counts['경계']} / 위험 {counts['위험']}")
    for role, row in (("stable", stable), ("border", border), ("risk", risk)):
        print(f"{role}: {row['show_title']} {row['rank']}위 {prob_txt(row)} {views_txt(row)}")


if __name__ == "__main__":
    main()
