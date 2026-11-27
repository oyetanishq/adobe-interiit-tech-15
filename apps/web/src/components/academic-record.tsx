import type { ReactNode } from "react";
import { Chip, type ChipTone } from "@/components/ui";
import type { AcademicRecord as RecordData, Catalogue, Course, CourseLine, CourseStatus, NewCourseRow, SemesterRecord, StudentProfile } from "@/lib/api";
import { cellSelectClass, dangerButtonClass, STOP, stopClass, thClass } from "@/lib/styles";

type Profile = NonNullable<StudentProfile["profile"]>;

/** The admin page's controls. Each call saves straight away and the page re-renders with the numbers worked out afresh. */
export interface RecordEditor {
	catalogue: Catalogue;
	busy: boolean; // a save is in flight
	addCourse: (row: NewCourseRow) => void;
	gradeCourse: (rowId: number, grade: string | null) => void;
	removeCourse: (rowId: number) => void;
}

const STATUS: Record<CourseStatus, { label: string; tone: ChipTone }> = {
	passed: { label: "Passed", tone: "done" },
	failed: { label: "Failed", tone: "alert" },
	"in progress": { label: "In progress", tone: "here" },
	ungraded: { label: "No grade", tone: "upcoming" },
	"not chosen": { label: "Not chosen", tone: "faint" },
};

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** On the read-only table: a column that a phone has no room for. */
const NARROW_HIDDEN = "max-sm:hidden";

function Stat({ label, value, note, alert }: { label: string; value: string | number; note: string; alert?: boolean }) {
	return (
		<div className={`border-[3px] border-map-ink p-4 shadow-[4px_4px_0_var(--color-map-ink)] ${alert ? "bg-map-route text-map-paper" : "bg-map-paper"}`}>
			<dt className={`text-[11px] font-bold uppercase tracking-wider ${alert ? "" : "text-map-muted"}`}>{label}</dt>
			<dd className="mt-2 font-map-display text-5xl font-black leading-none">{value}</dd>
			<dd className={`mt-2 text-[11px] ${alert ? "" : "text-map-muted"}`}>{note}</dd>
		</div>
	);
}

/** One line of what stands out in the record, marked like an entry in the map's key. */
function Note({ mark, children }: { mark: string; children: ReactNode }) {
	return (
		<li className="flex items-baseline gap-2.5">
			<span aria-hidden className={`size-2.5 shrink-0 translate-y-px ${mark}`} />
			<span>{children}</span>
		</li>
	);
}

/**
 * A student's academic record: CPI, credits and backlogs, then every semester with its courses, newest first.
 * Read-only for the student; with `edit`, the admin records courses and grades in place.
 */
export default function AcademicRecord({ profile, record, edit }: { profile: Profile; record: RecordData; edit?: RecordEditor }) {
	const active = record.active_backlogs;
	const cleared = record.total_backlogs.filter((b) => !active.some((a) => a.course_id === b.course_id));
	const batch = `the ${profile.admission_year} batch, which is in semester ${record.expected_semester}`;
	const names = (courses: { course_id: string; name: string }[]) => courses.map((c) => `${c.name} (${c.course_id})`).join(", ");

	// Only the latest attempt at a course can be removed
	const latestAttempt = new Map<string, number>();
	for (const line of record.semesters.flatMap((s) => s.courses)) {
		if (line.course_id) latestAttempt.set(line.course_id, Math.max(latestAttempt.get(line.course_id) ?? 0, line.attempt));
	}

	return (
		<>
			<dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
				<Stat label="CPI" value={record.cpi?.toFixed(2) ?? "—"} note={`Year ${record.year}, semester ${profile.current_semester}`} />
				<Stat label="Credits earned" value={record.credits_earned} note="Activity courses not counted" />
				<Stat label="Active backlogs" value={active.length} alert={active.length > 0} note={active.length > 0 ? "Still to clear" : "Nothing to clear"} />
				<Stat label="Total backlogs" value={record.total_backlogs.length} note={record.total_backlogs.length > 0 ? `${cleared.length} cleared` : "Never failed a course"} />
			</dl>

			{(record.semesters_behind > 0 || record.expected_semester < profile.current_semester || record.ungraded > 0 || record.total_backlogs.length > 0) && (
				<ul className="flex flex-col gap-1.5 border-2 border-dashed border-map-ink/50 px-4 py-3 text-xs leading-relaxed">
					{record.semesters_behind > 0 && (
						<Note mark="bg-map-here">
							<b>{plural(record.semesters_behind, "semester")} behind</b> {batch}.
						</Note>
					)}
					{record.expected_semester < profile.current_semester && <Note mark="bg-map-ink">Ahead of {batch}.</Note>}
					{active.length > 0 && (
						<Note mark="bg-map-route">
							<b>Active {active.length === 1 ? "backlog" : "backlogs"}:</b> {names(active)}.
						</Note>
					)}
					{cleared.length > 0 && (
						<Note mark="bg-map-done">
							<b>Cleared:</b> {names(cleared)}.
						</Note>
					)}
					{record.ungraded > 0 && (
						<Note mark="border-2 border-map-route">
							<b>{plural(record.ungraded, "course")} from earlier semesters</b> {record.ungraded === 1 ? "has" : "have"} no grade, so CPI and credits leave{" "}
							{record.ungraded === 1 ? "it" : "them"} out.
						</Note>
					)}
				</ul>
			)}

			{[...record.semesters].reverse().map((semester) => (
				<Semester key={semester.semester} semester={semester} profile={profile} latestAttempt={latestAttempt} edit={edit} />
			))}
		</>
	);
}

