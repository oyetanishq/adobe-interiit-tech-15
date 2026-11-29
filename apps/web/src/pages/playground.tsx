import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import { NotebookCells } from "@/components/notebook-cells";
import { Box, Note, Tag } from "@/components/work-ui";
import { learnApi, type PlaygroundInfo, type PlaygroundOutput, type PlaygroundRun, type PlaygroundTool } from "@/lib/learn";
import { toIpynb } from "@/lib/notebook";

// The editor brings CodeMirror, so it loads with the page rather than with the app
const CodeEditor = lazy(() => import("@/components/code-editor"));

const TOOLS: { id: PlaygroundTool; label: string; note: string }[] = [
	{ id: "cpp", label: "C++", note: "g++ 14 · C++20" },
	{ id: "python", label: "Python", note: "Python 3.12 · standard library" },
	{ id: "sql", label: "SQL", note: "DuckDB · a fresh database every run" },
	{ id: "notebook", label: "Notebook", note: "Python 3.12 · pandas, numpy, matplotlib" },
];

const STARTERS: Record<Exclude<PlaygroundTool, "notebook">, string> = {
	cpp: `#include <bits/stdc++.h>
using namespace std;

int main() {
    string name;
    getline(cin, name);
    cout << "Hello, " << name << "!" << endl;
    return 0;
}
`,
	python: `name = input()
print(f"Hello, {name}!")
`,
	sql: `-- The shop database has two tables: customers and orders.
-- You can also CREATE TABLE and INSERT your own; everything is wiped after the run.
SELECT c.city, COUNT(*) AS orders, ROUND(SUM(o.amount), 2) AS revenue
FROM orders o
JOIN customers c USING (customer_id)
GROUP BY c.city
ORDER BY revenue DESC;
`,
};

const NOTEBOOK_STARTER = ["import numpy as np\nimport pandas as pd\n\ndf = pd.DataFrame({\"x\": np.arange(1, 6)})\ndf[\"square\"] = df.x ** 2\ndf", "df.plot(x=\"x\", y=\"square\", title=\"Squares\")"];

const STATUS: Record<string, string> = { ok: "Exited normally", runtime_error: "Runtime error", time_limit: "Time limit (5 s)", memory_limit: "Out of memory", output_limit: "Too much output" };
const STAGE: Record<string, string> = { queued: "Queued", processing: "Running", unreachable: "Waiting for the runner" };

/** localStorage that never throws: when it's full or blocked, work just isn't kept across visits. */
const store = {
	get: (key: string) => {
		try {
			return localStorage.getItem(key);
		} catch {
			return null;
		}
	},
	set: (key: string, value: string) => {
		try {
			localStorage.setItem(key, value);
		} catch {
			// storage full or blocked
		}
	},
};

function loadCells(): string[] {
	try {
		const saved = store.get("lb_pg:notebook");
		if (saved) return JSON.parse(saved) as string[];
	} catch {
		// a broken draft: start again
	}
	return NOTEBOOK_STARTER;
}

/** Asks for a run every 0.7 s until it has finished. A network error ends it like a failed run. */
function pollRun(token: string, timer: { current: number | null }, onStage: (stage: string | null) => void, onDone: (r: PlaygroundRun) => void) {
	learnApi
		.playgroundPoll(token)
		.then((r) => {
			if (r.status === "pending") {
				onStage(r.stage ?? null);
				timer.current = window.setTimeout(() => pollRun(token, timer, onStage, onDone), 700);
			} else onDone(r);
		})
		.catch((e: Error) => onDone({ status: "failed", error: e.message }));
}

