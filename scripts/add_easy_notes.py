"""쉬운 발표자료에 짧은 발표자 노트를 넣는다."""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "reports" / "presentations" / "쉬운_발표자료.pptx"

NOTES = [
    "이번에는 전문 용어를 빼고 쉬운 말로 설명하겠습니다. 넷플릭스 인기 순위가 다음 주에도 이어질지 보는 이야기입니다.",
    "세 가지만 기억하면 됩니다. 순위는 바뀌고, 다음 주를 예상하고, 남을 작품에 먼저 홍보합니다.",
    "매주 40개 중 약 18개가 다음 주에 사라집니다. 남는 건 10개 중 6개 정도입니다.",
    "1등은 100번 중 98번 남았고, 10등은 100번 중 20번만 남았습니다. 5등과 6등 사이에서 반반이 됩니다.",
    "처음에는 10번 중 8번, 지금은 10번 중 9번 정도 맞힙니다. 순위, 조회수, 국가 수, 지난주 기록을 같이 봤습니다.",
    "빨강은 떠날 가능성이 크고, 초록은 남을 가능성이 큽니다. 노란불은 반반이라 홍보로 바뀔 수 있습니다.",
    "오래 사랑받은 작품은 마지막 주에도 노란불이었습니다. 위험하다고 바로 끊지 않고 조금 더 지켜봅니다.",
    "효과는 반은 홍보하고 반은 그대로 두고 12주 동안 비교합니다. 연습은 효과가 아닙니다.",
    "수요일마다 점수, 확인, 후보, 반씩 나누기, 화면, 기록 순서로 돕니다.",
    "노란불 작품부터 시작하고, 효과는 반쪽 실험으로 확인하겠습니다.",
]


def main() -> None:
    prs = Presentation(PATH)
    assert len(prs.slides) == len(NOTES), (len(prs.slides), len(NOTES))
    for slide, note in zip(prs.slides, NOTES):
        slide.notes_slide.notes_text_frame.text = note
    prs.save(PATH)
    print("NOTES:", PATH, len(NOTES))


if __name__ == "__main__":
    main()
