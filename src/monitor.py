"""주간 채점 결과를 점검하고 전주 대비 경보 리포트를 만든다.

실행:
    python -m src.monitor                    # 최신 주 채점 후 점검
    python -m src.monitor --week 2026-12-06  # 특정 주
    python -m src.monitor --no-score         # 이미 만든 CSV만 점검

산출물:
    reports/monitoring/monitoring_<날짜>.md
    data/processed/stay_alerts_<날짜>.csv  (경보·신규·이탈이 있을 때)

종료 코드:
    0 정상, 1 --strict에서 악화 경보 또는 신규 위험, 2 데이터 품질 실패
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from src.modeling import BAND_LABELS
from src.score_latest import ROOT, main as score_main
from src.store import StoreError, fetch_scores
from src.targets import write_targets

REPORTS = ROOT / "reports"
PROCESSED = ROOT / "data" / "processed"
BAND_RANK = {label: i for i, label in enumerate(BAND_LABELS)}  # 위험 0, 경계 1, 안정 2
REQUIRED = {"week", "category", "weekly_rank", "show_title", "season_title",
            "n_countries", "weekly_views", "prob", "band"}
CHANGE_COLS = ["week", "category", "show_title", "season_title", "prob", "band",
               "prev_prob", "prob_delta", "alert", "전주 신규"]


def score_path(week: pd.Timestamp) -> Path:
    return PROCESSED / f"stay_scores_{week.date()}.csv"


def available_weeks() -> list[pd.Timestamp]:
    weeks = []
    for path in PROCESSED.glob("stay_scores_*.csv"):
        m = re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", path.name)
        if m:
            weeks.append(pd.Timestamp(m.group(1)))
    return sorted(weeks)


def clean_text(df: pd.DataFrame) -> pd.DataFrame:
    """표시·병합용으로 시즌 표기의 N/A와 결측을 빈 문자열로 맞춘다."""
    df = df.copy()
    df["season_title"] = df["season_title"].fillna("").astype(str).replace("N/A", "")
    df["_key"] = df["category"] + "|" + df["show_title"] + "|" + df["season_title"]
    return df


def load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig")
    df["week"] = pd.to_datetime(df["week"])
    return clean_text(df)


def load_previous(target: pd.Timestamp) -> tuple[pd.DataFrame | None, str]:
    """로컬 CSV를 먼저 찾고, 없으면 Supabase의 직전 주를 쓴다."""
    weeks = [w for w in available_weeks() if w < target]
    if weeks:
        week = weeks[-1]
        return load_csv(score_path(week)), str(week.date())
    try:
        hist = fetch_scores()
    except StoreError:
        return None, ""
    if hist.empty:
        return None, ""
    hist = hist[hist["week"] < target]
    if hist.empty:
        return None, ""
    week = hist["week"].max()
    return clean_text(hist[hist["week"] == week].copy()), str(week.date())


def quality_checks(cur: pd.DataFrame, target: pd.Timestamp) -> pd.DataFrame:
    rows = []
    missing = REQUIRED - set(cur.columns)
    rows.append({"점검": "필수 열", "결과": "누락 없음" if not missing else ", ".join(sorted(missing)),
                 "기준": "필수 9개 열", "판정": "통과" if not missing else "실패"})

    rows.append({"점검": "행 수", "결과": f"{len(cur)}행", "기준": "40행",
                 "판정": "통과" if len(cur) == 40 else "실패"})

    per_cat = cur.groupby("category").size()
    cat_ok = len(per_cat) == 4 and per_cat.eq(10).all()
    rows.append({"점검": "카테고리별 행 수", "결과": ", ".join(f"{k} {v}" for k, v in per_cat.items()),
                 "기준": "4개 카테고리 × 10행", "판정": "통과" if cat_ok else "실패"})

    dup = int(cur["_key"].duplicated().sum())
    rows.append({"점검": "중복 키", "결과": f"{dup}건", "기준": "0건",
                 "판정": "통과" if dup == 0 else "실패"})

    prob_ok = cur["prob"].between(0, 1).all() and cur["prob"].notna().all()
    rows.append({"점검": "확률 범위", "결과": f"{cur['prob'].min():.3f}~{cur['prob'].max():.3f}",
                 "기준": "0~1, 결측 없음", "판정": "통과" if prob_ok else "실패"})

    band_ok = cur["band"].isin(BAND_LABELS).all()
    rows.append({"점검": "구간 값", "결과": ", ".join(sorted(cur["band"].unique())),
                 "기준": "위험/경계/안정", "판정": "통과" if band_ok else "실패"})

    week_ok = cur["week"].nunique() == 1 and cur["week"].iloc[0] == target
    rows.append({"점검": "주차 일치", "결과": str(cur["week"].iloc[0].date()),
                 "기준": str(target.date()), "판정": "통과" if week_ok else "실패"})
    return pd.DataFrame(rows)


def build_changes(cur: pd.DataFrame, prev: pd.DataFrame | None,
                  min_drop: float, prev2: pd.DataFrame | None = None
                  ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """전주 대비 (악화 경보, 신규 진입, Top10 이탈)을 만든다.

    신규 진입과 이탈은 Top10 변동이라 정상이다. 악화 경보는 두 주 모두
    있던 작품이 구간 하락하거나 확률이 min_drop 이상 빠진 경우만 잡는다.
    prev2(2주 전)가 정확히 7일 전이면, 그 주에 없던 작품에 「전주 신규」를
    붙여 신규 진입 첫 주의 과신이 정정된 급락을 실제 이탈 위험과 구분한다.
    """
    empty = pd.DataFrame(columns=CHANGE_COLS)
    if prev is None or prev.empty:
        return empty, empty, empty

    prev2_keys: set[str] | None = None
    if prev2 is not None and not prev2.empty and {"week", "_key"} <= set(prev2.columns):
        gap = (pd.Timestamp(prev["week"].iloc[0]) - pd.Timestamp(prev2["week"].iloc[0])).days
        if gap == 7:
            prev2_keys = set(prev2["_key"])

    merged = cur.merge(
        prev[["_key", "prob", "band"]].rename(columns={"prob": "prev_prob", "band": "prev_band"}),
        on="_key", how="left", validate="one_to_one")
    merged["prob_delta"] = merged["prob"] - merged["prev_prob"]
    merged["_rank_cur"] = merged["band"].map(BAND_RANK)
    merged["_rank_prev"] = merged["prev_band"].map(BAND_RANK)

    alerts, entries = [], []
    for _, r in merged.iterrows():
        base = {
            "week": r["week"], "category": r["category"], "show_title": r["show_title"],
            "season_title": r["season_title"], "prob": r["prob"], "band": r["band"],
            "prev_prob": r["prev_prob"], "prob_delta": r["prob_delta"],
        }
        if pd.isna(r["prev_prob"]):
            entries.append({**base, "alert": "신규 위험" if r["band"] == "위험" else "신규 진입",
                            "전주 신규": ""})
            continue
        reasons = []
        if r["_rank_cur"] < r["_rank_prev"]:
            reasons.append(f"구간 악화 {r['prev_band']}→{r['band']}")
        if r["prob_delta"] <= -min_drop:
            reasons.append(f"확률 급락 {r['prob_delta']:+.1%}p")
        if reasons:
            prev_new = "예" if prev2_keys is not None and r["_key"] not in prev2_keys else ""
            alerts.append({**base, "alert": " / ".join(reasons), "전주 신규": prev_new})

    current_keys = set(cur["_key"])
    exits = []
    for _, r in prev[~prev["_key"].isin(current_keys)].iterrows():
        exits.append({
            "week": cur["week"].iloc[0], "category": r["category"],
            "show_title": r["show_title"], "season_title": r["season_title"],
            "prob": None, "band": "이탈", "prev_prob": r["prob"],
            "prob_delta": None, "alert": "Top10 이탈", "전주 신규": "",
        })
    return (pd.DataFrame(alerts, columns=CHANGE_COLS),
            pd.DataFrame(entries, columns=CHANGE_COLS),
            pd.DataFrame(exits, columns=CHANGE_COLS))


def md_table(df: pd.DataFrame, formatters: dict | None = None) -> str:
    if df.empty:
        return "_없음_"
    formatters = formatters or {}
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |",
             "|" + "|".join("---" for _ in cols) + "|"]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if pd.isna(v):
                cells.append("")
            elif c in formatters:
                cells.append(format(v, formatters[c]))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(target: pd.Timestamp, checks: pd.DataFrame, cur: pd.DataFrame,
                 prev_label: str, prev_version: str, alerts: pd.DataFrame,
                 entries: pd.DataFrame, exits: pd.DataFrame, top: int,
                 model_version: str, target_path: Path | None) -> Path:
    counts = cur["band"].value_counts().reindex(BAND_LABELS).fillna(0).astype(int)
    risk = cur[cur["band"] == "위험"].nsmallest(top, "prob")[
        ["category", "season_title", "weekly_rank", "show_title", "prob", "band"]]
    edge = cur[cur["band"] == "경계"].assign(
        _dist=lambda d: (d["prob"] - 0.5).abs()).nsmallest(top, "_dist")[
        ["category", "season_title", "weekly_rank", "show_title", "prob", "band"]]

    failed = checks[checks["판정"] != "통과"]
    if prev_label:
        prev_text = f"{prev_label} ({prev_version or 'unknown'})"
    else:
        prev_text = "이전 주 CSV 없음"
    target_text = (
        f"- 전체 프로모션 후보: `data/processed/promo_targets_{target.date()}.csv`"
        if target_path else "- 품질 실패로 프로모션 후보 목록을 만들지 않았다."
    )
    lines = [
        f"# 주간 모니터링: {target.date()}",
        "",
        f"- 모델: `{model_version}`",
        f"- 비교 주: {prev_text}",
        f"- 채점 파일: `data/processed/stay_scores_{target.date()}.csv`",
        "",
        "## 1. 데이터 품질",
        "",
        md_table(checks),
        "",
    ]
    if prev_label and prev_version and prev_version not in ("unknown", model_version):
        lines += [
            f"> 모델 버전이 `{prev_version}` → `{model_version}`로 바뀌었다. "
            "전주 대비 확률 차이를 모델 변경 효과와 섞지 않는다.",
            "",
        ]
    if not failed.empty:
        lines += [f"> 품질 실패 {len(failed)}건. 채점 결과를 배포하기 전에 원본과 모델 입력을 확인한다.", ""]

    change_cols = ["category", "season_title", "show_title", "prob", "prev_prob",
                   "prob_delta", "band", "alert", "전주 신규"]
    lines += [
        "## 2. 구간 요약",
        "",
        f"- 안정 {counts['안정']} / 경계 {counts['경계']} / 위험 {counts['위험']}",
        f"- 위험 비중: {counts['위험'] / len(cur):.1%}",
        "",
        "## 3. 전주 대비 악화 경보",
        "",
        md_table(alerts[change_cols] if not alerts.empty else alerts,
                 {"prob": ".1%", "prev_prob": ".1%", "prob_delta": "+.1%"}),
        "",
        "## 4. 신규 진입",
        "",
        md_table(entries[["category", "season_title", "show_title", "prob", "band", "alert"]]
                 if not entries.empty else entries, {"prob": ".1%"}),
        "",
        "## 5. Top10 이탈",
        "",
        md_table(exits[["category", "season_title", "show_title", "prev_prob", "alert"]]
                 if not exits.empty else exits, {"prev_prob": ".1%"}),
        "",
        f"## 6. 위험 상위 {top}",
        "",
        md_table(risk, {"prob": ".1%"}),
        "",
        f"## 7. 경계 상위 {top} (0.5에 가까운 순)",
        "",
        md_table(edge, {"prob": ".1%"}),
        "",
        target_text,
        "",
        "## 8. 다음 행동",
        "",
        "- 품질 실패가 있으면 배포를 멈추고 원본·모델 입력을 확인한다.",
        "- 악화 경보 작품은 홈 노출·SNS 프로모션 후보에서 우선 제외한다.",
        "- 「전주 신규」가 붙은 급락은 목표 주가 다른 전주 확률과의 비교에서 생기는 정상 갱신일 수 있으니 실제 이탈 위험과 구분한다.",
        "- 신규 위험 작품은 진입 첫 주라 이력이 없으니 저비용 모니터링만 한다.",
        "- 경계 상위는 프로모션 1순위 후보로 검토하되, 인과 효과는 A/B 테스트로만 확인한다.",
    ]
    path = REPORTS / "monitoring" / f"monitoring_{target.date()}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(week: str | None = None, run_score: bool = True, strict: bool = False,
         min_drop: float = 0.20, top: int = 5) -> Path:
    if run_score:
        path = score_main(week, upload=False)
    else:
        if week:
            target = pd.Timestamp(week)
        else:
            weeks = available_weeks()
            if not weeks:
                raise SystemExit("채점 CSV가 없다. 먼저 `python -m src.score_latest`를 실행한다.")
            target = weeks[-1]
        path = score_path(target)

    if not path.exists():
        raise SystemExit(f"채점 CSV가 없다: {path}\n먼저 `python -m src.score_latest --week {target.date()}`를 실행한다.")
    cur = load_csv(path)
    target = cur["week"].iloc[0]
    checks = quality_checks(cur, target)
    failed = checks[checks["판정"] != "통과"]
    target_path = write_targets(cur) if failed.empty else None
    prev, prev_label = load_previous(target)
    prev2 = None
    if prev is not None and not prev.empty:
        prev2, _ = load_previous(pd.Timestamp(prev["week"].iloc[0]))
    alerts, entries, exits = build_changes(cur, prev, min_drop, prev2=prev2)
    version = str(cur["model_version"].iloc[0]) if "model_version" in cur.columns else "unknown"
    prev_version = ""
    if prev is not None and not prev.empty and "model_version" in prev.columns:
        prev_version = str(prev["model_version"].iloc[0])

    report = write_report(target, checks, cur, prev_label, prev_version,
                          alerts, entries, exits, top, version, target_path)
    alert_path = None
    if not alerts.empty or not entries.empty or not exits.empty:
        alert_path = PROCESSED / f"stay_alerts_{target.date()}.csv"
        pd.concat([alerts, entries, exits], ignore_index=True).to_csv(
            alert_path, index=False, encoding="utf-8-sig")

    counts = cur["band"].value_counts().reindex(BAND_LABELS).fillna(0).astype(int)
    risk_entries = int((entries["band"] == "위험").sum()) if not entries.empty else 0
    print(f"{target.date()} 모니터링 ({version})")
    print(f"  안정 {counts['안정']} / 경계 {counts['경계']} / 위험 {counts['위험']}")
    print(f"  악화 경보 {len(alerts)}건, 신규 {len(entries)}건(위험 {risk_entries}), 이탈 {len(exits)}건")
    print(f"  리포트: {report}")
    if target_path:
        print(f"  프로모션 후보: {target_path}")
    if alert_path:
        print(f"  경보 CSV: {alert_path}")

    if not failed.empty:
        print("데이터 품질 실패:")
        print(failed.to_string(index=False))
        raise SystemExit(2)
    if strict and (not alerts.empty or risk_entries):
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="주간 채점 모니터링")
    parser.add_argument("--week", default=None, help="YYYY-MM-DD (기본: 최신 주)")
    parser.add_argument("--no-score", action="store_true", help="배치 채점을 다시 하지 않고 CSV만 점검")
    parser.add_argument("--strict", action="store_true", help="악화 경보·신규 위험이 있으면 종료 코드 1")
    parser.add_argument("--min-drop", type=float, default=0.20, help="확률 급락 기준(%p/100)")
    parser.add_argument("--top", type=int, default=5, help="위험·경계 상위 개수")
    args = parser.parse_args()
    main(args.week, run_score=not args.no_score, strict=args.strict,
         min_drop=args.min_drop, top=args.top)