/** Write and run C++, Python, SQL or a notebook in the grader's sandbox. Nothing is marked or kept as evidence. */
export default function PlaygroundPage() {
	const [info, setInfo] = useState<PlaygroundInfo | null>(null);
	const [tool, setTool] = useState<PlaygroundTool>(() => (store.get("lb_pg_tool") as PlaygroundTool | null) ?? "python");
	const [code, setCode] = useState<string>(() => (tool === "notebook" ? "" : (store.get(`lb_pg:${tool}`) ?? STARTERS[tool])));
	const [cells, setCells] = useState<string[]>(loadCells);
	const [stdin, setStdin] = useState<string>(() => store.get(`lb_pg_stdin:${tool}`) ?? "World");
	const [dataset, setDataset] = useState("shop");
	const [docKey, setDocKey] = useState(0);
	const [busy, setBusy] = useState(false);
	const [stage, setStage] = useState<string | null>(null);
	const [output, setOutput] = useState<PlaygroundOutput | null>(null);
	const [error, setError] = useState<string | null>(null);
	const timer = useRef<number | null>(null);

	useEffect(() => {
		learnApi
			.playground()
			.then(setInfo)
			.catch((e: Error) => setInfo({ available: false, reason: e.message, datasets: ["empty"] }));
	}, []);

	useEffect(
		() => () => {
			if (timer.current) window.clearTimeout(timer.current);
		},
		[],
	);

	const pick = (next: PlaygroundTool) => {
		if (next === tool || busy) return;
		store.set("lb_pg_tool", next);
		setTool(next);
		if (next !== "notebook") setCode(store.get(`lb_pg:${next}`) ?? STARTERS[next]);
		setStdin(store.get(`lb_pg_stdin:${next}`) ?? "World");
		setOutput(null);
		setError(null);
		setDocKey((k) => k + 1);
	};
	const changeCode = (next: string) => {
		setCode(next);
		store.set(`lb_pg:${tool}`, next);
	};
	const changeStdin = (next: string) => {
		setStdin(next);
		store.set(`lb_pg_stdin:${tool}`, next);
	};
	const saveCells = (next: string[]) => {
		setCells(next);
		store.set("lb_pg:notebook", JSON.stringify(next));
	};
	const reset = () => {
		if (!window.confirm("Replace your code with the starting example?")) return;
		if (tool === "notebook") saveCells(NOTEBOOK_STARTER);
		else changeCode(STARTERS[tool]);
		setOutput(null);
		setDocKey((k) => k + 1);
	};

	const run = () => {
		if (busy) return;
		if (timer.current) window.clearTimeout(timer.current);
		setBusy(true);
		setError(null);
		setStage("queued");
		const source = tool === "notebook" ? toIpynb(cells) : code;
		learnApi
			.playgroundRun(tool, source, tool === "cpp" || tool === "python" ? stdin : "", tool === "sql" ? dataset : "empty")
			.then(({ token }) =>
				pollRun(token, timer, setStage, (r) => {
					setBusy(false);
					setStage(null);
					if (r.status === "done" && r.output) setOutput(r.output);
					else setError(r.error ?? "The run failed");
				}),
			)
			.catch((e: Error) => {
				setBusy(false);
				setStage(null);
				setError(e.message);
			});
	};

	const meta = TOOLS.find((t) => t.id === tool)!;
	const program = tool === "cpp" || tool === "python";
	const file = { cpp: "main.cpp", python: "main.py", sql: "query.sql", notebook: "notebook.ipynb" }[tool];

	return (
		<div className="fork-container">
			<div className="fork-page playground-page">
				<div className="view-header">
					<div>
						<div className="eyebrow">
							<span className="dot" />
							Try things out
						</div>
						<h1 className="h1">Playground</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Write and run C++, Python, SQL or a notebook in the same sandbox that grades your practicals. Nothing here is marked or counted.
						</p>
					</div>
				</div>
				{!info && <Note>Getting the runner ready…</Note>}
				{info && !info.available && <Note alert>The runner isn’t available right now: {info.reason ?? "the grader is not configured"}.</Note>}
				{info && (
					<>
						<div role="radiogroup" aria-label="Language" className="lesson-nav">
							{TOOLS.map((t) => (
								<button key={t.id} type="button" role="radio" aria-checked={t.id === tool} disabled={busy} onClick={() => pick(t.id)} className={`step-tab${t.id === tool ? " active" : ""}`}>
									{t.label}
								</button>
							))}
						</div>
						<div className={`work-grid ${tool === "notebook" ? "is-single" : "is-editor-left"}`}>
							<section className="card work-editor">
								<div className="work-editor-head">
									<h2>{file}</h2>
									<div className="row">
										<span className="muted tiny max-sm:hidden">{meta.note} · saved in this browser</span>
										<button type="button" onClick={reset} title="Start again from the example" aria-label="Reset the code" className="work-icon">
											<RotateCcw size={13} />
										</button>
									</div>
								</div>
								{tool === "notebook" ? (
									<NotebookCells
										id="playground"
										cells={cells}
										docKey={docKey}
										results={output?.kind === "notebook" ? output.cells : []}
										onEdit={(i, t) => saveCells(cells.map((c, j) => (j === i ? t : c)))}
										onAdd={(at) => {
											saveCells([...cells.slice(0, at), "", ...cells.slice(at)]);
											setDocKey((k) => k + 1);
										}}
										onRemove={(i) => {
											if (cells.length === 1) return;
											saveCells(cells.filter((_, j) => j !== i));
											setDocKey((k) => k + 1);
										}}
										onRun={run}
									/>
								) : (
									<div className="h-[30rem]">
										<Suspense fallback={<p className="nb-wait">Loading the editor…</p>}>
											<CodeEditor docKey={`playground:${tool}:${docKey}`} value={code} onChange={changeCode} onRun={run} language={tool} />
										</Suspense>
									</div>
								)}
								<div className="work-runbar">
									{tool === "sql" ? (
										<label className="work-select">
											<b>Database</b>
											<select value={dataset} onChange={(e) => setDataset(e.target.value)}>
												{info.datasets.map((d) => (
													<option key={d} value={d}>
														{d === "empty" ? "empty (create your own tables)" : d}
													</option>
												))}
											</select>
										</label>
									) : (
										<p className="muted">{busy ? `${STAGE[stage ?? ""] ?? "Running"}…` : "Ctrl/⌘ + Enter runs it."}</p>
									)}
									<button type="button" disabled={busy || !info.available} onClick={run} className="btn sm">
										<Play size={13} /> {busy ? "Running…" : tool === "notebook" ? "Run all" : "Run"}
									</button>
								</div>
							</section>

							{tool !== "notebook" && (
								<div className="work-side">
									{program && (
										<Box title="Input (stdin)">
											<textarea value={stdin} onChange={(e) => changeStdin(e.target.value)} rows={5} spellCheck={false} className="work-textarea is-mono" placeholder="What the program reads from standard input" />
										</Box>
									)}
									{error && <Note alert>{error}</Note>}
									<OutputPanel output={output} busy={busy} />
								</div>
							)}
						</div>
						{tool === "notebook" && error && <Note alert>{error}</Note>}
						{tool === "notebook" && output?.kind === "notebook" && <Note>{output.completed ? "Every cell ran. The output is under each cell." : "The notebook stopped at the error shown above."}</Note>}
					</>
				)}
			</div>
		</div>
	);
}

