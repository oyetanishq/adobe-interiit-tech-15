import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { ArrowLeft, X } from "lucide-react";
import AcademicRecord from "@/components/academic-record";
import ProfileFieldInputs from "@/components/profile-fields";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { adminApi, type Catalogue, type ProfileFields, type StudentProfile, type StudentUpdate } from "@/lib/api";
import { emptyProfile } from "@/lib/profile";
import { inputClass, labelClass, linkClass, primaryButtonClass } from "@/lib/styles";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

const back = (
	<Link to="/admin" className={`${linkClass} inline-flex items-center gap-1.5`}>
		<ArrowLeft size={14} />
		All students
	</Link>
);

/** Admin: one student's profile and academic record. Every change saves straight away. */
export default function AdminStudent() {
	const studentId = Number(useParams().id);

	const [student, setStudent] = useState<StudentProfile | null>(null); // null while loading
	const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);

	const [busy, setBusy] = useState(false); // a save is in flight
	const [error, setError] = useState<string | null>(null);
	const [saves, setSaves] = useState(0); // profile saves so far: re-keys the form so it shows what the server stored

	useEffect(() => {
		Promise.all([adminApi.getStudent(studentId), adminApi.catalogue()]).then(
			([loaded, courses]) => {
				setStudent(loaded);
				setCatalogue(courses);
			},
			(err: unknown) => setLoadError(message(err, "Could not load the student")),
		);
	}, [studentId]);

	/** Run one save. Each returns the whole student again, with CPI and backlogs worked out afresh. */
	const save = async (action: () => Promise<StudentProfile>, fallback: string) => {
		setBusy(true);
		setError(null);
		try {
			setStudent(await action());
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
			<>
				<p className="text-xs">{back}</p>
				<ErrorNote>{loadError}</ErrorNote>
			</>
		);
	}
	if (!student || !catalogue) return <Loading />;

	const { profile, record } = student;

	return (
		<>
			<PageHeader
				back={back}
				eyebrow={profile ? `Student record · ${profile.roll_no}` : "Student record"}
				title={student.name}
				intro={
					<>
						{student.email}
						{profile && ` · ${profile.programme.name} · ${profile.programme.department_name} · ${profile.admission_year} batch`}
					</>
				}
			/>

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
				<p className="border-2 border-dashed border-map-ink/50 px-4 py-3 text-xs text-map-muted">
					No academic profile yet. Fill in the form above and create it to start recording courses and grades.
				</p>
			)}

			{/* Fixed, so it shows wherever on a long record the failed change was made */}
			{error && (
				<div
					role="alert"
					className="fixed right-4 bottom-4 left-4 flex items-start gap-3 border-[3px] border-map-route bg-map-paper p-4 text-xs font-bold text-map-route shadow-[4px_4px_0_var(--color-map-ink)] sm:left-auto sm:max-w-md"
				>
					<p className="flex-1">{error}</p>
					<button type="button" aria-label="Dismiss" onClick={() => setError(null)} className="-m-1 cursor-pointer p-1 hover:bg-map-could">
						<X size={16} />
					</button>
				</div>
			)}
		</>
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
		<Panel title="Profile" aside={saved && !edited && <Chip tone="done">Saved</Chip>}>
			<form
				onSubmit={(e) => {
					e.preventDefault();
					onSave({ name, ...fields });
				}}
				className="grid gap-x-4 gap-y-4 sm:grid-cols-2 lg:grid-cols-4"
			>
				<label className={labelClass}>
					Name
					<input
						required
						autoComplete="off"
						maxLength={100}
						value={name}
						onChange={(e) => {
							setName(e.target.value);
							setEdited(true);
						}}
						className={inputClass}
					/>
				</label>
				<ProfileFieldInputs
					value={fields}
					programmes={catalogue.programmes}
					onChange={(value) => {
						setFields(value);
						setEdited(true);
					}}
				/>
				<button type="submit" disabled={busy} className={`${primaryButtonClass} self-end sm:col-start-2 lg:col-start-4`}>
					{student.profile ? "Save profile" : "Create profile"}
				</button>
			</form>
		</Panel>
	);
}
