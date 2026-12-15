"""주간 채점 결과를 정적 HTML 대시보드로 만든다.

실행:
    python -m src.build_dashboard --week 2026-12-06
    python -m src.build_dashboard            # data/processed의 최신 주

입력:
    data/processed/stay_scores_<주>.csv       필수 (채점 결과)
    data/processed/promo_shap_<주>.csv        선택 (경계 후보 요인 설명)
    reports/model_calibration.md              선택 (검증 2026 지표)

산출물:
    reports/dashboard_<주>.html
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

# 마케팅 우선순위: 경계 후보 안에서 순위·조회수·국가 수·불확실성(50%에 가까울수록 높음)의 백분위 가중합.
WEIGHTS = {"rank": 0.30, "views": 0.30, "countries": 0.25, "uncertainty": 0.15}
CAT_ORDER = {"Films (English)": 0, "Films (Non-English)": 1,
             "TV (English)": 2, "TV (Non-English)": 3}
MODEL_LABELS = {"rf_v3_calibrated": "v3 + 보정", "rf_v3": "v3",
                "rf_v2": "v2", "logistic": "v1 로지스틱"}
BAND_ORDER = ["위험", "경계", "안정"]
BAND_CLASS = {"위험": "risk", "경계": "edge", "안정": "stable"}

CSS = """
:root{--bg:#0B0B0D;--panel:#121216;--line:#26262B;--fg:#F3F3F4;--mut:#9AA0A6;--dim:#6E7378;--red:#E50914;--amber:#F5C518;--green:#4CC38A}
*{margin:0;padding:0;box-sizing:border-box}
body{background:var(--bg);color:var(--fg);font-family:"Noto Sans KR","Malgun Gothic",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1240px;margin:0 auto;padding:36px 28px 60px}
.top{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--mut);letter-spacing:.02em}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--fg)}
.logo{width:26px;height:26px;background:var(--red);border-radius:5px;display:flex;align-items:center;justify-content:center;font-weight:900;color:#fff;font-size:15px}
.top .sep{color:var(--dim)}
.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;margin-top:34px}
h1{font-size:40px;line-height:1.25;letter-spacing:-1.2px;font-weight:800;max-width:640px}
.hero p{margin-top:12px;color:var(--mut);font-size:15px;line-height:1.6}
.hero-stats{display:flex;gap:36px;text-align:right}
.hero-stats b{display:block;font-size:36px;font-weight:800;letter-spacing:-1px;color:var(--red)}
.hero-stats span{display:block;margin-top:2px;font-size:12px;color:var(--mut)}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:30px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 20px}
.kpi .label{font-size:12px;color:var(--mut)}
.kpi b{display:block;margin-top:6px;font-size:38px;font-weight:800;letter-spacing:-1px;line-height:1.1}
.kpi small{font-size:12px;color:var(--dim);margin-left:4px;font-weight:400}
.bandsec{margin-top:26px}
.bandhead{display:flex;justify-content:space-between;align-items:baseline;font-size:12px;color:var(--mut);margin-bottom:8px}
.bandbar{display:flex;height:16px;border-radius:8px;overflow:hidden;background:var(--line)}
.bandbar i{display:block;height:100%}
.bandbar .risk{background:var(--red)}
.bandbar .edge{background:var(--amber)}
.bandbar .stable{background:var(--green)}
.bandnote{margin-top:8px;font-size:13.5px;color:var(--mut);line-height:1.7}
.sortnote{margin:6px 0 16px;font-size:15.5px;font-weight:500;color:#D0D2D6;line-height:1.6}
.guide{display:grid;grid-template-columns:repeat(3,1fr);margin-top:26px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.guide > div{padding:14px 18px;border-left:1px solid var(--line)}
.guide > div:first-child{border-left:0;padding-left:0}
.guide span{display:block;font-size:11.5px;color:var(--dim)}
.guide b{display:block;margin-top:4px;font-size:13.5px;font-weight:600}
.advice{display:inline-block;padding:4px 8px;border-radius:6px;font-size:11.5px;font-weight:600;white-space:nowrap}
.advice.a{color:#FF7A7A;background:rgba(229,9,20,.10)}
.advice.b{color:#F5C518;background:rgba(245,197,24,.10)}
.advice.c{color:#6FE0AC;background:rgba(76,195,138,.10)}
section{margin-top:38px}
.sec-head{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap;margin-bottom:12px}
h2{font-size:22px;font-weight:700;letter-spacing:-.4px}
.sec-head .note{font-size:12px;color:var(--mut)}
table{width:100%;border-collapse:collapse}
th{font-size:12px;color:var(--dim);font-weight:500;text-align:left;padding:0 8px 9px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:10px 8px;border-bottom:1px solid #1B1B20;font-size:14px;vertical-align:middle}
td.num{font-variant-numeric:tabular-nums;color:var(--mut);white-space:nowrap}
td.title{font-weight:600;line-height:1.35}
td.muted{color:var(--mut);font-size:13px}
.probcell{display:flex;align-items:center;gap:10px;justify-content:flex-end}
.track{width:96px;height:6px;background:#2A2A30;border-radius:3px;overflow:hidden;flex:none}
.track i{display:block;height:100%;border-radius:3px;background:var(--mut)}
.track i.risk{background:var(--red)}
.track i.edge{background:var(--amber)}
.track i.stable{background:var(--green)}
.probcell b{font-variant-numeric:tabular-nums;font-size:13px;min-width:48px;text-align:right}
.chip{display:inline-block;padding:3px 8px;border-radius:999px;font-size:11.5px;font-weight:600;white-space:nowrap}
.chip.risk{color:#FF7A7A;background:rgba(229,9,20,.13)}
.chip.edge{color:#F5C518;background:rgba(245,197,24,.12)}
.chip.stable{color:#6FE0AC;background:rgba(76,195,138,.12)}
.tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.chips{display:flex;gap:6px}
.chipbtn{background:#17171C;border:1px solid #2A2A30;color:var(--mut);padding:6px 11px;border-radius:999px;font-size:12px;cursor:pointer;font-family:inherit}
.chipbtn:hover{color:var(--fg)}
.chipbtn.active{background:var(--fg);color:#0B0B0D;border-color:var(--fg);font-weight:700}
input,select{background:#121216;border:1px solid #2A2A30;color:var(--fg);padding:7px 11px;border-radius:8px;font-size:12.5px;font-family:inherit;outline:none}
#cand-sort{min-width:230px;padding-right:28px}
input{width:160px}
input:focus,select:focus{border-color:#4A4A52}
.tblwrap{overflow-x:auto}
.empty{padding:28px;text-align:center;color:var(--dim);font-size:13px}
.factors{display:flex;flex-wrap:wrap;gap:5px}
.factor{display:inline-flex;align-items:center;gap:4px;padding:3px 7px;border-radius:6px;font-size:11.5px;white-space:nowrap}
.factor.up{color:#6FE0AC;background:rgba(76,195,138,.10)}
.factor.down{color:#FF7A7A;background:rgba(229,9,20,.10)}
.factor b{font-weight:700;font-variant-numeric:tabular-nums}
.foot{margin-top:40px;padding-top:18px;border-top:1px solid var(--line);font-size:12px;color:var(--dim);line-height:1.7}
.foot a{color:var(--mut)}
@media (max-width:900px){
 .wrap{padding:24px 18px 48px}
 .top{flex-direction:column;align-items:flex-start;gap:8px;font-size:11px}
 .hero{flex-direction:column;align-items:flex-start;gap:18px;margin-top:24px;width:100%;max-width:100%}
 .hero > div{width:100%;max-width:100%;min-width:0}
 .hero-stats{text-align:left;gap:24px}
 .kpis{grid-template-columns:repeat(2,1fr)}
 h1{font-size:28px;letter-spacing:-0.8px;max-width:100%}
 .hero p{font-size:14px;max-width:100%}
 .sec-head{flex-direction:column;align-items:flex-start;gap:10px}
 .tools{width:100%}
 input{width:130px}
 .guide{grid-template-columns:1fr}
 .guide > div{border-left:0;padding:10px 0}
 .guide > div + div{border-top:1px solid var(--line)}
 table{min-width:820px}
 .track{width:64px}
}
"""

JS = """
const CAT_ORDER = {"Films (English)":0,"Films (Non-English)":1,"TV (English)":2,"TV (Non-English)":3};
const BAND_CLASS = {"위험":"risk","경계":"edge","안정":"stable"};
const state = {band:"all", q:"", sort:"default"};
const tbody = document.getElementById("rows");
const empty = document.getElementById("empty");

function esc(s){
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function fmtViews(v){
  return Math.round(v/10000).toLocaleString("ko-KR") + "만";
}
function render(){
  let list = ROWS.filter(r => {
    if (state.band !== "all" && r.band !== state.band) return false;
    if (state.q) {
      const hay = (r.title + " " + r.category).toLowerCase();
      if (!hay.includes(state.q)) return false;
    }
    return true;
  });
  if (state.sort === "prob-asc") list.sort((a,b) => a.prob - b.prob);
  else if (state.sort === "prob-desc") list.sort((a,b) => b.prob - a.prob);
  else list.sort((a,b) => (CAT_ORDER[a.category]-CAT_ORDER[b.category]) || (a.rank-b.rank));

  tbody.innerHTML = list.map(r => {
    const cls = BAND_CLASS[r.band];
    return `<tr>
      <td><span class="chip ${cls}">${r.band}</span></td>
      <td class="title">${esc(r.title)}</td>
      <td class="muted">${esc(r.category)}</td>
      <td class="num">${r.rank}</td>
      <td class="num">${r.countries}개국</td>
      <td class="num">${fmtViews(r.views)}</td>
      <td><div class="probcell"><div class="track"><i class="${cls}" style="width:${(r.prob*100).toFixed(1)}%"></i></div><b>${(r.prob*100).toFixed(1)}%</b></div></td>
    </tr>`;
  }).join("");
  empty.hidden = list.length > 0;
}
document.querySelectorAll(".chipbtn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".chipbtn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.band = btn.dataset.band;
    render();
  });
});
document.getElementById("q").addEventListener("input", e => {
  state.q = e.target.value.trim().toLowerCase();
  render();
});
document.getElementById("sort").addEventListener("change", e => {
  state.sort = e.target.value;
  render();
});

const candBody = document.getElementById("cand-rows");
const candSort = document.getElementById("cand-sort");
candSort.addEventListener("change", () => {
  const key = candSort.value;
  const rows = Array.from(candBody.querySelectorAll("tr"));
  rows.sort((a, b) => {
    if (key === "mkt-desc") return Number(b.dataset.mkt) - Number(a.dataset.mkt);
    if (key === "unc-asc") return Number(a.dataset.unc) - Number(b.dataset.unc);
    if (key === "prob-desc") return Number(b.dataset.prob) - Number(a.dataset.prob);
    if (key === "prob-asc") return Number(a.dataset.prob) - Number(b.dataset.prob);
    if (key === "rank-asc") return Number(a.dataset.rank) - Number(b.dataset.rank);
    if (key === "views-desc") return Number(b.dataset.views) - Number(a.dataset.views);
    if (key === "countries-desc") return Number(b.dataset.countries) - Number(a.dataset.countries);
    return 0;
  });
  rows.forEach(r => candBody.appendChild(r));
});

render();
"""


def latest_week() -> str:
    """data/processed에서 가장 최근 stay_scores_<날짜>.csv의 날짜를 찾는다."""
    weeks = [m.group(1) for p in PROCESSED.glob("stay_scores_*.csv")
             if (m := re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", p.name))]
    if not weeks:
        raise SystemExit("stay_scores_<날짜>.csv가 없습니다. 먼저 python -m src.score_latest를 실행하세요.")
    return max(weeks)


def load_scores(week: str) -> pd.DataFrame:
    path = PROCESSED / f"stay_scores_{week}.csv"
    if not path.exists():
        raise SystemExit(f"채점 결과가 없습니다: {path}")
    df = pd.read_csv(path, encoding="utf-8-sig")
    required = {"week", "category", "weekly_rank", "show_title", "season_title",
                "n_countries", "weekly_views", "prob", "band", "model_version"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"채점 CSV에 필요한 열이 없습니다: {', '.join(sorted(missing))}")
    weeks = df["week"].astype(str).unique()
    if len(weeks) != 1 or weeks[0] != week:
        raise SystemExit(f"채점 CSV의 주가 맞지 않습니다: {weeks.tolist()}")
    return df


def load_shap(week: str) -> pd.DataFrame | None:
    path = PROCESSED / f"promo_shap_{week}.csv"
    if not path.exists():
        return None
    return pd.read_csv(path, encoding="utf-8-sig")


def calibration_stats() -> dict[str, float]:
    """model_calibration.md에서 검증 2026 지표를 읽는다. 없으면 빈 dict."""
    path = REPORTS / "model_calibration.md"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    stats: dict[str, float] = {}

    if m := re.search(r"\| v3 \+ Platt \| (0\.\d+) \|", text):
        stats["auc"] = float(m.group(1))
    if m := re.search(r"\| 경계\(0\.3~0\.7\) \| \d+ \| [\d.]+% \| ([\d.]+)% \|", text):
        stats["edge_stay"] = float(m.group(1)) / 100

    # 3번 절 신뢰도 표에서 0.5 임계값 적중률을 계산한다.
    rows = re.findall(r"\| (0\.\d)~(0\.\d|1\.0) \| (\d+) \| ([\d.]+) \| ([\d.]+) \|", text)
    if rows:
        total = correct = 0.0
        for _, _, count, pred_mean, stay_rate in rows:
            n = float(count)
            rate = float(stay_rate)
            total += n
            correct += n * (rate if float(pred_mean) >= 0.5 else 1 - rate)
        if total:
            stats["accuracy"] = correct / total
    return stats


def marketing_priority(edge: pd.DataFrame) -> pd.Series:
    """경계 후보 안 백분위 가중합. 값이 클수록 먼저 본다."""
    if len(edge) <= 1:
        return pd.Series(1.0, index=edge.index)
    rank_score = edge["weekly_rank"].rank(ascending=False, pct=True)
    views_score = edge["weekly_views"].rank(pct=True)
    countries_score = edge["n_countries"].rank(pct=True)
    uncertainty_score = edge["prob"].sub(0.5).abs().rank(ascending=False, pct=True)
    return (WEIGHTS["rank"] * rank_score
            + WEIGHTS["views"] * views_score
            + WEIGHTS["countries"] * countries_score
            + WEIGHTS["uncertainty"] * uncertainty_score)


def advice_for(prob: float) -> tuple[str, str]:
    if prob < 0.4:
        return "a", "A · SNS 클립으로 밀기"
    if prob < 0.6:
        return "b", "B · 홈 노출 + 리마인드"
    return "c", "C · 작은 넛지로 유지"


def fmt_man(views: float) -> str:
    if pd.isna(views):
        return "-"
    return f"{round(views / 10_000):,}만"


def fmt_prob(prob: float) -> str:
    return f"{prob * 100:.1f}%"


def factor_cells(shap_row: pd.Series | None) -> tuple[str, str]:
    """SHAP 상위 2개 상승·하락 요인을 배지 HTML로 만든다."""
    if shap_row is None:
        return "<span class=\"muted\">-</span>", "<span class=\"muted\">-</span>"
    meta = {"priority", "title", "category", "rank", "cal", "raw"}
    values = shap_row.drop(labels=[c for c in shap_row.index if c in meta])
    values = pd.to_numeric(values, errors="coerce").dropna()
    ups = values[values > 0].nlargest(2)
    downs = values[values < 0].nsmallest(2)

    def chips(series: pd.Series, cls: str) -> str:
        if series.empty:
            return "<span class=\"muted\">-</span>"
        return "".join(
            f"<span class=\"factor {cls}\">{html.escape(str(name))}<b>{value * 100:+.1f}</b></span>"
            for name, value in series.items())

    return chips(ups, "up"), chips(downs, "down")


def candidate_rows(edge: pd.DataFrame, shap: pd.DataFrame | None) -> str:
    if edge.empty:
        return ""
    shap_lookup: dict[tuple[str, str], pd.Series] = {}
    if shap is not None:
        for _, row in shap.iterrows():
            shap_lookup[(str(row["title"]), str(row["category"]))] = row

    ordered = edge.sort_values("mkt", ascending=False)
    rows = []
    for rank_no, (_, r) in enumerate(ordered.iterrows(), start=1):
        shap_row = shap_lookup.get((str(r["show_title"]), str(r["category"])))
        ups, downs = factor_cells(shap_row)
        adv_cls, adv_text = advice_for(float(r["prob"]))
        unc = abs(float(r["prob"]) - 0.5)
        rows.append(
            f'<tr data-mkt="{r["mkt"]:.4f}" data-unc="{unc:.4f}" data-prob="{r["prob"]:.4f}" '
            f'data-rank="{int(r["weekly_rank"])}" data-views="{float(r["weekly_views"]):.0f}" '
            f'data-countries="{int(r["n_countries"])}">'
            f'<td class="num">{rank_no:02d}</td>'
            f'<td><div class="title">{html.escape(str(r["show_title"]))}</div>'
            f'<div class="muted">{html.escape(str(r["category"]))} · {int(r["weekly_rank"])}위 · '
            f'{int(r["n_countries"])}개국 · {fmt_man(float(r["weekly_views"]))}</div></td>'
            f'<td><div class="probcell"><div class="track"><i class="edge" '
            f'style="width:{r["prob"] * 100:.1f}%"></i></div><b>{fmt_prob(float(r["prob"]))}</b></div></td>'
            f'<td><div class="factors">{ups}</div></td>'
            f'<td><div class="factors">{downs}</div></td>'
            f'<td><span class="advice {adv_cls}">{adv_text}</span></td></tr>\n')
    return "".join(rows)


def rows_json(df: pd.DataFrame) -> str:
    rows = [{"title": str(r["show_title"]), "category": str(r["category"]),
             "rank": int(r["weekly_rank"]), "countries": int(r["n_countries"]),
             "views": float(r["weekly_views"]), "prob": float(r["prob"]),
             "band": str(r["band"])} for _, r in df.iterrows()]
    return json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")


def width_share(count: int, total: int) -> str:
    pct = count / total * 100 if total else 0
    return f"{pct:.1f}".rstrip("0").rstrip(".")


def build(week: str, out: Path | None = None) -> Path:
    scores = load_scores(week)
    shap = load_shap(week)
    stats = calibration_stats()

    total = len(scores)
    counts = scores["band"].value_counts().reindex(BAND_ORDER).fillna(0).astype(int)
    edge = scores[scores["band"] == "경계"].copy()
    if not edge.empty:
        edge["mkt"] = marketing_priority(edge)
    edge_count = len(edge)
    model_version = str(scores["model_version"].iloc[0])
    model_label = MODEL_LABELS.get(model_version, model_version)

    hero_stats = ""
    if "accuracy" in stats:
        hero_stats += f'<div><b>{stats["accuracy"]:.0%}</b><span>2026 적중률</span></div>'
    if "auc" in stats:
        hero_stats += f'<div><b>{stats["auc"]:.4f}</b><span>구분 점수 (AUC)</span></div>'
    hero_stats = f'<div class="hero-stats">{hero_stats}</div>' if hero_stats else ""

    if "edge_stay" in stats:
        edge_note = (f'검증 2026 기준 경계 구간의 실제 유지율은 {stats["edge_stay"]:.1%}로, '
                     "남을지 빠질지 갈리는 구간입니다. 확률은 프로모션을 하지 않았을 때의 자연 유지 확률입니다.")
    else:
        edge_note = "경계 구간은 남을지 빠질지 갈리는 구간입니다. 확률은 프로모션을 하지 않았을 때의 자연 유지 확률입니다."

    if shap is None:
        factor_note = "<div class=\"bandnote\">이번 주는 SHAP 파일(promo_shap_&lt;주&gt;.csv)이 없어 요인 설명을 생략했습니다.</div>"
    else:
        factor_note = "<div class=\"bandnote\">점수 근거는 보정 전 모델 점수 기준(SHAP 상위 2개)입니다.</div>"

    if edge_count:
        candidate_section = f"""
    <div class="sortnote">기본 정렬은 마케팅 우선순위입니다.<br>경계 {edge_count}개 안에서 순위 30%, 조회수 30%, 국가 수 25%, 불확실성 15%로 점수를 냅니다.<br>효과 크기 순은 아닙니다.<br>50%에 가까운 순(불확실성)은 정렬에서 따로 볼 수 있습니다.</div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>우선</th><th>작품</th><th style="text-align:right">최종 확률</th><th>점수를 준 요인</th><th>점수를 깎은 요인</th><th>제안</th></tr></thead>
        <tbody id="cand-rows">
{candidate_rows(edge, shap)}        </tbody>
      </table>
    </div>
    {factor_note}
    <div class="bandnote">제안(가설): A(30~40%)는 더 큰 상승이 필요해 SNS 클립으로 밀기, B(40~60%)는 홈 노출 + SNS 리마인드, C(60~70%)는 작은 넛지로 유지.</div>
    <div class="bandnote">국가 50개 이상은 홈 노출, 20개 미만은 현지 SNS 중심. TV는 에피소드, 영화는 예고편, 비영어는 현지어 채널.</div>
    <div class="bandnote">효과와 유지 1건당 비용은 12주 파일럿으로 검증합니다.</div>"""
    else:
        candidate_section = """
    <div class="tblwrap">
      <table>
        <thead><tr><th>우선</th><th>작품</th><th style="text-align:right">최종 확률</th><th>점수를 준 요인</th><th>점수를 깎은 요인</th><th>제안</th></tr></thead>
        <tbody id="cand-rows"></tbody>
      </table>
    </div>
    <div class="empty">이번 주는 경계 구간 작품이 없습니다.</div>"""

    doc = (
        "<!DOCTYPE html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>넷플릭스 Top 10 잔류 예측 · {week} 주간 대시보드</title>\n"
        "<style>" + CSS + "</style>\n</head>\n<body>\n<div class=\"wrap\">\n"
        f"""  <div class="top">
    <div class="brand"><span class="logo">N</span> NETFLIX TOP 10 <span class="sep">·</span> 주간 대시보드</div>
    <div>{week} 주 · 모델 {model_label} · {total}작품</div>
  </div>

  <div class="hero">
    <div>
      <h1>이번 주, 프로모션은 어디에 먼저 쓸까</h1>
      <p>다음 주에도 Top 10에 남을 확률을 계산했습니다. 경계 구간 {edge_count}개를 프로모션 후보로 먼저 봅니다.</p>
    </div>
    {hero_stats}
  </div>

  <div class="guide">
    <div><span>무엇에 쓰나</span><b>월요일 프로모션 후보 확인</b></div>
    <div><span>언제 갱신되나</span><b>매주 새 Top 10 · 이 화면은 {week}</b></div>
    <div><span>후보란</span><b>경계 30~70% 작품 {edge_count}개</b></div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="label">이번 주 작품</div><b>{total}<small>개</small></b></div>
    <div class="kpi"><div class="label">안정 · 70% 이상</div><b style="color:var(--green)">{counts["안정"]}<small>개</small></b></div>
    <div class="kpi"><div class="label">경계 · 30~70%</div><b style="color:var(--amber)">{counts["경계"]}<small>개</small></b></div>
    <div class="kpi"><div class="label">위험 · 30% 미만</div><b style="color:var(--red)">{counts["위험"]}<small>개</small></b></div>
  </div>

  <div class="bandsec">
    <div class="bandhead"><span>이번 주 구간 분포</span><span>{total}작품 기준</span></div>
    <div class="bandbar">
      <i class="risk" style="width:{width_share(counts["위험"], total)}%"></i>
      <i class="edge" style="width:{width_share(counts["경계"], total)}%"></i>
      <i class="stable" style="width:{width_share(counts["안정"], total)}%"></i>
    </div>
    <div class="bandnote">위험 {counts["위험"]} · 경계 {counts["경계"]} · 안정 {counts["안정"]} &nbsp;|&nbsp; {edge_note}</div>
  </div>

  <section>
    <div class="sec-head">
      <h2>프로모션 후보 {edge_count}개, 점수 근거</h2>
      <div class="tools">
        <select id="cand-sort">
          <option value="mkt-desc">마케팅 우선순위</option>
          <option value="unc-asc">불확실성 순 (50% 가까운 순)</option>
          <option value="prob-desc">확률 높은 순</option>
          <option value="prob-asc">확률 낮은 순</option>
          <option value="rank-asc">순위 높은 순</option>
          <option value="views-desc">조회수 많은 순</option>
          <option value="countries-desc">국가 수 많은 순</option>
        </select>
      </div>
    </div>{candidate_section}
  </section>

  <section>
    <div class="sec-head">
      <h2>전체 {total}작품</h2>
      <div class="tools">
        <div class="chips">
          <button class="chipbtn active" data-band="all">전체 {total}</button>
          <button class="chipbtn" data-band="경계">경계 {counts["경계"]}</button>
          <button class="chipbtn" data-band="위험">위험 {counts["위험"]}</button>
          <button class="chipbtn" data-band="안정">안정 {counts["안정"]}</button>
        </div>
        <input id="q" type="search" placeholder="작품 검색">
        <select id="sort">
          <option value="default">카테고리·순위</option>
          <option value="prob-asc">확률 낮은 순</option>
          <option value="prob-desc">확률 높은 순</option>
        </select>
      </div>
    </div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>구간</th><th>작품</th><th>카테고리</th><th>순위</th><th>국가</th><th>주간 조회수</th><th style="text-align:right">유지 확률</th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
    <div class="empty" id="empty" hidden>조건에 맞는 작품이 없습니다.</div>
  </section>

  <div class="foot">
    데이터: Netflix Tudum Top 10 · {week} 주 {total}작품 · 모델 {model_version}<br>
    확률은 프로모션을 하지 않았을 때의 자연 유지 확률이며, 프로모션 인과 효과가 아닙니다. 후보 기본 정렬은 마케팅 우선순위(순위 30%·조회수 30%·국가 수 25%·불확실성 15%)입니다.
  </div>
</div>
"""
        "<script>\nconst ROWS = " + rows_json(scores) + ";\n" + JS + "</script>\n</body>\n</html>\n"
    )

    out = out or (REPORTS / f"dashboard_{week}.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    print(f"저장: {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="주간 채점 결과 HTML 대시보드")
    parser.add_argument("--week", default=None, help="주 (예: 2026-12-06). 생략하면 최신 주")
    parser.add_argument("--out", type=Path, default=None, help="출력 경로 (기본: reports/dashboard_<주>.html)")
    args = parser.parse_args()
    week = args.week or latest_week()
    build(week, args.out)


if __name__ == "__main__":
    main()
