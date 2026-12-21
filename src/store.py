"""주간 채점 결과를 Supabase(PostgREST)에 저장하고 조회한다.

설정은 환경 변수 또는 `.streamlit/secrets.toml`에서 읽는다.
    SUPABASE_URL          (기본값: 프로젝트 URL)
    SUPABASE_ANON_KEY     읽기 전용 키 (대시보드)
    SUPABASE_SERVICE_KEY  쓰기 키 (배치). RLS를 우회하므로 배포 서버에 두지 않는다.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "https://zllwdonvvqzujwujeeem.supabase.co"
# 예전 프로젝트 URL이 환경변수에 남아 있어도 실제 프로젝트로 연결한다.
LEGACY_PROJECTS = {
    "https://cqnscrbnetcxbzktyliv.supabase.co",
    "https://zlwdqonwqzujwjeem.supabase.co",
}
SCORES_TABLE = "netflix_weekly_scores"
RUNS_TABLE = "netflix_scoring_runs"
PROMO_LOG_TABLE = "promo_log"
PAGE_SIZE = 1000
TIMEOUT = 20

SCORE_COLUMNS = ["week", "category", "weekly_rank", "show_title", "season_title",
                 "n_countries", "weekly_views", "prob", "band", "model_version"]
PROMO_LOG_COLUMNS = ["assignment_id", "week", "category", "key", "country",
                     "arm", "placement", "assigned_at", "cost", "compliant",
                     "model_version", "prob", "notes"]
PROMO_PLACEMENTS = {"home_slot", "local_push", "global_sns", "home_slot+local_push"}


class StoreError(RuntimeError):
    """Supabase 요청이 실패했을 때."""


class StoreNotConfigured(StoreError):
    """필요한 키가 없을 때."""


def _secrets() -> dict:
    path = ROOT / ".streamlit" / "secrets.toml"
    if not path.exists():
        return {}
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _get(name: str, secrets: dict) -> str | None:
    return os.environ.get(name) or secrets.get(name)


def _url(secrets: dict) -> str:
    url = (_get("SUPABASE_URL", secrets) or DEFAULT_URL).rstrip("/")
    return DEFAULT_URL if url in LEGACY_PROJECTS else url


def _headers(key: str) -> dict:
    return {"apikey": key, "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"}


def read_config() -> tuple[str, str]:
    secrets = _secrets()
    key = _get("SUPABASE_ANON_KEY", secrets) or _get("SUPABASE_SERVICE_KEY", secrets)
    if not key:
        raise StoreNotConfigured(
            "SUPABASE_ANON_KEY가 없다. .streamlit/secrets.toml 또는 환경 변수에 넣어라.")
    return _url(secrets), key


def write_config() -> tuple[str, str]:
    secrets = _secrets()
    key = _get("SUPABASE_SERVICE_KEY", secrets)
    if not key:
        raise StoreNotConfigured(
            "SUPABASE_SERVICE_KEY가 없다. .streamlit/secrets.toml 또는 환경 변수에 넣어라.")
    return _url(secrets), key


def _post(table: str, params: dict, payload: list[dict]) -> None:
    url, key = write_config()
    try:
        resp = requests.post(
            f"{url}/rest/v1/{table}",
            params=params,
            json=payload,
            headers={**_headers(key), "Prefer": "resolution=merge-duplicates,return=minimal"},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        detail = getattr(exc.response, "text", "") or str(exc)
        raise StoreError(f"{table} 업로드 실패: {detail[:300]}") from exc


def upload_scores(scores: pd.DataFrame, week, model_version: str) -> None:
    """한 주 채점 결과를 주차·작품 기준으로 덮어쓴다."""
    records = []
    for row in scores.to_dict("records"):
        views = row.get("weekly_views")
        season = row.get("season_title")
        records.append({
            "week": str(pd.Timestamp(row["week"]).date()),
            "category": row["category"],
            "weekly_rank": int(row["weekly_rank"]),
            "show_title": row["show_title"],
            "season_title": "" if pd.isna(season) else str(season),
            "n_countries": int(row["n_countries"]),
            "weekly_views": None if pd.isna(views) else int(views),
            "prob": float(row["prob"]),
            "band": row["band"],
            "model_version": model_version,
        })
    _post(SCORES_TABLE,
          {"on_conflict": "week,category,show_title,season_title"},
          records)


def upload_run(scores: pd.DataFrame, week, model_version: str) -> None:
    """채점 실행 요약을 주차당 1행으로 덮어쓴다."""
    counts = scores["band"].value_counts()
    payload = [{
        "week": str(pd.Timestamp(week).date()),
        "row_count": int(len(scores)),
        "n_risk": int(counts.get("위험", 0)),
        "n_edge": int(counts.get("경계", 0)),
        "n_stable": int(counts.get("안정", 0)),
        "model_version": model_version,
    }]
    _post(RUNS_TABLE, {"on_conflict": "week"}, payload)


def upload_promo_log(log: pd.DataFrame) -> None:
    """실제 프로모션 집행 로그를 promo_log에 upsert한다. service 키가 필요하다."""
    missing = set(PROMO_LOG_COLUMNS[:-1]) - set(log.columns)
    if missing:
        raise ValueError(f"promo_log에 필요한 열이 없습니다: {sorted(missing)}")
    records = []
    for row in log.to_dict("records"):
        arm = str(row["arm"])
        placement = str(row["placement"])
        if arm not in {"treatment", "control"}:
            raise ValueError(f"arm 값이 올바르지 않습니다: {arm}")
        if placement not in PROMO_PLACEMENTS:
            raise ValueError(f"placement 값이 올바르지 않습니다: {placement}")
        cost = float(row.get("cost", 0) or 0)
        prob = float(row["prob"])
        if cost < 0:
            raise ValueError(f"cost는 0 이상이어야 합니다: {cost}")
        if not 0 <= prob <= 1:
            raise ValueError(f"prob는 0~1이어야 합니다: {prob}")
        compliant = row.get("compliant", False)
        if isinstance(compliant, str):
            compliant = compliant.strip().lower() in {"true", "1", "yes", "y"}
        notes = row.get("notes")
        records.append({
            "assignment_id": str(row["assignment_id"]),
            "week": str(pd.Timestamp(row["week"]).date()),
            "category": str(row["category"]),
            "key": str(row["key"]),
            "country": str(row["country"]),
            "arm": arm,
            "placement": placement,
            "assigned_at": pd.Timestamp(row["assigned_at"]).isoformat(),
            "cost": cost,
            "compliant": bool(compliant),
            "model_version": str(row["model_version"]),
            "prob": prob,
            "notes": "" if notes is None or pd.isna(notes) else str(notes),
        })
    ids = [r["assignment_id"] for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("assignment_id가 중복되었습니다.")
    _post(PROMO_LOG_TABLE, {"on_conflict": "assignment_id"}, records)


def verify_week(week, expected: pd.DataFrame, model_version: str) -> dict:
    """업로드한 주를 다시 읽어 행 수·구간 분포·모델 버전이 맞는지 확인한다.

    대시보드는 Supabase만 읽으므로, 업로드가 조용히 어긋나면 낡은 화면이 남는다.
    반환값: {"rows": int, "bands": dict, "run": dict | None, "problems": list[str]}
    """
    url, key = read_config()
    target = str(pd.Timestamp(week).date())
    try:
        resp = requests.get(
            f"{url}/rest/v1/{SCORES_TABLE}",
            params={"select": "week,category,show_title,season_title,band,model_version",
                    "week": f"eq.{target}"},
            headers=_headers(key), timeout=TIMEOUT)
        resp.raise_for_status()
        rows = resp.json()
        run_resp = requests.get(
            f"{url}/rest/v1/{RUNS_TABLE}",
            params={"select": "week,row_count,n_risk,n_edge,n_stable,model_version",
                    "week": f"eq.{target}"},
            headers=_headers(key), timeout=TIMEOUT)
        run_resp.raise_for_status()
        runs = run_resp.json()
    except requests.RequestException as exc:
        detail = getattr(exc.response, "text", "") or str(exc)
        raise StoreError(f"업로드 검증 조회 실패: {detail[:300]}") from exc

    stored = pd.DataFrame(rows, columns=SCORE_COLUMNS)
    bands = stored["band"].value_counts().to_dict() if not stored.empty else {}
    expected_bands = expected["band"].value_counts().to_dict()
    problems = []
    if len(stored) != len(expected):
        problems.append(f"행 수 불일치: 저장 {len(stored)}행 / 기대 {len(expected)}행")
    for label in ("위험", "경계", "안정"):
        if int(bands.get(label, 0)) != int(expected_bands.get(label, 0)):
            problems.append(
                f"{label} 구간 불일치: 저장 {int(bands.get(label, 0))} / "
                f"기대 {int(expected_bands.get(label, 0))}")
    if not stored.empty and set(stored["model_version"]) != {model_version}:
        problems.append(f"모델 버전 불일치: 저장 {sorted(set(stored['model_version']))} / "
                        f"기대 {model_version}")
    run = runs[0] if runs else None
    if run is None:
        problems.append("실행 요약 행이 없다.")
    elif int(run.get("row_count", -1)) != len(expected):
        problems.append(f"실행 요약 행 수 불일치: 저장 {run.get('row_count')} / 기대 {len(expected)}")
    return {"rows": len(stored), "bands": bands, "run": run, "problems": problems}


def fetch_scores(url: str | None = None, key: str | None = None) -> pd.DataFrame:
    """전체 주간 채점 결과를 최신 주부터 가져온다. 키가 없으면 StoreNotConfigured.

    url·key를 넘기면 그 값을 쓴다(Streamlit `st.secrets` 연동용). 없으면 환경 변수/파일에서 읽는다.
    """
    if not url or not key:
        cfg_url, cfg_key = read_config()
        url = url or cfg_url
        key = key or cfg_key
    rows: list[dict] = []
    offset = 0
    try:
        while offset < 50000:
            resp = requests.get(
                f"{url}/rest/v1/{SCORES_TABLE}",
                params={
                    "select": ",".join(SCORE_COLUMNS),
                    "order": "week.desc,category.asc,weekly_rank.asc",
                    "limit": PAGE_SIZE,
                    "offset": offset,
                },
                headers=_headers(key),
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            batch = resp.json()
            rows.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
    except requests.RequestException as exc:
        detail = getattr(exc.response, "text", "") or str(exc)
        raise StoreError(f"채점 결과 조회 실패: {detail[:300]}") from exc

    df = pd.DataFrame(rows, columns=SCORE_COLUMNS)
    if df.empty:
        return df
    df["week"] = pd.to_datetime(df["week"])
    df["weekly_rank"] = df["weekly_rank"].astype(int)
    df["n_countries"] = df["n_countries"].astype(int)
    df["weekly_views"] = pd.to_numeric(df["weekly_views"], errors="coerce")
    df["prob"] = df["prob"].astype(float)
    df["season_title"] = df["season_title"].fillna("")
    return df
