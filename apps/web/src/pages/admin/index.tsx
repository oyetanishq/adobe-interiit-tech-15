import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Button, Card, Chip, ErrorNote, Field, Input, Loading, PageHeader } from "@/components/fork/ui";
import ProfileFieldInputs from "@/components/profile-fields";
import { adminApi, type Programme, type ProfileFields, type Student } from "@/lib/api";
import { emptyProfile } from "@/lib/profile";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

const th = "px-5 py-2.5 text-[10px] font-bold uppercase tracking-[0.09em] text-fork-muted";
const td = "px-5 py-3";

/**
 * Admin: list, add and delete students. A student's name opens their profile and academic record.
 * In the FORK look (docs/fork-redesign, Phase 7); the template has no admin screens, so it uses the
 * shared FORK components.
 */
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
		<div className="flex flex-col gap-7 font-fork text-fork-ink">
			<PageHeader eyebrow="Admin" title="Students" sub="A name opens the student's profile and academic record." />

			<Card>
				<h2 className="text-[17px] font-semibold tracking-[-0.02em]">Add a student</h2>
				{/* autoComplete off / new-password, so the browser doesn't fill in the admin's own login */}
				<form
					onSubmit={(e) => {
						e.preventDefault();
						void addStudent();
					}}
					className="mt-4 grid gap-x-4 gap-y-4 sm:grid-cols-2 lg:grid-cols-4"
				>
					<Field label="Name">
						<Input required autoComplete="off" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
					</Field>
					<Field label="Email">
						<Input type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} />
					</Field>
					<Field label="Password" hint="8 characters or more">
						<Input type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
					</Field>
					{profile && <ProfileFieldInputs value={profile} programmes={programmes} onChange={setProfile} />}
					<Button type="submit" disabled={pending || !profile} className="self-end sm:col-start-2 lg:col-start-4">
						{pending ? "Adding…" : "Add student"}
					</Button>
				</form>
			</Card>

			{error && <ErrorNote>{error}</ErrorNote>}

			{students === null ? (
				!error && <Loading />
			) : (
				<Card className="!p-0 overflow-hidden">
					<div className="flex items-baseline justify-between gap-3 border-b border-fork-line px-5 py-4">
						<h2 className="text-[17px] font-semibold tracking-[-0.02em]">All students</h2>
						<span className="text-[12px] text-fork-muted">{students.length}</span>
					</div>
					{students.length === 0 ? (
						<p className="px-5 py-4 text-[13px] text-fork-muted">No students yet. Add one above.</p>
					) : (
						<div className="overflow-x-auto">
							<table className="w-full min-w-[52rem] text-left text-[13px]">
								<thead>
									<tr className="border-b border-fork-line">
										<th className={th}>Roll no.</th>
										<th className={th}>Name</th>
										<th className={th}>Programme</th>
										<th className={`${th} text-center`}>Semester</th>
										<th className={`${th} text-right`}>CGPA</th>
										<th className={th}>Backlogs</th>
										<th className={th} />
									</tr>
								</thead>
								<tbody>
									{students.map((student) => (
										<tr key={student.id} className="border-t border-fork-line first:border-t-0 hover:bg-fork-soft">
											<td className={`${td} font-semibold whitespace-nowrap`}>{student.profile?.roll_no ?? "—"}</td>
											<td className={td}>
												<Link to={`/admin/students/${student.id}`} className="font-semibold underline decoration-fork-line underline-offset-4 hover:decoration-fork-ink">
													{student.name}
												</Link>
												<p className="mt-0.5 text-[11px] text-fork-muted">{student.email}</p>
											</td>
											{student.profile ? (
												<>
													<td className={td}>{student.profile.programme_name}</td>
													<td className={`${td} text-center`}>
														<span className="inline-grid size-6 place-items-center rounded-full border border-fork-line text-[11px] font-semibold">{student.profile.current_semester}</span>
													</td>
													<td className={`${td} text-right font-semibold`}>{student.cgpa?.toFixed(2) ?? "—"}</td>
													<td className={td}>
														<span className="flex flex-wrap gap-1.5">
															{student.active_backlogs > 0 && <Chip tone="alert">{student.active_backlogs} active</Chip>}
															{student.total_backlogs > student.active_backlogs && <Chip>{student.total_backlogs - student.active_backlogs} cleared</Chip>}
															{student.total_backlogs === 0 && <span className="text-fork-muted">None</span>}
														</span>
													</td>
												</>
											) : (
												<td colSpan={4} className={td}>
													<Chip>No profile yet</Chip>
												</td>
											)}
											<td className={`${td} text-right`}>
												<button
													type="button"
													onClick={() => void deleteStudent(student)}
													className="cursor-pointer rounded-full border border-[color:light-dark(#f0d3cc,#3e2b27)] px-3 py-1 text-[11px] font-semibold text-[color:light-dark(#a4442f,#e07a63)] hover:bg-[color:light-dark(#fbeee9,#251e1b)] focus-visible:outline-2 focus-visible:outline-fork-deep"
												>
													Delete
												</button>
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					)}
				</Card>
			)}
		</div>
	);
}
