/**
 * Semester Planning's left side, ported from the template (pages/semester/timetable.tsx): the academic
 * session with the semesters before and after it, and for the term being planned its pinned courses, weekly
 * timetable, class visibility and credit load.
 */
import type { CSSProperties } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { conflicts, timetableCourses, type Course, type Draft, type Term } from "@/lib/semester/model";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const COURSE_PALETTE = [
	{ bg: "light-dark(#d6e8fb, #1e2935)", accent: "#3b82c4" },
	{ bg: "light-dark(#d5f0e3, #182a23)", accent: "#2f9468" },
	{ bg: "light-dark(#e7defa, #2c2638)", accent: "#7a56c2" },
	{ bg: "light-dark(#fbecc8, #2b2108)", accent: "#c4841d" },
	{ bg: "light-dark(#f9dce6, #342329)", accent: "#c74d7b" },
	{ bg: "light-dark(#d2eff0, #162a2b)", accent: "#288b94" },
	{ bg: "light-dark(#dce1fb, #26293a)", accent: "#4e5fc4" },
	{ bg: "light-dark(#e3f2cb, #1f280d)", accent: "#659429" },
	{ bg: "light-dark(#f2dcf5, #312333)", accent: "#a446b3" },
	{ bg: "light-dark(#dce8ee, #22292d)", accent: "#4a788f" },
] as const;

function courseColorMap(courses: Course[]) {
	const map = new Map<string, { bg: string; accent: string }>();
	for (const course of courses) {
		if (!map.has(course.code)) {
			map.set(course.code, COURSE_PALETTE[map.size % COURSE_PALETTE.length]);
		}
	}
	return map;
}

export default function PlannerSidebar({
	terms,
	term,
	draft,
	preview,
	changeTerm,
	toggleVisibility,
	load,
}: {
	terms: Term[];
	term: Term;
	draft: Draft;
	preview?: Course;
	changeTerm: (id: string) => void;
	toggleVisibility: (code: string) => void;
	/** The semester's credits: its curriculum (elective slots included), the overloads added, and the institute's maximum */
	load: { curriculum: number; overload: number; max: number | null };
}) {
	const total = load.curriculum + load.overload;
	const index = terms.findIndex(({ id }) => id === term.id); // by id: the page may pass a copy of the term
	const { visible, controls } = timetableCourses(term, draft, preview);
	const colors = courseColorMap([...controls, ...visible]);
	const [previous, next] = [terms[index - 1], terms[index + 1]];
	return (
		<aside className="sp-side" aria-label="Academic session and timetable">
			<div className="sp-period">
				<small>Academic session</small>
				<div className="sp-row">
					<h2>{term.label}</h2>
					<div className="sp-term-buttons">
						<button type="button" aria-label="Previous semester" disabled={!previous} onClick={() => changeTerm(previous.id)}>
							<ChevronLeft size={15} aria-hidden />
						</button>
						<button type="button" aria-label="Next semester" disabled={!next} onClick={() => changeTerm(next.id)}>
							<ChevronRight size={15} aria-hidden />
						</button>
					</div>
				</div>
			</div>
			{term.time === "current" && (
				<details id="sp-timetable" className="sp-panel-details" open={typeof window === "undefined" || window.matchMedia("(min-width: 761px)").matches}>
					<summary>Timetable &amp; credits</summary>
					<h3>Pinned courses</h3>
					{term.pinned.length ? (
						<ul className="sp-pinned">
							{term.pinned.map((course) => (
								<li key={course.code}>
									<b>{course.code}</b>
									<span>{course.name}</span>
								</li>
							))}
						</ul>
					) : (
						<p className="sp-note">Pinned courses will appear here when they’re on your record.</p>
					)}
					<h3>Weekly timetable</h3>
					<Timetable courses={visible} pinned={term.pinned} preview={preview?.code} colors={colors} />
					{term.placeholderTimetable && <p className="sp-note">Some meeting times in the catalogue are provisional.</p>}
					{controls.some((course) => course.sessions.length) && (
						<>
							<p className="sp-note">Class visibility</p>
							<div className="sp-checks">
								{controls
									.filter((course) => course.sessions.length)
									.map((course) => {
										const tone = colors.get(course.code);
										return (
											<label key={course.code}>
												<input type="checkbox" checked={!draft.hidden.includes(course.code)} onChange={() => toggleVisibility(course.code)} />
												<span className="sp-color-dot" aria-hidden="true" style={tone ? { backgroundColor: tone.accent } : undefined} />
												{course.code}
											</label>
										);
									})}
							</div>
						</>
					)}
					<div className={`sp-load${load.max !== null && total > load.max ? " is-over" : ""}`}>
						<small>Credits this semester</small>
						<strong>
							{total}
							{load.max !== null && <em> / {load.max}</em>}
						</strong>
						{load.max !== null && <progress aria-label="Credit load" value={Math.min(total, load.max)} max={load.max} />}
						<p className="sp-note">
							{load.curriculum} in the curriculum{load.overload ? ` · ${load.overload} overload` : ""}
							{load.max !== null ? ` · at most ${load.max}` : " · no limit recorded"}
						</p>
					</div>
				</details>
			)}
			{term.time !== "current" && <p className="sp-note">{term.time === "past" ? "Previous semester" : "Future semester"}</p>}
		</aside>
	);
}

function Timetable({ courses, pinned, preview, colors }: { courses: Course[]; pinned: Course[]; preview?: string; colors: Map<string, { bg: string; accent: string }> }) {
	const events = courses.flatMap((course) => course.sessions.map((session) => ({ course, session })));
	if (!events.length) return <p className="sp-note">No class times to display.</p>;
	const days = events.some(({ session }) => session.day === "Sat" || session.day === "Sun") ? WEEKDAYS : WEEKDAYS.slice(0, 5);
	const hours = [...new Set(events.map(({ session }) => session.start))].sort();
	return (
		<table className="sp-week">
			<caption className="sr-only">Weekly timetable with overlap and course previews</caption>
			<thead>
				<tr>
					<th scope="col">Time</th>
					{days.map((day) => (
						<th scope="col" key={day}>
							{day}
						</th>
					))}
				</tr>
			</thead>
			<tbody>
				{hours.map((hour) => (
					<tr key={hour}>
						<th scope="row">{hour}</th>
						{days.map((day) => {
							const meetings = events.filter(({ session }) => session.day === day && session.start === hour);
							const colliding = meetings.some(({ course, session }) => conflicts({ ...course, sessions: [session] }, courses).length > 0);
							return (
								<td key={day} className={colliding ? "collision" : undefined}>
									{meetings.map(({ course, session }, index) => {
										const tone = colors.get(course.code);
										const style = tone ? ({ "--slot-bg": tone.bg, "--slot-accent": tone.accent } as CSSProperties) : undefined;
										return (
											<span
												key={`${course.code}:${index}`}
												title={`${course.name} · ${session.start}–${session.end}${colliding ? " · Overlap" : ""}`}
												style={style}
												className={`${pinned.some((item) => item.code === course.code) ? "fixed-slot" : "choice-slot"}${course.code === preview ? " preview" : ""}`}
											>
												{course.code}
												{colliding && <span className="sr-only"> overlaps another class</span>}
											</span>
										);
									})}
								</td>
							);
						})}
					</tr>
				))}
			</tbody>
		</table>
	);
}
