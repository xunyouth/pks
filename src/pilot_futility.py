"""4·8주 futility 판정용 국가 단위 잔류 분석.

실행:
    python -m src.pilot_futility --start 2026-11-08 --end 2026-11-29
    python -m src.pilot_futility --week 2026-11-29 --label "모의 리허설"

모형:
    stay_country ~ arm + C(work_week) + C(country)  (선형확률모형)
    작품×국가 클러스터 로버스트 SE, 95% 양측 CI.

결과:
    reports/pilot/pilot_futility_<마지막 주>.md
    reports/pilot/pilot_futility_<마지막 주>.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"


def load_outcomes(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    weeks = pd.date_range(start, end, freq="7D")
    frames = []
    for week in weeks:
        path = PROCESSED / f"pilot_outcomes_{week.date()}.csv"
        if not path.exists():
            raise SystemExit(
                f"국가별 결과가 없다: {path}\n"
                f"먼저 `python -m src.pilot_outcome --week {week.date()}`를 실행한다.")
        frames.append(pd.read_csv(path, encoding="utf-8-sig"))
    df = pd.concat(frames, ignore_index=True)
    df["week"] = pd.to_datetime(df["week"])
    df["outcome_week"] = pd.to_datetime(df["outcome_week"])
    df["stay_country"] = pd.to_numeric(df["stay_country"], errors="coerce")
    return df


def fit_lpm(df: pd.DataFrame) -> dict:
    """LPM + 작품×주·국가 고정효과, 작품×국가 클러스터 SE."""
    d = df.copy()
    d["is_treat"] = (d["arm"] == "treatment").astype(float)
    d["work_week"] = (d["category"].astype(str) + "|" + d["key_norm"].astype(str)
                      + "|" + d["week"].dt.strftime("%Y-%m-%d"))
    d["cluster"] = d["work_week"] + "|" + d["country"].astype(str)

    parts = [np.ones((len(d), 1)), d["is_treat"].to_numpy(dtype=float)[:, None]]
    for col in ["work_week", "country"]:
        dummies = pd.get_dummies(d[col], drop_first=True, dtype=float)
        parts.append(dummies.to_numpy(dtype=float))
    X = np.hstack(parts)
    y = d["stay_country"].to_numpy(dtype=float)

    beta, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    if rank < X.shape[1]:
        print(f"경고: 설계행렬 rank {rank} < 열 {X.shape[1]}. pseudoinverse를 쓴다.")
    XtX_inv = np.linalg.pinv(X.T @ X)
    resid = y - X @ beta

    meat = np.zeros((X.shape[1], X.shape[1]))
    for idx in d.groupby("cluster", sort=False).indices.values():
        score = X[idx].T @ resid[idx]
        meat += np.outer(score, score)

    n, k = X.shape
    n_clusters = int(d["cluster"].nunique())
    correction = 1.0
    if n_clusters > 1 and n > k:
        correction = (n_clusters / (n_clusters - 1)) * ((n - 1) / (n - k))
    cov = correction * (XtX_inv @ meat @ XtX_inv)

    arm = 1
    se = float(np.sqrt(max(cov[arm, arm], 0.0)))
    if se > 0 and n_clusters > 1:
        tcrit = float(stats.t.ppf(0.975, n_clusters - 1))
        p_value = float(2 * stats.t.sf(abs(beta[arm] / se), n_clusters - 1))
    else:
        tcrit = 1.96
        p_value = float("nan")

    lift = float(beta[arm]) * 100
    ci_low = (float(beta[arm]) - tcrit * se) * 100
    ci_high = (float(beta[arm]) + tcrit * se) * 100

    treat = d[d["is_treat"] == 1]["stay_country"]
    control = d[d["is_treat"] == 0]["stay_country"]
    raw_diff = (float(treat.mean()) - float(control.mean())) * 100

    return {
        "n": int(n),
        "n_clusters": n_clusters,
        "n_work_weeks": int(d["work_week"].nunique()),
        "n_countries": int(d["country"].nunique()),
        "n_treat": int(len(treat)),
        "n_control": int(len(control)),
        "treat_rate": float(treat.mean()),
        "control_rate": float(control.mean()),
        "raw_diff_pp": raw_diff,
        "lift_pp": lift,
        "se_pp": se * 100,
        "ci_low_pp": ci_low,
        "ci_high_pp": ci_high,
        "p_value": p_value,
        "rank": int(rank),
        "n_params": int(k),
    }


def decide(result: dict) -> tuple[str, str]:
    lift = result["lift_pp"]
    high = result["ci_high_pp"]
    if not np.isfinite(lift) or not np.isfinite(high):
        return "수동 검토", "추정값이 유한하지 않다."
    if lift < 2.0 and high < 5.0:
        return "중단", "조정 lift < 2pp이고 95% CI 상한 < 5pp다."
    if lift < 2.0:
        return "계속", "lift < 2pp이지만 95% CI가 5pp를 포함한다."
    return "계속", "조정 lift ≥ 2pp다."


def write_report(result: dict, start: pd.Timestamp, end: pd.Timestamp,
                 label: str, out: Path) -> Path:
    decision, reason = decide(result)
    cluster_note = ""
    if result["n_clusters"] == result["n"]:
        cluster_note = ("- 이 표본에서는 작품×국가 조합이 모두 1회씩만 등장해 "
                        "클러스터 SE가 행 단위 HC와 동일하다.")
    report = f"""# 4·8주 futility 분석: {start.date()} ~ {end.date()}

