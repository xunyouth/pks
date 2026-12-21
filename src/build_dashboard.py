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
import base64
import html
import json
import re
import sys
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

from src.store import StoreNotConfigured, read_config
from src.title_details import api_key as tmdb_api_key
from src.title_details import details_for, details_for_weeks, fetch_missing, week_entries

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
APP_URL = "https://netflix-top10.streamlit.app"
POSTER_DIR = ROOT / "assets" / "posters"

# Windows 콘솔(cp949)에서 악센트가 있는 작품명을 출력하다 죽지 않게 한다.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")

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
MODEL_LABELS = {"rf_v3_calibrated": "v3(보정)", "rf_v3": "v3",
                "rf_v2": "v2", "logistic": "v1 예전 모델"}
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
    "Top3 국가 비중": "상위 3개국 비율",
    "Top5 국가 비중": "상위 5개국 비율",
    "1위 국가 수": "1위를 한 국가 수",
    "전주 국가 수": "지난주 국가 수",
    "전주 국가 최고 순위": "지난주 국가별 최고 순위",
    "전주 국가 중앙 순위": "지난주 국가별 중간 순위",
    "재진입 간격": "다시 진입까지 걸린 주",
    "누적 주수": "Top 10 누적 주수",
    "과거 최고 순위": "역대 최고 순위",
    "과거 유지율": "과거에 남은 비율",
    "진입 회차": "진입 횟수",
    "시즌 번호": "시즌 수",
    "리미티드 시리즈": "한정 시리즈",
    "멀티 파트": "여러 편",
    "원본/라이선스": "자체 제작/외부 작품",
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
:root{
  --bg:#0A0A0C;--panel:#131317;--panel-soft:#17171C;--input-bg:#101014;--ctrl-bg:#1A1A20;
  --line:#27272E;--line-soft:#1D1D23;--ctrl-border:#303038;--focus-border:#70707C;
  --track-bg:#2A2A32;--row-hover:rgba(255,255,255,.028);--sort-fg:#D2D4D8;
  --fg:#F4F4F5;--mut:#A7ABB2;--dim:#7F848C;
  --red:#E50914;--amber:#F5C518;--green:#4CC38A;
  --red-fg:#FF7A7A;--amber-fg:#F0C64A;--green-fg:#72E0B0;
  --radius:12px;--radius-lg:16px;--shadow:0 18px 48px rgba(0,0,0,.5);
  color-scheme:dark;
}
:root[data-theme=light]{
  --bg:#F6F6F8;--panel:#FFFFFF;--panel-soft:#FAFAFB;--input-bg:#FFFFFF;--ctrl-bg:#F1F1F4;
  --line:#E2E2E7;--line-soft:#EDEDF1;--ctrl-border:#D5D5DB;--focus-border:#9A9AA4;
  --track-bg:#E7E7EB;--row-hover:rgba(17,17,20,.025);--sort-fg:#3A3D42;
  --fg:#111114;--mut:#585D65;--dim:#878C94;
  --red:#D60812;--amber:#B07D00;--green:#22885A;
  --red-fg:#B3121B;--amber-fg:#7A5A00;--green-fg:#0C6E3F;
  --shadow:0 18px 44px rgba(17,17,20,.10);
  color-scheme:light;
}
*{margin:0;padding:0;box-sizing:border-box}
[hidden]{display:none !important}
body{background:var(--bg);color:var(--fg);font-family:"Noto Sans KR","Pretendard","Malgun Gothic",sans-serif;font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased;word-break:keep-all}
::selection{background:rgba(229,9,20,.28)}
a{color:var(--mut)}
button{font-family:inherit}
button:focus-visible,a:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--focus-border);outline-offset:2px}
.wrap{max-width:1240px;margin:0 auto;padding:22px 28px 168px}
.top{display:flex;justify-content:space-between;align-items:center;gap:16px;font-size:12.5px;color:var(--mut);letter-spacing:.01em;padding-bottom:16px;border-bottom:1px solid var(--line-soft)}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;color:var(--fg);letter-spacing:.02em}
.logo{width:26px;height:26px;background:var(--red);border-radius:7px;display:flex;align-items:center;justify-content:center;font-weight:900;color:#fff;font-size:15px;box-shadow:0 4px 14px rgba(229,9,20,.28)}
.top .sep{color:var(--dim)}
.topright{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.themebar{display:flex;align-items:center;gap:2px;background:var(--input-bg);border:1px solid var(--ctrl-border);border-radius:999px;padding:2px}
.themebtn{background:none;border:0;color:var(--mut);padding:5px 11px;border-radius:999px;font-size:12px;cursor:pointer;transition:background .15s,color .15s}
.themebtn:hover{color:var(--fg)}
.themebtn.active{background:var(--fg);color:var(--bg);font-weight:700}
.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;margin-top:28px}
h1{font-size:33px;line-height:1.22;letter-spacing:-.9px;font-weight:800;max-width:640px}
.hero p{margin-top:9px;color:var(--mut);font-size:15px;line-height:1.6;max-width:660px}
.guide-stats{display:flex;flex:none;min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;white-space:nowrap}
.guide-stats .stat{display:flex;flex-direction:column;gap:4px;padding:11px 18px}
.guide-stats .stat + .stat{border-left:1px solid var(--line-soft)}
.guide-stats span{font-size:11.5px;color:var(--dim);font-weight:500}
.guide-stats b{font-size:22px;line-height:1.1;color:var(--fg);font-weight:800;letter-spacing:-.4px;font-variant-numeric:tabular-nums}
.summary{display:grid;grid-template-columns:auto minmax(0,1fr);margin-top:18px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);overflow:hidden}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(112px,auto))}
.kpi{background:none;border:0;border-left:1px solid var(--line-soft);padding:13px 18px;display:flex;flex-direction:column;justify-content:center;gap:3px;text-align:left;font-family:inherit;color:inherit;cursor:pointer;transition:background .15s}
.kpi:first-child{border-left:0}
.kpi:hover{background:var(--row-hover)}
.kpi:focus-visible{outline-offset:-2px}
.kpi .label{font-size:12.5px;color:var(--mut);white-space:nowrap;font-weight:500}
.kpi b{font-size:24px;font-weight:800;letter-spacing:-.6px;line-height:1.05;color:var(--fg);white-space:nowrap;font-variant-numeric:tabular-nums}
.kpi small{font-size:11.5px;color:var(--dim);margin-left:3px;font-weight:500}
.bandsec{display:flex;flex-direction:column;justify-content:center;gap:8px;padding:13px 18px;border-left:1px solid var(--line)}
.bandhead{display:flex;justify-content:space-between;align-items:baseline;gap:12px;font-size:12.5px;color:var(--mut)}
.bandbar{display:flex;height:8px;border-radius:999px;overflow:hidden;background:var(--track-bg)}
.bandbar i{display:block;height:100%}
.bandbar .risk{background:var(--red)}
.bandbar .edge{background:var(--amber)}
.bandbar .stable{background:var(--green)}
.bandnote{margin-top:1px;font-size:12.5px;color:var(--mut);line-height:1.5;display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center}
.bandnote .sep-dot{color:var(--dim)}
.effect-strip{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.effect-strip-card{display:flex;flex-direction:column;gap:3px;padding:12px 16px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);text-align:left;font-family:inherit;color:inherit;cursor:pointer;transition:border-color .15s,background .15s,transform .15s}
.effect-strip-card:hover{border-color:var(--focus-border);background:var(--panel-soft);transform:translateY(-1px)}
.effect-strip-card span{font-size:11.5px;color:var(--dim);font-weight:600}
.effect-strip-card b{font-size:15px;letter-spacing:-.2px;color:var(--fg);font-weight:700}
.effect-strip-card small{font-size:12px;color:var(--mut)}
.effect-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-top:4px}
.effect-card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius-lg);padding:20px 22px}
.effect-card.wide{grid-column:1/-1}
.effect-kicker{font-size:11px;font-weight:700;letter-spacing:.1em;color:var(--dim)}
.effect-title{margin-top:5px;font-size:19px;font-weight:800;letter-spacing:-.35px;line-height:1.35}
.effect-copy{margin-top:9px;font-size:14px;line-height:1.7;color:var(--mut)}
.effect-copy strong{color:var(--fg);font-weight:800}
.effect-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:14px}
.effect-stat{background:var(--panel-soft);border:1px solid var(--line-soft);border-radius:10px;padding:10px 12px}
.effect-stat span{display:block;font-size:11.5px;color:var(--dim)}
.effect-stat b{display:block;margin-top:3px;font-size:21px;font-weight:800;letter-spacing:-.5px;font-variant-numeric:tabular-nums;line-height:1.15}
.effect-stat b small{font-size:11.5px;color:var(--mut);font-weight:500;letter-spacing:0}
.effect-badge{display:inline-flex;align-items:center;gap:6px;margin-top:10px;padding:4px 10px;border-radius:999px;font-size:11.5px;font-weight:700;background:rgba(245,197,24,.12);color:var(--amber-fg)}
.effect-pilot{margin-top:12px;padding:10px 13px;border-radius:10px;background:var(--panel-soft);border:1px solid var(--line-soft);font-size:12.5px;line-height:1.7;color:var(--mut)}
.effect-pilot b{color:var(--fg)}
.effect-list{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.effect-chip{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;background:var(--panel-soft);border:1px solid var(--line);font-size:12px;color:var(--mut)}
.effect-chip b{color:var(--fg);font-variant-numeric:tabular-nums}
.effect-cta{margin-top:14px;background:var(--fg);border:1px solid var(--fg);color:var(--bg);padding:8px 14px;border-radius:9px;font-family:inherit;font-size:12.5px;font-weight:700;cursor:pointer;transition:opacity .15s}
.effect-cta:hover{opacity:.86}
.effect-source{margin-top:11px;font-size:11.5px;color:var(--dim);line-height:1.6}
.picksbar{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:70;display:flex;align-items:center;gap:12px;max-width:calc(100vw - 28px);padding:10px 12px 10px 18px;border:1px solid var(--ctrl-border);border-radius:14px;background:var(--panel);box-shadow:var(--shadow);font-size:12.5px;color:var(--mut);white-space:nowrap}
.picksbar[hidden]{display:none}
.picksbar b{color:var(--fg);font-variant-numeric:tabular-nums;font-weight:800}
.picksbar .picksbar-note{font-size:11.5px;color:var(--dim)}
.picksbar button{background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--fg);padding:7px 12px;border-radius:9px;font-family:inherit;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap;transition:border-color .15s,opacity .15s}
.picksbar button:hover{border-color:var(--focus-border)}
.picksbar button.primary{background:var(--fg);border-color:var(--fg);color:var(--bg)}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:4px;vertical-align:1px}
.dot.risk{background:var(--red)}
.dot.edge{background:var(--amber)}
.dot.stable{background:var(--green)}
.detail-chartbox{width:100%;height:118px;margin-top:4px}
.detail-chartbox svg{width:100%;height:100%;display:block;overflow:visible}
.detail-chartbox text{font-family:inherit}
.cpoint.risk{fill:var(--red)}
.cpoint.edge{fill:var(--amber)}
.cpoint.stable{fill:var(--green)}
.cline{stroke:var(--mut);stroke-width:1.8;fill:none}
.thr{stroke:var(--line);stroke-width:1;stroke-dasharray:3 3}
.ax{stroke:var(--line);stroke-width:1}
.axislabel{fill:var(--dim);font-size:10px}
.sortnote{margin:0 0 12px;padding-left:22px;border-left:2px solid var(--line);font-size:13px;font-weight:500;color:var(--sort-fg);line-height:1.65;list-style:disc}
.sortnote li{margin:0}
.sortnote li + li{margin-top:2px}
.sortnote li::marker{color:var(--dim)}
.layout{display:grid;grid-template-columns:184px minmax(0,1fr);gap:28px;margin-top:22px;align-items:start}
.sidenav{position:sticky;top:18px;display:flex;flex-direction:column;gap:2px;padding:7px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius)}
.viewbtn{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;text-align:left;background:none;border:0;border-radius:9px;padding:9px 11px;font-size:13.5px;font-family:inherit;color:var(--mut);cursor:pointer;white-space:nowrap;transition:background .15s,color .15s}
.viewbtn:hover{background:var(--row-hover);color:var(--fg)}
.viewbtn.active{background:var(--panel-soft);color:var(--fg);font-weight:700;box-shadow:inset 3px 0 0 var(--red)}
.navcount{font-size:11.5px;font-weight:600;color:var(--dim);font-variant-numeric:tabular-nums}
.viewbtn.active .navcount{color:var(--fg)}
.panel{min-width:0}
.panel > section:first-child{margin-top:0}
section{margin-top:22px;scroll-margin-top:18px}
.sec-head{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap;margin-bottom:12px}
h2{font-size:22px;font-weight:800;letter-spacing:-.4px;line-height:1.3}
.tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.weights{position:relative}
.weights summary{list-style:none;cursor:pointer;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);padding:7px 12px;border-radius:9px;font-size:12.5px;font-weight:600;white-space:nowrap;user-select:none}
.weights summary::-webkit-details-marker{display:none}
.weights summary::after{content:"▾";margin-left:6px;font-size:10px;color:var(--dim)}
.weights[open] summary{color:var(--fg)}
.weights[open] summary::after{content:"▴"}
.weightbox{position:absolute;right:0;top:calc(100% + 6px);z-index:10;background:var(--panel);border:1px solid var(--ctrl-border);border-radius:var(--radius);padding:13px 15px;width:280px;box-shadow:var(--shadow)}
.weightbox .weighthead{margin-bottom:7px;font-size:11.5px;color:var(--dim)}
.weightbox .wrow{display:flex;justify-content:space-between;gap:16px;padding:3px 0;font-size:12.5px;color:var(--mut)}
.weightbox .wrow b{color:var(--fg);font-variant-numeric:tabular-nums}
.weightbox p{margin:9px 0 0;padding-top:9px;border-top:1px solid var(--line-soft);font-size:11.5px;color:var(--dim);line-height:1.55}
.chips{display:flex;gap:6px}
.chipbtn{background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);padding:7px 12px;border-radius:999px;font-size:12.5px;cursor:pointer;font-family:inherit;transition:background .15s,color .15s}
.chipbtn:hover{color:var(--fg)}
.chipbtn.active{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:700}
input,select{background:var(--input-bg);border:1px solid var(--ctrl-border);color:var(--fg);padding:7px 11px;border-radius:9px;font-size:13px;font-family:inherit;outline:none;transition:border-color .15s}
option{background:var(--panel);color:var(--fg)}
#cand-sort{min-width:270px;padding-right:28px}
input{width:170px}
#sec-cand th:nth-child(2){min-width:230px}
#sec-all th:nth-child(2){min-width:240px}
#sec-cand td.title .muted{font-size:11.5px;white-space:nowrap}
#sec-cand .factor{font-size:11px;padding:2px 7px}
input::placeholder{color:var(--dim)}
input:focus,select:focus{border-color:var(--focus-border)}
.tblwrap{overflow-x:auto;margin-top:2px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);scrollbar-width:thin;scrollbar-color:var(--ctrl-border) transparent}
.tblwrap::-webkit-scrollbar{height:8px}
.tblwrap::-webkit-scrollbar-thumb{background:var(--ctrl-border);border-radius:999px}
.tblwrap::-webkit-scrollbar-track{background:transparent}
.tblwrap thead th{position:sticky;top:0;z-index:2;background:var(--panel)}
table{width:100%;border-collapse:collapse}
th{font-size:12.5px;color:var(--dim);font-weight:600;text-align:left;padding:11px 10px;border-bottom:1px solid var(--line);white-space:nowrap;letter-spacing:.01em}
td{padding:11px 10px;border-bottom:1px solid var(--line-soft);font-size:15px;vertical-align:middle}
th:first-child,td:first-child{padding-left:16px}
th:last-child,td:last-child{padding-right:16px}
tbody tr{transition:background .15s}
tbody tr:hover{background:var(--row-hover)}
tbody tr:last-child td{border-bottom:0}
#sec-cand td:nth-child(4),#sec-all td:last-child{text-align:right}
td.num{font-variant-numeric:tabular-nums;color:var(--mut);white-space:nowrap}
.rankcell{display:flex;flex-direction:column;gap:2px;line-height:1.15}
.rank-cur{font-size:13px;font-weight:600;color:var(--mut);font-variant-numeric:tabular-nums}
.rank-sub{font-size:10.5px;color:var(--dim);font-weight:500}
td.title{font-weight:600;line-height:1.3}
.titlewrap{display:flex;gap:11px;align-items:center;min-width:0}
.titlebody{min-width:0}
.titlebody > .title{font-weight:600;line-height:1.35}
.titlebody .muted{margin-top:3px;font-size:12px;color:var(--dim);line-height:1.45}
.thumb{width:36px;height:52px;object-fit:cover;border-radius:6px;border:1px solid var(--line);flex:none;background:var(--ctrl-bg);cursor:zoom-in}
.lightbox{position:fixed;inset:0;z-index:100;background:rgba(0,0,0,.86);display:flex;align-items:center;justify-content:center;padding:24px;cursor:zoom-out}
.lightbox img{max-width:min(92vw,880px);max-height:88vh;width:auto;height:auto;border-radius:12px;box-shadow:0 24px 70px rgba(0,0,0,.55)}
.detail-btn{background:none;border:0;padding:0;margin:0;font:inherit;color:inherit;text-align:left;cursor:pointer}
.detail-btn:hover{text-decoration:underline;text-underline-offset:3px}
#cand-rows tr[data-id],#rows tr[data-title],#week-rows tr[data-title]{cursor:pointer}
.detail-backdrop{position:fixed;inset:0;z-index:90;background:rgba(6,6,8,.6)}
.detail-panel{position:fixed;top:0;right:0;bottom:0;z-index:95;width:min(500px,100vw);background:var(--panel);border-left:1px solid var(--line);box-shadow:-24px 0 60px rgba(0,0,0,.4);transform:translateX(102%);transition:transform .22s ease;overflow-y:auto;padding:30px 26px 40px;scrollbar-width:thin;scrollbar-color:var(--ctrl-border) transparent}
.detail-panel::-webkit-scrollbar{width:8px}
.detail-panel::-webkit-scrollbar-thumb{background:var(--ctrl-border);border-radius:999px}
.detail-panel.open{transform:none}
.detail-close{position:absolute;top:14px;right:14px;width:34px;height:34px;border-radius:9px;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);font-size:19px;line-height:1;cursor:pointer;font-family:inherit}
.detail-close:hover{color:var(--fg)}
.detail-head{display:flex;gap:16px;align-items:flex-start;padding-right:40px}
.detail-poster{width:126px;flex:none;border-radius:9px;border:1px solid var(--line);display:block;background:var(--ctrl-bg)}
.detail-kicker{font-size:12.5px;color:var(--dim);margin-bottom:5px}
.detail-title{font-size:25px;font-weight:800;line-height:1.28;letter-spacing:-.5px}
.detail-sub{margin-top:7px;font-size:14px;color:var(--mut);line-height:1.55}
.detail-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:9px;margin-top:18px}
.detail-stat{background:var(--panel-soft);border:1px solid var(--line-soft);border-radius:10px;padding:10px 12px;display:flex;flex-direction:column;gap:3px}
.detail-stat span{font-size:11.5px;color:var(--dim)}
.detail-stat b{font-size:22px;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.4px}
.detail-stat b.risk{color:var(--red-fg)}
.detail-stat b.edge{color:var(--amber-fg)}
.detail-stat b.stable{color:var(--green-fg)}
.detail-meta{display:flex;flex-wrap:wrap;gap:6px;margin-top:11px}
.detail-meta .chip{font-size:12.5px;padding:4px 10px}
.detail-block{margin-top:22px}
.detail-block h3{font-size:12.5px;color:var(--dim);font-weight:700;margin-bottom:8px;letter-spacing:.02em}
.detail-block p{font-size:15px;line-height:1.75;color:var(--fg)}
.detail-block p strong{font-weight:800;color:var(--fg)}
.detail-block p + p{margin-top:12px}
.detail-overview p + p{margin-top:12px}
.detail-people{display:flex;flex-wrap:wrap;gap:7px}
.detail-person{font-size:13.5px;padding:5px 11px;border-radius:999px;background:var(--panel-soft);border:1px solid var(--line);color:var(--mut);white-space:nowrap}
.detail-person.lead{color:var(--fg);font-weight:700;border-color:var(--focus-border)}
.detail-src{margin-top:24px;font-size:12.5px;color:var(--dim)}
.detail-src a{color:var(--mut);text-decoration:underline;text-underline-offset:2px}
.detail-empty{font-size:13.5px;color:var(--mut);line-height:1.65}
.detail-v1row{display:flex;align-items:baseline;gap:10px;margin-bottom:6px}
.detail-v1row b{font-size:31px;font-weight:800;letter-spacing:-.6px;font-variant-numeric:tabular-nums}
.detail-v1row b.risk{color:var(--red-fg)}
.detail-v1row b.edge{color:var(--amber-fg)}
.detail-v1row b.stable{color:var(--green-fg)}
.detail-v1row span{font-size:13px;color:var(--mut)}
.batch-list{margin-top:14px}
.batch-item{display:flex;align-items:center;gap:10px;padding:11px 0;border-bottom:1px solid var(--line-soft);font-size:14.5px}
.batch-item:last-child{border-bottom:0}
.batch-item .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.batch-item b{font-size:15px;font-variant-numeric:tabular-nums}
.batch-item b.risk{color:var(--red-fg)}
.batch-item b.edge{color:var(--amber-fg)}
.batch-item b.stable{color:var(--green-fg)}
.batch-item .chip{font-size:11.5px}
.season{display:inline-block;margin-left:5px;padding:1px 6px;border-radius:5px;font-size:10.5px;font-weight:600;color:var(--mut);background:var(--ctrl-bg);border:1px solid var(--line);vertical-align:1px;white-space:nowrap}
.mkt-pill{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:5px;font-size:11px;font-weight:600;color:var(--amber-fg);background:rgba(245,197,24,.12);vertical-align:1px;white-space:nowrap}
td.muted{color:var(--mut);font-size:12.5px}
.probcell{display:flex;align-items:center;gap:9px;justify-content:flex-end}
.track{width:72px;height:7px;background:var(--track-bg);border-radius:999px;overflow:hidden;flex:none}
.track i{display:block;height:100%;border-radius:999px;background:var(--mut)}
.track i.risk{background:var(--red)}
.track i.edge{background:var(--amber)}
.track i.stable{background:var(--green)}
.probcell b{font-variant-numeric:tabular-nums;font-size:14px;font-weight:700;min-width:50px;text-align:right}
.chip{display:inline-block;padding:3px 9px;border-radius:999px;font-size:11.5px;font-weight:600;white-space:nowrap}
.chip.risk{color:var(--red-fg);background:rgba(229,9,20,.13)}
.chip.edge{color:var(--amber-fg);background:rgba(245,197,24,.13)}
.chip.stable{color:var(--green-fg);background:rgba(76,195,138,.13)}
.pager{display:flex;justify-content:center;align-items:center;gap:12px;flex-wrap:wrap;margin-top:16px;font-size:12.5px;color:var(--mut)}
.pager .pages{display:flex;gap:6px}
.pagebtn{min-width:32px;height:32px;padding:0 10px;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);border-radius:9px;font-size:12.5px;font-family:inherit;font-variant-numeric:tabular-nums;cursor:pointer;transition:background .15s,color .15s}
.pagebtn:hover:not(:disabled){color:var(--fg)}
.pagebtn.active{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:700}
.pagebtn:disabled{opacity:.35;cursor:default}
.empty{padding:30px;margin-top:10px;text-align:center;color:var(--dim);font-size:13px;border:1px dashed var(--ctrl-border);border-radius:var(--radius)}
.weekmeta{margin:0 0 12px;font-size:13px;color:var(--mut)}
.weekmeta b{color:var(--fg);font-variant-numeric:tabular-nums}
.factors{display:flex;flex-wrap:wrap;gap:5px}
.factor{display:inline-flex;align-items:center;gap:4px;padding:3px 8px;border-radius:6px;font-size:11.5px;white-space:nowrap}
.factor.up{color:var(--green-fg);background:rgba(76,195,138,.10)}
.factor.down{color:var(--red-fg);background:rgba(229,9,20,.10)}
.factor b{font-weight:700;font-variant-numeric:tabular-nums}
.pick-summary{display:inline-flex;align-items:center;gap:6px;padding:7px 11px;border-radius:9px;background:var(--panel);border:1px solid var(--line);font-size:12px;color:var(--mut);white-space:nowrap}
.pick-summary b{color:var(--fg);font-variant-numeric:tabular-nums}
.pick-reset{background:none;border:0;color:var(--dim);font-size:11.5px;font-family:inherit;cursor:pointer;padding:0 2px;text-decoration:underline;text-underline-offset:2px}
.pick-reset:hover{color:var(--fg)}
.pick-all{background:none;border:0;color:var(--dim);font-size:11.5px;font-family:inherit;cursor:pointer;padding:0 2px;text-decoration:underline;text-underline-offset:2px}
.pick-all:hover{color:var(--fg)}
.pick-btn{display:inline-flex;align-items:center;gap:6px;height:31px;padding:0 10px;border-radius:8px;background:var(--ctrl-bg);border:1px solid var(--ctrl-border);color:var(--mut);font-size:12px;font-weight:600;font-family:inherit;cursor:pointer;white-space:nowrap;transition:background .15s,border-color .15s,color .15s}
.pick-btn:hover{color:var(--fg);border-color:var(--focus-border)}
.pick-box{width:13px;height:13px;border-radius:4px;border:1.5px solid var(--dim);display:inline-flex;align-items:center;justify-content:center;flex:none;font-size:10px;line-height:1}
.pick-btn[aria-pressed="true"]{background:rgba(245,197,24,.14);border-color:var(--amber);color:var(--amber-fg)}
.pickcell{display:flex;flex-direction:column;align-items:flex-end;gap:4px}
.st-link{background:none;border:0;padding:0;font:inherit;font-size:12.5px;font-weight:600;color:var(--amber-fg);text-decoration:none;border-bottom:1px solid currentColor;white-space:nowrap;cursor:pointer}
.st-link:hover{color:var(--fg)}
.pick-btn[aria-pressed="true"] .pick-box{background:var(--amber);border-color:var(--amber);color:#111}
.pick-btn[aria-pressed="true"] .pick-box::after{content:"✓";font-weight:900}
#cand-rows tr.is-picked{background:rgba(245,197,24,.05);box-shadow:inset 3px 0 0 var(--amber)}
.cand-notes{margin-top:12px;display:flex;flex-direction:column;gap:7px}
.cand-notes-lead{font-size:13px;color:var(--mut);line-height:1.55}
.exp-note{font-size:12.5px;color:var(--mut)}
.exp-note summary{display:inline-flex;align-items:center;gap:6px;cursor:pointer;color:var(--sort-fg);font-weight:600;list-style:none;user-select:none}
.exp-note summary::-webkit-details-marker{display:none}
.exp-note summary::after{content:"▾";font-size:10px;color:var(--dim)}
.exp-note[open] summary::after{content:"▴"}
.exp-note-body{margin-top:7px;padding:11px 13px;background:var(--panel);border:1px solid var(--line);border-radius:10px;display:flex;flex-direction:column;gap:5px;font-size:12.5px;color:var(--mut);line-height:1.6}
.foot{margin-top:32px;padding-top:18px;border-top:1px solid var(--line);font-size:12px;color:var(--dim);line-height:1.75}
.foot a{color:var(--mut)}
@media (max-width:1180px){
 .layout{grid-template-columns:168px minmax(0,1fr);gap:18px}
 .viewbtn{padding:9px 10px;font-size:13px}
}
@media (max-width:900px){
 .wrap{padding:16px 16px 136px}
 .top{flex-direction:column;align-items:flex-start;gap:10px;font-size:11.5px;padding-bottom:12px}
 .topright{width:100%;justify-content:space-between;gap:8px}
 .themebar{flex:none}
 .hero{flex-direction:column;align-items:flex-start;gap:16px;margin-top:22px;width:100%;max-width:100%}
 .hero > div{width:100%;max-width:100%;min-width:0}
 h1{font-size:26px;letter-spacing:-.6px;max-width:100%}
 .hero p{font-size:13.5px;max-width:100%}
 .guide-stats{width:100%;white-space:normal}
 .guide-stats .stat{flex:1;min-width:0;padding:10px 12px}
 .guide-stats span{font-size:11px}
 .guide-stats b{font-size:19px}
 .summary{grid-template-columns:1fr}
 .kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
 .kpi{padding:12px 14px;min-width:0}
 .kpi .label{white-space:normal}
 .kpi:nth-child(3){border-left:0}
 .kpi:nth-child(n+3){border-top:1px solid var(--line-soft)}
 .bandsec{border-left:0;border-top:1px solid var(--line);padding:12px 14px}
 .bandnote .sep-dot{display:none}
 .effect-strip,.effect-grid{grid-template-columns:1fr}
 .effect-card.wide{grid-column:auto}
 .effect-card{padding:16px 17px}
 .effect-stats{grid-template-columns:1fr}
 .layout{grid-template-columns:1fr;gap:14px;margin-top:16px}
 .sidenav{position:static;flex-direction:row;gap:2px;padding:0;background:none;border:0;border-bottom:1px solid var(--line);border-radius:0;overflow-x:auto;max-width:100%}
 .viewbtn{width:auto;padding:9px 12px;border-radius:8px 8px 0 0;border-bottom:2px solid transparent;margin-bottom:-1px;display:inline-flex;gap:6px}
 .viewbtn:hover{background:none}
 .viewbtn.active{background:none;box-shadow:none;border-bottom-color:var(--fg)}
 .detail-chartbox{height:108px}
 .picksbar{left:14px;right:14px;bottom:12px;transform:none;max-width:none;white-space:normal;flex-wrap:wrap;gap:8px 10px;padding:11px 12px}
 .picksbar > span:first-child{flex:1 0 100%}
 .picksbar .picksbar-note{flex:1 0 100%;order:3;font-size:11px}
 .sec-head{flex-direction:column;align-items:flex-start;gap:9px}
 .tools{width:100%}
 #cand-sort{width:100%;min-width:0}
 .weights{width:100%}
 .weightbox{position:static;width:100%;margin-top:6px;box-shadow:none}
 input{flex:1;min-width:120px}
 .tblwrap{overflow-x:visible;border:0;border-radius:0;background:none}
 table,thead,tbody,tr,td{display:block;width:100%}
 thead{display:none}
 tbody tr{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:8px}
 tbody tr:hover{background:var(--panel)}
 tbody td{border-bottom:0;padding:3px 0}
 tbody td:first-child,tbody td:last-child{padding-left:0;padding-right:0}
 #cand-rows tr{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:6px 12px;align-items:start}
 #cand-rows td:nth-child(1){grid-column:1;grid-row:1;font-size:12px;padding-top:2px}
 #cand-rows td:nth-child(2){grid-column:2;grid-row:1;min-width:0}
 #sec-cand td.title .muted{white-space:normal}
 #cand-rows td:nth-child(7){grid-column:3;grid-row:1;width:auto;justify-self:end;padding-top:0}
 #cand-rows td:nth-child(3){grid-column:1 / -1;grid-row:2;padding-top:8px}
 #cand-rows td:nth-child(3) .probcell{justify-content:flex-start}
 #cand-rows td:nth-child(3) .track{flex:1;max-width:none}
 #cand-rows td:nth-child(3) b{min-width:auto}
 #cand-rows td:nth-child(4){grid-column:1 / -1;grid-row:3;padding-top:6px;text-align:left}
 #rows td:last-child{text-align:left}
 #cand-rows td:nth-child(5){grid-column:1 / -1;grid-row:4;padding-top:6px}
 #cand-rows td:nth-child(6){grid-column:1 / -1;grid-row:5;padding-top:4px}
 #cand-rows td[data-label]::before{content:attr(data-label);display:block;font-size:11px;font-weight:600;color:var(--dim);margin-bottom:4px}
 #rows tr{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center}
 #rows td:nth-child(1){order:1;width:auto}
 #rows td:nth-child(2){order:2;flex:1;min-width:0}
 #rows td:nth-child(3){order:3;flex:0 0 100%;font-size:12px}
 #rows td:nth-child(4),#rows td:nth-child(5),#rows td:nth-child(6){order:4;width:auto;font-size:12px}
 #rows td:nth-child(4)::after{content:"위"}
 #rows td:nth-child(6)::before{content:"조회 "}
 #rows td:nth-child(8){order:4;width:auto;font-size:12px}
 #rows td:nth-child(8)::before{content:"남으면 예상 "}
 #rows td:nth-child(7){order:5;flex:0 0 100%;padding-top:4px}
 #rows td:nth-child(7) .probcell{justify-content:flex-start}
 #rows td:nth-child(7) .track{flex:1;max-width:none}
 #rows td:nth-child(7) b{min-width:auto}
 .detail-panel{width:100vw;padding:24px 20px 96px}
}
@media (prefers-reduced-motion:reduce){
 *{transition:none !important;animation:none !important}
 .detail-panel{transition:none}
}
"""

JS = """
const CAT_ORDER = {"Films (English)":0,"Films (Non-English)":1,"TV (English)":2,"TV (Non-English)":3};
const BAND_CLASS = {"위험":"risk","경계":"edge","안정":"stable"};
const BAND_LABEL = {"위험":"위험","경계":"후보","안정":"안정"};
const COUNTRY_KO = {"US":"미국","GB":"영국","KR":"한국","JP":"일본","FR":"프랑스","DE":"독일","ES":"스페인","IT":"이탈리아","SE":"스웨덴","NO":"노르웨이","DK":"덴마크","NL":"네덜란드","BE":"벨기에","CA":"캐나다","AU":"호주","IN":"인도","BR":"브라질","MX":"멕시코","CO":"콜롬비아","PL":"폴란드","AR":"아르헨티나","TR":"튀르키예","TH":"태국","PH":"필리핀","ID":"인도네시아","CN":"중국","TW":"대만","HK":"홍콩","SG":"싱가포르","MY":"말레이시아","IL":"이스라엘","IE":"아일랜드","AT":"오스트리아","CH":"스위스","FI":"핀란드","PT":"포르투갈","GR":"그리스","RU":"러시아","UA":"우크라이나","CZ":"체코","HU":"헝가리","RO":"루마니아","ZA":"남아프리카공화국","NG":"나이지리아","EG":"이집트","SA":"사우디아라비아","AE":"아랍에미리트","NZ":"뉴질랜드","CL":"칠레","PE":"페루","VE":"베네수엘라","CU":"쿠바","PR":"푸에르토리코"};
const state = {band:"all", q:"", sort:"default", page:1};
const PAGE_SIZE = 10;
const DASH_WEEK = "__WEEK__";
const tbody = document.getElementById("rows");
const empty = document.getElementById("empty");
const pager = document.getElementById("pager");
const qInput = document.getElementById("q");
const secCand = document.getElementById("sec-cand");
const secAll = document.getElementById("sec-all");
const secWeek = document.getElementById("sec-week");
const secEffect = document.getElementById("sec-effect");
const weekPick = document.getElementById("week-pick");
const weekRows = document.getElementById("week-rows");
const weekMeta = document.getElementById("week-meta");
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
function escA(s){
  return esc(s).replace(/"/g,"&quot;");
}
function fmtViews(v){
  return Math.round(v/10000).toLocaleString("ko-KR") + "만";
}
function fmtRank(v){
  return v == null ? "-" : "≈" + Math.round(v) + "위";
}
function svgLine(el, points, label){
  if (!el) return;
  const valid = points.filter(p => p.prob != null);
  if (!valid.length){ el.innerHTML = '<p class="detail-empty">최근 이력이 없습니다.</p>'; return; }
  const W = 420, H = 112, L = 26, R = 10, T = 10, B = 20;
  const innerW = W - L - R, innerH = H - T - B;
  const xAt = i => L + (points.length <= 1 ? innerW / 2 : i / (points.length - 1) * innerW);
  const yAt = v => T + (1 - v) * innerH;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escA(label)}">`;
  [0.3, 0.7].forEach(v => {
    s += `<line class="thr" x1="${L}" y1="${yAt(v).toFixed(1)}" x2="${W - R}" y2="${yAt(v).toFixed(1)}"></line>`;
    s += `<text class="axislabel" x="${L - 3}" y="${(yAt(v) + 3).toFixed(1)}" text-anchor="end">${Math.round(v * 100)}%</text>`;
  });
  s += `<text class="axislabel" x="${L - 3}" y="${T + 3}" text-anchor="end">100%</text>`;
  s += `<text class="axislabel" x="${L - 3}" y="${T + innerH + 3}" text-anchor="end">0%</text>`;
  for (let i = 1; i < points.length; i++){
    const a = points[i - 1], b = points[i];
    if (a.prob == null || b.prob == null) continue;
    if ((new Date(b.week) - new Date(a.week)) / 86400000 !== 7) continue;
    s += `<line class="cline" x1="${xAt(i - 1).toFixed(1)}" y1="${yAt(a.prob).toFixed(1)}" x2="${xAt(i).toFixed(1)}" y2="${yAt(b.prob).toFixed(1)}"></line>`;
  }
  points.forEach((p, i) => {
    if (p.prob == null) return;
    s += `<circle class="cpoint ${BAND_CLASS[p.band] || ""}" cx="${xAt(i).toFixed(1)}" cy="${yAt(p.prob).toFixed(1)}" r="${p.current ? 4.5 : 3.2}"><title>${esc(p.week)} · ${(p.prob * 100).toFixed(1)}%</title></circle>`;
  });
  if (points.length){
    s += `<text class="axislabel" x="${L}" y="${H - 6}" text-anchor="start">${esc(points[0].week.slice(5))}</text>`;
    if (points.length > 1){
      s += `<text class="axislabel" x="${W - R}" y="${H - 6}" text-anchor="end">${esc(points[points.length - 1].week.slice(5))}</text>`;
    }
  }
  el.innerHTML = s + "</svg>";
}
function renderTitleHistory(title, category, season, el){
  if (!el) return;
  const weeks = Object.keys(HISTORY).sort();
  const currentWeek = weeks.length ? weeks[weeks.length - 1] : "";
  const pts = [];
  weeks.forEach(w => {
    const hit = (HISTORY[w] || []).find(r => r.title === title && r.category === category && (r.season || "") === (season || ""));
    if (hit) pts.push({week: w, prob: hit.prob, band: hit.band, current: w === currentWeek});
  });
  const recent = pts.slice(-12);
  const titleEl = document.getElementById("detail-chart-title");
  if (titleEl) titleEl.textContent = recent.length ? `최근 ${recent.length}주 남을 확률` : "최근 남을 확률";
  svgLine(el, recent, `${title} 최근 ${recent.length}주 남을 확률`);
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
  else if (state.sort === "pred-asc") list.sort((a,b) => (a.pred_rank == null ? 99 : a.pred_rank) - (b.pred_rank == null ? 99 : b.pred_rank));
  else if (state.sort === "pred-desc") list.sort((a,b) => (b.pred_rank == null ? -1 : b.pred_rank) - (a.pred_rank == null ? -1 : a.pred_rank));
  else list.sort((a,b) => (CAT_ORDER[a.category]-CAT_ORDER[b.category]) || (a.rank-b.rank));

  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  state.page = Math.min(Math.max(1, state.page), pages);
  const start = (state.page - 1) * PAGE_SIZE;
  const view = list.slice(start, start + PAGE_SIZE);

  tbody.innerHTML = view.map(r => {
    const cls = BAND_CLASS[r.band];
    return `<tr data-title="${escA(r.title)}" data-category="${escA(r.category)}">
      <td><span class="chip ${cls}">${BAND_LABEL[r.band]}</span></td>
      <td class="title"><div class="titlewrap">${r.poster ? `<img class="thumb" src="${r.poster}" data-full="${r.full}" alt="${esc(r.title)} 포스터" loading="lazy">` : ""}<div class="titlebody"><button type="button" class="title detail-btn" data-detail-title="${escA(r.title)}" data-detail-category="${escA(r.category)}" title="출연진·줄거리 보기">${esc(r.title)}${r.season ? ` <span class="season">${esc(r.season)}</span>` : ""}</button></div></div></td>
      <td class="muted">${esc(r.cat_label || r.category)}</td>
      <td class="num">${r.rank}</td>
      <td class="num">${r.countries}개국</td>
      <td class="num">${fmtViews(r.views)}</td>
      <td><div class="probcell"><div class="track"><i class="${cls}" style="width:${(r.prob*100).toFixed(1)}%"></i></div><b>${(r.prob*100).toFixed(1)}%</b></div></td>
      <td class="num" title="다음 주에도 Top 10에 남았을 때의 예상 순위 · 실제 결과와 평균 1.5위 차이">${fmtRank(r.pred_rank)}</td>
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
function renderWeek(){
  const rows = HISTORY[weekPick.value] || [];
  const counts = {"위험":0, "경계":0, "안정":0};
  rows.forEach(r => { if (counts[r.band] !== undefined) counts[r.band]++; });
  weekMeta.innerHTML = `<b>${weekPick.value}</b> 주 · 작품 ${rows.length}개 · 위험 ${counts["위험"]} · 후보 ${counts["경계"]} · 안정 ${counts["안정"]}`;
  weekRows.innerHTML = rows.map(r => {
    const cls = BAND_CLASS[r.band];
    return `<tr data-title="${escA(r.title)}" data-category="${escA(r.category)}">
      <td><span class="chip ${cls}">${BAND_LABEL[r.band]}</span></td>
      <td class="title"><div class="titlewrap"><div class="titlebody"><button type="button" class="title detail-btn" data-detail-title="${escA(r.title)}" data-detail-category="${escA(r.category)}" title="출연진·줄거리 보기">${esc(r.title)}${r.season ? ` <span class="season">${esc(r.season)}</span>` : ""}</button></div></div></td>
      <td class="muted">${esc(r.cat)}</td>
      <td class="num">${r.rank}</td>
      <td class="num">${r.countries}개국</td>
      <td class="num">${fmtViews(r.views)}</td>
      <td><div class="probcell"><div class="track"><i class="${cls}" style="width:${(r.prob*100).toFixed(1)}%"></i></div><b>${(r.prob*100).toFixed(1)}%</b></div></td>
    </tr>`;
  }).join("");
}
weekPick.addEventListener("change", renderWeek);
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
  secCand.hidden = !(v === "both" || v === "cand");
  secAll.hidden = !(v === "both" || v === "all");
  secWeek.hidden = v !== "week";
  secEffect.hidden = v !== "effect";
}
function scrollToSection(el){
  if (!el) return;
  const top = el.getBoundingClientRect().top + window.scrollY - 12;
  window.scrollTo({top: Math.max(0, top), behavior: "auto"});
}
function clearSearch(){
  state.q = "";
  if (qInput) qInput.value = "";
}
viewBtns.forEach(b => b.addEventListener("click", () => {
  if (b.classList.contains("active")) {
    setView("both");
    return;
  }
  const v = b.dataset.view;
  setView(v);
  if (v === "cand") scrollToSection(secCand);
  else if (v === "all") scrollToSection(secAll);
  else if (v === "week") scrollToSection(secWeek);
  else if (v === "effect") scrollToSection(secEffect);
}));
document.querySelectorAll("[data-view-link]").forEach(btn => {
  btn.addEventListener("click", () => {
    setView(btn.dataset.viewLink);
    scrollToSection(secEffect);
  });
});
document.querySelectorAll(".kpi[data-kpi-band]").forEach(btn => {
  btn.addEventListener("click", () => {
    const band = btn.dataset.kpiBand;
    if (band === "경계") {
      setView("cand");
      scrollToSection(secCand);
      return;
    }
    clearSearch();
    setBand(band);
    setView("all");
    scrollToSection(secAll);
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
    if (key === "pred-asc") return Number(a.dataset.predRank) - Number(b.dataset.predRank);
    if (key === "pred-desc") return Number(b.dataset.predRank) - Number(a.dataset.predRank);
    if (key === "rank-asc") return Number(a.dataset.rank) - Number(b.dataset.rank);
    if (key === "views-desc") return Number(b.dataset.views) - Number(a.dataset.views);
    if (key === "countries-desc") return Number(b.dataset.countries) - Number(a.dataset.countries);
    return 0;
  });
  const isBase = key === "ab-asc";
  const isMkt = key === "mkt-desc";
  rows.forEach((r, idx) => {
    const cur = r.querySelector(".rank-cur");
    const sub = r.querySelector(".rank-sub");
    const mktPill = r.querySelector(".mkt-pill");
    if (cur) cur.textContent = String(idx + 1).padStart(2, "0");
    if (sub) sub.hidden = isBase;
    if (mktPill) mktPill.hidden = !isMkt;
    candBody.appendChild(r);
  });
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

const APP_URL = "__APP_URL__";
const API_URL = "https://netflix-top10-api.vercel.app";
const PICKS_CFG = __PICKS_CFG__;
const PICK_KEY = "dashboard-picks-__WEEK__";
const pickCountEl = document.getElementById("pick-count");
const pickResetEl = document.getElementById("pick-reset");
const pickAllEl = document.getElementById("pick-all");
function loadPicks(){
  try {
    const raw = localStorage.getItem(PICK_KEY);
    return raw ? new Set(JSON.parse(raw)) : new Set();
  } catch(e) { return new Set(); }
}
function savePicks(set){
  try { localStorage.setItem(PICK_KEY, JSON.stringify(Array.from(set))); } catch(e) {}
}
const picks = loadPicks();
function pickKey(tr){
  return (tr.dataset.title || "") + "\u0000" + (tr.dataset.category || "");
}
function dbOn(){
  return Boolean(PICKS_CFG.url && PICKS_CFG.key);
}
function dbHeaders(extra){
  return Object.assign({
    "apikey": PICKS_CFG.key,
    "Authorization": "Bearer " + PICKS_CFG.key,
    "Content-Type": "application/json"
  }, extra || {});
}
function dbUrl(path){
  return PICKS_CFG.url.replace(/\\/$/, "") + path;
}
function pickUser(){
  try { return localStorage.getItem("dashboard-user") || "dashboard"; } catch(e) { return "dashboard"; }
}
async function dbFetchPicks(){
  const q = dbUrl("/rest/v1/promo_picks?week=eq." + encodeURIComponent(PICKS_CFG.week) + "&select=show_title,category");
  const res = await fetch(q, {headers: dbHeaders()});
  if (!res.ok) throw new Error("pick fetch " + res.status);
  const rows = await res.json();
  return new Set(rows.map(r => String(r.show_title || "") + "\u0000" + String(r.category || "")));
}
async function dbAdd(tr){
  const body = [{
    week: PICKS_CFG.week,
    show_title: tr.dataset.title || "",
    category: tr.dataset.category || "",
    season_title: tr.dataset.season || null,
    selected_by: pickUser()
  }];
  const res = await fetch(dbUrl("/rest/v1/promo_picks"), {
    method: "POST",
    headers: dbHeaders({"Prefer": "resolution=ignore-duplicates,return=minimal"}),
    body: JSON.stringify(body)
  });
  if (!res.ok) throw new Error("pick add " + res.status);
}
async function dbRemove(tr){
  const q = dbUrl("/rest/v1/promo_picks?week=eq." + encodeURIComponent(PICKS_CFG.week)
    + "&show_title=eq." + encodeURIComponent(tr.dataset.title || "")
    + "&category=eq." + encodeURIComponent(tr.dataset.category || ""));
  const res = await fetch(q, {
    method: "DELETE",
    headers: dbHeaders({"Prefer": "return=minimal"})
  });
  if (!res.ok) throw new Error("pick remove " + res.status);
}
async function dbClear(){
  const res = await fetch(dbUrl("/rest/v1/promo_picks?week=eq." + encodeURIComponent(PICKS_CFG.week)), {
    method: "DELETE",
    headers: dbHeaders({"Prefer": "return=minimal"})
  });
  if (!res.ok) throw new Error("pick clear " + res.status);
}
function syncPick(tr, on){
  if (!dbOn()) return;
  const job = on ? dbAdd(tr) : dbRemove(tr);
  job.catch(e => console.warn(e));
}
function syncPicks(){
  const rows = candBody.querySelectorAll("tr[data-id]");
  rows.forEach(tr => {
    const on = picks.has(tr.dataset.id);
    tr.classList.toggle("is-picked", on);
    const btn = tr.querySelector(".pick-btn");
    const txt = tr.querySelector(".pick-txt");
    if (btn) btn.setAttribute("aria-pressed", on ? "true" : "false");
    if (txt) txt.textContent = on ? "선택됨" : "선택";
  });
  if (pickCountEl) pickCountEl.textContent = String(picks.size);
  if (pickResetEl) pickResetEl.hidden = picks.size === 0;
  const allIds = Array.from(candBody.querySelectorAll("tr[data-id]")).map(tr => tr.dataset.id);
  if (pickAllEl) {
    pickAllEl.hidden = allIds.length === 0;
    pickAllEl.textContent = allIds.length && picks.size === allIds.length ? "전체 해제" : "전체 선택";
  }
  const bulk = document.getElementById("st-bulk");
  if (bulk) bulk.hidden = picks.size === 0;
  updatePicksBar();
  renderEffectPicks();
}
function pickedItems(){
  return Array.from(candBody.querySelectorAll("tr[data-id]"))
    .filter(tr => picks.has(tr.dataset.id))
    .map(tr => ({
      title: tr.dataset.title || "",
      category: tr.dataset.category || "",
      season: tr.dataset.season || "",
      rank: Number(tr.dataset.rank),
      views: Number(tr.dataset.views),
      countries: Number(tr.dataset.countries),
      prob: Number(tr.dataset.prob),
    }));
}
function renderEffectPicks(){
  const titleEl = document.getElementById("effect-picks-title");
  const copyEl = document.getElementById("effect-picks-copy");
  const statsEl = document.getElementById("effect-picks-stats");
  const listEl = document.getElementById("effect-picks-list");
  const effectEl = document.getElementById("effect-picks-effect");
  const ctaEl = document.getElementById("effect-go-cand");
  if (!titleEl || !copyEl || !statsEl || !listEl) return;
  const items = pickedItems();
  if (ctaEl) ctaEl.textContent = items.length ? "후보 표에서 더 고르기" : "홍보 후보 보기";
  if (!items.length) {
    titleEl.textContent = "아직 선택한 작품이 없습니다";
    copyEl.textContent = "후보 표에서 작품을 선택하면 홍보 없이 남을 기대와 선택한 작품 목록이 여기에 표시됩니다.";
    statsEl.hidden = true;
    listEl.innerHTML = "";
    if (effectEl) effectEl.hidden = true;
    return;
  }
  const expected = items.reduce((s, x) => s + (Number.isFinite(x.prob) ? x.prob : 0), 0);
  const avg = expected / items.length;
  const views = items.reduce((s, x) => s + (x.views || 0), 0);
  const countries = items.reduce((s, x) => s + (x.countries || 0), 0) / items.length;
  titleEl.textContent = `${items.length}개 선택 · 홍보 없이 남을 기대 ${expected.toFixed(1)}개`;
  copyEl.innerHTML = `평균 남을 확률 <strong>${(avg * 100).toFixed(1)}%</strong> · 이번 주 조회수 합계 <strong>${fmtViews(views)} 회</strong> · 평균 <strong>${countries.toFixed(1)}개국</strong>.<br>홍보 효과는 이 기대에 더하지 않았습니다.`;
  statsEl.hidden = false;
  document.getElementById("effect-count").innerHTML = `${items.length}<small>개</small>`;
  document.getElementById("effect-expected").innerHTML = `${expected.toFixed(1)}<small>개</small>`;
  document.getElementById("effect-avg").innerHTML = `${(avg * 100).toFixed(1)}<small>%</small>`;
  listEl.innerHTML = items.map(x => `<span class="effect-chip"><span>${esc(x.title)}</span><b>${(x.prob * 100).toFixed(1)}%</b></span>`).join("");
  if (effectEl) effectEl.hidden = false;
}
function updatePicksBar(){
  const bar = document.getElementById("picksbar");
  if (!bar) return;
  const items = pickedItems();
  bar.hidden = items.length === 0;
  if (!items.length) return;
  const expected = items.reduce((s, x) => s + (Number.isFinite(x.prob) ? x.prob : 0), 0);
  document.getElementById("picksbar-count").textContent = items.length;
  document.getElementById("picksbar-exp").textContent = expected.toFixed(1);
  document.getElementById("picksbar-avg").textContent = `· 평균 ${(expected / items.length * 100).toFixed(1)}%`;
}
function clearPicks(){
  picks.clear();
  savePicks(picks);
  syncPicks();
  if (dbOn()) dbClear().catch(e => console.warn(e));
}
async function loadSharedPicks(){
  if (!dbOn()) return;
  try {
    const shared = await dbFetchPicks();
    const all = Array.from(candBody.querySelectorAll("tr[data-id]"));
    if (!shared.size && picks.size) {
      await Promise.all(all.filter(tr => picks.has(tr.dataset.id)).map(dbAdd));
      return;
    }
    picks.clear();
    all.forEach(tr => { if (shared.has(pickKey(tr))) picks.add(tr.dataset.id); });
    savePicks(picks);
    syncPicks();
  } catch(e) { console.warn(e); }
}
candBody.addEventListener("click", e => {
  const btn = e.target.closest(".pick-btn");
  if (!btn) return;
  const tr = btn.closest("tr[data-id]");
  if (!tr) return;
  const id = tr.dataset.id;
  const on = !picks.has(id);
  if (on) picks.add(id);
  else picks.delete(id);
  savePicks(picks);
  syncPicks();
  syncPick(tr, on);
});
if (pickResetEl) {
  pickResetEl.addEventListener("click", clearPicks);
}
if (pickAllEl) {
  pickAllEl.addEventListener("click", () => {
    const all = Array.from(candBody.querySelectorAll("tr[data-id]"));
    const allIds = all.map(tr => tr.dataset.id);
    if (!allIds.length) return;
    const clear = picks.size === allIds.length;
    picks.clear();
    if (!clear) allIds.forEach(id => picks.add(id));
    savePicks(picks);
    syncPicks();
    if (dbOn()) {
      dbClear()
        .then(() => clear ? null : Promise.all(all.map(dbAdd)))
        .catch(e => console.warn(e));
    }
  });
}
syncPicks();
loadSharedPicks();

const picksbarEffect = document.getElementById("picksbar-effect");
if (picksbarEffect) {
  picksbarEffect.addEventListener("click", () => {
    setView("effect");
    scrollToSection(secEffect);
  });
}
const picksbarClear = document.getElementById("picksbar-clear");
if (picksbarClear) picksbarClear.addEventListener("click", clearPicks);
const effectGoCand = document.getElementById("effect-go-cand");
if (effectGoCand) {
  effectGoCand.addEventListener("click", () => {
    setView("cand");
    scrollToSection(secCand);
  });
}

const bulkBtn = document.getElementById("st-bulk");
if (bulkBtn) {
  bulkBtn.addEventListener("click", () => {
    const items = pickedItems();
    if (items.length) openBatch(items, bulkBtn);
  });
}

const lightbox = document.getElementById("lightbox");
const lightboxImg = document.getElementById("lightbox-img");
function showPoster(src, alt){
  if (!src) return;
  lightboxImg.src = src;
  lightboxImg.alt = alt || "포스터";
  lightbox.hidden = false;
}
function hidePoster(){
  lightbox.hidden = true;
  lightboxImg.removeAttribute("src");
}
document.addEventListener("click", e => {
  const img = e.target.closest("img.thumb");
  if (img) {
    e.preventDefault();
    showPoster(img.dataset.full || img.src, img.alt);
    return;
  }
  if (e.target.closest(".lightbox")) hidePoster();
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (!lightbox.hidden) hidePoster();
  else closeDetail();
});

const detailPanel = document.getElementById("detail-panel");
const detailBackdrop = document.getElementById("detail-backdrop");
const detailBody = document.getElementById("detail-body");
const detailCloseBtn = document.getElementById("detail-close");
const pageWrap = document.querySelector(".wrap");
const hoverCapable = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
let detailFallback = null;
let detailReturnFocus = null;
let detailPinned = false;
let hoverOpenTimer = null;
let hoverCloseTimer = null;
let hoverOpenKey = null;
function personChips(list, lead = 0){
  if (!list || !list.length) return '<span class="detail-empty">정보 없음</span>';
  return list.map((n, i) =>
    `<span class="detail-person${i < lead ? " lead" : ""}">${esc(n)}</span>`).join("");
}
function overviewHtml(text){
  if (!text) return '<span class="detail-empty">줄거리 정보가 없습니다.</span>';
  const clean = text.replace(/\\s+/g, " ").trim();
  const sentences = clean.match(/[^.!?。！？]+[.!?。！？]+|[^.!?。！？]+$/g) || [clean];
  return sentences.map((s, i) => {
    const t = s.trim();
    if (!t) return "";
    return `<p>${i === 0 ? `<strong>${esc(t)}</strong>` : esc(t)}</p>`;
  }).join("");
}
function countryNames(list){
  return (list || []).map(c => COUNTRY_KO[c]).filter(Boolean).join(", ");
}
function openDetail(title, category, trigger, pinned = true, historyRow = null){
  if (!title) return;
  const d = DETAILS[title + "||" + category];
  const current = ROWS.find(r => r.title === title && r.category === category);
  const row = historyRow ? (historyRow.week === DASH_WEEK && current ? current : historyRow) : current;
  const week = historyRow ? historyRow.week : "";
  const country = d ? countryNames(d.country) : "";
  let html = "";
  if (d) {
    const bits = [];
    if (d.name && d.name !== title) bits.push(esc(d.name));
    if (d.year) bits.push(esc(d.year));
    if (d.media === "movie" && d.runtime) bits.push(esc(d.runtime) + "분");
    if (d.media === "tv" && d.seasons) bits.push("시즌 " + esc(d.seasons));
    (d.genres || []).forEach(g => bits.push(esc(g)));
    html += `<div class="detail-head">${d.poster ? `<img class="detail-poster" src="${escA(d.poster)}" alt="${escA(title)} 포스터" loading="lazy">` : ""}<div><div class="detail-kicker">${d.media === "movie" ? "영화" : "시리즈"}${country ? " · " + esc(country) : ""}</div><h2 class="detail-title" id="detail-title">${esc(title)}</h2>${bits.length ? `<div class="detail-sub">${bits.join(" · ")}</div>` : ""}</div></div>`;
  } else {
    html += `<div class="detail-head"><div><div class="detail-kicker">작품 정보</div><h2 class="detail-title" id="detail-title">${esc(title)}</h2><div class="detail-sub">${esc(category || "")}</div></div></div>`;
  }
  if (row) {
    html += `<div class="detail-stats">`
      + `<div class="detail-stat"><span>주간 예측 확률</span><b class="${BAND_CLASS[row.band]}">${(row.prob * 100).toFixed(1)}%</b></div>`
      + `<div class="detail-stat"><span>Top 10 순위</span><b>${row.rank}위</b></div>`
      + `<div class="detail-stat"><span>Top 10에 든 국가</span><b>${row.countries}개국</b></div>`
      + `</div>`
      + `<div class="detail-meta"><span class="chip ${BAND_CLASS[row.band]}">${BAND_LABEL[row.band]}</span>`
      + (week ? `<span class="detail-person">${esc(week)} 주</span>` : "")
      + `<span class="detail-person">${esc(row.cat_label || row.cat || row.category)}</span>`
      + `<span class="detail-person">조회수 ${fmtViews(row.views)}</span></div>`;
    if (row.pred_rank != null) {
      html += `<div class="detail-block"><h3>남으면 예상 순위</h3>`
        + `<div class="detail-v1row"><b>${fmtRank(row.pred_rank)}</b><span>다음 주 · 참고</span></div>`
        + `<p class="detail-empty">다음 주에도 Top 10에 남았을 때의 예상 순위입니다.</p>`
        + `<p class="detail-empty">떠날 가능성은 위의 주간 예측 확률을 보세요.</p>`
        + `<p class="detail-empty">2026년 실제 결과와는 평균 1.5위 차이가 납니다.</p></div>`;
    }
    if (RETENTION && RETENTION.n) {
      html += `<div class="detail-block"><h3>남으면 생기는 일</h3>`
        + `<p>과거에 남은 작품은 다음 주에 평균 <strong>조회수 ${fmtViews(RETENTION.views_m * 1e6)} 회</strong>를 기록했습니다.</p>`
        + `<p>또 <strong>${RETENTION.countries.toFixed(1)}개국</strong>에서 Top 10에 올랐고, 평균 <strong>${RETENTION.rank.toFixed(1)}위</strong>였습니다.</p>`
        + `<p class="detail-empty">떠나면 다음 주에는 Top 10에 없습니다. Top 10 밖에서 본 횟수는 원본 데이터에 없어 알 수 없습니다.</p></div>`;
    }
    html += `<div class="detail-block"><h3>홍보하면</h3>`
      + `<p class="detail-empty">위 확률은 홍보하지 않았을 때 남을 확률입니다.</p>`
      + (PILOT && PILOT.n ? `<p class="detail-empty">가상 연습 추정값은 ${PILOT.lift_pp >= 0 ? "+" : ""}${PILOT.lift_pp.toFixed(2)}%포인트이고, 오차 범위(95%)는 ${PILOT.ci_low_pp.toFixed(2)}~${PILOT.ci_high_pp.toFixed(2)}%포인트입니다.</p><p class="detail-empty">실제로 홍보하지 않았으므로 홍보 때문에 생긴 효과가 아닙니다.</p>` : "")
      + `<p class="detail-empty">홍보 효과는 12주 비교 실험 전이라 아직 확인되지 않았습니다.</p></div>`;
    html += `<div class="detail-block"><h3 id="detail-chart-title">최근 12주 남을 확률</h3>`
      + `<div class="detail-chartbox" id="detail-chart" role="img" aria-label="최근 12주 남을 확률"></div></div>`;
    html += `<div class="detail-block" id="detail-v1"><h3>v1 예전 모델 계산</h3><p class="detail-empty">계산 중…</p></div>`;
  }
  if (d) {
    html += `<div class="detail-block"><h3>출연</h3><div class="detail-people">${personChips(d.cast, 2)}</div></div>`;
    html += `<div class="detail-block"><h3>${d.media === "movie" ? "감독" : "연출"}</h3><div class="detail-people">${personChips(d.director)}</div></div>`;
    html += `<div class="detail-block"><h3>줄거리</h3><div class="detail-overview">${overviewHtml(d.overview)}</div></div>`;
    html += `<div class="detail-src">출처: TMDB · <a href="${escA(d.tmdb_url)}" target="_blank" rel="noopener">상세 페이지</a></div>`;
  } else {
    html += `<div class="detail-block"><p class="detail-empty">출연진과 줄거리 정보가 아직 없습니다. 작품 정보를 새로 받아오면 채워집니다.</p></div>`;
  }
  detailBody.innerHTML = html;
  detailPanel.dataset.key = title + "||" + category;
  showPanel(trigger, pinned);
  if (row) renderTitleHistory(title, category, row.season, document.getElementById("detail-chart"));
  if (row) fetchV1(row, detailPanel.dataset.key);
}
function showPanel(trigger, pinned){
  detailPinned = pinned;
  detailReturnFocus = pinned ? (trigger || document.activeElement) : null;
  detailPanel.hidden = false;
  detailBackdrop.hidden = !pinned;
  if (pinned) {
    if (pageWrap) pageWrap.inert = true;
    document.body.style.overflow = "hidden";
  }
  requestAnimationFrame(() => detailPanel.classList.add("open"));
  if (pinned) detailCloseBtn.focus();
}
const v1Cache = new Map();
function bandInfo(prob){
  if (prob < 0.3) return {label: "위험", cls: "risk"};
  if (prob < 0.7) return {label: "후보", cls: "edge"};
  return {label: "안정", cls: "stable"};
}
function v1Key(row){
  return [row.title, row.category, row.rank, row.views, row.countries].join("|");
}
async function fetchV1(row, key){
  const box = document.getElementById("detail-v1");
  if (!box) return;
  const ck = v1Key(row);
  let result = v1Cache.get(ck);
  if (!result) {
    try {
      const url = `${API_URL}/api/predict?rank=${row.rank}&views=${Math.round(row.views)}`
        + `&countries=${row.countries}&category=${encodeURIComponent(row.category)}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error("HTTP " + res.status);
      result = await res.json();
      v1Cache.set(ck, result);
    } catch (e) {
      if (detailPanel.dataset.key === key) {
        box.innerHTML = '<h3>v1 예전 모델 계산</h3><p class="detail-empty">서버에 연결하지 못해 계산하지 못했습니다.</p>';
      }
      return;
    }
  }
  if (detailPanel.dataset.key !== key) return;
  const b = bandInfo(result.prob);
  box.innerHTML = `<h3>v1 예전 모델 계산</h3><div class="detail-v1row"><b class="${b.cls}">${(result.prob * 100).toFixed(1)}%</b><span>${b.label} · 서버 계산</span></div><p class="detail-empty">지난주 기록 없이 계산하는 예전 모델(v1) 값입니다.</p><p class="detail-empty">위의 주간 예측(v3)과 다를 수 있습니다.</p>`;
}
async function openBatch(items, trigger){
  detailPanel.dataset.key = "batch";
  detailBody.innerHTML = `<div class="detail-kicker">v1 예전 모델 · 서버 계산</div><h2 class="detail-title" id="detail-title">선택한 ${items.length}개 확률</h2><div class="detail-sub">대시보드에서 선택한 작품을 서버에서 다시 계산했습니다.</div><div class="batch-list" id="batch-list"><p class="detail-empty">계산 중…</p></div>`;
  showPanel(trigger, true);
  try {
    const res = await fetch(API_URL + "/api/predict", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({items}),
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    if (detailPanel.dataset.key !== "batch") return;
    const list = document.getElementById("batch-list");
    list.innerHTML = (data.results || []).map(r => {
      const b = bandInfo(r.prob);
      return `<div class="batch-item"><span class="t">${esc(r.title)}</span><b class="${b.cls}">${(r.prob * 100).toFixed(1)}%</b><span class="chip ${b.cls}">${b.label}</span></div>`;
    }).join("");
  } catch (e) {
    const list = document.getElementById("batch-list");
    if (list) list.innerHTML = '<p class="detail-empty">서버에 연결하지 못해 계산하지 못했습니다.</p>';
  }
}
function closeDetail(){
  if (!detailPanel || detailPanel.hidden) return;
  detailPanel.classList.remove("open");
  detailBackdrop.hidden = true;
  detailPinned = false;
  detailPanel.dataset.key = "";
  hoverOpenKey = null;
  clearTimeout(hoverOpenTimer);
  clearTimeout(hoverCloseTimer);
  if (pageWrap) pageWrap.inert = false;
  document.body.style.overflow = "";
  clearTimeout(detailFallback);
  detailFallback = setTimeout(() => { detailPanel.hidden = true; }, 260);
  if (detailReturnFocus && detailReturnFocus.focus) detailReturnFocus.focus();
  detailReturnFocus = null;
}
function trapDetailTab(e){
  if (e.key !== "Tab" || detailPanel.hidden) return;
  const items = detailPanel.querySelectorAll('a[href],button:not([disabled]),[tabindex]:not([tabindex="-1"])');
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}
if (detailCloseBtn) detailCloseBtn.addEventListener("click", closeDetail);
if (detailBackdrop) detailBackdrop.addEventListener("click", closeDetail);
detailPanel.addEventListener("keydown", trapDetailTab);
document.addEventListener("click", e => {
  const btn = e.target.closest("[data-detail-title]");
  if (btn) {
    e.preventDefault();
    openDetail(btn.dataset.detailTitle, btn.dataset.detailCategory, btn, true, weekHistoryRow(btn));
    return;
  }
  const tr = e.target.closest("#cand-rows tr[data-id], #rows tr[data-title], #week-rows tr[data-title]");
  if (!tr) return;
  if (e.target.closest(".pick-btn, .st-link, a, button, img.thumb, input, select, label")) return;
  openDetail(tr.dataset.title, tr.dataset.category, tr, true, weekHistoryRow(tr));
});

function weekHistoryRow(el){
  const tr = el && el.closest ? el.closest("#week-rows tr[data-title]") : null;
  if (!tr) return null;
  return (HISTORY[weekPick.value] || []).find(r => r.title === tr.dataset.title && r.category === tr.dataset.category) || null;
}
function detailRow(el){
  return el && el.closest ? el.closest("#cand-rows tr[data-id], #rows tr[data-title], #week-rows tr[data-title]") : null;
}
function detailHotspot(el){
  return el && el.closest ? el.closest("[data-detail-title]") : null;
}
function scheduleHoverClose(){
  if (detailPinned || !hoverOpenKey) return;
  clearTimeout(hoverCloseTimer);
  hoverCloseTimer = setTimeout(() => {
    if (!detailPinned && !detailPanel.matches(":hover")) closeDetail();
  }, 260);
}
document.addEventListener("pointerover", e => {
  if (!hoverCapable || detailPinned) return;
  if (e.target.closest(".pick-btn, .st-link, img.thumb, input, select")) return;
  const hot = detailHotspot(e.target);
  if (!hot || (e.relatedTarget && hot.contains(e.relatedTarget))) return;
  const tr = detailRow(hot);
  if (!tr) return;
  clearTimeout(hoverOpenTimer);
  clearTimeout(hoverCloseTimer);
  hoverOpenTimer = setTimeout(() => {
    if (detailPinned) return;
    const title = tr.dataset.title || "";
    const category = tr.dataset.category || "";
    if (!title) return;
    openDetail(title, category, null, false, weekHistoryRow(tr));
    hoverOpenKey = title + "||" + category;
  }, 300);
});
document.addEventListener("pointerout", e => {
  if (!hoverCapable) return;
  const hot = detailHotspot(e.target);
  if (!hot || (e.relatedTarget && hot.contains(e.relatedTarget))) return;
  clearTimeout(hoverOpenTimer);
  scheduleHoverClose();
});
detailPanel.addEventListener("pointerenter", () => { clearTimeout(hoverCloseTimer); });
detailPanel.addEventListener("pointerleave", scheduleHoverClose);

const initialView = (location.hash || "").replace("#", "");
setView(["cand", "all", "week", "effect"].includes(initialView) ? initialView : "both");
render();
renderWeek();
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
    if "pred_rank" in df.columns:
        df["pred_rank"] = pd.to_numeric(df["pred_rank"], errors="coerce")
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


def retention_effect() -> dict[str, float | int | str]:
    """잔류한 작품이 다음 주에 남긴 노출 규모를 과거 라벨 데이터로 계산한다."""
    path = PROCESSED / "top10_global_labeled.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path, encoding="utf-8-sig")
    need = {"week", "category", "key", "stay", "weekly_views",
            "weekly_hours_viewed", "n_countries", "weekly_rank"}
    if not need <= set(df.columns):
        return {}
    df["week"] = pd.to_datetime(df["week"], errors="coerce")
    nxt = df[["week", "category", "key", "weekly_views", "weekly_hours_viewed",
              "n_countries", "weekly_rank"]].copy()
    nxt["week"] = nxt["week"] - pd.Timedelta(days=7)
    merged = df.merge(nxt, on=["week", "category", "key"], how="inner",
                      suffixes=("", "_next"))
    stayed = merged[merged["stay"] == 1]
    if stayed.empty:
        return {}
    return {
        "n": int(len(stayed)),
        "views_m": float(stayed["weekly_views_next"].mean()) / 1_000_000,
        "hours_m": float(stayed["weekly_hours_viewed_next"].mean()) / 1_000_000,
        "countries": float(stayed["n_countries_next"].mean()),
        "rank": float(stayed["weekly_rank_next"].mean()),
        "start": df["week"].min().strftime("%Y-%m"),
        "end": df["week"].max().strftime("%Y-%m"),
    }


def pilot_effect() -> dict[str, float | str]:
    """모의 리허설 결과(8주)를 읽는다. 실제 프로모션 인과 효과가 아니다."""
    path = REPORTS / "pilot_futility_8week_2026-11-29.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    keys = {"lift_pp": float, "ci_low_pp": float, "ci_high_pp": float,
            "n": int, "decision": str}
    return {k: conv(data[k]) for k, conv in keys.items() if k in data}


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


def fmt_rank(value) -> str:
    """잔류 시 예상 순위를 한 자리 정수로 보여 준다. 없으면 '-'.

    순위 모델은 1~10위 연속값을 내므로 표에서는 가까운 정수에 ≈를 붙인다.
    """
    if pd.isna(value):
        return "-"
    return f"≈{int(float(value) + 0.5)}위"


def download_poster(url: str, path: Path, max_side: int, quality: int = 80) -> Path | None:
    """TMDB 포스터를 받아 필요한 크기로 줄여 저장한다. 이미 있으면 다시 받지 않는다."""
    if not url:
        return None
    if path.exists():
        return path
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "netflix-top10-dashboard"})
        with urllib.request.urlopen(req, timeout=20) as res:
            data = res.read()
        from io import BytesIO

        from PIL import Image

        with Image.open(BytesIO(data)) as im:
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            path.parent.mkdir(parents=True, exist_ok=True)
            im.save(path, "JPEG", quality=quality, optimize=True)
        return path
    except Exception:
        return None


