#!/usr/bin/env python3
"""Render 04_report/presentation/PPE_Viva_PPT_Script.md to a clean, styled PDF
using headless Chrome Print-to-PDF (zero extra dependencies)."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MD_PATH = ROOT / "PPE_Viva_PPT_Script.md"
PDF_PATH = ROOT / "PPE_Viva_PPT_Script.pdf"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def _inline_fmt(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    return text


def md_to_html(md_text: str) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    in_ul = False
    in_ol = False
    in_table = False
    table_rows: list[list[str]] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def flush_table() -> None:
        nonlocal in_table, table_rows
        if not in_table:
            return
        out.append("<table>")
        for r_idx, row in enumerate(table_rows):
            if r_idx == 1 and all(re.match(r"^:?-{2,}:?$", c.strip()) for c in row):
                continue
            tag = "th" if r_idx == 0 else "td"
            out.append("<tr>" + "".join(f"<{tag}>{_inline_fmt(c.strip())}</{tag}>" for c in row) + "</tr>")
        out.append("</table>")
        in_table = False
        table_rows = []

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()

        if stripped.startswith("|") and stripped.endswith("|"):
            close_lists()
            in_table = True
            cells = [c for c in stripped[1:-1].split("|")]
            table_rows.append(cells)
            continue
        else:
            flush_table()

        if not stripped:
            close_lists()
            continue

        if stripped == "---":
            close_lists()
            out.append("<hr/>")
            continue

        if stripped.startswith("### "):
            close_lists()
            title = stripped[4:]
            cls = ' class="slide-header"' if title.startswith("Slide ") else ""
            out.append(f"<h3{cls}>{_inline_fmt(title)}</h3>")
            continue
        if stripped.startswith("## "):
            close_lists()
            out.append(f"<h2>{_inline_fmt(stripped[3:])}</h2>")
            continue
        if stripped.startswith("# "):
            close_lists()
            out.append(f"<h1>{_inline_fmt(stripped[2:])}</h1>")
            continue

        m_ul = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m_ul:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            indent = len(m_ul.group(1))
            cls = ' class="sub-li"' if indent >= 2 else ""
            out.append(f"<li{cls}>{_inline_fmt(m_ul.group(2))}</li>")
            continue

        m_ol = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if m_ol:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_inline_fmt(m_ol.group(2))}</li>")
            continue

        close_lists()
        out.append(f"<p>{_inline_fmt(stripped)}</p>")

    close_lists()
    flush_table()

    body = "\n".join(out)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>PPE Viva Presentation Script (Canva MCP)</title>
<style>
  @page {{ size: A4; margin: 16mm 15mm 16mm 15mm; }}
  body {{
    font-family: "Segoe UI", "Inter", Arial, sans-serif;
    font-size: 9.8pt;
    line-height: 1.45;
    color: #0F172A;
    margin: 0;
  }}
  h1 {{
    font-size: 17pt;
    color: #1E3A5F;
    border-bottom: 2.5px solid #1E3A5F;
    padding-bottom: 6px;
    margin: 0 0 10px 0;
  }}
  h2 {{
    font-size: 13pt;
    color: #1E3A5F;
    border-left: 4px solid #0D9488;
    padding-left: 8px;
    margin: 18px 0 8px 0;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 11pt;
    color: #0D9488;
    margin: 12px 0 6px 0;
    page-break-after: avoid;
  }}
  h3.slide-header {{
    background: #1E3A5F;
    color: #FFFFFF;
    padding: 6px 10px;
    border-radius: 4px;
    font-size: 11pt;
    margin: 16px 0 8px 0;
    page-break-before: auto;
    page-break-after: avoid;
  }}
  p {{ margin: 4px 0 7px 0; }}
  ul, ol {{ margin: 4px 0 8px 0; padding-left: 20px; }}
  li {{ margin: 2.5px 0; }}
  li.sub-li {{ margin-left: 16px; list-style-type: circle; color: #334155; }}
  code {{
    font-family: "Consolas", "JetBrains Mono", monospace;
    font-size: 8.8pt;
    background: #F1F5F9;
    color: #0F172A;
    padding: 1px 4px;
    border-radius: 3px;
  }}
  hr {{ border: none; border-top: 1px solid #E2E8F0; margin: 10px 0; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 10px 0;
    font-size: 8.6pt;
    page-break-inside: avoid;
  }}
  th {{
    background: #1E3A5F;
    color: #FFFFFF;
    text-align: left;
    padding: 5px 6px;
    border: 1px solid #1E3A5F;
  }}
  td {{
    padding: 4.5px 6px;
    border: 1px solid #CBD5E1;
    vertical-align: top;
  }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def main() -> None:
    html_str = md_to_html(MD_PATH.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="ppt_pdf_") as tmp:
        html_file = Path(tmp) / "script.html"
        html_file.write_text(html_str, encoding="utf-8")
        cmd = [
            str(CHROME_EXE),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={PDF_PATH.resolve()}",
            html_file.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[PDF] Generated {PDF_PATH} ({PDF_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
