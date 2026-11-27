import { useEffect, useState } from "react";
import { Link } from "react-router";
import ProfileFieldInputs from "@/components/profile-fields";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { adminApi, type Programme, type ProfileFields, type Student } from "@/lib/api";
import { emptyProfile } from "@/lib/profile";
import { dangerButtonClass, inputClass, labelClass, linkClass, primaryButtonClass, STOP, stopClass, thClass } from "@/lib/styles";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

/** Admin: list, add and delete students. A student's name opens their profile and academic record. */
export default function AdminStudents() {
	const [students, setStudents] = useState<Student[] | null>(null); // null while loading
	const [programmes, setProgrammes] = useState<Programme[]>([]);
	const [error, setError] = useState<string | null>(null);

	const [name, setName] = useState("");
	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");
	const [profile, setProfile] = useState<ProfileFields | null>(null); // null until the programmes have loaded
	const [pending, setPending] = useState(false);

	useEffect(() => {
		adminApi.listStudents().then(setStudents, (err: unknown) => setError(message(err, "Could not load students")));
		adminApi.catalogue().then(
			(catalogue) => {
				setProgrammes(catalogue.programmes);
				setProfile(emptyProfile(catalogue.programmes));
			},
			(err: unknown) => setError(message(err, "Could not load the programmes")),
		);
	}, []);

	const addStudent = async () => {
		if (!profile) return;
		setPending(true);
		setError(null);
		try {
			await adminApi.createStudent({ name, email, password, ...profile });
			setName("");
			setEmail("");
			setPassword("");
			setProfile({ ...profile, roll_no: "" }); // the next student is usually from the same batch
			setStudents(await adminApi.listStudents());
		} catch (err) {
			setError(message(err, "Could not add the student"));
		} finally {
			setPending(false);
		}
	};

	const deleteStudent = async (student: Student) => {
		if (!window.confirm(`Delete ${student.name} (${student.email})? Their profile and course record go too, and they will be logged out.`)) return;
		setError(null);
		try {
			await adminApi.deleteStudent(student.id);
			setStudents((list) => (list ?? []).filter((s) => s.id !== student.id));
		} catch (err) {
			setError(message(err, "Could not delete the student"));
		}
	};

	return (
		<>
			<PageHeader eyebrow="Admin" title="Students" intro="A name opens the student's profile and academic record." />

			<Panel title="Add a student">
				{/* autoComplete off / new-password, so the browser doesn't fill in the admin's own login */}
				<form
					onSubmit={(e) => {
						e.preventDefault();
						void addStudent();
					}}
					className="grid gap-x-4 gap-y-4 sm:grid-cols-2 lg:grid-cols-4"
				>
					<label className={labelClass}>
						Name
						<input required autoComplete="off" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
					</label>
					<label className={labelClass}>
						Email
						<input type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
					</label>
					<label className={labelClass}>
						<span className="flex items-baseline justify-between gap-3">
							Password
							<span className="font-normal normal-case tracking-normal text-map-muted">8 characters or more</span>
						</span>
						<input type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
					</label>
					{profile && <ProfileFieldInputs value={profile} programmes={programmes} onChange={setProfile} />}
					<button type="submit" disabled={pending || !profile} className={`${primaryButtonClass} self-end sm:col-start-2 lg:col-start-4`}>
						{pending ? "Adding…" : "Add student"}
					</button>
				</form>
			</Panel>

			{error && <ErrorNote>{error}</ErrorNote>}

			{students === null ? (
				!error && <Loading />
			) : (
				<Panel flush title="All students" aside={<span className="text-xs text-map-muted">{students.length}</span>}>
					{students.length === 0 ? (
						<p className="p-4 text-xs text-map-muted">No students yet. Add one above.</p>
					) : (
						<div className="overflow-x-auto">
							<table className="w-full min-w-[52rem] text-left text-xs">
								<thead>
									<tr className="border-b-2 border-map-ink/15">
										<th className={thClass}>Roll no.</th>
										<th className={thClass}>Name</th>
										<th className={thClass}>Programme</th>
										<th className={`${thClass} text-center`}>Semester</th>
										<th className={`${thClass} text-right`}>CPI</th>
										<th className={thClass}>Backlogs</th>
										<th className={thClass} />
									</tr>
								</thead>
								<tbody>
									{students.map((student) => (
										<tr key={student.id} className="border-t-2 border-dashed border-map-ink/15 first:border-t-0 hover:bg-map-could/30">
											<td className="px-4 py-2.5 font-bold whitespace-nowrap">{student.profile?.roll_no ?? "—"}</td>
											<td className="px-4 py-2.5">
												<Link to={`/admin/students/${student.id}`} className={linkClass}>
													{student.name}
												</Link>
												<p className="mt-0.5 text-[11px] text-map-muted">{student.email}</p>
											</td>
											{student.profile ? (
												<>
													<td className="px-4 py-2.5">{student.profile.programme_name}</td>
													<td className="px-4 py-2.5">
														<span className={`${stopClass} ${STOP.plain} mx-auto`}>{student.profile.current_semester}</span>
													</td>
													<td className="px-4 py-2.5 text-right text-sm font-bold">{student.cpi?.toFixed(2) ?? "—"}</td>
													<td className="px-4 py-2.5">
														<span className="flex flex-wrap gap-1.5">
															{student.active_backlogs > 0 && <Chip tone="alert">{student.active_backlogs} active</Chip>}
															{student.total_backlogs > student.active_backlogs && <Chip tone="plain">{student.total_backlogs - student.active_backlogs} cleared</Chip>}
															{student.total_backlogs === 0 && <span className="text-map-muted">None</span>}
														</span>
													</td>
												</>
											) : (
												<td colSpan={4} className="px-4 py-2.5">
													<Chip tone="upcoming">No profile yet</Chip>
												</td>
											)}
											<td className="px-4 py-2.5 text-right">
												<button type="button" onClick={() => void deleteStudent(student)} className={dangerButtonClass}>
													Delete
												</button>
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					)}
				</Panel>
			)}
		</>
	);
}
