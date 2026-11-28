"""Copy the illustrations embedded in template/index.html into apps/web/public/fork/.

The template keeps every picture as a base64 data URL in a `window.forkPictures`-style map,
keyed by its path ("calm-waters/buddies/penguin/waving.webp", "journey/discovery.webp", ...).
This writes each one to apps/web/public/fork/<that path>, so the web app can use the same
names the template's code uses. Run it again whenever the template changes:

    python3 template/extract_assets.py
"""

import base64
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "template" / "index.html"
TARGET = ROOT / "apps" / "web" / "public" / "fork"
ENTRY = re.compile(r'"([a-zA-Z0-9/_.-]+\.webp)"\s*:\s*"data:image/webp;base64,([A-Za-z0-9+/=]+)"')


def main() -> int:
    html = SOURCE.read_text(encoding="utf-8")
    written = 0
    for path, data in ENTRY.findall(html):
        if ".." in Path(path).parts:  # never write outside the target folder
            continue
        out = TARGET / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(data))
        written += 1
    print(f"wrote {written} pictures to {TARGET.relative_to(ROOT)}")
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main())
