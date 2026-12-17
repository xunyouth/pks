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

# 홍보 검토 순위: 경계 후보 안에서 순위·조회수·국가 수·50% 근접도의 백분위 가중합.
WEIGHTS = {"rank": 0.30, "views": 0.30, "countries": 0.25, "uncertainty": 0.15}
CAT_ORDER = {"Films (English)": 0, "Films (Non-English)": 1,
             "TV (English)": 2, "TV (Non-English)": 3}
CATEGORY_LABELS = {
    "Films (English)": "영화(영어)",
    "Films (Non-English)": "영화(비영어)",
    "TV (English)": "드라마(영어)",
    "TV (Non-English)": "드라마(비영어)",
}
MODEL_LABELS = {"rf_v3_calibrated": "v3 + 확률 조정", "rf_v3": "v3",
                "rf_v2": "v2", "logistic": "v1 로지스틱"}
FACTOR_LABELS = {
    "순위": "Top 10 순위",
    "주간 조회수": "이번 주 조회수",
    "Top10 국가 수": "Top 10에 든 국가 수",
    "전주 순위": "지난주 순위",
    "순위 변화": "지난주 대비 순위 변화",
    "조회수 변화": "지난주 대비 조회수",
    "연속 주수": "연속 Top 10 주 수",
    "국가 최고 순위": "국가별 최고 순위",
    "국가 중앙 순위": "국가별 중간 순위",
    "국가 순위 편차": "국가별 순위 차이",
    "Top3 국가 비중": "상위 3개국 비중",
    "Top5 국가 비중": "상위 5개국 비중",
    "1위 국가 수": "1위를 한 국가 수",
    "전주 국가 수": "지난주 국가 수",
    "전주 국가 최고 순위": "지난주 국가별 최고 순위",
    "전주 국가 중앙 순위": "지난주 국가별 중간 순위",
    "재진입 간격": "다시 진입까지 걸린 주",
    "누적 주수": "Top 10 누적 주수",
    "과거 최고 순위": "역대 최고 순위",
    "과거 유지율": "과거 생존율",
    "진입 회차": "진입 횟수",
    "시즌 번호": "시즌 수",
    "리미티드 시리즈": "한정 시리즈",
    "멀티 파트": "여러 편",
    "원본/라이선스": "자체 제작/라이선스",
    "연중 주차": "올해 주차",
    "러닝타임": "상영 시간",
    "비영어 영화": "비영어 영화",
    "영어 TV": "영어 드라마",
    "비영어 TV": "비영어 드라마",
    "누적 2~3주": "2~3주째",
    "누적 4~7주": "4~7주째",
    "누적 8~15주": "8~15주째",
    "누적 16주+": "16주 이상",
}
BAND_ORDER = ["위험", "경계", "안정"]
BAND_CLASS = {"위험": "risk", "경계": "edge", "안정": "stable"}

