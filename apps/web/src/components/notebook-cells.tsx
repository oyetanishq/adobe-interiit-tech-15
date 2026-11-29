import { lazy, Suspense } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { NotebookCell } from "@/lib/learn";

// The editor brings CodeMirror, so it loads only where cells are shown
const CodeEditor = lazy(() => import("@/components/code-editor"));

/** Python cells, each with its output (from the last run) underneath, styled by styles/practice.css (nb-*). Bump `docKey` after replacing `cells`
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
			<ol className="nb-cells">
				{cells.map((cell, i) => (
					<li key={`${docKey}:${i}`} className="nb-cell">
						<div className="nb-cell-head">
							<span>In [{i + 1}]</span>
							<span>
								<button type="button" onClick={() => onAdd(i + 1)} title="Add a cell below" aria-label={`Add a cell below cell ${i + 1}`} className="nb-tool">
									<Plus size={12} />
								</button>
								<button type="button" onClick={() => onRemove(i)} disabled={cells.length === 1} title="Delete this cell" aria-label={`Delete cell ${i + 1}`} className="nb-tool">
									<Trash2 size={12} />
								</button>
							</span>
						</div>
						<div className="nb-editor">
							<Suspense fallback={<p className="nb-wait">Loading the editor…</p>}>
								<CodeEditor docKey={`${id}:${docKey}:${i}`} value={cell} onChange={(t) => onEdit(i, t)} onRun={onRun} language="python" compact />
							</Suspense>
						</div>
						<CellOutput cell={results.find((r) => r.index === i + 1)} />
					</li>
				))}
			</ol>
			{stop && <p className="nb-stop">{stop.error}</p>}
		</>
	);
}

export function CellOutput({ cell }: { cell?: NotebookCell }) {
	if (!cell) return null;
	const empty = !cell.output && !cell.result && !cell.error && !cell.images?.length;
	if (empty) return null;
	return (
		<div className="nb-output">
			{cell.output && <pre className="nb-stdout">{cell.output}</pre>}
			{cell.result && <pre className="nb-result">{cell.result}</pre>}
			{cell.error && <pre className="nb-error">{cell.error}</pre>}
			{cell.images?.map((src, k) => <img key={k} src={src} alt={`Chart ${k + 1} from cell ${cell.index}`} className="nb-image" />)}
		</div>
	);
}
