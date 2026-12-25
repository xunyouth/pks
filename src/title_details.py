"""TMDB에서 작품 상세(출연진·감독·줄거리)를 받아 references/title_details.json에 모은다.

키는 환경 변수 TMDB_API_KEY 또는 .streamlit/secrets.toml의 TMDB_API_KEY에서 읽는다.
네트워크가 없거나 키가 없으면 저장된 캐시만 쓴다(대시보드는 정보 없음으로 표시).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# Windows 콘솔(cp949)에서 악센트가 있는 작품명을 출력하다 죽지 않게 한다.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
PROCESSED = ROOT / "data" / "processed"
CACHE = ROOT / "references" / "title_details.json"
API = "https://api.themoviedb.org/3"
IMAGE = "https://image.tmdb.org/t/p/w342"
CAST_LIMIT = 6

# 넷플릭스 표기와 TMDB 영문 제목이 달라 자동 검색으로 잡히지 않는 작품.
OVERRIDES: dict[str, tuple[str, int]] = {
    "Dr. Seuss' The Grinch": ("movie", 360920),
    "Prahaar - The Nikam Story": ("movie", 1081010),
    "O Saathi Re: The Shape of Desire": ("tv", 281722),
    # 넷플릭스가 시리즈 번호·부제를 붙여 표기한 작품 (TMDB 영문 제목과 다름)
    "Ice Age 5: Collision Course": ("movie", 278154),
    "Ice Age 2: The Meltdown": ("movie", 950),
    "Ice Age 4: Continental Drift": ("movie", 57800),
    "Demon Slayer: Kimetsu no Yaiba Infinity Castle I": ("movie", 1311031),
    "Enna Vilai : The Price of Dignity": ("movie", 1686999),
    "Ādarsha Kutumbam House No: 47-AK47": ("movie", 1496785),
    "Kungfu (International Cut)": ("movie", 1272405),
    # 넷플릭스는 TV로 분류하지만 TMDB에는 영화(스탠드업 스페셜)로 등록된 작품
    "Mojo Brookzz: I Know You Lying": ("movie", 1789554),
    "Nate Bargatze: Good For Nathan": ("movie", 1824177),
    "Akka: The Protectors": ("tv", 243555),
}


def api_key() -> str:
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if key:
        return key
    path = ROOT / ".streamlit" / "secrets.toml"
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'TMDB_API_KEY\s*=\s*"([^"]+)"', text)
    return m.group(1).strip() if m else ""


def load_cache() -> dict[str, dict]:
    if not CACHE.exists():
        return {}
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_cache(data: dict[str, dict]) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                     encoding="utf-8")


def cache_key(title: str, category: str) -> str:
    return f"{title}||{category}"


def _get(path: str, key: str, **params) -> dict:
    params["api_key"] = key
    url = API + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read().decode("utf-8"))


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    text = text.replace("&", " and ")
    return re.sub(r"[^0-9a-z가-힣]+", " ", text).strip()


def _pick_result(results: list[dict], title: str) -> dict | None:
    """이름이 정확히 같은 후보 중 인기 높은 것을 고른다. 없으면 None(잘못된 작품보다 빈칸이 낫다)."""
    want = _norm(title)
    if not want:
        return None

    def exact(r: dict) -> bool:
        names = {_norm(r.get(k, "")) for k in ("title", "name", "original_title", "original_name")}
        return want in names

    hits = [r for r in results if exact(r)]
    if not hits:
        return None
    return max(hits, key=lambda r: float(r.get("popularity") or 0))


def _search(key: str, title: str, media: str) -> dict | None:
    # 이름 매칭은 영문 기준으로 한다. ko-KR 검색은 한국어 제목으로 바뀌어 넷플릭스 영문 제목과 어긋난다.
    path = "/search/movie" if media == "movie" else "/search/tv"
    results: list[dict] = []
    for page in (1, 2):
        data = _get(path, key, query=title, language="en-US",
                    include_adult="false", page=page)
        results.extend(data.get("results", []))
        if page >= int(data.get("total_pages") or 1):
            break
    return _pick_result(results, title)


def _overview_fallback(key: str, media: str, tmdb_id: int) -> str:
    path = f"/{media}/{tmdb_id}"
    data = _get(path, key, language="en-US")
    return str(data.get("overview") or "").strip()


def _detail(key: str, hit: dict, media: str) -> dict:
    tmdb_id = int(hit["id"])
    path = f"/{media}/{tmdb_id}"
    if media == "movie":
        data = _get(path, key, language="ko-KR", append_to_response="credits")
        crew = data.get("credits", {}).get("crew", [])
        cast = [c.get("name", "") for c in data.get("credits", {}).get("cast", [])[:CAST_LIMIT]]
        directors = [c.get("name", "") for c in crew if c.get("job") == "Director"]
        name = data.get("title") or hit.get("title") or ""
        original = data.get("original_title") or hit.get("original_title") or ""
        year = str(data.get("release_date") or "")[:4]
        runtime = data.get("runtime")
        seasons = None
    else:
        data = _get(path, key, language="ko-KR", append_to_response="aggregate_credits")
        credits = data.get("aggregate_credits", {})
        cast = [c.get("name", "") for c in credits.get("cast", [])[:CAST_LIMIT]]
        directors = [c.get("name", "") for c in data.get("created_by", [])]
        name = data.get("name") or hit.get("name") or ""
        original = data.get("original_name") or hit.get("original_name") or ""
        year = str(data.get("first_air_date") or "")[:4]
        runtime = (data.get("episode_run_time") or [None])[0]
        seasons = data.get("number_of_seasons")

    overview = str(data.get("overview") or "").strip()
    if not overview:
        try:
            overview = _overview_fallback(key, media, tmdb_id)
        except Exception:
            overview = ""
    poster = data.get("poster_path") or hit.get("poster_path") or ""
    genres = [g.get("name", "") for g in data.get("genres", [])]
    return {
        "tmdb_id": tmdb_id,
        "media": media,
        "name": name,
        "original_name": original,
        "year": year,
        "popularity": float(hit.get("popularity") or 0),
        "cast": [c for c in cast if c],
        "director": [d for d in directors if d],
        "overview": overview,
        "poster": (IMAGE + poster) if poster else "",
        "genres": [g for g in genres if g],
        "runtime": runtime,
        "seasons": seasons,
        "country": data.get("origin_country") or ([data["production_countries"][0]["iso_3166_1"]]
                                                   if data.get("production_countries") else []),
        "tmdb_url": f"https://www.themoviedb.org/{media}/{tmdb_id}",
    }


def fetch_missing(entries: list[tuple[str, str]], key: str | None = None,
                  force: bool = False) -> dict[str, dict]:
    """(제목, 카테고리) 목록에서 캐시에 없는 작품만 TMDB에서 받아 저장한다."""
    key = key or api_key()
    cache = load_cache()
    if not key:
        return cache
    todo = []
    seen = set()
    for title, category in entries:
        ck = cache_key(title, category)
        if ck in seen:
            continue
        seen.add(ck)
        if ck in cache and not force:
            continue
        todo.append((title, category))
    for i, (title, category) in enumerate(todo, start=1):
        media = "movie" if category.startswith("Films") else "tv"
        try:
            override = OVERRIDES.get(title)
            # 지정한 작품은 카테고리와 TMDB 분류가 달라도(TV 스페셜 등) 그대로 쓴다.
            hit = {"id": override[1]} if override else _search(key, title, media)
            if hit is None:
                if force:
                    cache.pop(cache_key(title, category), None)
                print(f"[{i}/{len(todo)}] {title} ({media}) → 일치하는 작품 없음")
                continue
            detail_media = override[0] if override else media
            cache[cache_key(title, category)] = _detail(key, hit, detail_media)
            print(f"[{i}/{len(todo)}] {title} ({media}) → TMDB {hit['id']}")
        except urllib.error.HTTPError as exc:
            print(f"[{i}/{len(todo)}] {title} 실패: HTTP {exc.code}")
            if exc.code == 401:
                break
        except Exception as exc:  # 네트워크 오류는 나머지 작품에 영향 주지 않게 넘어간다.
            print(f"[{i}/{len(todo)}] {title} 실패: {exc}")
        time.sleep(0.05)
    if todo:
        save_cache(cache)
    return cache


def week_entries(week: str) -> list[tuple[str, str]]:
    path = PROCESSED / f"stay_scores_{week}.csv"
    if not path.exists():
        raise SystemExit(f"채점 결과가 없습니다: {path}")
    df = pd.read_csv(path, encoding="utf-8-sig")
    pairs = df[["show_title", "category"]].dropna().drop_duplicates()
    return [(str(t), str(c)) for t, c in pairs.itertuples(index=False)]


def details_for(week: str) -> dict[str, dict]:
    """해당 주 작품의 캐시 항목만 골라 돌려준다."""
    cache = load_cache()
    return {cache_key(t, c): cache[cache_key(t, c)]
            for t, c in week_entries(week) if cache_key(t, c) in cache}


def details_for_weeks(weeks: list[str]) -> dict[str, dict]:
    """여러 주 작품의 캐시 항목을 한 번에 골라 돌려준다."""
    cache = load_cache()
    keep = {cache_key(t, c) for w in weeks for t, c in week_entries(w)}
    return {k: cache[k] for k in keep if k in cache}


def latest_week() -> str:
    weeks = [m.group(1) for p in PROCESSED.glob("stay_scores_*.csv")
             if (m := re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", p.name))]
    if not weeks:
        raise SystemExit("stay_scores_<날짜>.csv가 없습니다. 먼저 python -m src.score_latest를 실행하세요.")
    return max(weeks)


def main() -> None:
    parser = argparse.ArgumentParser(description="TMDB 작품 상세 수집")
    parser.add_argument("--week", default=None, help="주 (예: 2026-12-13). 생략하면 최신 주")
    parser.add_argument("--force", action="store_true", help="캐시가 있어도 다시 받는다")
    args = parser.parse_args()
    if not api_key():
        raise SystemExit("TMDB_API_KEY가 없습니다. .streamlit/secrets.toml 또는 환경 변수에 넣어 주세요.")
    week = args.week or latest_week()
    entries = week_entries(week)
    cache = fetch_missing(entries, force=args.force)
    have = sum(1 for t, c in entries if cache_key(t, c) in cache)
    print(f"{week}: {have}/{len(entries)}작품 캐시 저장 → {CACHE}")


if __name__ == "__main__":
    main()
