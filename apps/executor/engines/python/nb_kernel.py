"""Runs a notebook's code cells in order, in one namespace, like Jupyter's "Run all".

Started by run.py as the sandbox user, in a folder holding the task's data files and kernel.json
({"cells": [source, ...], "extract": [variable names]}). Each cell's printed output, the value of its
last expression and any matplotlib figures are recorded. It stops at the first cell that raises.
Then the named variables are turned into plain JSON. The result is printed after a marker line,
because the student's code shares this process's stdout.
"""

import ast
import base64
import contextlib
import io
import json
import math
import sys
import traceback
from pathlib import Path

MARKER = "\x1eNOTEBOOK-RESULT "
MAX_OUTPUT = 20_000
MAX_ROWS = 1000
MAX_ITEMS = 1000
MAX_IMAGES = 3
MAX_IMAGE_BYTES = 400_000

real_stdout = sys.stdout


def plain(v, depth=0):
	"""A JSON-safe copy of a value: numbers, strings, lists, dicts, and tables for DataFrames."""
	if depth > 4:
		return {"kind": "other", "repr": repr(v)[:200]}
	if v is None or isinstance(v, (bool, str)):
		return v
	if isinstance(v, int):
		return v
	if isinstance(v, float):
		return v if math.isfinite(v) else None
	mod = type(v).__module__.split(".")[0]
	if mod == "numpy":
		if hasattr(v, "tolist"):
			return plain(v.tolist(), depth + 1)
	if mod == "pandas":
		import pandas as pd

		if isinstance(v, pd.DataFrame):
			# A named index (e.g. after groupby) is data; an unnamed one (row numbers, even after filtering) is not.
			named = isinstance(v.index, pd.MultiIndex) or v.index.name is not None
			df = v.reset_index() if named else v
			head = df.head(MAX_ROWS)
			rows = [[plain(x, depth + 1) for x in row] for row in head.astype(object).where(head.notna(), None).itertuples(index=False, name=None)]
			return {"kind": "table", "columns": [str(c) for c in df.columns], "rows": rows, "total_rows": int(len(df))}
		if isinstance(v, pd.Series):
			return plain(v.head(MAX_ITEMS).tolist(), depth + 1)
		if isinstance(v, pd.Timestamp):
			return v.isoformat()
	if isinstance(v, (list, tuple, set, frozenset)):
		items = sorted(v, key=repr) if isinstance(v, (set, frozenset)) else v
		return [plain(x, depth + 1) for x in list(items)[:MAX_ITEMS]]
	if isinstance(v, dict):
		return {str(k): plain(x, depth + 1) for k, x in list(v.items())[:MAX_ITEMS]}
	return {"kind": "other", "repr": repr(v)[:200]}


def show(value) -> str:
	try:
		if type(value).__module__.split(".")[0] == "pandas" and hasattr(value, "to_string"):
			return value.to_string(max_rows=30, max_cols=20)
		return repr(value)
	except Exception:  # noqa: BLE001 - a broken __repr__ must not stop the notebook
		return f"<{type(value).__name__}>"


def figures() -> list[str]:
	plt = sys.modules.get("matplotlib.pyplot")
	if plt is None:
		return []
	images = []
	for num in plt.get_fignums()[:MAX_IMAGES]:
		buf = io.BytesIO()
		try:
			plt.figure(num).savefig(buf, format="png", dpi=80, bbox_inches="tight")
		except Exception:  # noqa: BLE001
			continue
		if buf.tell() <= MAX_IMAGE_BYTES:
			images.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
	plt.close("all")
	return images


def run_cell(index: int, src: str, ns: dict) -> dict:
	buf = io.StringIO()
	entry = {"index": index, "status": "ok", "output": "", "result": None, "error": None, "images": []}
	name = f"<cell {index}>"
	try:
		tree = ast.parse(src, name)
		last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
		with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
			exec(compile(tree, name, "exec"), ns)
			if last is not None:
				value = eval(compile(ast.Expression(last.value), name, "eval"), ns)
				if value is not None:
					entry["result"] = show(value)[:MAX_OUTPUT]
	except BaseException as e:  # noqa: BLE001 - includes SystemExit and KeyboardInterrupt from student code
		entry["status"] = "error"
		tb = traceback.format_exception(type(e), e, e.__traceback__)
		# Drop the kernel's own frames: keep from the first frame inside a cell.
		keep = [ln for i, ln in enumerate(tb) if i == 0 or "<cell " in ln or i == len(tb) - 1]
		entry["error"] = "".join(keep)[-4000:]
	entry["output"] = buf.getvalue()[:MAX_OUTPUT]
	entry["images"] = figures()
	return entry


def main() -> None:
	cfg = json.loads(Path("kernel.json").read_text())
	Path("kernel.json").unlink(missing_ok=True)
	ns: dict = {"__name__": "__main__"}
	cells, completed = [], True
	for i, src in enumerate(cfg["cells"], 1):
		entry = run_cell(i, src, ns)
		cells.append(entry)
		if entry["status"] == "error":
			completed = False
			break
	values = {}
	for name in cfg.get("extract", []):
		if name in ns:
			try:
				values[name] = {"defined": True, "value": plain(ns[name])}
			except Exception as e:  # noqa: BLE001
				values[name] = {"defined": True, "value": None, "error": f"could not read the value: {type(e).__name__}"}
		else:
			values[name] = {"defined": False}
	real_stdout.write("\n" + MARKER + json.dumps({"cells": cells, "values": values, "completed": completed}) + "\n")
	real_stdout.flush()


if __name__ == "__main__":
	main()
