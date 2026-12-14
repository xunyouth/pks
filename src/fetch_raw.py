"""Netflix Tudum Top 10 원본 TSV를 내려받아 data/raw/에 저장한다.

실행:
    python -m src.fetch_raw                    # 기본 raw 폴더
    python -m src.fetch_raw --raw-dir data/raw # 폴더 지정

결과: data/raw/all-weeks-global.tsv, data/raw/all-weeks-countries.tsv
원본은 수정하지 않고 내려받은 바이트를 그대로 덮어쓴다.
두 파일을 모두 받아 검증한 뒤에 저장하므로, 실패하면 기존 파일이 유지된다.
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://www.netflix.com/tudum/top10/data"
TIMEOUT = 120
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# 파일별 필수 열 (원본 헤더가 바뀌면 조기에 실패하도록 확인한다)
REQUIRED_COLUMNS = {
    "all-weeks-global.tsv": [
        "week", "category", "weekly_rank", "show_title", "season_title",
        "weekly_hours_viewed", "weekly_views", "cumulative_weeks_in_top_10",
    ],
    "all-weeks-countries.tsv": [
        "country_name", "country_iso2", "week", "category", "weekly_rank",
        "show_title", "season_title", "cumulative_weeks_in_top_10",
    ],
}


def fetch_bytes(name: str) -> bytes:
    """URL에서 TSV 바이트를 받아 온다."""
    url = f"{BASE_URL}/{name}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise SystemExit(f"{name} 다운로드 실패: {exc}") from exc
    return resp.content


def validate(name: str, content: bytes) -> pd.DataFrame:
    """바이트를 읽어 필수 열과 행이 있는지 확인한다."""
    try:
        frame = pd.read_csv(io.BytesIO(content), sep="\t")
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise SystemExit(f"{name} 파싱 실패: {exc}") from exc
    if frame.empty:
        raise SystemExit(f"{name}가 비어 있다.")
    missing = [c for c in REQUIRED_COLUMNS[name] if c not in frame.columns]
    if missing:
        raise SystemExit(f"{name} 필수 열 누락: {missing}")
    return frame


def main(raw_dir: Path | None = None) -> None:
    raw_dir = raw_dir or ROOT / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    downloaded: dict[str, bytes] = {}
    for name in REQUIRED_COLUMNS:
        content = fetch_bytes(name)
        frame = validate(name, content)
        downloaded[name] = content
        last_week = pd.to_datetime(frame["week"], format="mixed").max().date()
        print(f"{name}: {len(frame):,}행, 마지막 주 {last_week}")

    for name, content in downloaded.items():
        path = raw_dir / name
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(content)
        os.replace(tmp, path)
        print(f"저장: {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Netflix Tudum Top 10 원본 TSV 다운로드")
    parser.add_argument("--raw-dir", default=None, help="저장 폴더 (기본: data/raw)")
    args = parser.parse_args()
    main(Path(args.raw_dir) if args.raw_dir else None)
