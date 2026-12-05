"""Print docs/knowledge-base/schema.html to data/schema.pdf, with its Mermaid diagrams drawn.

Uses the Mermaid copy the web app already installed (apps/web/node_modules) and a local Chrome or Chromium in headless
mode, so nothing is downloaded. Run from anywhere: python3 docs/knowledge-base/build_schema_pdf.py
"""

import glob
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
out = root / "data" / "schema.pdf"

mermaid = sorted(glob.glob(str(root / "apps/web/node_modules/.pnpm/mermaid@*/node_modules/mermaid/dist/mermaid.min.js")))
if not mermaid:
    sys.exit("No Mermaid in apps/web/node_modules: run pnpm install in apps/web first.")
chrome = next(
    (c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"), shutil.which("chromium")) if c and Path(c).exists()),
    None,
)
if not chrome:
    sys.exit("No Chrome or Chromium found.")

script = (
    "<script>" + Path(mermaid[-1]).read_text() + "</script>\n"
    "<script>mermaid.initialize({startOnLoad: true, theme: 'base', securityLevel: 'loose',"
    " fontFamily: '-apple-system, Helvetica, Arial, sans-serif',"
    " flowchart: {htmlLabels: true, useMaxWidth: false, nodeSpacing: 30, rankSpacing: 42, curve: 'basis', padding: 10},"
    ""
    " themeVariables: {fontSize: '14px', primaryColor: '#ffffff', primaryBorderColor: '#475569', primaryTextColor: '#0f172a',"
    " lineColor: '#94a3b8', secondaryColor: '#f8fafc', tertiaryColor: '#ffffff', edgeLabelBackground: '#ffffff',"
    " clusterBkg: '#ffffff', clusterBorder: '#cbd5e1', fontFamily: '-apple-system, Helvetica, Arial, sans-serif'}});</script>\n"
)
page = (here / "schema.html").read_text().replace("</body>", script + "</body>")
with tempfile.TemporaryDirectory() as tmp:
    html = Path(tmp) / "schema.html"
    html.write_text(page)
    subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=20000",
         f"--user-data-dir={tmp}/profile", f"--print-to-pdf={out}", html.as_uri()],
        check=True, capture_output=True,
    )
print(f"wrote {out.relative_to(root)} ({out.stat().st_size // 1024} KB)")