function Semester({ semester, profile, latestAttempt, edit }: { semester: SemesterRecord; profile: Profile; latestAttempt: Map<string, number>; edit?: RecordEditor }) {
	const n = semester.semester;
	const when = n < profile.current_semester ? "done" : n === profile.current_semester ? "here" : "upcoming";
	const mine = edit?.catalogue.courses.filter((c) => c.programme_id === profile.programme.id) ?? [];

	return (
		<section aria-label={`Semester ${n}`} className="border-[3px] border-map-ink bg-map-paper shadow-[4px_4px_0_var(--color-map-ink)]">
			<div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b-2 border-dashed border-map-ink/40 px-4 py-2.5">
				<span className={`${stopClass} ${STOP[when]}`}>{n}</span>
				<h2 className="font-map-display text-2xl font-black uppercase tracking-wide">Semester {n}</h2>
				{/* The student sees where they are on the route; the admin sees which semester is the current one */}
				{when === "here" && <Chip tone="here">{edit ? "Current" : "You are here"}</Chip>}
				<p className="ml-auto text-xs text-map-muted">
					{semester.credits} credits
					{semester.spi !== null && (
						<>
							{" · SPI "}
							<b className="text-sm text-map-ink">{semester.spi.toFixed(2)}</b>
						</>
					)}
				</p>
			</div>

			<div className="overflow-x-auto">
				{/*
				  Fixed column widths, so the columns line up from one semester's table to the next.
				  On a phone the read-only table folds the code and credits under the course name, so the
				  grade and status stay on screen; the admin's table, with its controls, scrolls sideways.
				*/}
				<table className={`w-full table-fixed text-left text-xs ${edit ? "min-w-[42rem]" : ""}`}>
					<thead>
						<tr className="border-b-2 border-map-ink/15">
							<th className={`${thClass} w-28 ${edit ? "" : NARROW_HIDDEN}`}>Code</th>
							<th className={thClass}>Course</th>
							<th className={`${thClass} w-20 text-right ${edit ? "" : NARROW_HIDDEN}`}>Credits</th>
							<th className={`${thClass} ${edit ? "w-24" : "w-16 sm:w-24"}`}>Grade</th>
							<th className={`${thClass} w-32`}>Status</th>
							{edit && <th className={`${thClass} w-28`} />}
						</tr>
					</thead>
					<tbody>
						{semester.courses.map((line) => (
							<Line
								key={line.row_id ?? line.course_id ?? line.slot_id}
								line={line}
								semester={n}
								// A course already on the record cannot fill a second slot
								options={mine.filter((c) => line.slot_id !== null && c.slots.includes(line.slot_id) && !latestAttempt.has(c.id))}
								removable={line.course_id !== null && latestAttempt.get(line.course_id) === line.attempt}
								edit={edit}
							/>
						))}
					</tbody>
				</table>
			</div>

			{edit && <AddCourse semester={semester} courses={mine} latestAttempt={latestAttempt} edit={edit} />}
		</section>
	);
}

