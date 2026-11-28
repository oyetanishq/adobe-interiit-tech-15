import { lazy, Suspense } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { NotebookCell } from "@/lib/learn";

// The editor brings CodeMirror, so it loads only where cells are shown
const CodeEditor = lazy(() => import("@/components/code-editor"));

/** Python cells, each with its output (from the last run) underneath. Bump `docKey` after replacing `cells`
 * from outside, so the editors reload. */
export function NotebookCells({
	id,
	cells,
	docKey,
	results,
	onEdit,
	onAdd,
	onRemove,
	onRun,
}: {
	id: string;
	cells: string[];
	docKey: number;
	results: NotebookCell[];
	onEdit(index: number, text: string): void;
	onAdd(at: number): void;
	onRemove(index: number): void;
	onRun(): void;
}) {
	const stop = results.find((r) => r.index === null);
	return (
		<>
			<ol className="flex flex-col gap-3 p-3">
				{cells.map((cell, i) => (
					<li key={`${docKey}:${i}`} className="flex flex-col gap-1">
						<div className="flex items-center justify-between text-[10px] text-map-muted">
							<span className="font-bold">In [{i + 1}]</span>
							<span className="flex gap-1">
								<button type="button" onClick={() => onAdd(i + 1)} title="Add a cell below" aria-label={`Add a cell below cell ${i + 1}`} className="px-1 hover:text-map-route">
									<Plus size={12} />
								</button>
								<button type="button" onClick={() => onRemove(i)} disabled={cells.length === 1} title="Delete this cell" aria-label={`Delete cell ${i + 1}`} className="px-1 hover:text-map-route disabled:opacity-30">
									<Trash2 size={12} />
								</button>
							</span>
						</div>
						<div className="border-2 border-map-ink/40">
							<Suspense fallback={<p className="p-2 text-xs text-map-muted">Loading the editor…</p>}>
								<CodeEditor docKey={`${id}:${docKey}:${i}`} value={cell} onChange={(t) => onEdit(i, t)} onRun={onRun} language="python" compact />
							</Suspense>
						</div>
						<CellOutput cell={results.find((r) => r.index === i + 1)} />
					</li>
				))}
			</ol>
			{stop && <p className="px-4 pb-2 text-[11px] font-bold text-map-route">{stop.error}</p>}
		</>
	);
}

export function CellOutput({ cell }: { cell?: NotebookCell }) {
	if (!cell) return null;
	const empty = !cell.output && !cell.result && !cell.error && !cell.images?.length;
	if (empty) return null;
	return (
		<div className="flex flex-col gap-1 border-l-4 border-map-ink/20 pl-2 text-[11px]">
			{cell.output && <pre className="max-h-48 overflow-auto whitespace-pre-wrap">{cell.output}</pre>}
			{cell.result && <pre className="max-h-64 overflow-auto bg-map-ink/5 p-1.5 whitespace-pre">{cell.result}</pre>}
			{cell.error && <pre className="max-h-48 overflow-auto bg-map-route/10 p-1.5 whitespace-pre-wrap text-map-route">{cell.error}</pre>}
			{cell.images?.map((src, k) => <img key={k} src={src} alt={`Chart ${k + 1} from cell ${cell.index}`} className="max-w-full self-start border-2 border-map-ink/20 bg-white" />)}
		</div>
	);
}
