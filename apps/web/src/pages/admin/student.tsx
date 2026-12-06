import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, X } from "lucide-react";
import AcademicRecord from "@/components/academic-record";
import { Button, Card, Chip, ErrorNote, Field, Input, Loading, PageHeader } from "@/components/fork/ui";
import ProfileFieldInputs from "@/components/profile-fields";
import { reprocessedLine } from "@/lib/admin";
import { adminApi, type Catalogue, type ProfileFields, type StudentProfile, type StudentUpdate } from "@/lib/api";
import { emptyProfile } from "@/lib/profile";
import { toast } from "@/lib/toast";
import { ScoresCard, SettingsCard, StudentChanges } from "./student-data";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

const back = (
	<Link to="/admin" className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-fork-muted hover:text-fork-ink">
		<ArrowLeft size={14} />
		All students
	</Link>
);

/**
 * Admin: one student's profile, academic record, scores and plan settings, in the FORK look. Every change saves
 * straight away and is re-processed before it answers (docs/data-control/README.md): the toast says what was redone.
 */
export default function AdminStudent() {
	const studentId = Number(useParams().id);

	const [student, setStudent] = useState<StudentProfile | null>(null); // null while loading
	const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);

	const [busy, setBusy] = useState(false); // a save is in flight
	const [error, setError] = useState<string | null>(null);
	const [saves, setSaves] = useState(0); // profile saves so far: re-keys the form so it shows what the server stored
	const [edits, setEdits] = useState(0); // any edit so far: reloads the cards that show what re-processing changed

	useEffect(() => {
		Promise.all([adminApi.getStudent(studentId), adminApi.catalogue()]).then(
			([loaded, courses]) => {
				setStudent(loaded);
				setCatalogue(courses);
			},
			(err: unknown) => setLoadError(message(err, "Could not load the student")),
		);
	}, [studentId]);

	/** Run one save. Each returns the whole student again, with CGPA and backlogs worked out afresh. */
	const save = async (action: () => Promise<StudentProfile>, fallback: string) => {
		setBusy(true);
		setError(null);
		try {
			const out = await action();
			setStudent(out);
			toast(reprocessedLine(out.reprocessed));
			setEdits((n) => n + 1);
			return true;
		} catch (err) {
			setError(message(err, fallback));
			return false;
		} finally {
			setBusy(false);
		}
	};

	const saveProfile = async (update: StudentUpdate) => {
		if (await save(() => adminApi.updateStudent(studentId, update), "Could not save the profile")) setSaves((n) => n + 1);
	};

	if (loadError) {
		return (
			<div className="flex flex-col gap-5 font-fork text-fork-ink">
				<p>{back}</p>
				<ErrorNote>{loadError}</ErrorNote>
			</div>
		);
	}
	if (!student || !catalogue)
		return (
			<div className="font-fork">
				<Loading />
			</div>
		);

	const { profile, record } = student;

	return (
		<div className="flex flex-col gap-7 font-fork text-fork-ink">
			<div className="flex flex-col gap-4">
				<p>{back}</p>
				<PageHeader
					eyebrow={profile ? `Student record · ${profile.roll_no}` : "Student record"}
					title={student.name}
					sub={
						<>
							{student.email}
							{profile && ` · ${profile.programme.name} · ${profile.programme.department_name} · ${profile.admission_year} batch`}
						</>
					}
				/>
			</div>

			<ProfileForm key={saves} student={student} catalogue={catalogue} busy={busy} saved={saves > 0} onSave={(update) => void saveProfile(update)} />

			{profile && record ? (
				<AcademicRecord
					profile={profile}
					record={record}
					edit={{
						catalogue,
						busy,
						addCourse: (row) => void save(() => adminApi.addCourse(studentId, row), "Could not record the course"),
						gradeCourse: (rowId, grade) => void save(() => adminApi.gradeCourse(studentId, rowId, grade), "Could not save the grade"),
						removeCourse: (rowId) => void save(() => adminApi.removeCourse(studentId, rowId), "Could not remove the course"),
					}}
				/>
			) : (
				<p className="rounded-[14px] bg-fork-soft px-4 py-3 text-[13px] text-fork-muted">
					No academic profile yet. Fill in the form above and create it to start recording courses and grades.
				</p>
			)}

			<ScoresCard studentId={studentId} onChanged={() => setEdits((n) => n + 1)} />
			<SettingsCard key={`settings-${edits}`} studentId={studentId} onChanged={() => setEdits((n) => n + 1)} />
			<StudentChanges studentId={studentId} version={edits} />

			{/* Fixed, so it shows wherever on a long record the failed change was made */}
			{error && (
				<div
					role="alert"
					className="fixed right-4 bottom-4 left-4 z-30 flex items-start gap-3 rounded-[14px] border border-[color:light-dark(#f0d3cc,#3e2b27)] bg-[color:light-dark(#fbeee9,#251e1b)] p-4 text-[13px] font-medium text-[color:light-dark(#a4442f,#e07a63)] shadow-[0_12px_35px_light-dark(#191d292b,#00000069)] sm:left-auto sm:max-w-md"
				>
					<p className="flex-1">{error}</p>
					<button type="button" aria-label="Dismiss" onClick={() => setError(null)} className="-m-1 cursor-pointer rounded-full p-1 hover:bg-[color:light-dark(#f0d3cc,#3e2b27)]/60">
						<X size={16} />
					</button>
				</div>
			)}
		</div>
	);
}

function ProfileForm({ student, catalogue, busy, saved, onSave }: { student: StudentProfile; catalogue: Catalogue; busy: boolean; saved: boolean; onSave: (update: StudentUpdate) => void }) {
	const [name, setName] = useState(student.name);
	const [fields, setFields] = useState<ProfileFields>(() => {
		if (!student.profile) return emptyProfile(catalogue.programmes);
		const { programme, ...rest } = student.profile;
		return { ...rest, programme_id: programme.id };
	});
	const [edited, setEdited] = useState(false);

	return (
		<Card>
			<div className="flex items-center justify-between gap-3">
				<h2 className="text-[17px] font-semibold tracking-[-0.02em]">Profile</h2>
				{saved && !edited && <Chip tone="done">Saved</Chip>}
			</div>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					onSave({ name, ...fields });
				}}
				className="mt-4 grid gap-x-4 gap-y-4 sm:grid-cols-2 lg:grid-cols-4"
			>
				<Field label="Name">
					<Input
						required
						autoComplete="off"
						maxLength={100}
						value={name}
						onChange={(e) => {
							setName(e.target.value);
							setEdited(true);
						}}
					/>
				</Field>
				<ProfileFieldInputs
					value={fields}
					programmes={catalogue.programmes}
					onChange={(value) => {
						setFields(value);
						setEdited(true);
					}}
				/>
				<Button type="submit" disabled={busy} className="self-end sm:col-start-2 lg:col-start-4">
					{student.profile ? "Save profile" : "Create profile"}
				</Button>
			</form>
		</Card>
	);
}
