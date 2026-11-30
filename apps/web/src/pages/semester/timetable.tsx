import type { CSSProperties } from "react";
import { Link } from "react-router";
import { ArrowLeft, ChevronLeft, ChevronRight } from "lucide-react";
import { creditsOf, conflicts, firstChoices, timetableCourses, type Course, type Draft, type Term } from "@/lib/semester/model";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const COURSE_PALETTE = [
	{ bg: "#d6e8fb", accent: "#3b82c4" },
	{ bg: "#d5f0e3", accent: "#2f9468" },
	{ bg: "#e7defa", accent: "#7a56c2" },
	{ bg: "#fbecc8", accent: "#c4841d" },
	{ bg: "#f9dce6", accent: "#c74d7b" },
	{ bg: "#d2eff0", accent: "#288b94" },
	{ bg: "#dce1fb", accent: "#4e5fc4" },
	{ bg: "#e3f2cb", accent: "#659429" },
	{ bg: "#f2dcf5", accent: "#a446b3" },
	{ bg: "#dce8ee", accent: "#4a788f" },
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

export default function PlannerSidebar({ terms, term, draft, preview, back, courseHref, changeTerm, toggleVisibility }: {
	terms: Term[]; term: Term; draft: Draft; preview?: Course; back: string; courseHref: (code: string) => string;
	changeTerm: (id: string) => void; toggleVisibility: (code: string) => void;
}) {
	const index = terms.indexOf(term);
	const { visible, controls } = timetableCourses(term, draft, preview);
	const colors = courseColorMap([...controls, ...visible]);
	const [previous, next] = [terms[index - 1], terms[index + 1]];
	const creditTotal = creditsOf([...term.pinned, ...firstChoices(term, draft)]);
	return (
		<aside className="sp-side" aria-label="Academic session and timetable">
			<Link to={back} className="sp-button sp-back"><ArrowLeft size={14} aria-hidden /> Back to FORK</Link>
			<div className="sp-period"><small>Academic session</small>
				<div className="sp-row"><h2>{term.label}</h2><div className="sp-term-buttons">
					<button type="button" aria-label="Previous semester" disabled={!previous} onClick={() => changeTerm(previous.id)}><ChevronLeft size={15} aria-hidden /></button>
					<button type="button" aria-label="Next semester" disabled={!next} onClick={() => changeTerm(next.id)}><ChevronRight size={15} aria-hidden /></button>
				</div></div>
			</div>
			{term.time === "current" && <details id="sp-timetable" className="sp-panel-details" open={typeof window === "undefined" || window.matchMedia("(min-width: 761px)").matches}>
				<summary>Timetable &amp; credits</summary>
				<h3>Pinned courses</h3>
				{term.pinned.length
					? <ul className="sp-pinned">{term.pinned.map((course) => <li key={course.code}><b>{course.code}</b><span>{course.name}</span></li>)}</ul>
					: <p className="sp-note">Pinned courses will appear here when they’re on your record.</p>}
				<h3>Weekly timetable</h3>
				<Timetable courses={visible} pinned={term.pinned} preview={preview?.code} colors={colors} />
				{term.placeholderTimetable && <p className="sp-note">Some meeting times in the catalogue are provisional.</p>}
				{controls.some((course) => course.sessions.length) && <>
					<p className="sp-note">Class visibility</p>
					<div className="sp-checks">{controls.filter((course) => course.sessions.length).map((course) => {
						const tone = colors.get(course.code);
						return (
							<label key={course.code}>
								<input type="checkbox" checked={!draft.hidden.includes(course.code)} onChange={() => toggleVisibility(course.code)} />
								<span className="sp-color-dot" aria-hidden="true" style={tone ? { backgroundColor: tone.accent } : undefined} />
								{course.code}
							</label>
						);
					})}</div>
				</>}
				<h3>Your shortlist</h3>
				{draft.shortlist.length
					? <ul className="sp-shortlist">{draft.shortlist.map((code) => {
						const course = term.courses.find((item) => item.code === code);
						return <li key={code}>{course ? <Link to={courseHref(code)}>{code} · {course.name}</Link> : <span>{code} · Unavailable</span>}</li>;
					})}</ul>
					: <p className="sp-note">Save courses while you explore.</p>}
				<div className="sp-load"><small>{draft.locked ? "Locked credits" : "Proposed credits"}</small>
					<strong>{draft.locked?.credits ?? creditTotal}{term.limits && <em> / {term.limits.max}</em>}</strong>
					{term.limits && <progress aria-label="Proposed credit load" value={Math.min(draft.locked?.credits ?? creditTotal, term.limits.max)} max={term.limits.max} />}
					<p className="sp-note">{creditsOf(term.pinned)} pinned{term.limits ? ` · ${term.limits.normal} normal load · ${term.limits.max} with approval` : ""}</p>
				</div>
			</details>}
			{term.time !== "current" && <p className="sp-note">{term.time === "past" ? "Previous semester" : "Future semester"}</p>}
		</aside>
	);
}

function Timetable({ courses, pinned, preview, colors }: {
	courses: Course[];
	pinned: Course[];
	preview?: string;
	colors: Map<string, { bg: string; accent: string }>;
}) {
	const events = courses.flatMap((course) => course.sessions.map((session) => ({ course, session })));
	if (!events.length) return <p className="sp-note">No class times to display.</p>;
	const days = events.some(({ session }) => session.day === "Sat" || session.day === "Sun") ? WEEKDAYS : WEEKDAYS.slice(0, 5);
	const hours = [...new Set(events.map(({ session }) => session.start))].sort();
	return (
		<table className="sp-week"><caption className="sr-only">Weekly timetable with overlap and course previews</caption>
			<thead><tr><th scope="col">Time</th>{days.map((day) => <th scope="col" key={day}>{day}</th>)}</tr></thead>
			<tbody>{hours.map((hour) => <tr key={hour}><th scope="row">{hour}</th>{days.map((day) => {
				const meetings = events.filter(({ session }) => session.day === day && session.start === hour);
				const colliding = meetings.some(({ course, session }) => conflicts({ ...course, sessions: [session] }, courses).length > 0);
				return <td key={day} className={colliding ? "collision" : undefined}>{meetings.map(({ course, session }, index) => {
					const tone = colors.get(course.code);
					const style = tone ? { "--slot-bg": tone.bg, "--slot-accent": tone.accent } as CSSProperties : undefined;
					return (
						<span key={`${course.code}:${index}`} title={`${course.name} · ${session.start}–${session.end}${colliding ? " · Overlap" : ""}`}
							style={style}
							className={`${pinned.some((item) => item.code === course.code) ? "fixed-slot" : "choice-slot"}${course.code === preview ? " preview" : ""}`}>
							{course.code}{colliding && <span className="sr-only"> overlaps another class</span>}
						</span>
					);
				})}</td>;
			})}</tr>)}</tbody>
		</table>
	);
}