CSS = """
:root{--bg:#0B0B0D;--panel:#121216;--input-bg:#121216;--ctrl-bg:#17171C;--line:#26262B;--line-soft:#1B1B20;--ctrl-border:#2A2A30;--focus-border:#4A4A52;--track-bg:#2A2A30;--sort-fg:#D0D2D6;--fg:#F3F3F4;--mut:#9AA0A6;--dim:#6E7378;--red:#E50914;--amber:#F5C518;--green:#4CC38A;--red-fg:#FF7A7A;--amber-fg:#F5C518;--green-fg:#6FE0AC;color-scheme:dark}
:root[data-theme=light]{--bg:#F7F7F8;--panel:#FFFFFF;--input-bg:#FFFFFF;--ctrl-bg:#FFFFFF;--line:#E3E3E7;--line-soft:#EDEDF0;--ctrl-border:#D4D4D9;--focus-border:#9A9AA2;--track-bg:#E4E4E8;--sort-fg:#3A3D42;--fg:#111114;--mut:#5A5F66;--dim:#8A8F96;--red:#E50914;--amber:#C08400;--green:#2E9E68;--red-fg:#B3121B;--amber-fg:#7A5A00;--green-fg:#0F7A46;color-scheme:light}
*{margin:0;padding:0;box-sizing:border-box}
body{background:var(--bg);color:var(--fg);font-family:"Noto Sans KR","Malgun Gothic",sans-serif;-webkit-font-smoothing:antialiased;word-break:keep-all}
.wrap{max-width:1160px;margin:0 auto;padding:28px 24px 48px}
.top{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--mut);letter-spacing:.02em}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--fg)}
.logo{width:26px;height:26px;background:var(--red);border-radius:5px;display:flex;align-items:center;justify-content:center;font-weight:900;color:#fff;font-size:15px}
.top .sep{color:var(--dim)}
.topright{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.themebar{display:flex;align-items:center;gap:3px;background:var(--input-bg);border:1px solid var(--ctrl-border);border-radius:999px;padding:3px}
.themebtn{background:none;border:0;color:var(--mut);padding:4px 10px;border-radius:999px;font-size:11.5px;font-family:inherit;cursor:pointer}
.themebtn:hover{color:var(--fg)}
.themebtn.active{background:var(--fg);color:var(--bg);font-weight:700}
.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:28px;margin-top:20px}
h1{font-size:32px;line-height:1.25;letter-spacing:-.8px;font-weight:800;max-width:600px}
.hero p{margin-top:8px;color:var(--mut);font-size:14px;line-height:1.6}
.hero-stats{display:flex;gap:28px;text-align:right}
.hero-stats b{display:block;font-size:30px;font-weight:800;letter-spacing:-.8px;color:var(--red)}
.hero-stats span{display:block;margin-top:2px;font-size:12px;color:var(--mut)}
.summary{display:grid;grid-template-columns:auto 1fr;gap:10px;margin-top:12px;align-items:stretch}
.kpis{display:grid;grid-template-columns:repeat(4,auto);background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.kpi{background:none;border:0;border-left:1px solid var(--line);padding:8px 14px;display:flex;flex-direction:column;justify-content:center;gap:2px;text-align:left;font-family:inherit;color:inherit;cursor:pointer;transition:background .15s}
.kpi:hover{background:var(--ctrl-bg)}
.kpi:focus-visible{outline:2px solid var(--focus-border);outline-offset:-2px}
.kpi:first-child{border-left:0}
.kpi .label{font-size:11.5px;color:var(--mut);white-space:nowrap}
.kpi b{font-size:22px;font-weight:800;letter-spacing:-.6px;line-height:1.1;white-space:nowrap}
.kpi small{font-size:11.5px;color:var(--dim);margin-left:2px;font-weight:400}
.bandsec{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:8px 14px;display:flex;flex-direction:column;justify-content:space-between;gap:6px}
.bandhead{display:flex;justify-content:space-between;align-items:baseline;font-size:11.5px;color:var(--mut)}
.bandbar{display:flex;height:6px;border-radius:999px;overflow:hidden;background:var(--line)}
.bandbar i{display:block;height:100%}
.bandbar .risk{background:var(--red)}
.bandbar .edge{background:var(--amber)}
.bandbar .stable{background:var(--green)}
.bandnote{margin-top:6px;font-size:11.5px;color:var(--mut);line-height:1.45}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:4px;vertical-align:1px}
.dot.risk{background:var(--red)}
.dot.edge{background:var(--amber)}
.dot.stable{background:var(--green)}
.sortnote{margin:2px 0 10px;font-size:13.5px;font-weight:500;color:var(--sort-fg);line-height:1.6}
.viewbar{display:inline-flex;gap:2px;margin-top:14px;border-bottom:1px solid var(--line);max-width:100%;overflow-x:auto}
.viewbtn{background:none;border:0;border-bottom:2px solid transparent;margin-bottom:-1px;padding:6px 12px;font-size:13px;font-family:inherit;color:var(--mut);cursor:pointer;white-space:nowrap}
.viewbtn:hover{color:var(--fg)}
.viewbtn.active{color:var(--fg);font-weight:700;border-bottom-color:var(--fg)}
.guide{display:grid;grid-template-columns:repeat(3,1fr);margin-top:12px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.guide > div{padding:8px 14px;border-left:1px solid var(--line)}
.guide > div:first-child{border-left:0;padding-left:0}
.guide span{display:block;font-size:11.5px;color:var(--dim)}
.guide b{display:block;margin-top:2px;font-size:13.5px;font-weight:600}
.advice{display:inline-block;padding:4px 8px;border-radius:6px;font-size:11.5px;font-weight:600;white-space:nowrap}
.advice.a{color:var(--red-fg);background:rgba(229,9,20,.10)}
.advice.b{color:var(--amber-fg);background:rgba(245,197,24,.10)}
.advice.c{color:var(--green-fg);background:rgba(76,195,138,.10)}
section{margin-top:16px}
.sec-head{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap;margin-bottom:8px}
h2{font-size:19px;font-weight:700;letter-spacing:-.3px}
.sec-head .note{font-size:12px;color:var(--mut)}
table{width:100%;border-collapse:collapse}
th{font-size:11.5px;color:var(--dim);font-weight:500;text-align:left;padding:0 8px 7px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:8px;border-bottom:1px solid var(--line-soft);font-size:13.5px;vertical-align:middle}
td.num{font-variant-numeric:tabular-nums;color:var(--mut);white-space:nowrap}
td.title{font-weight:600;line-height:1.3}
.season{display:inline-block;margin-left:5px;padding:1px 5px;border-radius:4px;font-size:10.5px;font-weight:600;color:var(--mut);background:var(--ctrl-bg);border:1px solid var(--line);vertical-align:1px;white-space:nowrap}
td.muted{color:var(--mut);font-size:12.5px}
.probcell{display:flex;align-items:center;gap:8px;justify-content:flex-end}
.track{width:80px;height:6px;background:var(--track-bg);border-radius:3px;overflow:hidden;flex:none}
.track i{display:block;height:100%;border-radius:3px;background:var(--mut)}
.track i.risk{background:var(--red)}
.track i.edge{background:var(--amber)}
.track i.stable{background:var(--green)}
.probcell b{font-variant-numeric:tabular-nums;font-size:13px;min-width:48px;text-align:right}
.chip{display:inline-block;padding:3px 8px;border-radius:999px;font-size:11.5px;font-weight:600;white-space:nowrap}
.chip.risk{color:var(--red-fg);background:rgba(229,9,20,.13)}
.chip.edge{color:var(--amber-fg);background:rgba(245,197,24,.12)}
.chip.stable{color:var(--green-fg);background:rgba(76,195,138,.12)}
.tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.weights{position:relative}
.weights summary{list-style:none;cursor:pointer;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);padding:7px 11px;border-radius:8px;font-size:12.5px;font-weight:600;white-space:nowrap;user-select:none}
.weights summary::-webkit-details-marker{display:none}
.weights summary::after{content:"▾";margin-left:6px;font-size:10px}
.weights[open] summary{color:var(--fg)}
.weights[open] summary::after{content:"▴"}
.weightbox{position:absolute;right:0;top:calc(100% + 6px);z-index:10;background:var(--panel);border:1px solid var(--ctrl-border);border-radius:10px;padding:12px 14px;width:280px;box-shadow:0 8px 24px rgba(0,0,0,.18)}
.weightbox .weighthead{margin-bottom:6px;font-size:11.5px;color:var(--dim)}
.weightbox .wrow{display:flex;justify-content:space-between;gap:16px;padding:3px 0;font-size:12.5px;color:var(--mut)}
.weightbox .wrow b{color:var(--fg);font-variant-numeric:tabular-nums}
.weightbox p{margin:8px 0 0;padding-top:8px;border-top:1px solid var(--line-soft);font-size:11.5px;color:var(--dim);line-height:1.5}
.chips{display:flex;gap:6px}
.chipbtn{background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);padding:6px 11px;border-radius:999px;font-size:12px;cursor:pointer;font-family:inherit}
.chipbtn:hover{color:var(--fg)}
.chipbtn.active{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:700}
input,select{background:var(--input-bg);border:1px solid var(--ctrl-border);color:var(--fg);padding:7px 11px;border-radius:8px;font-size:12.5px;font-family:inherit;outline:none}
option{background:var(--panel);color:var(--fg)}
#cand-sort{min-width:230px;padding-right:28px}
input{width:160px}
input::placeholder{color:var(--dim)}
input:focus,select:focus{border-color:var(--focus-border)}
.tblwrap{overflow-x:auto}
.pager{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-top:14px;font-size:12.5px;color:var(--mut)}
.pager .pages{display:flex;gap:6px}
.pagebtn{min-width:30px;height:30px;padding:0 9px;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);border-radius:8px;font-size:12.5px;font-family:inherit;font-variant-numeric:tabular-nums;cursor:pointer}
.pagebtn:hover:not(:disabled){color:var(--fg)}
.pagebtn.active{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:700}
.pagebtn:disabled{opacity:.35;cursor:default}
.empty{padding:28px;text-align:center;color:var(--dim);font-size:13px}
.factors{display:flex;flex-wrap:wrap;gap:5px}
.factor{display:inline-flex;align-items:center;gap:4px;padding:3px 7px;border-radius:6px;font-size:11.5px;white-space:nowrap}
.factor.up{color:var(--green-fg);background:rgba(76,195,138,.10)}
.factor.down{color:var(--red-fg);background:rgba(229,9,20,.10)}
.factor b{font-weight:700;font-variant-numeric:tabular-nums}
.foot{margin-top:28px;padding-top:16px;border-top:1px solid var(--line);font-size:12px;color:var(--dim);line-height:1.7}
.foot a{color:var(--mut)}
@media (max-width:900px){
 .wrap{padding:14px 14px 28px}
 .top{flex-direction:column;align-items:flex-start;gap:6px;font-size:11px}
 .hero{flex-direction:column;align-items:flex-start;gap:12px;margin-top:14px;width:100%;max-width:100%}
 .hero > div{width:100%;max-width:100%;min-width:0}
 .hero-stats{text-align:left;gap:20px}
 .hero-stats b{font-size:26px}
 .summary{grid-template-columns:1fr}
 .kpis{grid-template-columns:repeat(2,1fr)}
 .kpi{padding:8px 10px}
 .kpi:nth-child(3){border-left:0}
 .kpi:nth-child(n+3){border-top:1px solid var(--line)}
 h1{font-size:24px;letter-spacing:-0.6px;max-width:100%}
 .hero p{font-size:13.5px;max-width:100%}
 .sec-head{flex-direction:column;align-items:flex-start;gap:8px}
 .tools{width:100%}
 #cand-sort{width:100%;min-width:0}
 .weights{width:100%}
 .weightbox{position:static;width:100%;margin-top:6px;box-shadow:none}
 input{flex:1;min-width:120px}
 .guide{grid-template-columns:1fr}
 .guide > div{border-left:0;padding:8px 0}
 .guide > div + div{border-top:1px solid var(--line)}
 .tblwrap{overflow-x:visible}
 table,thead,tbody,tr,td{display:block;width:100%}
 thead{display:none}
 tbody tr{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:8px}
 tbody td{border-bottom:0;padding:3px 0}
 #cand-rows tr{display:grid;grid-template-columns:auto 1fr auto;gap:4px 10px;align-items:center}
 #cand-rows td:nth-child(1){grid-column:1;grid-row:1;font-size:12px}
 #cand-rows td:nth-child(2){grid-column:2 / -1;grid-row:1}
 #cand-rows td:nth-child(3){grid-column:1 / -1;grid-row:2;padding-top:6px}
 #cand-rows td:nth-child(3) .probcell{justify-content:flex-start}
 #cand-rows td:nth-child(3) .track{flex:1;max-width:none}
 #cand-rows td:nth-child(3) b{min-width:auto}
 #cand-rows td:nth-child(4){grid-column:1 / -1;grid-row:3;padding-top:6px}
 #cand-rows td:nth-child(5){grid-column:1 / -1;grid-row:4}
 #cand-rows td:nth-child(6){grid-column:1 / -1;grid-row:5;padding-top:6px}
 #rows tr{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center}
 #rows td:nth-child(1){order:1;width:auto}
 #rows td:nth-child(2){order:2;flex:1;min-width:0}
 #rows td:nth-child(3){order:3;flex:0 0 100%;font-size:12px}
 #rows td:nth-child(4),#rows td:nth-child(5),#rows td:nth-child(6){order:4;width:auto;font-size:12px}
 #rows td:nth-child(4)::after{content:"위"}
 #rows td:nth-child(6)::before{content:"조회 "}
 #rows td:nth-child(7){order:5;flex:0 0 100%;padding-top:4px}
 #rows td:nth-child(7) .probcell{justify-content:flex-start}
 #rows td:nth-child(7) .track{flex:1;max-width:none}
 #rows td:nth-child(7) b{min-width:auto}
}
"""

