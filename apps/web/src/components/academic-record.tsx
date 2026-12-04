import type { ReactNode } from "react";
import { MessageSquarePlus, MessageSquareText } from "lucide-react";
import { Chip } from "@/components/fork/ui";
import type { AcademicRecord as RecordData, Catalogue, Course, CourseLine, CourseStatus, NewCourseRow, SemesterRecord, StudentProfile } from "@/lib/api";

/** The record's classes, in the FORK look (shared by the student's Profile and the admin's student page). */
const S = {
	stat: "rounded-[17px] border border-fork-line bg-fork-paper p-5",
	statAlert: "rounded-[17px] border border-[color:light-dark(#f0d3cc,#3e2b27)] bg-[color:light-dark(#fbeee9,#251e1b)] p-5 text-[color:light-dark(#a4442f,#e07a63)]",
	statLabel: "text-[10px] font-bold uppercase tracking-[0.09em]",
	statValue: "fork-display mt-2 text-[40px] leading-none",
	muted: "text-fork-muted",
	ink: "text-fork-ink",
	failed: "text-[color:light-dark(#a4442f,#e07a63)]",
	notes: "flex flex-col gap-1.5 rounded-[14px] bg-fork-soft px-4 py-3 text-[12px] leading-relaxed",
	mark: { behind: "rounded-full bg-[color:light-dark(#d7a64a,#6e4e05)]", ahead: "rounded-full bg-fork-deep", active: "rounded-full bg-[color:light-dark(#c0533b,#cf6148)]", cleared: "rounded-full bg-[color:light-dark(#4f8f6a,#51916c)]", ungraded: "rounded-full border-2 border-[color:light-dark(#c0533b,#cf6148)]" },
	section: "overflow-hidden rounded-[17px] border border-fork-line bg-fork-paper",
	sectionHead: "flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-fork-line px-5 py-3",
	title: "text-[17px] font-semibold tracking-[-0.02em]",
	stop: (when: "done" | "here" | "upcoming") =>
		`flex size-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${{ done: "bg-[color:light-dark(#eaf4ee,#1b211e)] text-[color:light-dark(#2f6b4b,#76b390)]", here: "bg-fork-ink text-white", upcoming: "border border-fork-line bg-white text-fork-muted" }[when]}`,
	headRow: "border-b border-fork-line",
	th: "px-5 py-2.5 text-[10px] font-bold uppercase tracking-[0.09em] text-fork-muted",
	row: "border-t border-fork-line first:border-t-0 hover:bg-fork-soft",
	select: "max-w-full cursor-pointer rounded-[9px] border border-fork-line bg-white px-2 py-1.5 text-[12px] text-fork-ink outline-none focus:border-fork-deep disabled:cursor-default disabled:opacity-60",
	remove: "cursor-pointer rounded-full border border-[color:light-dark(#f0d3cc,#3e2b27)] px-3 py-1 text-[11px] font-semibold text-[color:light-dark(#a4442f,#e07a63)] hover:bg-[color:light-dark(#fbeee9,#251e1b)] focus-visible:outline-2 focus-visible:outline-fork-deep disabled:pointer-events-none disabled:opacity-50",
	addRow: "flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-fork-line px-5 py-3 text-[12px] font-semibold text-fork-muted",
	review: "inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full border border-fork-line bg-fork-paper text-fork-muted hover:border-fork-deep hover:text-fork-ink focus-visible:outline-2 focus-visible:outline-fork-deep",
	reviewed: "inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full border border-fork-deep bg-fork-deep text-white hover:opacity-85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fork-deep",
	addSelect: "w-full max-w-sm cursor-pointer rounded-[9px] border border-fork-line bg-white px-2 py-1.5 text-[12px] font-normal text-fork-ink outline-none focus:border-fork-deep disabled:opacity-60",
};

type Profile = NonNullable<StudentProfile["profile"]>;

/** The student's course reviews (pages/profile/reviews.tsx): a button beside each passed course's status */
export interface RecordReviews {
	/** course id → whether the student has reviewed it, for every course they may review */
	reviewable: Map<string, boolean>;
	open: (courseId: string) => void;
}

/** The admin page's controls. Each call saves straight away and the page re-renders with the numbers worked out afresh. */
export interface RecordEditor {
	catalogue: Catalogue;
	busy: boolean; // a save is in flight
	addCourse: (row: NewCourseRow) => void;
	gradeCourse: (rowId: number, grade: string | null) => void;
	removeCourse: (rowId: number) => void;
}

