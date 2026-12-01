/**
 * Semester Planning's left side, ported from the template (pages/semester/timetable.tsx): the academic
 * session with the semesters before and after it, and for the term being planned its pinned courses, weekly
 * timetable, class visibility and credit load. Clashes come from the API's check of the draft (POST /planning/check):
 * every clashing pair with the minutes a week it overlaps, or unknown while a class time isn't out. The timetable's
 * own overlap shading uses the same rule (lib/semester/sections.ts overlapMinutes). Below the credits, the draft's
 * weekly study load against the study hours the student set (F-042, from the same check): an estimate from L-T-P,
 * with a warning when it is more than those hours. Never grades.
 */
import type { CSSProperties } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { provenanceLabel, type ClashCheck, type Provenance, type Workload } from "@/lib/acads";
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
	clashes,
	workload,
	sources,
}: {
	terms: Term[];
	term: Term;
	draft: Draft;
	preview?: Course;
	changeTerm: (id: string) => void;
	toggleVisibility: (code: string) => void;
	/** The semester's credits: its curriculum (elective slots included), the overloads added, and the institute's maximum */
	load: { curriculum: number; overload: number; max: number | null };
	/** The API's clash check of the courses on the timetable; undefined while it loads or if it failed */
	clashes?: ClashCheck;
	/** The draft's weekly study load (API check); undefined while it loads or if it failed */
	workload?: Workload;
	/** Where the credit limit and the class times come from */
	sources?: { credit_limit: Provenance; timetable: Provenance };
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
					{term.placeholderTimetable && (
						<p className="sp-note" title={sources?.timetable.note}>
							Some meeting times in the catalogue are provisional{sources ? ` (${provenanceLabel(sources.timetable).toLowerCase()})` : ""}.
						</p>
					)}
					<Clashes check={clashes} />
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
						{sources && (
							<p className="sp-note" title={sources.credit_limit.note}>
								Limit: {provenanceLabel(sources.credit_limit).toLowerCase()}
							</p>
						)}
					</div>
					<StudyLoad workload={workload} />
				</details>
			)}
			{term.time !== "current" && <p className="sp-note">{term.time === "past" ? "Previous semester" : "Future semester"}</p>}
		</aside>
	);
}

const LOAD: Record<Workload["status"], string> = {
	"LOW LOAD": "Fits the study hours you set",
	WATCH: "Close to the study hours you set",
	"OVER CAPACITY": "More than the study hours you set",
	UNKNOWN: "Can’t be worked out yet",
	NONE: "No study load",
};

/** F-042: weekly hours outside class for the draft's courses, with a 20% margin, against the student's study hours */
function StudyLoad({ workload }: { workload?: Workload }) {
	if (!workload) return null;
	const { status, hours, capacity_hours: capacity, ratio, missing } = workload;
	const over = status === "OVER CAPACITY";
	return (
		<div className={`sp-load${over ? " is-over" : status === "WATCH" ? " is-watch" : ""}`}>
			<small>Weekly study load (estimate)</small>
			<strong>
				{hours} h{capacity !== null && <em> / {capacity} h</em>}
			</strong>
			{capacity ? <progress aria-label="Study load" value={Math.min(hours, capacity)} max={capacity} /> : null}
			<p className="sp-note">
				{LOAD[status]}
				{ratio !== null ? ` · ${ratio.toFixed(2)}× your hours` : ""}
			</p>
			{over && (
				<p className="sp-note" role="status">
					This plan needs about {hours} h of study a week{capacity ? `, more than the ${capacity} h you set` : ""}. Fewer overloads or more study hours would make room.
				</p>
			)}
			{status === "UNKNOWN" && <p className="sp-note">{missing.length ? `No L-T-P on file for ${missing.join(", ")}.` : "Set your study hours on your profile to see this."}</p>}
			<p className="sp-note">2 h outside class per lecture hour and 1 per tutorial hour, plus a 20% margin.</p>
		</div>
	);
}

/** Every clashing pair with its minutes a week; unknown (not clear) while a class time isn't out */
function Clashes({ check }: { check?: ClashCheck }) {
	if (!check) return null;
	if (check.status === "CLEAR") return <p className="sp-note">No clashes between your courses.</p>;
	return (
		<>
			{check.pairs.length > 0 && (
				<ul className="sp-rule-list" aria-label="Clashes">
					{check.pairs.map((pair) => (
						<li key={pair.courses.join()} className="is-fail">
							<span>
								{pair.courses[0]} and {pair.courses[1]}
								<small>{pair.meetings.map((m) => `${m.day} ${m.a} / ${m.b}`).join(" · ")}</small>
							</span>
							<b>{pair.minutes} min a week</b>
						</li>
					))}
				</ul>
			)}
			{check.unresolved.length > 0 && (
				<p className="sp-note">
					Clashes unknown for {check.unresolved.join(", ")}: class times aren’t out yet. Verify with the office.
				</p>
			)}
		</>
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
