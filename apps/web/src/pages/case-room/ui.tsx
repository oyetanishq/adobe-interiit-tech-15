/** Components shared by the case room's views: the case's rich text, portraits, the dialog, a result table. */
import { Fragment, useEffect, useRef, type ReactNode } from "react";
import { lookFor, portrait, UNKNOWN, type Look } from "./art";
import type { RoomPerson } from "@/lib/learn";

/** Case text: plain, with **bold** and line breaks allowed (case.yaml carries no HTML). */
export function Rich({ text }: { text?: string | null }) {
	if (!text) return null;
	return (
		<>
			{text.split("\n").map((line, i) => (
				<Fragment key={i}>
					{i > 0 && <br />}
					{line.split(/(\*\*[^*]+\*\*)/g).map((part, j) => (part.startsWith("**") && part.endsWith("**") ? <b key={j}>{part.slice(2, -2)}</b> : <Fragment key={j}>{part}</Fragment>))}
				</Fragment>
			))}
		</>
	);
}

/** A portrait drawn from the person's look (or the unnamed figure). Static SVG we generate: no user text inside. */
export function Portrait({ person, keyName }: { person?: Pick<RoomPerson, "key" | "look"> | null; keyName?: string }) {
	const look: Look = person ? lookFor(person.key, person.look as Look) : keyName ? lookFor(keyName) : UNKNOWN;
	return <span style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: portrait(look) }} />;
}

/** The room's dialog: a title, a body, Close (and Escape, and a click outside). Focus moves in and back. */
export function Modal({ title, onClose, children }: { title: string; onClose(): void; children: ReactNode }) {
	const close = useRef<HTMLButtonElement>(null);
	useEffect(() => {
		const back = document.activeElement as HTMLElement | null;
		close.current?.focus();
		const key = (e: KeyboardEvent) => {
			if (e.key === "Escape") onClose();
		};
		window.addEventListener("keydown", key);
		return () => {
			window.removeEventListener("keydown", key);
			back?.focus?.();
		};
	}, [onClose]);
	return (
		<div
			className="modal"
			onClick={(e) => {
				if (e.target === e.currentTarget) onClose();
			}}
		>
			<div className="modal-box" role="dialog" aria-modal="true" aria-labelledby="cr-modal-title">
				<div className="modal-h">
					<span id="cr-modal-title">{title}</span>
					<button ref={close} type="button" className="btn small ghost" onClick={onClose}>
						Close
					</button>
				</div>
				<div className="modal-b">{children}</div>
			</div>
		</div>
	);
}

/** A result table in the template's look: numbers right-aligned, NULL marked, long text wrapped. */
export function ResultTable({ columns, rows, label, empty = "No rows returned." }: { columns: string[]; rows: unknown[][]; label: string; empty?: string }) {
	if (!columns.length)
		return (
			<div className="tbl">
				<div className="empty">The statement returned no columns.</div>
			</div>
		);
	return (
		<div className="tbl" tabIndex={0} role="region" aria-label={label}>
			<table>
				<thead>
					<tr>
						{columns.map((c, i) => (
							<th scope="col" key={i}>
								{c}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{rows.map((r, i) => (
						<tr key={i}>
							{r.map((v, j) => {
								if (v === null || v === undefined || v === "") return <td key={j} className="null">NULL</td>;
								const f = typeof v === "number" && !Number.isInteger(v) ? String(+v.toFixed(6)) : String(v);
								const numeric = typeof v === "number" || (/^-?\d+(\.\d+)?$/.test(f) && f.length < 16);
								return (
									<td key={j} className={numeric ? "n" : f.length > 48 ? "l" : f.length <= 20 ? "s" : ""}>
										{f}
									</td>
								);
							})}
						</tr>
					))}
				</tbody>
			</table>
			{rows.length === 0 && <div className="empty">{empty}</div>}
		</div>
	);
}
