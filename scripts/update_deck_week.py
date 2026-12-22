"""포트폴리오 발표자료(reports/presentations/포트폴리오_발표자료.pptx)의 주간 수치를 바꾼다.

실행:
    python scripts/update_deck_week.py --week 2026-12-20

바꾸는 곳:
- 슬라이드 8 제목 아래 요약과 발표자 노트의 주·구간·후보 수
- 슬라이드 6 그림 설명과 슬라이드 10의 주당 경계 후보 수

`scripts/update_presentation_week.py`는 8장 레거시 발표자료용이라 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "data" / "processed"


def load_counts(week: str) -> dict[str, int]:
    path = SCORES / f"stay_scores_{week}.csv"
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    counts = {b: sum(r["band"] == b for r in rows) for b in ("안정", "경계", "위험")}
    assert sum(counts.values()) == 40, counts
    assert counts["경계"] > 0, counts
    return counts


def set_run(shape, text: str) -> None:
    runs = shape.text_frame.paragraphs[0].runs
    assert len(runs) == 1, f"런이 1개가 아님: {shape.text_frame.text!r}"
    runs[0].text = text


def main() -> None:
    parser = argparse.ArgumentParser(description="포트폴리오 발표자료 주간 수치 갱신")
    parser.add_argument("--week", required=True)
    parser.add_argument("--pptx", default=str(ROOT / "reports" / "presentations" / "포트폴리오_발표자료.pptx"))
    parser.add_argument("--out", default=None, help="저장 경로 (기본: --pptx 덮어쓰기)")
    args = parser.parse_args()

    counts = load_counts(args.week)
    border = counts["경계"]
    prs = Presentation(args.pptx)

    slide8 = prs.slides[7]
    summary = next(sh for sh in slide8.shapes
                   if sh.has_text_frame and re.search(r"· 안정 \d+ / 경계 \d+ / 위험 \d+", sh.text_frame.text))
    set_run(summary, f"{args.week} · 안정 {counts['안정']} / 경계 {border} / 위험 {counts['위험']} · "
                     f"경계 {border}개가 1순위 명단")

    note_frame = slide8.notes_slide.notes_text_frame
    note, n = re.subn(r"\d{4}-\d{2}-\d{2}에는 경계가 \d+개였고, 그 \d+개가 1순위 명단이었습니다\.",
                      f"{args.week}에는 경계가 {border}개였고, 그 {border}개가 1순위 명단이었습니다.",
                      note_frame.text)
    assert n == 1, "슬라이드 8 노트 문장을 찾지 못함"
    note_frame.text = note

    caption = prs.slides[5].shapes[9]
    assert "주당 후보" in caption.text_frame.text, caption.text_frame.text
    set_run(caption, re.sub(r"주당 후보 \d+개", f"주당 후보 {border}개",
                            caption.text_frame.text))

    big = next(sh for sh in prs.slides[9].shapes
               if sh.has_text_frame and re.fullmatch(r"\d+개", sh.text_frame.text))
    set_run(big, f"{border}개")

    out = args.out or args.pptx
    prs.save(out)
    print("저장:", out)
    print(f"안정 {counts['안정']} / 경계 {border} / 위험 {counts['위험']}")


if __name__ == "__main__":
    main()