JS = """
const CAT_ORDER = {"Films (English)":0,"Films (Non-English)":1,"TV (English)":2,"TV (Non-English)":3};
const BAND_CLASS = {"위험":"risk","경계":"edge","안정":"stable"};
const BAND_LABEL = {"위험":"위험","경계":"후보","안정":"안정"};
const state = {band:"all", q:"", sort:"default", page:1};
const PAGE_SIZE = 10;
const tbody = document.getElementById("rows");
const empty = document.getElementById("empty");
const pager = document.getElementById("pager");
const qInput = document.getElementById("q");
const secCand = document.getElementById("sec-cand");
const secAll = document.getElementById("sec-all");
const viewBtns = document.querySelectorAll(".viewbtn");

const themeBtns = document.querySelectorAll(".themebtn");
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
function themePref(){
  try { return localStorage.getItem("dashboard-theme") || "system"; } catch(e) { return "system"; }
}
function applyTheme(pref){
  const dark = pref === "dark" || (pref === "system" && systemDark.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  themeBtns.forEach(b => b.classList.toggle("active", b.dataset.themeOpt === pref));
}
themeBtns.forEach(b => b.addEventListener("click", () => {
  try { localStorage.setItem("dashboard-theme", b.dataset.themeOpt); } catch(e) {}
  applyTheme(b.dataset.themeOpt);
}));
systemDark.addEventListener("change", () => {
  if (themePref() === "system") applyTheme("system");
});
applyTheme(themePref());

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
      const hay = (r.title + " " + (r.season || "") + " " + (r.cat_label || r.category) + " " + r.category).toLowerCase();
      if (!hay.includes(state.q)) return false;
    }
    return true;
  });
  if (state.sort === "prob-asc") list.sort((a,b) => a.prob - b.prob);
  else if (state.sort === "prob-desc") list.sort((a,b) => b.prob - a.prob);
  else list.sort((a,b) => (CAT_ORDER[a.category]-CAT_ORDER[b.category]) || (a.rank-b.rank));

  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  state.page = Math.min(Math.max(1, state.page), pages);
  const start = (state.page - 1) * PAGE_SIZE;
  const view = list.slice(start, start + PAGE_SIZE);

  tbody.innerHTML = view.map(r => {
    const cls = BAND_CLASS[r.band];
    return `<tr>
      <td><span class="chip ${cls}">${BAND_LABEL[r.band]}</span></td>
      <td class="title">${esc(r.title)}${r.season ? ` <span class="season">${esc(r.season)}</span>` : ""}</td>
      <td class="muted">${esc(r.cat_label || r.category)}</td>
      <td class="num">${r.rank}</td>
      <td class="num">${r.countries}개국</td>
      <td class="num">${fmtViews(r.views)}</td>
      <td><div class="probcell"><div class="track"><i class="${cls}" style="width:${(r.prob*100).toFixed(1)}%"></i></div><b>${(r.prob*100).toFixed(1)}%</b></div></td>
    </tr>`;
  }).join("");
  empty.hidden = list.length > 0;
  renderPager(list.length, pages, start, view.length);
}
function renderPager(total, pages, start, shown){
  if (!total){ pager.innerHTML = ""; return; }
  let html = `<span>${start + 1}–${start + shown} / ${total}작품</span><div class="pages">`;
  html += `<button class="pagebtn" data-page="${state.page - 1}" ${state.page === 1 ? "disabled" : ""} aria-label="이전 페이지">‹</button>`;
  for (let p = 1; p <= pages; p++){
    html += `<button class="pagebtn${p === state.page ? " active" : ""}" data-page="${p}" aria-current="${p === state.page ? "page" : "false"}">${p}</button>`;
  }
  html += `<button class="pagebtn" data-page="${state.page + 1}" ${state.page === pages ? "disabled" : ""} aria-label="다음 페이지">›</button></div>`;
  pager.innerHTML = html;
}
pager.addEventListener("click", e => {
  const btn = e.target.closest(".pagebtn");
  if (!btn || btn.disabled) return;
  state.page = Number(btn.dataset.page);
  render();
});
const chipBtns = document.querySelectorAll(".chipbtn");
function setBand(band){
  chipBtns.forEach(b => b.classList.toggle("active", b.dataset.band === band));
  state.band = band;
  state.page = 1;
  render();
}
chipBtns.forEach(btn => btn.addEventListener("click", () => setBand(btn.dataset.band)));
qInput.addEventListener("input", e => {
  state.q = e.target.value.trim().toLowerCase();
  state.page = 1;
  render();
});
document.getElementById("sort").addEventListener("change", e => {
  state.sort = e.target.value;
  state.page = 1;
  render();
});

function setView(v){
  viewBtns.forEach(b => {
    const on = b.dataset.view === v;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", on ? "true" : "false");
  });
  secCand.hidden = v === "all";
  secAll.hidden = v === "cand";
}
function clearSearch(){
  state.q = "";
  if (qInput) qInput.value = "";
}
viewBtns.forEach(b => b.addEventListener("click", () => {
  if (b.dataset.view === "all") {
    clearSearch();
    setBand("all");
  }
  setView(b.dataset.view);
}));
document.querySelectorAll(".kpi[data-kpi-band]").forEach(btn => {
  btn.addEventListener("click", () => {
    clearSearch();
    setBand(btn.dataset.kpiBand);
    setView("all");
  });
});

const candBody = document.getElementById("cand-rows");
const candSort = document.getElementById("cand-sort");
candSort.addEventListener("change", () => {
  const key = candSort.value;
  const rows = Array.from(candBody.querySelectorAll("tr"));
  rows.sort((a, b) => {
    if (key === "ab-asc") return Number(a.dataset.ab) - Number(b.dataset.ab);
    if (key === "mkt-desc") return Number(b.dataset.mkt) - Number(a.dataset.mkt);
    if (key === "prob-desc") return Number(b.dataset.prob) - Number(a.dataset.prob);
    if (key === "prob-asc") return Number(a.dataset.prob) - Number(b.dataset.prob);
    if (key === "rank-asc") return Number(a.dataset.rank) - Number(b.dataset.rank);
    if (key === "views-desc") return Number(b.dataset.views) - Number(a.dataset.views);
    if (key === "countries-desc") return Number(b.dataset.countries) - Number(a.dataset.countries);
    return 0;
  });
  rows.forEach(r => candBody.appendChild(r));
});

const weights = document.querySelector(".weights");
if (weights) {
  document.addEventListener("click", e => {
    if (weights.open && !weights.contains(e.target)) weights.open = false;
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && weights.open) weights.open = false;
  });
}

setView("cand");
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
    """경계 후보 안 마케팅 검토용 백분위 가중합. 값이 클수록 먼저 본다."""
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


def official_priority(edge: pd.DataFrame) -> pd.Series:
    """targets.py와 같은 실험 배정 우선순위. 1이 50%에 가장 가깝다."""
    ordered = edge.assign(distance_to_0_5=(edge["prob"] - 0.5).abs()).sort_values(
        ["distance_to_0_5", "prob", "category", "weekly_rank"],
        ascending=[True, True, True, True],
    )
    priority = {idx: i for i, idx in enumerate(ordered.index, start=1)}
    return pd.Series(edge.index.map(priority), index=edge.index)


def fmt_man(views: float) -> str:
    if pd.isna(views):
        return "-"
    return f"{round(views / 10_000):,}만"


def fmt_prob(prob: float) -> str:
    return f"{prob * 100:.1f}%"


def season_suffix(row: pd.Series) -> str:
    """작품명과 겹치지 않는 시즌 표기를 짧게 만든다."""
    show = str(row["show_title"]).strip()
    season = row.get("season_title")
    if pd.isna(season):
        return ""
    season = str(season).strip()
    if not season or season == show or season.lower() in {"n/a", "na", "none", "nan"}:
        return ""
    prefix = show + ":"
    suffix = season[len(prefix):].strip() if season.startswith(prefix) else season
    if m := re.fullmatch(r"Season\s+(\d+)", suffix, re.I):
        return f"시즌 {m.group(1)}"
    if suffix.lower() == "limited series":
        return "리미티드 시리즈"
    dt = pd.to_datetime(suffix, errors="coerce")
    if pd.notna(dt):
        return f"{dt.month}월 {dt.day}일"
    return suffix


def factor_cells(shap_row: pd.Series | None) -> tuple[str, str]:
    """확률을 올린·내린 이유 상위 2개를 배지 HTML로 만든다."""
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
            f"<span class=\"factor {cls}\">{html.escape(FACTOR_LABELS.get(str(name), str(name)))}"
            f"<b>{value * 100:+.1f}</b></span>"
            for name, value in series.items())

    return chips(ups, "up"), chips(downs, "down")


def candidate_rows(edge: pd.DataFrame, shap: pd.DataFrame | None) -> str:
    if edge.empty:
        return ""
    shap_lookup: dict[tuple[str, str, int], pd.Series] = {}
    shap_fallback: dict[tuple[str, str], pd.Series] = {}
    if shap is not None:
        for _, row in shap.iterrows():
            key = (str(row["title"]), str(row["category"]))
            shap_fallback[key] = row
            if pd.notna(row.get("rank")):
                shap_lookup[(key[0], key[1], int(row["rank"]))] = row

    ordered = edge.sort_values("ab_priority")
    rows = []
    for _, r in ordered.iterrows():
        key = (str(r["show_title"]), str(r["category"]))
        shap_row = shap_lookup.get((key[0], key[1], int(r["weekly_rank"])))
        if shap_row is None:
            shap_row = shap_fallback.get(key)
        ups, downs = factor_cells(shap_row)
        season = season_suffix(r)
        season_html = f' <span class="season">{html.escape(season)}</span>' if season else ""
        rows.append(
            f'<tr data-ab="{int(r["ab_priority"])}" data-mkt="{r["mkt"]:.4f}" '
            f'data-prob="{r["prob"]:.4f}" '
            f'data-rank="{int(r["weekly_rank"])}" data-views="{float(r["weekly_views"]):.0f}" '
            f'data-countries="{int(r["n_countries"])}">'
            f'<td class="num">{int(r["ab_priority"]):02d}</td>'
            f'<td><div class="title">{html.escape(str(r["show_title"]))}{season_html}</div>'
            f'<div class="muted">{html.escape(CATEGORY_LABELS.get(str(r["category"]), str(r["category"])))} · {int(r["weekly_rank"])}위 · '
            f'{int(r["n_countries"])}개국 · {fmt_man(float(r["weekly_views"]))}</div></td>'
            f'<td><div class="probcell"><div class="track"><i class="edge" '
            f'style="width:{r["prob"] * 100:.1f}%"></i></div><b>{fmt_prob(float(r["prob"]))}</b></div></td>'
            f'<td><div class="factors">{ups}</div></td>'
            f'<td><div class="factors">{downs}</div></td>'
            f'<td><span class="advice b">홈 화면 1자리 + 국가별 앱 알림</span></td></tr>\n')
    return "".join(rows)


def rows_json(df: pd.DataFrame) -> str:
    rows = [{"title": str(r["show_title"]), "season": season_suffix(r),
             "category": str(r["category"]),
             "cat_label": CATEGORY_LABELS.get(str(r["category"]), str(r["category"])),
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
        edge["ab_priority"] = official_priority(edge)
    edge_count = len(edge)
    model_version = str(scores["model_version"].iloc[0])
    model_label = MODEL_LABELS.get(model_version, model_version)

    hero_stats = ""
    if "accuracy" in stats:
        hero_stats += f'<div title="전체 작품이 다음 주에 남을지 떠날지를 맞힌 비율"><b>{stats["accuracy"]:.1%}</b><span>2026년 검증 정확도</span></div>'
    if "auc" in stats:
        hero_stats += f'<div title="AUC라고도 하며, 1에 가까울수록 남음/떠남을 잘 구분합니다"><b>{stats["auc"]:.4f}</b><span>예측 구분력</span></div>'
    hero_stats = f'<div class="hero-stats">{hero_stats}</div>' if hero_stats else ""

    if "edge_stay" in stats:
        edge_note = f' &nbsp;|&nbsp; 2026년 검증에서 후보가 실제로 남은 비율 {stats["edge_stay"]:.1%}'
    else:
        edge_note = ""

    if shap is None:
        factor_note = "<div class=\"bandnote\">이번 주는 확률을 올리거나 내린 이유 데이터가 없어 표시하지 않습니다.</div>"
    else:
        factor_note = "<div class=\"bandnote\">이유는 확률을 조정하기 전 모델이 계산한 값 기준으로, 가장 크게 올린/내린 이유 2개입니다.</div>"

    if edge_count:
        candidate_section = f"""
    <div class="sortnote">기본 우선순위는 남을 확률 50%에 가까운 순입니다. “홍보 검토 순위”는 순위·조회수·국가 수·50% 근접도를 가중 합산합니다.</div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>우선순위</th><th>작품</th><th style="text-align:right">남을 확률</th><th>확률 올린 이유</th><th>확률 내린 이유</th><th>실험 방법</th></tr></thead>
        <tbody id="cand-rows">
{candidate_rows(edge, shap)}        </tbody>
      </table>
    </div>
    {factor_note}
    <div class="bandnote">실험 방법: 홈 화면 1자리 + 국가별 앱 알림 1회. 비교군: 기존 운영. 전 세계 SNS는 쓰지 않습니다.</div>
    <div class="bandnote">홍보 강도나 국가별 SNS 채널을 나누는 것은 이번 실험 계획에 없습니다.</div>
    <div class="bandnote">홍보 효과와 '한 작품을 더 남게 할 때 드는 비용'은 12주 실험으로 확인할 예정입니다(현재는 가상 연습).</div>"""
    else:
        candidate_section = """
    <div class="tblwrap">
      <table>
        <thead><tr><th>우선순위</th><th>작품</th><th style="text-align:right">남을 확률</th><th>확률 올린 이유</th><th>확률 내린 이유</th><th>실험 방법</th></tr></thead>
        <tbody id="cand-rows"></tbody>
      </table>
    </div>
    <div class="empty">이번 주는 후보(남을 확률 30~70%) 작품이 없습니다.</div>"""

    doc = (
        "<!DOCTYPE html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        '<script>(function(){var p="system";try{p=localStorage.getItem("dashboard-theme")||"system"}catch(e){}var d=p==="dark"||(p==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light";})();</script>\n'
        f"<title>넷플릭스 Top 10, 다음 주에도 남을까 · {week} 주간 대시보드</title>\n"
        "<style>" + CSS + "</style>\n</head>\n<body>\n<div class=\"wrap\">\n"
        f"""  <div class="top">
    <div class="brand"><span class="logo">N</span> NETFLIX TOP 10 <span class="sep">·</span> 주간 대시보드</div>
    <div class="topright">
      <div>{week} 주 · 모델 {model_label} · {total}작품</div>
      <div class="themebar" role="group" aria-label="화면 테마">
        <button class="themebtn" data-theme-opt="system">시스템</button>
        <button class="themebtn" data-theme-opt="light">라이트</button>
        <button class="themebtn" data-theme-opt="dark">다크</button>
      </div>
    </div>
  </div>

  <div class="hero">
    <div>
      <h1>이번 주, 홍보는 어디에 먼저 쓸까</h1>
      <p>다음 주에도 Top 10에 남을 확률을 계산했습니다. 남을 확률 30~70%인 후보 {edge_count}개를 먼저 봅니다.</p>
    </div>
    {hero_stats}
  </div>

  <div class="guide">
    <div><span>무엇에 쓰나</span><b>월요일 홍보 후보 확인</b></div>
    <div><span>언제 갱신되나</span><b>매주 새 Top 10 · 이 화면은 {week}</b></div>
    <div><span>후보란</span><b>남을 확률 30~70%인 작품 {edge_count}개</b></div>
  </div>

  <div class="summary">
    <div class="kpis">
      <button type="button" class="kpi" data-kpi-band="all"><span class="label">이번 주 작품</span><b>{total}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="안정"><span class="label">안정 · 70% 이상</span><b style="color:var(--green)">{counts["안정"]}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="경계"><span class="label">후보 · 30~70%</span><b style="color:var(--amber)">{counts["경계"]}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="위험"><span class="label">위험 · 30% 미만</span><b style="color:var(--red)">{counts["위험"]}<small>개</small></b></button>
    </div>

    <div class="bandsec">
      <div class="bandhead"><span>이번 주 상태별 비율 · 남을 확률 기준</span><span>{total}작품 기준</span></div>
      <div class="bandbar" role="img" aria-label="위험 {counts["위험"]}, 후보 {counts["경계"]}, 안정 {counts["안정"]}">
        <i class="risk" style="width:{width_share(counts["위험"], total)}%"></i>
        <i class="edge" style="width:{width_share(counts["경계"], total)}%"></i>
        <i class="stable" style="width:{width_share(counts["안정"], total)}%"></i>
      </div>
      <div class="bandnote"><i class="dot risk" aria-hidden="true"></i>위험 {counts["위험"]} · <i class="dot edge" aria-hidden="true"></i>후보 {counts["경계"]} · <i class="dot stable" aria-hidden="true"></i>안정 {counts["안정"]}{edge_note}</div>
    </div>
  </div>

  <div class="viewbar" role="tablist" aria-label="섹션 보기">
    <button class="viewbtn active" role="tab" aria-selected="true" aria-controls="sec-cand" data-view="cand">홍보 후보 {edge_count}</button>
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-all" data-view="all">전체 {total}작품</button>
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-cand sec-all" data-view="both">함께 보기</button>
  </div>

  <section id="sec-cand">
    <div class="sec-head">
      <h2>홍보 후보 {edge_count}개, 확률과 이유</h2>
      <div class="tools">
        <select id="cand-sort" aria-label="홍보 후보 정렬">
          <option value="ab-asc">우선순위(기본)</option>
          <option value="mkt-desc">홍보 검토 순위</option>
          <option value="prob-desc">남을 확률 높은 순</option>
          <option value="prob-asc">남을 확률 낮은 순</option>
          <option value="rank-asc">Top 10 순위 높은 순</option>
          <option value="views-desc">이번 주 조회수 많은 순</option>
          <option value="countries-desc">Top 10 국가 많은 순</option>
        </select>
        <details class="weights">
          <summary title="홍보 검토 순위 가중치">가중치</summary>
          <div class="weightbox">
            <div class="weighthead">홍보 검토 순위 구성</div>
            <div class="wrow"><span>Top 10 순위</span><b>30%</b></div>
            <div class="wrow"><span>이번 주 조회수</span><b>30%</b></div>
            <div class="wrow"><span>Top 10 국가 수</span><b>25%</b></div>
            <div class="wrow"><span>50% 근접도</span><b>15%</b></div>
            <p>각 항목은 후보 {edge_count}개 안 상대 순위 기준입니다.</p>
          </div>
        </details>
      </div>
    </div>{candidate_section}
  </section>

  <section id="sec-all" hidden>
    <div class="sec-head">
      <h2>전체 {total}작품</h2>
      <div class="tools">
        <div class="chips">
          <button class="chipbtn active" data-band="all">전체 {total}</button>
          <button class="chipbtn" data-band="경계" title="다음 주에 남을 확률 30~70%">후보 {counts["경계"]}</button>
          <button class="chipbtn" data-band="위험" title="다음 주에 남을 확률 30% 미만">위험 {counts["위험"]}</button>
          <button class="chipbtn" data-band="안정" title="다음 주에 남을 확률 70% 이상">안정 {counts["안정"]}</button>
        </div>
        <input id="q" type="search" placeholder="작품 검색" aria-label="작품 검색">
        <select id="sort" aria-label="전체 작품 정렬">
          <option value="default">종류·순위</option>
          <option value="prob-asc">확률 낮은 순</option>
          <option value="prob-desc">확률 높은 순</option>
        </select>
      </div>
    </div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>상태</th><th>작품</th><th>종류</th><th>순위</th><th>국가</th><th>이번 주 조회수</th><th style="text-align:right">남을 확률</th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
    <div class="empty" id="empty" hidden>조건에 맞는 작품이 없습니다.</div>
    <div class="pager" id="pager"></div>
  </section>

  <div class="foot">
    데이터: Netflix Tudum Top 10 · {week} 주 {total}작품 · 모델 {model_label}<br>
    확률은 홍보를 하지 않았을 때 다음 주에도 Top 10에 남을 확률입니다. 홍보 때문에 생긴 효과는 아닙니다. 기본 정렬은 우선순위(남을 확률 50%에 가까운 순)이고, “홍보 검토 순위”는 보조 정렬입니다.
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
