/** Breaks text into lines of at most `max` characters, at word boundaries. Extra lines are cut with an ellipsis. */
export function wrap(text: string, max: number, maxLines = 3): string[] {
	const lines: string[] = [];
	let current = "";
	for (const word of text.split(/\s+/)) {
		if (!current) current = word;
		else if (current.length + 1 + word.length <= max) current += " " + word;
		else {
			lines.push(current);
			current = word;
		}
	}
	if (current) lines.push(current);
	if (lines.length <= maxLines) return lines;
	const kept = lines.slice(0, maxLines);
	kept[maxLines - 1] = kept[maxLines - 1].replace(/[\s,:;]+$/, "") + "…";
	return kept;
}

export function formatMinutes(minutes: number) {
	if (minutes < 60) return `${minutes} min`;
	const hours = Math.floor(minutes / 60);
	return minutes % 60 === 0 ? `${hours} h` : `${hours} h ${minutes % 60} min`;
}

export const formatHours = (minutes: number) => `${Math.round(minutes / 60)} h`;

// Dates in the file are plain days (2025-08-15); read them as local days, not UTC midnights
const day = (iso: string) => new Date(`${iso}T00:00:00`);

export function formatDay(iso: string) {
	return day(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** "15 Aug 2025", "15 – 16 Aug 2025" or "30 Sep – 1 Oct 2025" */
export function formatDays(first: string, last: string) {
	if (first === last) return formatDay(first);
	const a = day(first);
	const b = day(last);
	const sameMonth = a.getMonth() === b.getMonth() && a.getFullYear() === b.getFullYear();
	const start = sameMonth ? String(a.getDate()) : a.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(a.getFullYear() === b.getFullYear() ? {} : { year: "numeric" }) });
	return `${start} – ${formatDay(last)}`;
}