function OutputPanel({ output, busy }: { output: PlaygroundOutput | null; busy: boolean }) {
	if (!output) {
		return (
			<Box title="Output">
				<Note>{busy ? "Running…" : "Run the code to see its output here."}</Note>
			</Box>
		);
	}
	if (output.kind === "program") {
		const ok = output.compiled && output.status === "ok";
		const status = !output.compiled ? (output.language === "python" ? "Syntax error" : "Didn't compile") : output.status === "runtime_error" && output.exit_code ? `Exit code ${output.exit_code}` : (STATUS[output.status ?? ""] ?? output.status);
		return (
			<Box title="Output" aside={<Tag tone={ok ? "done" : "alert"}>{status}</Tag>}>
				<div className="work-result">
					{output.compiled && (
						<p className="muted tiny">
							{output.time_ms !== undefined && `${output.time_ms} ms`}
							{output.memory_mb ? ` · ${Math.round(output.memory_mb)} MB` : ""}
							{output.version ? ` · ${output.version}` : ""}
						</p>
					)}
					{output.diagnostics && (
						<details open={!output.compiled}>
							<summary>
								<b>{output.compiled ? "Compiler messages" : "Errors"}</b>
							</summary>
							<pre className="work-pre is-dark">{output.diagnostics}</pre>
						</details>
					)}
					{output.compiled && (
						<div>
							<p className="caption">stdout</p>
							<pre className="work-pre is-tall">{output.stdout || <span className="muted">(nothing printed)</span>}</pre>
						</div>
					)}
					{output.stderr && (
						<div>
							<p className="caption work-alert">stderr</p>
							<pre className="work-pre is-error">{output.stderr}</pre>
						</div>
					)}
				</div>
			</Box>
		);
	}
	if (output.kind === "sql") {
		const ok = output.status === "ok";
		return (
			<Box title="Result" aside={<Tag tone={ok ? "done" : "alert"}>{ok ? `${output.rows.length}${output.truncated ? "+" : ""} row${output.rows.length === 1 ? "" : "s"}` : "error"}</Tag>}>
				<div className="work-result">
					{output.statements.length > 1 && (
						<ol className="work-marks">
							{output.statements.map((s, i) => (
								<li key={i}>
									<code className="truncate">{s.sql}</code>
									<span className="muted">{s.rows === null ? "done" : `${s.rows} row${s.rows === 1 ? "" : "s"}`}</span>
								</li>
							))}
						</ol>
					)}
					{output.error && <pre className="work-pre is-dark">{output.error}</pre>}
					{output.columns.length > 0 && <ResultTable columns={output.columns} rows={output.rows} />}
					{output.truncated && <p className="muted tiny">Only the first {output.rows.length} rows are shown.</p>}
					{ok && output.columns.length === 0 && <p className="muted tiny">Done. End with a SELECT to see a table.</p>}
				</div>
			</Box>
		);
	}
	return null;
}

function cellText(v: unknown): string {
	if (v === null || v === undefined) return "NULL";
	return typeof v === "object" ? JSON.stringify(v) : String(v);
}

function ResultTable({ columns, rows }: { columns: string[]; rows: unknown[][] }) {
	return (
		<div className="work-table is-tall">
			<table>
				<thead>
					<tr>
						{columns.map((c, i) => (
							<th key={i}>{c}</th>
						))}
					</tr>
				</thead>
				<tbody>
					{rows.map((r, i) => (
						<tr key={i}>
							{r.map((v, j) => (
								<td key={j}>{cellText(v)}</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}