// Dark is kept for the semester's "Current" tag, so an in-progress course gets the plain chip
const STATUS: Record<CourseStatus, { label: string; tone: "done" | "alert" | "plain" }> = {
	passed: { label: "Passed", tone: "done" },
	failed: { label: "Failed", tone: "alert" },
	"in progress": { label: "In progress", tone: "plain" },
	ungraded: { label: "No grade", tone: "plain" },
	"not chosen": { label: "Not chosen", tone: "plain" },
};

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** On the read-only table: a column that a phone has no room for. */
const NARROW_HIDDEN = "max-sm:hidden";

function Stat({ label, value, note, alert }: { label: string; value: string | number; note: string; alert?: boolean }) {
	return (
		<div className={alert ? S.statAlert : S.stat}>
			<dt className={`${S.statLabel} ${alert ? "" : S.muted}`}>{label}</dt>
			<dd className={S.statValue}>{value}</dd>
			<dd className={`mt-2 text-[11px] ${alert ? "" : S.muted}`}>{note}</dd>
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
 * A student's academic record: CGPA, credits and backlogs, then every semester with its courses, newest first.
 * Read-only for the student; with `edit`, the admin records courses and grades in place.
 */
export default function AcademicRecord({ profile, record, edit, reviews }: { profile: Profile; record: RecordData; edit?: RecordEditor; reviews?: RecordReviews }) {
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
				<Stat label="CGPA" value={record.cgpa?.toFixed(2) ?? "—"} note={`Year ${record.year}, semester ${profile.current_semester}`} />
				<Stat label="Credits earned" value={record.credits_earned} note="Activity courses not counted" />
				<Stat label="Active backlogs" value={active.length} alert={active.length > 0} note={active.length > 0 ? "Still to clear" : "Nothing to clear"} />
				<Stat label="Total backlogs" value={record.total_backlogs.length} note={record.total_backlogs.length > 0 ? `${cleared.length} cleared` : "Never failed a course"} />
			</dl>

			{(record.semesters_behind > 0 || record.expected_semester < profile.current_semester || record.ungraded > 0 || record.total_backlogs.length > 0) && (
				<ul className={S.notes}>
					{record.semesters_behind > 0 && (
						<Note mark={S.mark.behind}>
							<b>{plural(record.semesters_behind, "semester")} behind</b> {batch}.
						</Note>
					)}
					{record.expected_semester < profile.current_semester && <Note mark={S.mark.ahead}>Ahead of {batch}.</Note>}
					{active.length > 0 && (
						<Note mark={S.mark.active}>
							<b>Active {active.length === 1 ? "backlog" : "backlogs"}:</b> {names(active)}.
						</Note>
					)}
					{cleared.length > 0 && (
						<Note mark={S.mark.cleared}>
							<b>Cleared:</b> {names(cleared)}.
						</Note>
					)}
					{record.ungraded > 0 && (
						<Note mark={S.mark.ungraded}>
							<b>{plural(record.ungraded, "course")} from earlier semesters</b> {record.ungraded === 1 ? "has" : "have"} no grade, so CGPA and credits leave{" "}
							{record.ungraded === 1 ? "it" : "them"} out.
						</Note>
					)}
				</ul>
			)}

			{[...record.semesters].reverse().map((semester) => (
				<Semester key={semester.semester} semester={semester} profile={profile} latestAttempt={latestAttempt} edit={edit} reviews={reviews} />
			))}
		</>
	);
}

function Semester({ semester, profile, latestAttempt, edit, reviews }: { semester: SemesterRecord; profile: Profile; latestAttempt: Map<string, number>; edit?: RecordEditor; reviews?: RecordReviews }) {
	const n = semester.semester;
	const when = n < profile.current_semester ? "done" : n === profile.current_semester ? "here" : "upcoming";
	const mine = edit?.catalogue.courses.filter((c) => c.programme_id === profile.programme.id) ?? [];

	return (
		<section aria-label={`Semester ${n}`} className={S.section}>
			<div className={S.sectionHead}>
				<span className={S.stop(when)}>{n}</span>
				<h2 className={S.title}>Semester {n}</h2>
				{/* The student sees where they are on the route; the admin sees which semester is the current one */}
				{when === "here" && (
					<Chip tone="dark">{edit ? "Current" : "You are here"}</Chip>
				)}
				<p className={`ml-auto text-xs ${S.muted}`}>
					{semester.credits} credits
					{semester.sgpa !== null && (
						<>
							{" · SGPA "}
							<b className={`text-sm ${S.ink}`}>{semester.sgpa.toFixed(2)}</b>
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
						<tr className={S.headRow}>
							<th className={`${S.th} w-28 ${edit ? "" : NARROW_HIDDEN}`}>Code</th>
							<th className={S.th}>Course</th>
							<th className={`${S.th} w-20 text-right ${edit ? "" : NARROW_HIDDEN}`}>Credits</th>
							<th className={`${S.th} ${edit ? "w-24" : "w-16 sm:w-24"}`}>Grade</th>
							<th className={`${S.th} ${reviews ? "w-40" : "w-32"}`}>Status</th>
							{edit && <th className={`${S.th} w-28`} />}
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
								reviews={reviews}
							/>
						))}
					</tbody>
				</table>
			</div>

			{edit && <AddCourse semester={semester} courses={mine} latestAttempt={latestAttempt} edit={edit} />}
		</section>
	);
}

