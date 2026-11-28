import { useEffect, useState } from "react";
import { Link } from "react-router";
import AcademicRecord from "@/components/academic-record";
import { ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { profileApi, type StudentProfile } from "@/lib/api";
import { buttonClass } from "@/lib/styles";
import { useAuthStore } from "@/store/auth";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

/** Student: your own profile and academic record. Read-only; an admin makes the changes. */
export default function Profile() {
	const [student, setStudent] = useState<StudentProfile | null>(null); // null while loading
	const [error, setError] = useState<string | null>(null);
	const logout = useAuthStore((s) => s.logout);

	useEffect(() => {
		profileApi.mine().then(setStudent, (err: unknown) => setError(message(err, "Could not load your profile")));
	}, []);

	if (error) return <ErrorNote>{error}</ErrorNote>;
	if (!student) return <Loading />;

	const { profile, record } = student;

	return (
		<>
			<PageHeader eyebrow={profile ? `Your profile · ${profile.roll_no}` : "Your profile"} title={student.name}
				intro={student.email}
				actions={
					<>
						<Link to="/sessions" className={buttonClass}>
							Sessions
						</Link>
						<button type="button" onClick={() => void logout()} className={buttonClass}>
							Log out
						</button>
					</>
				}
			/>

			{profile && record ? (
				<>
					<Panel title="About you" aside={<span className="text-[11px] text-map-muted">An admin keeps this up to date</span>}>
						<dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-xs sm:grid-cols-3 lg:grid-cols-5">
							<Fact label="Programme" value={profile.programme.name} />
							<Fact label="Department" value={profile.programme.department_name} />
							<Fact label="Batch" value={profile.admission_year} />
							<Fact label="Semester" value={`${profile.current_semester} of ${profile.programme.semesters}`} />
							<Fact label="Honours" value={profile.honours ? "Yes" : "No"} />
						</dl>
					</Panel>
					<AcademicRecord profile={profile} record={record} />
				</>
			) : (
				<p className="border-2 border-dashed border-map-ink/50 px-4 py-3 text-xs text-map-muted">Your academic profile has not been added yet. Ask an admin to add it.</p>
			)}
		</>
	);
}

function Fact({ label, value }: { label: string; value: string | number }) {
	return (
		<div>
			<dt className="text-[11px] font-bold uppercase tracking-wider text-map-muted">{label}</dt>
			<dd className="mt-1 text-sm font-bold">{value}</dd>
		</div>
	);
}
