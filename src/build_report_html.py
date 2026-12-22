"""마크다운 리포트를 그림 내장 HTML로 바꾼다.

실행:
    python -m src.build_report_html

산출물:
    reports/analysis/report.html
    reports/analysis/eda_report.html
"""
from __future__ import annotations

import base64
import html as html_lib
import re
from pathlib import Path

import mistune

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

CSS = """
  :root {
    --ink: #1d2025; --muted: #5c6570; --line: #e5e8ec; --soft: #f6f7f9;
    --brand: #e50914; --brand-dark: #b00610; --link: #b3121a; --bg: #ffffff;
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; scroll-padding-top: 76px; }
  body { margin: 0; background: var(--bg); color: var(--ink); font-size: 16.5px;
         line-height: 1.76; word-break: keep-all; overflow-wrap: break-word;
         font-family: "Pretendard Variable", Pretendard, "Malgun Gothic",
                      "Apple SD Gothic Neo", "Noto Sans KR", "Segoe UI", sans-serif; }
  a { color: var(--link); text-decoration: none; }
  a:hover { text-decoration: underline; text-underline-offset: 3px; }
  strong { color: #121418; }

  .topbar { position: sticky; top: 0; z-index: 20; display: flex; align-items: center;
            gap: 14px; height: 56px; padding: 0 28px; color: #fff;
            background: rgba(18, 20, 24, .97); backdrop-filter: blur(6px); }
  .brand { display: flex; align-items: center; gap: 9px; font-size: 12.5px;
           font-weight: 800; letter-spacing: .14em; }
  .brand::before { content: ""; width: 9px; height: 9px; border-radius: 2px;
                   background: var(--brand); }
  .doctype { color: #9aa3ad; font-size: 12.5px; letter-spacing: .08em; }
  .print-btn { margin-left: auto; appearance: none; cursor: pointer; color: #fff;
               font: inherit; font-size: 12.5px; letter-spacing: .02em;
               padding: 6px 14px; border: 1px solid rgba(255, 255, 255, .28);
               border-radius: 999px; background: transparent; }
  .print-btn:hover { background: rgba(255, 255, 255, .12); }

  .layout { display: flex; align-items: flex-start; gap: 52px;
            max-width: 1220px; margin: 0 auto; padding: 46px 30px 90px; }
  .sidebar { position: sticky; top: 86px; flex: 0 0 246px; width: 246px;
             max-height: calc(100vh - 118px); overflow-y: auto; padding-right: 4px; }
  .toc-title { font-size: 11.5px; font-weight: 800; letter-spacing: .16em;
               color: var(--brand); margin: 0 0 12px 2px; }
  .toc ul { list-style: none; margin: 0; padding: 0; }
  .toc > ul { border-left: 2px solid var(--line); }
  .toc ul ul { margin: 0; }
  .toc a { display: block; margin-left: -2px; padding: 5px 0 5px 13px;
           border-left: 2px solid transparent; color: var(--muted);
           font-size: 13.5px; line-height: 1.45; }
  .toc ul ul a { padding-left: 26px; font-size: 12.8px; }
  .toc a:hover { color: var(--ink); text-decoration: none; }
  .toc a.active { color: var(--brand-dark); border-left-color: var(--brand);
                  font-weight: 700; }

  .content { flex: 1 1 auto; min-width: 0; max-width: 880px; }
  .content > :first-child { margin-top: 0; }
  h1, h2, h3, h4 { line-height: 1.35; scroll-margin-top: 84px; }
  h1 { font-size: 31px; letter-spacing: -.015em; margin: 0 0 20px; padding-bottom: 20px;
       border-bottom: 1px solid var(--line); }
  h1::before { content: ""; display: block; width: 34px; height: 4px;
               border-radius: 2px; background: var(--brand); margin-bottom: 16px; }
  h2 { font-size: 23px; letter-spacing: -.01em; margin: 54px 0 16px; }
  h2::before { content: ""; display: inline-block; width: 10px; height: 10px;
               border-radius: 2px; background: var(--brand); margin-right: 10px;
               vertical-align: 2px; }
  h3 { font-size: 18.5px; margin: 34px 0 10px; }
  h4 { font-size: 16.5px; margin: 26px 0 8px; color: #33383f; }
  .anchor { opacity: 0; margin-left: 8px; color: #c6ccd3; font-weight: 500;
            font-size: .74em; transition: opacity .15s; }
  h2:hover .anchor, h3:hover .anchor, .anchor:focus { opacity: 1; }
  .anchor:hover { color: var(--brand); text-decoration: none; }

  .content p { margin: 12px 0; }
  .content p > strong:only-child { display: block; font-size: 16.5px;
                                   margin: 26px 0 4px; color: #121418; }
  ul, ol { margin: 10px 0 14px; padding-left: 24px; }
  li { margin: 7px 0; }
  li::marker { color: var(--brand); }
  h1 + ul { list-style: none; margin: 0 0 28px; padding: 14px 18px;
            background: var(--soft); border: 1px solid var(--line);
            border-radius: 10px; font-size: 13.8px; color: var(--muted);
            line-height: 1.66; }
  h1 + ul li { margin: 4px 0; }

  .table-wrap { margin: 18px 0 22px; overflow-x: auto;
                border: 1px solid var(--line); border-radius: 10px; }
  table { border-collapse: collapse; width: 100%; font-size: 14.5px;
          line-height: 1.55; font-variant-numeric: tabular-nums; }
  th, td { border-bottom: 1px solid var(--line); padding: 9px 13px;
           text-align: left; vertical-align: top; }
  thead th { background: var(--soft); color: #333a42; font-weight: 700;
             border-bottom: 1px solid #d9dee4; }
  tbody tr:last-child td { border-bottom: 0; }
  tbody tr:nth-child(even) td { background: #fbfbfc; }
  tbody tr:hover td { background: #fff4f4; }

  .content img { display: block; max-width: 100%; height: auto; margin: 20px auto 6px;
                 border: 1px solid var(--line); border-radius: 8px; background: #fff; }
  .content p > em:only-child { display: block; max-width: 660px; margin: 8px auto 26px;
                               font-style: normal; font-size: 13px; line-height: 1.65;
                               color: var(--muted); text-align: center; }
  code { background: #f2f4f6; border: 1px solid #e6e9ed; padding: .5px 5px;
         border-radius: 5px; font-size: .86em;
         font-family: "Cascadia Mono", Consolas, monospace; word-break: break-word; }
  pre { background: #14161a; color: #e8eaed; padding: 14px 16px;
        border-radius: 10px; overflow-x: auto; }
  pre code { background: none; border: 0; padding: 0; color: inherit; }
  blockquote { margin: 18px 0; padding: 12px 18px; background: var(--soft);
               border-left: 3px solid #c9cfd6; border-radius: 0 8px 8px 0;
               color: #41474f; }
  blockquote p { margin: 4px 0; }
  hr { border: 0; border-top: 1px solid var(--line); margin: 40px 0; }

  .summary { background: linear-gradient(180deg, #fff8f8, #fff);
             border: 1px solid #f3d4d5; border-radius: 12px;
             padding: 22px 24px 12px; margin: 24px 0 32px;
             box-shadow: 0 1px 2px rgba(229, 9, 20, .05); }
  .summary .label { display: inline-block; background: var(--brand); color: #fff;
                    font-size: 11.5px; font-weight: 800; letter-spacing: .14em;
                    padding: 4px 10px; border-radius: 999px; margin-bottom: 12px; }
  .summary p { margin: 10px 0; font-size: 15.5px; color: #2a2f36; }
  mark { background: #ffe9a8; color: inherit; padding: 0 4px; border-radius: 3px; }
  .nowrap { white-space: nowrap; }

  .to-top { position: fixed; right: 28px; bottom: 28px; z-index: 30;
            display: flex; align-items: center; justify-content: center;
            width: 42px; height: 42px; border-radius: 50%; background: #17191d;
            color: #fff; font-size: 17px; box-shadow: 0 6px 16px rgba(0, 0, 0, .18);
            opacity: 0; pointer-events: none; transition: opacity .2s; }
  .to-top.show { opacity: 1; pointer-events: auto; }

  @media (max-width: 1080px) {
    .layout { display: block; max-width: 940px; padding: 34px 22px 70px; }
    .sidebar { display: none; }
    .content { max-width: none; }
    body { font-size: 16px; }
  }
  @media (max-width: 640px) {
    .topbar { padding: 0 16px; }
    .doctype { display: none; }
    h1 { font-size: 25px; }
    h2 { font-size: 20px; }
    body { font-size: 15.5px; }
  }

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
    .topbar, .sidebar, .to-top, .anchor { display: none !important; }
    .layout { display: block; max-width: none; margin: 0; padding: 0; }
    .content { max-width: none; }
    body { max-width: none; margin: 0; padding: 0; font-size: 11.4pt;
           line-height: 1.62; color: #000; background: #fff; }
    a { color: inherit; text-decoration: none; }
    h1, h2, h3, h4 { break-after: avoid; }
    h1 { font-size: 23pt; }
    h2 { font-size: 16pt; margin-top: 22pt; }
    h3 { font-size: 12.5pt; }
    .content p { margin: 8px 0; }
    .content img { margin: 12px auto 4px; }
    .table-wrap { margin: 12px 0 16px; }
    img, pre, blockquote, .summary { break-inside: avoid; }
    tr { break-inside: avoid; }
    thead { display: table-header-group; }
    p > em { break-before: avoid; }
    p, li { orphans: 2; widows: 2; break-inside: avoid; }
    .table-wrap { overflow: visible; }
    .summary { box-shadow: none; padding: 16px 18px 6px; background: #fff8f8;
               -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .summary p { margin: 6px 0; font-size: 10.8pt; line-height: 1.6; }
    thead th, mark { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  }
"""