function Line({ line, semester, options, removable, edit, reviews }: { line: CourseLine; semester: number; options: Course[]; removable: boolean; edit?: RecordEditor; reviews?: RecordReviews }) {
	const status = STATUS[line.status];
	const reviewed = line.status === "passed" && line.course_id !== null ? reviews?.reviewable.get(line.course_id) : undefined;
	const unfilledSlot = line.course_id === null; // an elective slot waiting for a course

	const setGrade = (grade: string) => {
		if (!edit) return;
		if (line.row_id !== null) edit.gradeCourse(line.row_id, grade || null);
		// Nothing recorded yet: the first grade creates the record
		else if (line.course_id !== null && grade) edit.addCourse({ course_id: line.course_id, semester, grade });
	};

	return (
		<tr className={S.row}>
			<td className={`px-4 py-2 font-bold whitespace-nowrap ${edit ? "" : NARROW_HIDDEN}`}>{line.course_id ?? line.slot_id}</td>
			<td className="px-4 py-2">
				{edit && unfilledSlot && line.slot_id !== null ? (
					<select
						aria-label={`Course for ${line.name}`}
						value=""
						disabled={edit.busy}
						onChange={(e) => edit.addCourse({ course_id: e.target.value, semester, slot_id: line.slot_id ?? undefined })}
						className={`${S.select} w-full max-w-sm`}
					>
						<option value="">Choose the {line.name.toLowerCase()}…</option>
						{options.map((c) => (
							<option key={c.id} value={c.id}>
								{c.id} {c.name}
							</option>
						))}
					</select>
				) : (
					<span className={unfilledSlot ? S.muted : ""}>{line.name}</span>
				)}
				{line.slot_name && !unfilledSlot && <span className={`ml-2 text-[11px] ${S.muted}`}>{line.slot_name}</span>}
				{line.attempt > 1 && (
					<Chip tone="plain" className="ml-2">
						Attempt {line.attempt}
					</Chip>
				)}
				{!edit && (
					<span className={`mt-0.5 block text-[11px] sm:hidden ${S.muted}`}>
						{line.course_id ?? line.slot_id} · {line.credits} credits
					</span>
				)}
			</td>
			<td className={`px-4 py-2 text-right ${line.counts ? "" : S.muted} ${edit ? "" : NARROW_HIDDEN}`} title={line.counts ? undefined : "Not counted towards credits, SGPA or CGPA"}>
				{line.credits}
			</td>
			<td className="px-4 py-2">
				{edit && !unfilledSlot ? (
					<select
						aria-label={`Grade for ${line.name}`}
						value={line.grade ?? ""}
						disabled={edit.busy}
						onChange={(e) => setGrade(e.target.value)}
						className={`${S.select} w-16 font-bold ${line.status === "failed" ? S.failed : ""}`}
					>
						<option value="">—</option>
						{edit.catalogue.grades.map((g) => (
							<option key={g.grade} value={g.grade}>
								{g.grade}
							</option>
						))}
					</select>
				) : (
					<span className={`text-sm font-bold ${line.status === "failed" ? S.failed : line.grade ? "" : S.muted}`}>{line.grade ?? "—"}</span>
				)}
			</td>
			<td className="px-4 py-2">
				<span className="flex items-center gap-2">
					<Chip tone={status.tone}>{status.label}</Chip>
					{reviewed !== undefined && line.course_id !== null && (
						<button
							type="button"
							className={reviewed ? S.reviewed : S.review}
							aria-label={`${reviewed ? "Edit your review of" : "Review"} ${line.name}`}
							title={reviewed ? "Edit your review" : "Write a review"}
							onClick={() => line.course_id && reviews?.open(line.course_id)}
						>
							{reviewed ? <MessageSquareText size={14} aria-hidden /> : <MessageSquarePlus size={14} aria-hidden />}
						</button>
					)}
				</span>
			</td>
			{edit && (
				<td className="px-4 py-2 text-right">
					{line.row_id !== null && removable && (
						<button type="button" disabled={edit.busy} onClick={() => line.row_id !== null && edit.removeCourse(line.row_id)} className={S.remove}>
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
		<label className={S.addRow}>
			Add a retake or another course
			<select
				value=""
				disabled={edit.busy}
				onChange={(e) => edit.addCourse({ course_id: e.target.value, semester: semester.semester })}
				className={S.addSelect}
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
