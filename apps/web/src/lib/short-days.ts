/** Days too short to hold part of a module, so their minutes go unused (B5). Mirrors the planner: a module part is
 * at least 30 minutes, or the student's longest day when that is shorter (api/roadmap/build.py `_part_floor`), and
 * during term a day's courses take half its minutes, rounded to 5 (api/roadmap/daycap.py, `semester_share_teaching`). */

const MIN_PART = 30;
/** The most a day can hold, as the API allows it (api/hours.py, B10) */
export const MAX_DAY_MINUTES = 8 * 60;
const DAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const r5 = (x: number) => Math.floor((x + 2.5) / 5) * 5;

export function shortDays(mins: number[], includeSemester: boolean): { floor: number; always: number[]; inTerm: number[] } {
	const longest = Math.max(0, ...mins);
	const floor = longest > 0 ? Math.min(MIN_PART, longest) : MIN_PART;
	const always = mins.flatMap((m, i) => (m > 0 && m < floor ? [i] : []));
	const inTerm = includeSemester
		? mins.flatMap((m, i) => {
				const goal = m - Math.min(m, r5(m * 0.5));
				return m >= floor && goal > 0 && goal < floor ? [i] : [];
			})
		: [];
	return { floor, always, inTerm };
}

/** One line for the week editors, or null when every day can hold a part. */
export function shortDayNote(mins: number[], includeSemester: boolean): string | null {
	const { floor, always, inTerm } = shortDays(mins, includeSemester);
	const names = (days: number[]) => days.map((i) => DAY[i]).join(", ");
	if (always.length > 0)
		return `${names(always)}: under ${floor} minutes, too short to start a module, so that time goes unused. The same time on fewer days uses all of it.`;
	if (inTerm.length > 0)
		return `During term your courses take half of each day, which leaves ${names(inTerm)} with under ${floor} minutes for your goal: too short to start a module, so that time goes unused until the break. The same time on fewer days uses all of it.`;
	return null;
}
