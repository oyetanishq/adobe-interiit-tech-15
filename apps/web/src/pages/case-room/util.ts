/** Plain helpers for the case room: numbers, durations, and the sample CSVs Peek reads. */

export const pad = (n: number) => String(n).padStart(2, "0");

export function fmtTime(s: number | null): string {
	if (s == null) return "—";
	const h = Math.floor(s / 3600),
		m = Math.floor((s % 3600) / 60);
	if (h) return `${h}h ${pad(m)}m`;
	return m ? `${m}m ${pad(s % 60)}s` : `${s}s`;
}

/** A CSV as the grader stores a table (header row, quotes around commas), parsed for Peek. */
export function parseCsv(text: string, limit: number): { columns: string[]; rows: string[][]; total: number } {
	const rows: string[][] = [];
	let row: string[] = [],
		cell = "",
		quoted = false;
	for (let i = 0; i < text.length; i++) {
		const c = text[i];
		if (quoted) {
			if (c === '"' && text[i + 1] === '"') {
				cell += '"';
				i++;
			} else if (c === '"') quoted = false;
			else cell += c;
		} else if (c === '"') quoted = true;
		else if (c === ",") {
			row.push(cell);
			cell = "";
		} else if (c === "\n" || c === "\r") {
			if (c === "\r" && text[i + 1] === "\n") i++;
			row.push(cell);
			rows.push(row);
			row = [];
			cell = "";
		} else cell += c;
	}
	if (cell || row.length) {
		row.push(cell);
		rows.push(row);
	}
	const [columns = [], ...body] = rows.filter((r) => r.length > 1 || r[0] !== "");
	return { columns, rows: body.slice(0, limit), total: body.length };
}