function Line({ line, semester, options, removable, edit }: { line: CourseLine; semester: number; options: Course[]; removable: boolean; edit?: RecordEditor }) {
	const status = STATUS[line.status];
	const unfilledSlot = line.course_id === null; // an elective slot waiting for a course

	const setGrade = (grade: string) => {
		if (!edit) return;
		if (line.row_id !== null) edit.gradeCourse(line.row_id, grade || null);
		// Nothing recorded yet: the first grade creates the record
		else if (line.course_id !== null && grade) edit.addCourse({ course_id: line.course_id, semester, grade });
	};

	return (
		<tr className="border-t-2 border-dashed border-map-ink/15 first:border-t-0 hover:bg-map-could/30">
			<td className={`px-4 py-2 font-bold whitespace-nowrap ${edit ? "" : NARROW_HIDDEN}`}>{line.course_id ?? line.slot_id}</td>
			<td className="px-4 py-2">
				{edit && unfilledSlot && line.slot_id !== null ? (
					<select
						aria-label={`Course for ${line.name}`}
						value=""
						disabled={edit.busy}
						onChange={(e) => edit.addCourse({ course_id: e.target.value, semester, slot_id: line.slot_id ?? undefined })}
						className={`${cellSelectClass} w-full max-w-sm`}
					>
						<option value="">Choose the {line.name.toLowerCase()}…</option>
						{options.map((c) => (
							<option key={c.id} value={c.id}>
								{c.id} {c.name}
							</option>
						))}
					</select>
				) : (
					<span className={unfilledSlot ? "text-map-muted" : ""}>{line.name}</span>
				)}
				{line.slot_name && !unfilledSlot && <span className="ml-2 text-[11px] text-map-muted">{line.slot_name}</span>}
				{line.attempt > 1 && (
					<Chip tone="plain" className="ml-2">
						Attempt {line.attempt}
					</Chip>
				)}
				{!edit && (
					<span className="mt-0.5 block text-[11px] text-map-muted sm:hidden">
						{line.course_id ?? line.slot_id} · {line.credits} credits
					</span>
				)}
			</td>
			<td className={`px-4 py-2 text-right ${line.counts ? "" : "text-map-muted"} ${edit ? "" : NARROW_HIDDEN}`} title={line.counts ? undefined : "Not counted towards credits, SPI or CPI"}>
				{line.credits}
			</td>
			<td className="px-4 py-2">
				{edit && !unfilledSlot ? (
					<select
						aria-label={`Grade for ${line.name}`}
						value={line.grade ?? ""}
						disabled={edit.busy}
						onChange={(e) => setGrade(e.target.value)}
						className={`${cellSelectClass} w-16 font-bold ${line.status === "failed" ? "text-map-route" : ""}`}
					>
						<option value="">—</option>
						{edit.catalogue.grades.map((g) => (
							<option key={g.grade} value={g.grade}>
								{g.grade}
							</option>
						))}
					</select>
				) : (
					<span className={`text-sm font-bold ${line.status === "failed" ? "text-map-route" : line.grade ? "" : "text-map-muted"}`}>{line.grade ?? "—"}</span>
				)}
			</td>
			<td className="px-4 py-2">
				<Chip tone={status.tone}>{status.label}</Chip>
			</td>
			{edit && (
				<td className="px-4 py-2 text-right">
					{line.row_id !== null && removable && (
						<button type="button" disabled={edit.busy} onClick={() => line.row_id !== null && edit.removeCourse(line.row_id)} className={dangerButtonClass}>
							Remove
						</button>
					)}
				</td>
			)}
		</tr>
	);
}

/** For what the table above does not offer: a retake, or a course only some students take. */
function AddCourse({ semester, courses, latestAttempt, edit }: { semester: SemesterRecord; courses: Course[]; latestAttempt: Map<string, number>; edit: RecordEditor }) {
	const slotsWithOptions = new Set(courses.flatMap((c) => c.slots));
	// Electives are chosen in their slot's row, so an option is offered here only as a retake.
	// A slot with no options in the catalogue (an open elective) is recorded as the slot itself.
	const addable = courses.filter((c) => (c.kind === "option" ? latestAttempt.has(c.id) : c.kind !== "slot" || !slotsWithOptions.has(c.id)));
	const semesters = [...new Set(addable.map((c) => c.semester))].sort((a, b) => a - b);

	return (
		<label className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t-2 border-dashed border-map-ink/40 px-4 py-2.5 text-[11px] font-bold uppercase tracking-wider text-map-muted">
			Add a retake or another course
			<select
				value=""
				disabled={edit.busy}
				onChange={(e) => edit.addCourse({ course_id: e.target.value, semester: semester.semester })}
				className={`${cellSelectClass} w-full max-w-sm font-normal normal-case tracking-normal`}
			>
				<option value="">Choose a course for semester {semester.semester}…</option>
				{semesters.map((n) => (
					<optgroup key={n} label={`Semester ${n} courses`}>
						{addable
							.filter((c) => c.semester === n)
							.map((c) => (
								<option key={c.id} value={c.id}>
									{c.id} {c.name}
								</option>
							))}
					</optgroup>
				))}
			</select>
		</label>
	);
}
