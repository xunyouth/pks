"""마크다운 리포트를 그림 내장 HTML로 바꾼다.

실행:
    python -m src.build_report_html

산출물:
    reports/analysis/report.html
    reports/analysis/eda_report.html
"""
from __future__ import annotations

import base64
import re
from pathlib import Path

import mistune

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

CSS = """
  body { font-family: "Malgun Gothic", "Segoe UI", sans-serif; line-height: 1.7;
         font-size: 17px; max-width: 940px; margin: 44px auto; padding: 0 24px; color: #1f2328; }
  h1, h2, h3 { line-height: 1.3; margin-top: 1.6em; }
  h1 { font-size: 34px; border-bottom: 2px solid #d0d7de; padding-bottom: 10px; }
  h2 { font-size: 25px; border-bottom: 1px solid #d8dee4; padding-bottom: 7px; }
  h3 { font-size: 19px; }
  table { border-collapse: collapse; width: 100%; margin: 16px 0; font-size: 15px; }
  th, td { border: 1px solid #d0d7de; padding: 8px 11px; text-align: left; }
  th { background: #f6f8fa; }
  tr:nth-child(even) td { background: #fbfcfd; }
  img { max-width: 100%; height: auto; border: 1px solid #eaeef2; border-radius: 6px; }
  code { background: #f6f8fa; padding: 1px 5px; border-radius: 4px; }
  pre { background: #f6f8fa; padding: 12px; border-radius: 6px; overflow-x: auto; }
  blockquote { border-left: 4px solid #d0d7de; margin: 0; padding-left: 14px; color: #57606a; }
  hr { border: 0; border-top: 1px solid #d8dee4; margin: 28px 0; }
  .summary { background: #fff7f7; border: 1px solid #ffd9d9; border-left: 4px solid #E50914;
             border-radius: 8px; padding: 16px 20px; margin: 20px 0; }
  .summary .label { color: #E50914; font-size: 13px; font-weight: 800; letter-spacing: .12em;
                    margin-bottom: 8px; }
  .summary p { margin: 8px 0; }
  mark { background: #fff1a8; color: #1f2328; padding: 0 4px; border-radius: 3px; }
  .nowrap { white-space: nowrap; }
  @media print {
    @page {
      size: A4; margin: 14mm 12mm 15mm;
      @bottom-left {
        content: "NETFLIX TOP 10 · REPORT"; color: #6b7078; font-size: 7pt;
        letter-spacing: .12em; font-family: "Malgun Gothic", "Segoe UI", sans-serif;
      }
      @bottom-right {
        content: counter(page) " / " counter(pages); color: #57606a; font-size: 8pt;
        font-family: "Malgun Gothic", "Segoe UI", sans-serif;
      }
    }
    body { max-width: none; margin: 0; padding: 0; font-size: 11.4pt; }
    h1, h2, h3 { break-after: avoid; }
    table, img, pre, blockquote { break-inside: avoid; }
    tr { break-inside: avoid; }
    img { break-after: avoid; }
    p > em { break-before: avoid; break-after: avoid; }
    p, li { orphans: 2; widows: 2; break-inside: avoid; }
    .summary { break-inside: avoid; }
  }
"""


def keep_dates_together(html: str) -> str:
    """줄바꿈 때 날짜(2026-11-29, 11-29)가 하이픈에서 갈라지지 않게 감싼다."""
    pattern = re.compile(r"(?<![\d-])(\d{4}-\d{2}-\d{2}|\d{2}-\d{2})(?![\d-])")
    return pattern.sub(r'<span class="nowrap">\1</span>', html)


def embed_images(html: str, base_dir: Path) -> str:
    """<img src="../figures/x.png">를 base64 data URI로 바꾼다."""
    def repl(match: re.Match) -> str:
        src = match.group(1)
        path = (base_dir / src).resolve()
        if not path.exists():
            return match.group(0)
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'src="data:image/png;base64,{data}"'
    return re.sub(r'src="([^"]*figures/[^"]+)"', repl, html)


def build(src: Path, dst: Path) -> None:
    text = src.read_text(encoding="utf-8")
    title = next((line[2:].strip() for line in text.splitlines()
                  if line.startswith("# ")), src.stem)
    body = mistune.create_markdown(escape=False,
                                   plugins=["table", "strikethrough"])(text)
    body = keep_dates_together(body)
    body = embed_images(body, src.parent)
    html = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""
    dst.write_text(html, encoding="utf-8")
    print(f"저장: {dst}")


if __name__ == "__main__":
    build(REPORTS / "analysis" / "report.md", REPORTS / "analysis" / "report.html")
    build(REPORTS / "analysis" / "eda_report.md", REPORTS / "analysis" / "eda_report.html")
