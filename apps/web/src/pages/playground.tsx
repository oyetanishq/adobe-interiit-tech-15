import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import { NotebookCells } from "@/components/notebook-cells";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { learnApi, type PlaygroundInfo, type PlaygroundOutput, type PlaygroundRun, type PlaygroundTool } from "@/lib/learn";
import { toIpynb } from "@/lib/notebook";
import { buttonClass, inputClass, primaryButtonClass } from "@/lib/styles";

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

	if (!info) return <Loading />;
	const meta = TOOLS.find((t) => t.id === tool)!;
	const program = tool === "cpp" || tool === "python";
	const file = { cpp: "main.cpp", python: "main.py", sql: "query.sql", notebook: "notebook.ipynb" }[tool];

	return (
		<>
			<PageHeader eyebrow="Try things out" title="Playground" intro="Write and run C++, Python, SQL or a notebook in the same sandbox that grades your practicals. Nothing here is marked or counted." />
			{!info.available && <ErrorNote>The runner isn't available right now: {info.reason ?? "the grader is not configured"}.</ErrorNote>}
			<div role="radiogroup" aria-label="Language" className="flex flex-wrap gap-2">
				{TOOLS.map((t) => (
					<button key={t.id} type="button" role="radio" aria-checked={t.id === tool} disabled={busy} onClick={() => pick(t.id)} className={`${buttonClass} ${t.id === tool ? "bg-map-ink text-map-paper" : ""}`}>
						{t.label}
					</button>
				))}
			</div>
			<div className={`grid gap-6 ${tool === "notebook" ? "" : "xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]"}`}>
				<section className="flex min-w-0 flex-col border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
					<div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
						<h2 className="text-xs font-bold uppercase tracking-wider text-map-route">{file}</h2>
						<div className="flex items-center gap-2">
							<span className="text-[10px] text-map-muted max-sm:hidden">{meta.note} · saved in this browser</span>
							<button type="button" onClick={reset} title="Start again from the example" aria-label="Reset the code" className={`${buttonClass} px-2`}>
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
							<Suspense fallback={<p className="p-4 text-xs text-map-muted">Loading the editor…</p>}>
								<CodeEditor docKey={`playground:${tool}:${docKey}`} value={code} onChange={changeCode} onRun={run} language={tool} />
							</Suspense>
						</div>
					)}
					<div className="flex flex-wrap items-center justify-between gap-2 border-t-2 border-dashed border-map-ink/40 px-4 py-3">
						{tool === "sql" ? (
							<label className="flex items-center gap-2 text-[11px]">
								<span className="font-bold">Database</span>
								<select value={dataset} onChange={(e) => setDataset(e.target.value)} className={`${inputClass} py-1`}>
									{info.datasets.map((d) => (
										<option key={d} value={d}>
											{d === "empty" ? "empty (create your own tables)" : d}
										</option>
									))}
								</select>
							</label>
						) : (
							<p className="text-[10px] text-map-muted">{busy ? `${STAGE[stage ?? ""] ?? "Running"}…` : "Ctrl/⌘ + Enter runs it."}</p>
						)}
						<button type="button" disabled={busy || !info.available} onClick={run} className={`${primaryButtonClass} flex items-center gap-2`}>
							<Play size={13} /> {busy ? "Running…" : tool === "notebook" ? "Run all" : "Run"}
						</button>
					</div>
				</section>

				{tool !== "notebook" && (
					<div className="flex min-w-0 flex-col gap-6">
						{program && (
							<Panel title="Input (stdin)">
								<textarea value={stdin} onChange={(e) => changeStdin(e.target.value)} rows={5} spellCheck={false} className={`${inputClass} w-full font-mono text-xs`} placeholder="What the program reads from standard input" />
							</Panel>
						)}
						{error && <ErrorNote>{error}</ErrorNote>}
						<OutputPanel output={output} busy={busy} />
					</div>
				)}
			</div>
			{tool === "notebook" && error && <ErrorNote>{error}</ErrorNote>}
			{tool === "notebook" && output?.kind === "notebook" && (
				<p className="text-[11px] text-map-muted">{output.completed ? "Every cell ran. The output is under each cell." : "The notebook stopped at the error shown above."}</p>
			)}
		</>
	);
}