SCRIPT = """
(function () {
  var links = Array.prototype.slice.call(document.querySelectorAll('.toc a'));
  var heads = links.map(function (a) {
    return document.getElementById(decodeURIComponent(a.hash.slice(1)));
  }).filter(Boolean);

  function activate(id) {
    links.forEach(function (a) {
      a.classList.toggle('active', a.hash === '#' + id);
    });
  }

  function spy() {
    var current = null;
    heads.forEach(function (h) {
      if (h.getBoundingClientRect().top <= 120) { current = h.id; }
    });
    if (current) { activate(current); }
  }

  var toTop = document.querySelector('.to-top');
  function onScroll() {
    if (toTop) { toTop.classList.toggle('show', window.scrollY > 720); }
    spy();
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  var btn = document.querySelector('.print-btn');
  if (btn) { btn.addEventListener('click', function () { window.print(); }); }
})();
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


HEADING_RE = re.compile(r"<h([23])>(.*?)</h\1>", re.S)
TABLE_RE = re.compile(r"<table>.*?</table>", re.S)


def add_anchors(html: str) -> tuple[str, list[tuple[int, str, str]]]:
    """h2·h3에 id와 링크를 달고 목차에 쓸 (수준, id, 제목) 목록을 만든다."""
    entries: list[tuple[int, str, str]] = []

    def repl(match: re.Match) -> str:
        level = int(match.group(1))
        inner = match.group(2)
        label = html_lib.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        anchor = f"sec-{len(entries) + 1}"
        entries.append((level, anchor, label))
        return (f'<h{level} id="{anchor}">{inner}'
                f'<a class="anchor" href="#{anchor}" aria-hidden="true">#</a></h{level}>')

    return HEADING_RE.sub(repl, html), entries


def build_toc(entries: list[tuple[int, str, str]]) -> str:
    """제목 목록을 사이드바 목차로 바꾼다. h3는 h2 아래에 접어 넣는다."""
    if not entries:
        return ""
    tree: list[dict] = []
    for level, anchor, label in entries:
        item = {"anchor": anchor, "label": html_lib.escape(label), "children": []}
        if level == 2 or not tree:
            tree.append(item)
        else:
            tree[-1]["children"].append(item)

    def render(items: list[dict]) -> str:
        parts = ["<ul>"]
        for item in items:
            parts.append(f'<li><a href="#{item["anchor"]}">{item["label"]}</a>')
            if item["children"]:
                parts.append(render(item["children"]))
            parts.append("</li>")
        parts.append("</ul>")
        return "".join(parts)

    return ('<aside class="sidebar"><nav class="toc" aria-label="목차">'
            '<div class="toc-title">목차</div>' + render(tree) + "</nav></aside>")


def wrap_tables(html: str) -> str:
    """표를 가로 스크롤·둥근 테두리를 담당하는 상자로 감싼다."""
    return TABLE_RE.sub(lambda m: f'<div class="table-wrap">{m.group(0)}</div>', html)


def build(src: Path, dst: Path) -> None:
    text = src.read_text(encoding="utf-8")
    title = next((line[2:].strip() for line in text.splitlines()
                  if line.startswith("# ")), src.stem)
    body = mistune.create_markdown(escape=False,
                                   plugins=["table", "strikethrough"])(text)
    body = keep_dates_together(body)
    body = wrap_tables(body)
    body, entries = add_anchors(body)
    body = embed_images(body, src.parent)
    html = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{html_lib.escape(title)}</title>
<style>{CSS}</style>
</head>
<body id="page-top">
<header class="topbar">
  <span class="brand">NETFLIX TOP 10</span>
  <span class="doctype">분석 리포트</span>
  <button type="button" class="print-btn">인쇄 / PDF 저장</button>
</header>
<div class="layout">
{build_toc(entries)}
<main class="content">
{body}
</main>
</div>
<a class="to-top" href="#page-top" aria-label="맨 위로">↑</a>
<script>{SCRIPT}</script>
</body>
</html>
"""
    dst.write_text(html, encoding="utf-8")
    print(f"저장: {dst}")


if __name__ == "__main__":
    build(REPORTS / "analysis" / "report.md", REPORTS / "analysis" / "report.html")
    build(REPORTS / "analysis" / "eda_report.md", REPORTS / "analysis" / "eda_report.html")
