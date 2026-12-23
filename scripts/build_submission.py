"""제출물(리포트 PDF·코드 TXT·발표자료·대시보드 zip·GitLab 주소)을 다시 만든다.

실행:
    python scripts/build_submission.py                  # submission/ 전체 재생성
    python scripts/build_submission.py --outdir _dryrun # 임시 폴더로 드라이런
    python scripts/build_submission.py --week 2026-12-20 --skip txt

PDF는 reports/analysis/*.md를 그림 내장 HTML로 바꾼 뒤 Edge headless로 인쇄한다.
zip에 넣을 주는 --week(기본: reports/dashboards/dashboard_<주>.html 중 최신)로 정한다.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import date
from pathlib import Path

import mistune

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SUB = ROOT / "submission"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
PREFIX = "박경선_ABA6_"

PDF_SOURCES = [
    ("eda_report", f"{PREFIX}EDA_리포트.pdf"),
    ("modeling_report", f"{PREFIX}모델링_결과_보고서.pdf"),
    ("insight_report", f"{PREFIX}비즈니스_인사이트_리포트.pdf"),
]

REPORT_CSS = """
  @page {
  size: A4; margin: 15mm 15mm 17mm; background: #0B0B0D;
  @bottom-left {
    content: "NETFLIX TOP 10 · REPORT"; color: #6B7078; font-size: 8pt;
    letter-spacing: .12em; font-family: "Malgun Gothic", "Segoe UI", sans-serif;
  }
  @bottom-right {
    content: counter(page) " / " counter(pages); color: #9AA0A6; font-size: 8.6pt;
    font-family: "Malgun Gothic", "Segoe UI", sans-serif;
  }
}
  html, body { background: #0B0B0D !important; }
  body {
    font-family: "Noto Sans KR", "Malgun Gothic", "Segoe UI", sans-serif;
    line-height: 1.78; max-width: 880px; margin: 0 auto; padding: 38px 24px 44px;
    color: #F3F3F4; -webkit-print-color-adjust: exact; print-color-adjust: exact;
    word-break: keep-all;
  }
  body::before {
    content: "NETFLIX TOP 10 · REPORT";
    display: block; color: #E50914; font-size: 9.2pt; font-weight: 800;
    letter-spacing: .2em; margin: 0 0 12px;
  }
  h1, h2, h3 { line-height: 1.32; color: #fff; }
  h1 { font-size: 22pt; font-weight: 800; margin: 0 0 20px; padding-bottom: 14px;
       border-bottom: 2px solid #E50914; }
  h1::before {
    content: "N"; display: inline-block; width: 31px; height: 31px; line-height: 31px;
    margin-right: 10px; text-align: center; vertical-align: 4px;
    background: #E50914; color: #fff; border-radius: 7px;
    font-size: 19.5pt; font-weight: 900;
  }
  h2 { font-size: 17.5pt; margin: 32px 0 14px; padding-left: 12px;
       border-left: 4px solid #E50914; }
  h3 { font-size: 13.8pt; margin: 24px 0 10px; color: #F3F3F4; }
  p { margin: 11px 0; }
  strong { color: #fff; }
  a { color: #FF7A7A; text-decoration: none; }
  ul, ol { margin: 9px 0 14px; padding-left: 24px; }
  ul { break-inside: avoid; }
  li { margin: 5px 0; }
  li::marker { color: #E50914; }
  h1 + ul {
    list-style: none; padding: 14px 17px; margin: 0 0 24px;
    background: #121216; border: 1px solid #26262B; border-radius: 10px;
    color: #9AA0A6; font-size: 10.2pt; line-height: 1.7;
  }
  h1 + ul li { margin: 4px 0; }
  h1 + ul li::before { content: "•"; color: #E50914; margin-right: 7px; }
  h1 + ul li::marker { content: ""; }
  h1 + ul code { white-space: nowrap; }
  table { border-collapse: collapse; width: 100%; margin: 14px 0 16px;
          font-size: 10.6pt; background: #121216; border: 1px solid #26262B; }
  thead { display: table-header-group; }
  th, td { border: 1px solid #26262B; padding: 7px 10px; text-align: left;
           vertical-align: top; }
  th { background: #17171C; color: #9AA0A6; font-weight: 600; }
  td { color: #E6E6E8; }
  td:first-child:not(.plain) { color: #fff; font-weight: 600; }
  tr:nth-child(even) td { background: #101014; }
  img { max-width: 100%; height: auto; display: block; margin: 12px auto;
        background: #fff; padding: 8px; border: 1px solid #26262B; border-radius: 10px; }
  p > em { display: block; color: #9AA0A6; font-size: 9.9pt; font-style: normal;
           line-height: 1.6; margin: -4px 0 12px; }
  code { background: #1A1A1F; color: #FFB3B3; padding: 1px 5px; border-radius: 4px; }
  .nowrap { white-space: nowrap; }
  pre { background: #1A1A1F; border: 1px solid #26262B; padding: 12px;
        border-radius: 8px; overflow-x: auto; }
  blockquote { border-left: 3px solid #E50914; margin: 12px 0; padding-left: 14px;
               color: #9AA0A6; }
  hr { border: 0; border-top: 1px solid #26262B; margin: 24px 0; }
  .summary { background: #121216; border: 1px solid #2A2A30; border-left: 4px solid #E50914;
             border-radius: 8px; padding: 14px 18px; margin: 16px 0 22px; }
  .summary .label { color: #E50914; font-size: 9pt; font-weight: 800; letter-spacing: .14em;
                    margin-bottom: 8px; }
  .summary p { margin: 8px 0; }
  mark { background: #FFD166; color: #0B0B0D; padding: 0 4px; border-radius: 3px;
         font-weight: 700; }
  .pagebreak { break-before: page; page-break-before: always; }
  .table-wrap { break-inside: avoid; page-break-inside: avoid; }
  @media print {
    body { max-width: none; margin: 0; padding: 0; font-size: 11.5pt; }
    body::before { font-size: 8.8pt; }
    h1, h2, h3 { break-after: avoid-page; page-break-after: avoid; }
    img, pre, blockquote, table { break-inside: avoid; page-break-inside: avoid; }
    .summary { break-inside: avoid; page-break-inside: avoid; }
    img { max-width: 62%; max-height: 124mm; margin: 10px auto; break-after: avoid; }
    tr { break-inside: avoid; page-break-inside: avoid; }
    p > em { break-before: avoid; }
    p, li { orphans: 2; widows: 2; break-inside: avoid; }
    .pagebreak { break-before: page; }
  }
"""

ZIP_README = """넷플릭스 Top 10 잔류 예측 대시보드
====================================

[1] 정적 대시보드 (설치 없이 보기)
- dashboard_{week}.html 파일을 브라우저로 연다.
- {week} 주 40작품의 위험·경계·안정 구간, 경계 후보, 마케팅 우선순위, SHAP 상위 요인을 보여준다.
- 포스터·표·순위 그래프는 파일에 내장되어 오프라인에서도 보인다.
- 상세 패널의 v1 확률과 '일괄 계산'은 배포 서버 API를 호출하므로, 인터넷이 없으면 이 두 기능만 표시되지 않는다.

[2] Streamlit 대시보드 (직접 실행)
1) Python 3.12 환경에서: pip install -r requirements.txt
2) 이 폴더에서: streamlit run app/app.py
3) 브라우저에서 http://localhost:8501 접속

- 「잔류 예측」 탭: 전주 정보가 필요 없는 단건 계산기(v1 로지스틱, models/stay_logistic.joblib).
- 「주간 채점」 탭: Supabase에 올라온 배치 결과를 읽는다. 키가 없으면 안내 문구가 표시된다.

[3] 폴더 구성
- app/app.py          Streamlit 앱
- src/                공용 모듈(store 등)
- data/processed/     계산기·차트용 데이터(top10_global_labeled.csv)
- models/             계산기 모델(stay_logistic.joblib)
- dashboard_{week}.html  정적 대시보드
"""

ZIP_ENTRIES = [
    "requirements.txt",
    ".streamlit/config.toml",
    "app/app.py",
    "models/stay_logistic.joblib",
    "src/assign.py",
    "src/build_dashboard.py",
    "src/build_report_html.py",
    "src/calibrate.py",
    "src/features.py",
    "src/fetch_raw.py",
    "src/log_promo.py",
    "src/modeling.py",
    "src/monitor.py",
    "src/pilot_futility.py",
    "src/pilot_outcome.py",
    "src/rank.py",
    "src/score_latest.py",
    "src/store.py",
    "src/targets.py",
    "src/__init__.py",
    "data/processed/top10_global_labeled.csv",
]


def embed_images(html: str, base_dir: Path) -> str:
    def repl(match: re.Match) -> str:
        src = match.group(1)
        path = (base_dir / src).resolve()
        if not path.exists():
            raise FileNotFoundError(path)
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'src="data:image/png;base64,{data}"'
    return re.sub(r'src="([^"]*figures/[^"]+)"', repl, html)


def keep_dates_together(html: str) -> str:
    """줄바꿈 때 날짜(2026-11-29, 11-29)가 하이픈에서 갈라지지 않게 감싼다."""
    pattern = re.compile(r"(?<![\d-])(\d{4}-\d{2}-\d{2}|\d{2}-\d{2})(?![\d-])")
    return pattern.sub(r'<span class="nowrap">\1</span>', html)


def wrap_tables(html: str) -> str:
    """표가 페이지 경계에서 쪼개지지 않도록 블록으로 감싼다."""
    pattern = re.compile(r"<table>.*?</table>", re.S)
    return pattern.sub(lambda m: f'<div class="table-wrap">{m.group(0)}</div>', html)


def html_from_md(md: Path, dst: Path) -> None:
    text = md.read_text(encoding="utf-8")
    title = next(line[2:].strip() for line in text.splitlines() if line.startswith("# "))
    body = mistune.create_markdown(escape=False, plugins=["table", "strikethrough"])(text)
    body = keep_dates_together(body)
    body = wrap_tables(body)
    body = embed_images(body, md.parent)
    dst.write_text(f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
{REPORT_CSS}
</style>
</head>
<body>
{body}
</body>
</html>
""", encoding="utf-8")


def to_pdf(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    subprocess.run(
        [str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={dst}", src.as_uri()],
        check=True, timeout=180,
    )
    if not dst.exists() or dst.stat().st_size < 10_000:
        raise RuntimeError(f"PDF 생성 실패: {dst}")


def build_pdfs(html_dir: Path, outdir: Path) -> None:
    for stem, pdf_name in PDF_SOURCES:
        html = html_dir / f"{stem}.html"
        html_from_md(REPORTS / "analysis" / f"{stem}.md", html)
        to_pdf(html, outdir / pdf_name)
        print("PDF:", pdf_name, f"{(outdir / pdf_name).stat().st_size:,} bytes")


def notebook_body(path: Path) -> str:
    """노트북 셀을 순서대로. 코드 셀은 '# --- cell N ---' 머리말을 붙인다."""
    nb = json.loads(path.read_text(encoding="utf-8"))
    chunks: list[str] = []
    n = 0
    for cell in nb["cells"]:
        src = "".join(cell.get("source", [])).rstrip()
        if cell.get("cell_type") == "code":
            n += 1
            chunks.append(f"# --- cell {n} ---\n{src}".rstrip())
        elif cell.get("cell_type") == "markdown" and src:
            chunks.append(src)
    return "\n\n".join(chunks)


def section(title: str, body: str) -> str:
    return f"\n\n{'=' * 100}\n## {title}\n{'=' * 100}\n\n{body}"


def build_code_txt(dst: Path, gen_date: str) -> None:
    header = "\n".join([
        "넷플릭스 Top 10 잔류 예측 — 분석 코드",
        f"생성일: {gen_date}",
        "",
        "구성",
        "  PART 1. 노트북 분석 코드 (1.0 → 7.0, 코드·설명 셀 수록)",
        "  PART 2. 재사용 모듈·배치·대시보드·스크립트 (src/*.py, app/app.py, scripts/*.ps1, tests/*.py)",
        "",
        "실행 환경: Python 3.12, requirements.txt 참고",
        "데이터 준비: python -m src.fetch_raw",
        "노트북 실행 순서: 1.0 → 6.0 (7.0은 순위 예측, 선택)",
        "",
        "PART 1. 노트북 분석 코드",
    ])
    text = header
    for nb in sorted((ROOT / "notebooks").glob("*.ipynb")):
        text += section(f"notebooks/{nb.name}", notebook_body(nb))
    text += f"\n\n\n{'=' * 100}\nPART 2. 재사용 모듈·배치·대시보드·스크립트\n{'=' * 100}"

    files = (sorted((ROOT / "src").glob("*.py"))
             + [ROOT / "app" / "app.py"]
             + sorted((ROOT / "scripts").glob("*.ps1"))
             + sorted((ROOT / "scripts").glob("*.py"))
             + sorted((ROOT / "tests").glob("*.py")))
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        text += section(rel, path.read_text(encoding="utf-8").rstrip("\n"))

    dst.write_text(text + "\n", encoding="utf-8-sig")
    print("TXT:", dst.name, f"{dst.stat().st_size:,} bytes")


def make_dashboard_zip(dst: Path, week: str, stage: Path) -> None:
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "app").mkdir(parents=True)
    (stage / "src").mkdir()
    (stage / "data" / "processed").mkdir(parents=True)
    (stage / "models").mkdir()
    (stage / ".streamlit").mkdir()
    for rel in ZIP_ENTRIES:
        target = stage / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    dash = REPORTS / "dashboards" / f"dashboard_{week}.html"
    if not dash.exists():
        raise FileNotFoundError(f"대시보드 없음: {dash}")
    shutil.copy2(dash, stage / f"dashboard_{week}.html")
    (stage / "README.txt").write_text(ZIP_README.format(week=week), encoding="utf-8-sig")
    if dst.exists():
        dst.unlink()
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in stage.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(stage))
    with zipfile.ZipFile(dst) as zf:
        assert len(zf.namelist()) == len(ZIP_ENTRIES) + 2, zf.namelist()
    print("ZIP:", dst.name, f"{dst.stat().st_size:,} bytes", f"{len(ZIP_ENTRIES) + 2}항목")


def git_head() -> str:
    return subprocess.run(
        ["git", "log", "-1", "--date=format:%Y-%m-%d", "--format=%h %s (%ad)"],
        cwd=ROOT, check=True, capture_output=True, text=True,
        encoding="utf-8").stdout.strip()


def update_gitlab_txt(dst: Path, commit: str | None) -> None:
    path = dst / f"{PREFIX}GitLab_주소.txt"
    line = f"기준 커밋 ({date.today().isoformat()}): {commit or git_head()}"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else (
        "GitLab 저장소\n"
        "https://kdt-gitlab.elice.io/aba_track/class_06/project_01/pks\n\n"
        "브랜치: main\n"
        f"{line}\n\n"
        "클론: git clone https://kdt-gitlab.elice.io/aba_track/class_06/project_01/pks.git\n"
    )
    text = re.sub(r"^(?:최신|기준) 커밋.*$", line, text, count=1, flags=re.M)
    path.write_text(text, encoding="utf-8-sig")
    print("GitLab:", line)


def main() -> None:
    parser = argparse.ArgumentParser(description="제출물 재생성")
    parser.add_argument("--outdir", default=str(SUB), help="제출물 출력 폴더 (기본: submission)")
    parser.add_argument("--week", default=None, help="zip에 넣을 대시보드 주 (기본: 최신)")
    parser.add_argument("--date", default=date.today().isoformat(), help="코드 TXT 생성일")
    parser.add_argument("--commit", default=None, help="6_GitLab_주소.txt에 적을 커밋 (기본: git HEAD)")
    parser.add_argument("--skip", default="", help="건너뛸 단계: pdf,txt,ppt,zip,gitlab (쉼표 구분)")
    args = parser.parse_args()

    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    week = args.week or max(
        (p.stem.split("_", 1)[1] for p in (REPORTS / "dashboards").glob("dashboard_*.html")))

    build_dir = Path(tempfile.mkdtemp(prefix="submission_build_"))
    try:
        if "pdf" not in skip:
            build_pdfs(build_dir, outdir)
        if "txt" not in skip:
            build_code_txt(outdir / f"{PREFIX}분석_코드.txt", args.date)
        if "ppt" not in skip:
            shutil.copy2(REPORTS / "presentations" / "포트폴리오_발표자료.pptx", outdir / f"{PREFIX}발표자료.pptx")
            print("PPT:", (outdir / f"{PREFIX}발표자료.pptx").stat().st_size, "bytes")
        if "zip" not in skip:
            make_dashboard_zip(outdir / f"{PREFIX}대시보드.zip", week, build_dir / "dashboard")
        if "gitlab" not in skip:
            update_gitlab_txt(outdir, args.commit)
    finally:
        shutil.rmtree(build_dir, ignore_errors=True)

    print("완료:", outdir)


if __name__ == "__main__":
    main()