function OutputPanel({ output, busy }: { output: PlaygroundOutput | null; busy: boolean }) {
	if (!output) {
		return (
			<Panel title="Output">
				<p className="text-xs text-map-muted">{busy ? "Running…" : "Run the code to see its output here."}</p>
			</Panel>
		);
	}
	if (output.kind === "program") {
		const ok = output.compiled && output.status === "ok";
		const status = !output.compiled ? (output.language === "python" ? "Syntax error" : "Didn't compile") : output.status === "runtime_error" && output.exit_code ? `Exit code ${output.exit_code}` : (STATUS[output.status ?? ""] ?? output.status);
		return (
			<Panel title="Output" aside={<Chip tone={ok ? "done" : "alert"}>{status}</Chip>}>
				<div className="flex flex-col gap-3 text-xs">
					{output.compiled && (
						<p className="text-[11px] text-map-muted">
							{output.time_ms !== undefined && `${output.time_ms} ms`}
							{output.memory_mb ? ` · ${Math.round(output.memory_mb)} MB` : ""}
							{output.version ? ` · ${output.version}` : ""}
						</p>
					)}
					{output.diagnostics && (
						<details open={!output.compiled}>
							<summary className="cursor-pointer font-bold">{output.compiled ? "Compiler messages" : "Errors"}</summary>
							<pre className="mt-1 max-h-64 overflow-auto bg-map-ink p-2 text-[11px] whitespace-pre-wrap text-map-paper">{output.diagnostics}</pre>
						</details>
					)}
					{output.compiled && (
						<div>
							<p className="text-[10px] font-bold uppercase tracking-wider text-map-muted">stdout</p>
							<pre className="mt-1 max-h-[24rem] min-h-12 overflow-auto bg-map-ink/5 p-2 text-[12px] whitespace-pre-wrap">{output.stdout || <span className="text-map-muted">(nothing printed)</span>}</pre>
						</div>
					)}
					{output.stderr && (
						<div>
							<p className="text-[10px] font-bold uppercase tracking-wider text-map-route">stderr</p>
							<pre className="mt-1 max-h-64 overflow-auto bg-map-route/10 p-2 text-[11px] whitespace-pre-wrap text-map-route">{output.stderr}</pre>
						</div>
					)}
				</div>
			</Panel>
		);
	}
	if (output.kind === "sql") {
		const ok = output.status === "ok";
		return (
			<Panel title="Result" aside={<Chip tone={ok ? "done" : "alert"}>{ok ? `${output.rows.length}${output.truncated ? "+" : ""} row${output.rows.length === 1 ? "" : "s"}` : "error"}</Chip>}>
				<div className="flex flex-col gap-3 text-xs">
					{output.statements.length > 1 && (
						<ol className="flex flex-col gap-0.5 text-[11px]">
							{output.statements.map((s, i) => (
								<li key={i} className="flex justify-between gap-3">
									<code className="truncate">{s.sql}</code>
									<span className="shrink-0 text-map-muted">{s.rows === null ? "done" : `${s.rows} row${s.rows === 1 ? "" : "s"}`}</span>
								</li>
							))}
						</ol>
					)}
					{output.error && <pre className="max-h-48 overflow-auto bg-map-ink p-2 text-[11px] whitespace-pre-wrap text-map-paper">{output.error}</pre>}
					{output.columns.length > 0 && <ResultTable columns={output.columns} rows={output.rows} />}
					{output.truncated && <p className="text-[11px] text-map-muted">Only the first {output.rows.length} rows are shown.</p>}
					{ok && output.columns.length === 0 && <p className="text-[11px] text-map-muted">Done. End with a SELECT to see a table.</p>}
				</div>
			</Panel>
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
		<div className="max-h-[28rem] overflow-auto bg-map-ink/5">
			<table className="w-full text-[11px]">
				<thead className="sticky top-0 bg-map-paper">
					<tr>
						{columns.map((c, i) => (
							<th key={i} className="border-b-2 border-map-ink/30 px-1.5 py-0.5 text-left font-bold">
								{c}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{rows.map((r, i) => (
						<tr key={i} className="odd:bg-map-ink/5">
							{r.map((v, j) => (
								<td key={j} className="px-1.5 py-0.5 whitespace-nowrap">
									{cellText(v)}
								</td>
							))}
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}
