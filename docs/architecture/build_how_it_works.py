"""Copy the Mermaid diagrams from architecture-diagrams.md into how-it-works.html.

Each diagram in the Markdown file has a `<!-- id: name -->` line before its ```mermaid block; the page
has a matching `<!--M:name-->...<!--/M:name-->` slot. Run from anywhere: python3 docs/architecture/build_how_it_works.py
"""

import html
import re
from pathlib import Path

here = Path(__file__).parent
md = (here / "architecture-diagrams.md").read_text()
page_path = here / "how-it-works.html"
page = page_path.read_text()

diagrams = dict(re.findall(r"<!-- id: (\w+) -->\s*```mermaid\n(.*?)```", md, re.S))
for name, code in diagrams.items():
    block = f'<div class="scroll mm"><pre class="mermaid">{html.escape(code.strip(), quote=False)}</pre></div>'
    page, n = re.subn(rf"<!--M:{name}-->.*?<!--/M:{name}-->", lambda _: f"<!--M:{name}-->{block}<!--/M:{name}-->", page, flags=re.S)
    print(f"{name}: {'ok' if n else 'NO SLOT IN PAGE'}")
page_path.write_text(page)
