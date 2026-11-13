import { useEffect, useState } from "react";
import { adminApi, type Student } from "@/lib/api";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

/** Admin: list, add and delete student accounts. */
export default function AdminStudents() {
	const [students, setStudents] = useState<Student[] | null>(null); // null while loading
	const [error, setError] = useState<string | null>(null);

	const [name, setName] = useState("");
	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");
	const [pending, setPending] = useState(false);

	useEffect(() => {
		adminApi.listStudents().then(setStudents, (err: unknown) => setError(message(err, "Could not load students")));
	}, []);

	const addStudent = async () => {
		setPending(true);
		setError(null);
		try {
			const student = await adminApi.createStudent({ name, email, password });
			setStudents((list) => [student, ...(list ?? [])]);
			setName("");
			setEmail("");
			setPassword("");
		} catch (err) {
			setError(message(err, "Could not add the student"));
		} finally {
			setPending(false);
		}
	};

	const deleteStudent = async (student: Student) => {
		if (!window.confirm(`Delete ${student.name} (${student.email})? They will be logged out.`)) return;
		setError(null);
		try {
			await adminApi.deleteStudent(student.id);
			setStudents((list) => (list ?? []).filter((s) => s.id !== student.id));
		} catch (err) {
			setError(message(err, "Could not delete the student"));
		}
	};

	return (
		<section className="p-6 flex flex-col gap-6">
			<h1 className="text-2xl font-bold">Students</h1>

			{/* autoComplete off / new-password, so the browser doesn't fill in the admin's own login */}
			<form
				onSubmit={(e) => {
					e.preventDefault();
					void addStudent();
				}}
				className="flex flex-wrap items-end gap-3 rounded-lg border p-4"
			>
				<label className="flex flex-col gap-1 text-sm">
					Name
					<input required autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} className="rounded border px-3 py-2" />
				</label>
				<label className="flex flex-col gap-1 text-sm">
					Email
					<input type="email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded border px-3 py-2" />
				</label>
				<label className="flex flex-col gap-1 text-sm">
					Password (at least 8 characters)
					<input
						type="password"
						required
						minLength={8}
						autoComplete="new-password"
						value={password}
						onChange={(e) => setPassword(e.target.value)}
						className="rounded border px-3 py-2"
					/>
				</label>
				<button type="submit" disabled={pending} className="rounded bg-gray-900 px-4 py-2 text-white disabled:opacity-50 cursor-pointer">
					{pending ? "Adding…" : "Add student"}
				</button>
			</form>

			{error && <p className="text-sm text-red-600">{error}</p>}

			{students === null ? (
				!error && <p className="text-sm text-gray-500">Loading…</p>
			) : students.length === 0 ? (
				<p className="text-sm text-gray-500">No students yet. Add one above.</p>
			) : (
				<table className="w-full text-left text-sm">
					<thead className="text-gray-500">
						<tr>
							<th className="py-2 font-medium">Name</th>
							<th className="py-2 font-medium">Email</th>
							<th className="py-2" />
						</tr>
					</thead>
					<tbody>
						{students.map((student) => (
							<tr key={student.id} className="border-t">
								<td className="py-2">{student.name}</td>
								<td className="py-2">{student.email}</td>
								<td className="py-2 text-right">
									<button type="button" onClick={() => void deleteStudent(student)} className="rounded border px-3 py-1 text-red-700 hover:bg-red-50 cursor-pointer">
										Delete
									</button>
								</td>
							</tr>
						))}
					</tbody>
				</table>
			)}
		</section>
	);
}