def poster_data_uri(path: Path, max_side: int, quality: int = 82) -> str:
    """포스터를 표시에 필요한 크기로 줄여 base64 data URI로 만든다. HTML 용량을 줄인다."""
    try:
        from io import BytesIO

        from PIL import Image

        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            buf = BytesIO()
            im.save(buf, "JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
    except Exception:  # Pillow가 없으면 원본 그대로 넣는다.
        data = path.read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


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


def week_history(current: str, limit: int = 12) -> dict[str, list[dict]]:
    """저장된 채점 CSV에서 최근 주차별 결과를 모아 표용 dict로 만든다."""
    weeks = sorted((m.group(1) for p in PROCESSED.glob("stay_scores_*.csv")
                    if (m := re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", p.name))),
                   reverse=True)
    history: dict[str, list[dict]] = {}
    for w in [w for w in weeks if w <= current][:limit]:
        df = load_scores(w).sort_values("weekly_rank")
        history[w] = [{
            "title": str(r["show_title"]),
            "season": season_suffix(r),
            "week": w,
            "category": str(r["category"]),
            "cat": CATEGORY_LABELS.get(str(r["category"]), str(r["category"])),
            "rank": int(r["weekly_rank"]),
            "countries": int(r["n_countries"]),
            "views": float(r["weekly_views"]),
            "prob": float(r["prob"]),
            "band": str(r["band"]),
        } for _, r in df.iterrows()]
    return history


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


def candidate_rows(edge: pd.DataFrame, shap: pd.DataFrame | None,
                   posters: dict[str, str] | None = None,
                   full_posters: dict[str, str] | None = None) -> str:
    if edge.empty:
        return ""
    posters = posters or {}
    full_posters = full_posters or {}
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
        title = str(r["show_title"])
        poster = posters.get(title) or posters.get(title.replace("’", "'")) or ""
        poster_full = full_posters.get(title) or full_posters.get(title.replace("’", "'")) or poster
        poster_html = (f'<img class="thumb" src="{poster}" data-full="{poster_full}" '
                       f'alt="{html.escape(title)} 포스터" loading="lazy">' if poster else "")
        season = season_suffix(r)
        season_html = f' <span class="season">{html.escape(season)}</span>' if season else ""
        priority = int(r["ab_priority"])
        pred_rank_value = r.get("pred_rank")
        pred_rank = 99.0 if pd.isna(pred_rank_value) else float(pred_rank_value)
        mkt_pct = (Decimal(f"{r['mkt']:.4f}") * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        rows.append(
            f'<tr data-id="cand-{priority}" data-ab="{priority}" data-mkt="{r["mkt"]:.4f}" '
            f'data-prob="{r["prob"]:.4f}" data-pred-rank="{pred_rank:.4f}" '
            f'data-title="{html.escape(title)}" '
            f'data-category="{html.escape(str(r["category"]))}" '
            f'data-season="{html.escape(season)}" '
            f'data-rank="{int(r["weekly_rank"])}" data-views="{float(r["weekly_views"]):.0f}" '
            f'data-countries="{int(r["n_countries"])}">'
            f'<td class="num"><div class="rankcell"><span class="rank-cur">{priority:02d}</span>'
            f'<span class="rank-sub" hidden>기본 {priority}번</span></div></td>'
            f'<td><div class="titlewrap">{poster_html}<div class="titlebody">'
            f'<button type="button" class="title detail-btn" title="출연진·줄거리 보기" '
            f'data-detail-title="{html.escape(title)}" '
            f'data-detail-category="{html.escape(str(r["category"]))}">'
            f'{html.escape(title)}{season_html}'
            f'<span class="mkt-pill" hidden>검토 {mkt_pct}점</span></button>'
            f'<div class="muted">{html.escape(CATEGORY_LABELS.get(str(r["category"]), str(r["category"])))} · {int(r["weekly_rank"])}위 · '
            f'{int(r["n_countries"])}개국 · {fmt_man(float(r["weekly_views"]))}</div></div></div></td>'
            f'<td><div class="probcell"><div class="track"><i class="edge" '
            f'style="width:{r["prob"] * 100:.1f}%"></i></div><b>{fmt_prob(float(r["prob"]))}</b></div></td>'
            f'<td class="num" data-label="남으면 예상 순위" '
            f'title="다음 주에도 Top 10에 남았을 때의 예상 순위 · 실제 결과와 평균 1.5위 차이">{fmt_rank(r.get("pred_rank"))}</td>'
            f'<td data-label="확률 올린 이유"><div class="factors">{ups}</div></td>'
            f'<td data-label="확률 내린 이유"><div class="factors">{downs}</div></td>'
            f'<td style="text-align:right"><div class="pickcell">'
            f'<button type="button" class="pick-btn" aria-pressed="false">'
            f'<span class="pick-box" aria-hidden="true"></span><span class="pick-txt">선택</span></button>'
            f'</div></td></tr>\n')
    return "".join(rows)


def rows_json(df: pd.DataFrame, posters: dict[str, str] | None = None,
              full_posters: dict[str, str] | None = None) -> str:
    posters = posters or {}
    full_posters = full_posters or {}
    rows = []
    for _, r in df.iterrows():
        title = str(r["show_title"])
        poster = posters.get(title) or posters.get(title.replace("’", "'")) or ""
        full = full_posters.get(title) or full_posters.get(title.replace("’", "'")) or poster
        rows.append({"title": title, "season": season_suffix(r),
                     "category": str(r["category"]),
                     "cat_label": CATEGORY_LABELS.get(str(r["category"]), str(r["category"])),
                     "rank": int(r["weekly_rank"]), "countries": int(r["n_countries"]),
                     "views": float(r["weekly_views"]), "prob": float(r["prob"]),
                     "band": str(r["band"]),
                     "pred_rank": None if pd.isna(r.get("pred_rank")) else float(r["pred_rank"]),
                     "poster": poster, "full": full})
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

    history = week_history(week)
    week_options = "".join(f'<option value="{w}">{w}</option>' for w in history)
    history_json = json.dumps(history, ensure_ascii=False).replace("</", "<\\/")

    try:
        # 주간 채점 표에서도 상세를 열 수 있게 최근 주 작품의 상세까지 모은다.
        history_weeks = sorted(history)
        if tmdb_api_key():
            for w in history_weeks:
                fetch_missing(week_entries(w))
        details = details_for_weeks(history_weeks)
        current_details = details_for(week)
    except Exception as exc:  # 상세 정보가 없어도 대시보드는 만들어야 한다.
        details, current_details = {}, {}
        print(f"작품 상세 생략: {exc}")
    details_json = json.dumps(details, ensure_ascii=False).replace("</", "<\\/")

    try:
        sb_url, sb_key = read_config()
    except StoreNotConfigured:
        sb_url, sb_key = "", ""
    picks_cfg = {"url": sb_url, "key": sb_key, "week": week}
    picks_json = json.dumps(picks_cfg, ensure_ascii=False).replace("</", "<\\/")

    posters = {}
    poster_full = {}
    # 표에 보이는 이번 주 작품 포스터만 넣는다(오프라인에서도 표시).
    for cache_name, info in current_details.items():
        title = cache_name.split("||", 1)[0]
        url = str(info.get("poster") or "")
        if not url:
            continue
        slug = f"tmdb-{info.get('tmdb_id')}"
        if not posters.get(title):
            thumb_path = download_poster(url, POSTER_DIR / f"{slug}.jpg", 96, 85)
            posters[title] = poster_data_uri(thumb_path, 96, 85) if thumb_path else url
        if not poster_full.get(title):
            full_path = download_poster(url.replace("/w342/", "/w780/"),
                                        POSTER_DIR / "full" / f"{slug}.jpg", 520, 78)
            poster_full[title] = (poster_data_uri(full_path, 520, 78) if full_path
                                  else url.replace("/w342/", "/w780/"))

    guide_stats = ""
    if "accuracy" in stats:
        guide_stats += f'\n      <div class="stat"><span title="2026년 실제 결과와 비교해, 남음/떠남을 맞힌 비율입니다">2026년 예측 적중률</span><b>{stats["accuracy"]:.1%}</b></div>'
    if "auc" in stats:
        guide_stats += f'\n      <div class="stat"><span title="AUC라고도 합니다. 1에 가까울수록 남는 작품과 떠나는 작품을 잘 구분합니다">남음/떠남 구분력</span><b>{stats["auc"]:.4f}</b></div>'
    if guide_stats:
        guide_stats = f'\n    <div class="guide-stats">{guide_stats}\n    </div>'

    if "edge_stay" in stats:
        edge_note = (f'<span class="sep-dot" aria-hidden="true">|</span>\n'
                     f'        <span>2026년 실제 결과에서 후보가 남은 비율 {stats["edge_stay"]:.1%}</span>')
    else:
        edge_note = ""

    ret = retention_effect()
    pilot = pilot_effect()

    if ret:
        ret_period = f"{ret['start']} ~ {ret['end']}"
        effect_strip = f"""
  <div class="effect-strip">
    <button type="button" class="effect-strip-card" data-view-link="effect">
      <span>남으면</span>
      <b>다음 주 평균 {ret['views_m']*100:.0f}만 회 · {ret['countries']:.1f}개국</b>
      <small>Top 10에 한 주 더 남습니다</small>
    </button>
    <button type="button" class="effect-strip-card" data-view-link="effect">
      <span>홍보하면</span>
      <b>효과는 아직 확인 전</b>
      <small>가상 {pilot['lift_pp']:+.2f}%포인트, 오차 범위 {pilot['ci_low_pp']:+.2f}~{pilot['ci_high_pp']:+.2f}%포인트</small>
    </button>
  </div>""" if pilot else f"""
  <div class="effect-strip">
    <button type="button" class="effect-strip-card" data-view-link="effect">
      <span>남으면</span>
      <b>다음 주 평균 {ret['views_m']*100:.0f}만 회 · {ret['countries']:.1f}개국</b>
      <small>Top 10에 한 주 더 남습니다</small>
    </button>
    <button type="button" class="effect-strip-card" data-view-link="effect">
      <span>홍보하면</span>
      <b>효과는 아직 확인 전</b>
      <small>12주 비교 실험으로 확인합니다</small>
    </button>
  </div>"""
        retention_card = f"""
      <div class="effect-card">
        <div class="effect-kicker">남았을 때</div>
        <div class="effect-title">남으면 Top 10에 한 주 더 남습니다</div>
        <p class="effect-copy">2023~2026년에 다음 주에도 Top 10에 남은 사례는 <strong>{ret['n']:,}건</strong>입니다. 이들은 다음 주에 평균 <strong>조회수 {ret['views_m']*100:.0f}만 회</strong>를 기록했습니다.</p>
        <p class="effect-copy">또 <strong>{ret['countries']:.1f}개국</strong>에서 Top 10에 올랐고, 평균 <strong>{ret['rank']:.1f}위</strong>였습니다. 남으면 최소 한 주 더 Top 10에 남는다는 뜻입니다.</p>
        <div class="effect-stats">
          <div class="effect-stat"><span>다음 주 평균 조회수</span><b>{ret['views_m']*100:.0f}<small>만 회</small></b></div>
          <div class="effect-stat"><span>다음 주 평균 국가 수</span><b>{ret['countries']:.1f}<small>개국</small></b></div>
          <div class="effect-stat"><span>다음 주 평균 순위</span><b>{ret['rank']:.1f}<small>위</small></b></div>
        </div>
        <p class="effect-copy">떠나면 다음 주에는 Top 10에 없습니다. Top 10 밖에서 본 횟수는 원본 데이터에 없어 알 수 없습니다.</p>
      </div>"""
        effect_source = f"남은 사례: {ret_period} 과거 결과에서 다음 주까지 확인된 {ret['n']:,}건.<br>다음 주 조회수는 같은 작품의 다음 주 기록에서 계산했습니다."
    else:
        effect_strip = ""
        retention_card = """
      <div class="effect-card">
        <div class="effect-kicker">남았을 때</div>
        <div class="effect-title">남으면 Top 10에 한 주 더 남습니다</div>
        <p class="effect-copy">과거 결과 데이터를 불러오지 못해 평균 수치를 표시하지 않습니다.</p>
      </div>"""
        effect_source = "남은 사례: 과거 결과 데이터가 있으면 평균 수치를 계산합니다."

    if pilot:
        pilot_card = f"""
      <div class="effect-card">
        <div class="effect-kicker">홍보 효과</div>
        <div class="effect-title">아직 확인되지 않았습니다</div>
        <span class="effect-badge">12주 비교 실험 예정</span>
        <p class="effect-copy">이 대시보드의 확률은 홍보하지 않았을 때 남을 확률입니다. 홍보 때문에 생긴 효과는 아닙니다.</p>
        <div class="effect-pilot">
          <div><b>가상 연습 8주</b> · {pilot['n']:,}건 · 판단: {pilot['decision']}(연습)</div>
          <div>홍보 효과 차이 <b>{pilot['lift_pp']:+.2f}%포인트</b> · 오차 범위(95%) <b>{pilot['ci_low_pp']:+.2f}~{pilot['ci_high_pp']:+.2f}%포인트</b></div>
          <div>오차 범위에 0이 들어 있어 효과가 있다고 말할 수 없습니다. 실제로 홍보하지 않았으므로 홍보 때문에 생긴 효과도 아닙니다.</div>
        </div>
        <p class="effect-copy">12주 비교 실험에서 홍보 효과가 +5%포인트 이상이고, 오차 범위(95%)의 아래끝이 0보다 크면 효과가 있다고 판단합니다.</p>
      </div>"""
    else:
        pilot_card = """
      <div class="effect-card">
        <div class="effect-kicker">홍보 효과</div>
        <div class="effect-title">아직 확인되지 않았습니다</div>
        <span class="effect-badge">12주 비교 실험 예정</span>
        <p class="effect-copy">이 대시보드의 확률은 홍보하지 않았을 때 남을 확률입니다. 홍보 때문에 생긴 효과는 아닙니다.</p>
        <p class="effect-copy">12주 비교 실험에서 홍보 효과가 +5%포인트 이상이고, 오차 범위(95%)의 아래끝이 0보다 크면 효과가 있다고 판단합니다.</p>
      </div>"""

    effect_section = f"""
  <section id="sec-effect" hidden>
    <div class="sec-head">
      <h2>홍보 효과, 지금 말할 수 있는 것</h2>
      <div class="tools"><span class="effect-source">홍보하지 않았을 때 남을 확률과, 홍보 때문에 생긴 효과를 나눠 보여줍니다.</span></div>
    </div>
    <div class="effect-grid">{retention_card}{pilot_card}
      <div class="effect-card wide">
        <div class="effect-kicker">선택한 작품 기준</div>
        <div class="effect-title" id="effect-picks-title">아직 선택한 작품이 없습니다</div>
        <p class="effect-copy" id="effect-picks-copy">후보 표에서 작품을 선택하면 홍보 없이 남을 기대와 선택한 작품 목록이 여기에 표시됩니다.</p>
        <div class="effect-stats" id="effect-picks-stats" hidden>
          <div class="effect-stat"><span>선택한 작품</span><b id="effect-count">0<small>개</small></b></div>
          <div class="effect-stat"><span>홍보 없이 남을 기대</span><b id="effect-expected">0.0<small>개</small></b></div>
          <div class="effect-stat"><span>평균 남을 확률</span><b id="effect-avg">0.0<small>%</small></b></div>
        </div>
        <div class="effect-list" id="effect-picks-list"></div>
        <p class="effect-copy" id="effect-picks-effect" hidden>홍보로 남는 작품이 늘면 이 가운데 일부가 더 남을 수 있습니다. 다만 얼마나 늘지는 12주 비교 실험 전이라 알 수 없습니다.</p>
        <button type="button" class="effect-cta" id="effect-go-cand">홍보 후보 보기</button>
      </div>
    </div>
    <p class="effect-source">{effect_source}<br>아직 실제 홍보 전이라 효과를 숫자로 약속하지 않습니다.<br>홍보 없이 남을 기대는 선택한 작품의 ‘남을 확률’을 그대로 더한 값입니다.</p>
  </section>"""

    picksbar = """
<div class="picksbar" id="picksbar" hidden aria-live="polite">
  <span><b id="picksbar-count">0</b>개 선택 · 홍보 없이 남을 기대 <b id="picksbar-exp">0.0</b>개 <span id="picksbar-avg">· 평균 0.0%</span></span>
  <span class="picksbar-note">홍보 효과는 12주 비교 실험 전</span>
  <button type="button" class="primary" id="picksbar-effect">효과 보기</button>
  <button type="button" id="picksbar-clear">초기화</button>
</div>"""

    if shap is None:
        factor_lead = "이번 주는 확률을 올리거나 내린 이유 데이터가 없어 표시하지 않습니다."
    else:
        factor_lead = "이유는 예측 확률을 실제 결과에 맞추기 전, 모델이 계산한 값입니다.<br>확률을 가장 크게 올린 이유와 내린 이유를 각각 2개 보여줍니다."

    cand_notes = f"""
    <div class="cand-notes">
      <div class="cand-notes-lead">{factor_lead}</div>
      <details class="exp-note">
        <summary>실험 방법과 기준 보기</summary>
        <div class="exp-note-body">
          <div>• 홍보 방법: 홈 화면 첫 자리와 국가별 앱 알림 1회를 홍보합니다.<br>비교 집단에는 홍보하지 않습니다(전 세계 SNS도 쓰지 않음).</div>
          <div>• 홍보 세기: 이번 실험에서는 홍보 세기나 국가별 SNS 채널을 나누지 않습니다.</div>
          <div>• 확인 일정: 홍보 효과와 ‘한 작품을 더 남게 할 때 드는 비용’은 12주 비교 실험에서 확인합니다.<br>지금은 가상 연습 결과만 있습니다.</div>
        </div>
      </details>
    </div>"""

    if edge_count:
        candidate_section = f"""
    <ul class="sortnote" id="cand-sort-note">
      <li>기본 순서는 ‘남을 확률’이 50%에 가까운 작품부터입니다.</li>
      <li>‘홍보 검토 점수’는 Top 10 순위, 이번 주 조회수, 국가 수, 50%에 가까운 정도를 더해 매깁니다.</li>
      <li>‘남으면 예상 순위’는 다음 주에도 남았을 때의 예상 순위입니다.</li>
      <li>실제 결과와는 평균 1.5위 차이가 나고, ‘≈’는 예상값입니다.</li>
    </ul>
    <div class="tblwrap">
      <table>
        <thead><tr><th>순번</th><th>작품</th><th style="text-align:right">남을 확률</th><th style="text-align:right" title="다음 주에도 Top 10에 남았을 때의 예상 순위 · 실제 결과와 평균 1.5위 차이">남으면 예상 순위</th><th>확률 올린 이유</th><th>확률 내린 이유</th><th style="text-align:right">선택</th></tr></thead>
        <tbody id="cand-rows">
{candidate_rows(edge, shap, posters, poster_full)}        </tbody>
      </table>
    </div>{cand_notes}"""
    else:
        candidate_section = f"""
    <div class="tblwrap">
      <table>
        <thead><tr><th>순번</th><th>작품</th><th style="text-align:right">남을 확률</th><th style="text-align:right" title="다음 주에도 Top 10에 남았을 때의 예상 순위 · 실제 결과와 평균 1.5위 차이">남으면 예상 순위</th><th>확률 올린 이유</th><th>확률 내린 이유</th><th style="text-align:right">선택</th></tr></thead>
        <tbody id="cand-rows"></tbody>
      </table>
    </div>
    <div class="empty">이번 주는 남을 확률 30~70%인 후보 작품이 없습니다.</div>{cand_notes}"""

    retention_json = json.dumps(ret, ensure_ascii=False).replace("</", "<\\/")
    pilot_json = json.dumps(pilot, ensure_ascii=False).replace("</", "<\\/")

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
      <p>매주 새 Top 10이 나오면 다음 주에 남을 확률을 계산합니다.<br>이번 주({week})는 남을 확률이 30~70%인 홍보 후보 {edge_count}개를 먼저 골랐습니다.</p>
    </div>{guide_stats}
  </div>

  <div class="summary">
    <div class="kpis">
      <button type="button" class="kpi" data-kpi-band="all"><span class="label">이번 주 작품</span><b>{total}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="안정"><span class="label">안정 · 70% 이상</span><b style="color:var(--green)">{counts["안정"]}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="경계"><span class="label">후보 · 30~70%</span><b style="color:var(--amber)">{counts["경계"]}<small>개</small></b></button>
      <button type="button" class="kpi" data-kpi-band="위험"><span class="label">위험 · 30% 미만</span><b style="color:var(--red)">{counts["위험"]}<small>개</small></b></button>
    </div>

    <div class="bandsec">
      <div class="bandhead"><span>이번 주 상태별 비율 (남을 확률 기준)</span><span>{total}작품 기준</span></div>
      <div class="bandbar" role="img" aria-label="위험 {counts["위험"]}, 후보 {counts["경계"]}, 안정 {counts["안정"]}">
        <i class="risk" style="width:{width_share(counts["위험"], total)}%"></i>
        <i class="edge" style="width:{width_share(counts["경계"], total)}%"></i>
        <i class="stable" style="width:{width_share(counts["안정"], total)}%"></i>
      </div>
      <div class="bandnote">
        <span><i class="dot risk" aria-hidden="true"></i>위험 {counts["위험"]} · <i class="dot edge" aria-hidden="true"></i>후보 {counts["경계"]} · <i class="dot stable" aria-hidden="true"></i>안정 {counts["안정"]}</span>
        {edge_note}
      </div>
    </div>
  </div>{effect_strip}

  <div class="layout">
  <nav class="sidenav" role="tablist" aria-orientation="vertical" aria-label="섹션 보기">
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-cand" data-view="cand"><span>홍보 후보</span><span class="navcount">{edge_count}</span></button>
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-all" data-view="all"><span>전체 작품</span><span class="navcount">{total}</span></button>
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-week" data-view="week"><span>주별 예측</span><span class="navcount">{len(history)}주</span></button>
    <button class="viewbtn" role="tab" aria-selected="false" aria-controls="sec-effect" data-view="effect"><span>홍보 효과</span></button>
  </nav>
  <div class="panel">

  <section id="sec-cand">
    <div class="sec-head">
      <h2>홍보 후보 {edge_count}개, 확률과 이유</h2>
      <div class="tools">
        <span class="pick-summary" id="pick-summary">선택 <b id="pick-count">0</b> / {edge_count} <button type="button" class="pick-all" id="pick-all">전체 선택</button> <button type="button" class="pick-reset" id="pick-reset" hidden>초기화</button> <button type="button" class="st-link" id="st-bulk" hidden title="선택한 작품을 한 번에 계산">한꺼번에 계산</button></span>
        <select id="cand-sort" aria-label="홍보 후보 정렬">
          <option value="ab-asc">기본 순서 (50%에 가까운 순)</option>
          <option value="mkt-desc">홍보 검토 점수 순</option>
          <option value="prob-desc">남을 확률 높은 순</option>
          <option value="prob-asc">남을 확률 낮은 순</option>
          <option value="pred-asc">남으면 예상 순위 높은 순</option>
          <option value="pred-desc">남으면 예상 순위 낮은 순</option>
          <option value="rank-asc">Top 10 순위 높은 순</option>
          <option value="views-desc">이번 주 조회수 많은 순</option>
          <option value="countries-desc">Top 10에 든 국가 많은 순</option>
        </select>
        <details class="weights">
          <summary title="홍보 검토 점수 비중">점수 비중</summary>
          <div class="weightbox">
            <div class="weighthead">홍보 검토 점수 구성</div>
            <div class="wrow"><span>Top 10 순위</span><b>30%</b></div>
            <div class="wrow"><span>이번 주 조회수</span><b>30%</b></div>
            <div class="wrow"><span>Top 10에 든 국가 수</span><b>25%</b></div>
            <div class="wrow"><span>50%에 가까운 정도</span><b>15%</b></div>
            <p>각 항목은 후보 {edge_count}개 안에서 매긴 순위입니다.<br>점수가 높을수록 먼저 검토합니다.</p>
          </div>
        </details>
      </div>
    </div>{candidate_section}
  </section>

  <section id="sec-all">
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
          <option value="pred-asc">남으면 예상 순위 높은 순</option>
          <option value="pred-desc">남으면 예상 순위 낮은 순</option>
        </select>
      </div>
    </div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>상태</th><th>작품</th><th>종류</th><th>순위</th><th>국가</th><th>이번 주 조회수</th><th style="text-align:right">남을 확률</th><th style="text-align:right" title="다음 주에도 Top 10에 남았을 때의 예상 순위 · 실제 결과와 평균 1.5위 차이">남으면 예상 순위</th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
    <div class="empty" id="empty" hidden>조건에 맞는 작품이 없습니다.</div>
    <div class="pager" id="pager"></div>
  </section>

  <section id="sec-week" hidden>
    <div class="sec-head">
      <h2>주별 예측</h2>
      <div class="tools">
        <select id="week-pick" aria-label="주차 선택">
{week_options}
        </select>
      </div>
    </div>
    <div class="weekmeta" id="week-meta"></div>
    <div class="tblwrap">
      <table>
        <thead><tr><th>상태</th><th>작품</th><th>종류</th><th>순위</th><th>국가</th><th>이번 주 조회수</th><th style="text-align:right">남을 확률</th></tr></thead>
        <tbody id="week-rows"></tbody>
      </table>
    </div>
  </section>

{effect_section}
  </div>
  </div>
{picksbar}

  <div class="foot">
    데이터: Netflix Tudum Top 10 · {week} 주 {total}작품 · 모델 {model_label}<br>
    포스터: Netflix · TMDB<br>
    확률: 홍보하지 않았을 때 다음 주에도 Top 10에 남을 확률입니다. 홍보 때문에 생긴 효과는 아닙니다.<br>
    보정: 예측 확률을 실제 남은 비율에 맞춘 것입니다.<br>
    예상 순위: 다음 주에도 남았을 때를 기준으로 한 값입니다. 실제 결과와는 평균 1.5위 차이가 납니다.<br>
    정렬: 기본은 남을 확률이 50%에 가까운 순서입니다. ‘홍보 검토 점수’는 참고용입니다.<br>
    작품명을 누르면 출연진과 줄거리를 볼 수 있습니다.
  </div>
</div>
<div class="detail-backdrop" id="detail-backdrop" hidden></div>
<aside class="detail-panel" id="detail-panel" hidden role="dialog" aria-modal="true" aria-labelledby="detail-title">
  <button type="button" class="detail-close" id="detail-close" aria-label="닫기">×</button>
  <div id="detail-body"></div>
</aside>
<div class="lightbox" id="lightbox" hidden role="dialog" aria-modal="true" aria-label="포스터 크게 보기">
  <img id="lightbox-img" alt="">
</div>
"""
        "<script>\nconst ROWS = " + rows_json(scores, posters, poster_full) + ";\nconst HISTORY = " + history_json + ";\nconst DETAILS = " + details_json + ";\nconst RETENTION = " + retention_json + ";\nconst PILOT = " + pilot_json + ";\n" + JS.replace("__WEEK__", week).replace("__APP_URL__", APP_URL).replace("__PICKS_CFG__", picks_json) + "</script>\n</body>\n</html>\n"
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