- 실행 모드: **{label}**
- 모형: `stay_country ~ arm + C(work_week) + C(country)` 선형확률모형(OLS)
- 표준오차: 작품×국가 클러스터 로버스트, 95% 양측 CI
- 결과 파일: `{out.name}`, `{out.with_suffix('.json').name}`
{cluster_note}

> **해석 주의**: 모의 리허설은 실제 프로모션 집행 없이 배정과 분석 파이프라인만 검증한 것이다. 여기의 lift를 인과 효과로 해석하지 않는다.

## 1. 데이터

| 항목 | 값 |
|---|---|
| 배정 주 | {start.date()} ~ {end.date()} ({len(pd.date_range(start, end, freq='7D'))}주) |
| 분석 행 | {result['n']:,} |
| 작품×주 | {result['n_work_weeks']} |
| 국가 | {result['n_countries']} |
| 클러스터(작품×국가) | {result['n_clusters']:,} |
| treatment / control | {result['n_treat']:,} / {result['n_control']:,} |
| treatment 비율 | {result['n_treat'] / result['n']:.1%} |

## 2. 결과

| 지표 | 값 |
|---|---|
| 처치 잔류율 | {result['treat_rate']:.1%} |
| 대조 잔류율 | {result['control_rate']:.1%} |
| 원시 차이 | {result['raw_diff_pp']:+.2f}pp |
| **조정 lift** | **{result['lift_pp']:+.2f}pp** |
| 95% CI | [{result['ci_low_pp']:+.2f}, {result['ci_high_pp']:+.2f}]pp |
| p값(양측) | {result['p_value']:.4f} |

## 3. Futility 판정

| 항목 | 값 |
|---|---|
| 판정 | **{decision}** |
| 근거 | {reason} |

- 판정 규칙: 조정 lift < 2.0pp **그리고** 95% CI 상한 < 5.0pp일 때 중단.
- 이 결과는 `{label}` 기준이다. 실제 파일럿 판정에는 실제 집행 로그와 동결된 분석계획이 필요하다.

## 4. 결정 로그

| 날짜 | 시점 | lift | 95% CI | 판정 | 근거·비고 | 결정자 |
|---|---|---|---|---|---|---|
| {pd.Timestamp.today().date()} | {label} | {result['lift_pp']:+.2f}pp | [{result['ci_low_pp']:+.2f}, {result['ci_high_pp']:+.2f}] | {decision} | {reason} | 본인 |
"""
    out.write_text(report, encoding="utf-8")
    payload = {
        "start": str(start.date()),
        "end": str(end.date()),
        "label": label,
        "model": "LPM: stay_country ~ arm + C(work_week) + C(country), cluster-robust SE",
        "decision": decision,
        "reason": reason,
        **{k: (None if isinstance(v, float) and not np.isfinite(v) else v)
           for k, v in result.items()},
    }
    out.with_suffix(".json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main(start: str, end: str | None, label: str, out: Path | None) -> Path:
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end) if end else start_ts
    if end_ts < start_ts:
        raise SystemExit("--end가 --start보다 빠르다.")

    df = load_outcomes(start_ts, end_ts)
    observed = df[df["status"] == "ok"].copy()
    if observed.empty:
        raise SystemExit("관측된 결과가 없다. outcome 주의 국가 데이터를 확인한다.")
    if set(observed["arm"].unique()) != {"treatment", "control"}:
        raise SystemExit(f"arm 값이 이상하다: {observed['arm'].unique().tolist()}")

    result = fit_lpm(observed)
    out_path = out or REPORTS / "pilot" / f"pilot_futility_{end_ts.date()}.md"
    write_report(result, start_ts, end_ts, label, out_path)

    print(f"분석 {len(observed)}행, 클러스터 {result['n_clusters']}")
    print(f"조정 lift {result['lift_pp']:+.2f}pp "
          f"[{result['ci_low_pp']:+.2f}, {result['ci_high_pp']:+.2f}]")
    print(f"판정: {decide(result)[0]} -> {out_path}")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="4·8주 futility 분석 (국가 단위 LPM)")
    parser.add_argument("--start", required=True, help="첫 배정 주 YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="마지막 배정 주 YYYY-MM-DD")
    parser.add_argument("--label", default="모의 리허설", help="실행 모드 표시")
    parser.add_argument("--out", default=None, help="리포트 경로")
    args = parser.parse_args()
    main(args.start, args.end, args.label, Path(args.out) if args.out else None)
