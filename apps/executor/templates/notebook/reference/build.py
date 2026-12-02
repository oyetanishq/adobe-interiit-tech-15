"""Turn reference/solution.py into reference/solution.ipynb: cells are split at the "# ── cell ──" lines."""
import json
from pathlib import Path

here = Path(__file__).parent
cells = [c.strip("\n") for c in (here / "solution.py").read_text().split("# ── cell ──")]
nb = {
    "nbformat": 4,
    "nbformat_minor": 5,
    "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"}},
    "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": c} for c in cells],
}
(here / "solution.ipynb").write_text(json.dumps(nb, indent=1) + "\n")
