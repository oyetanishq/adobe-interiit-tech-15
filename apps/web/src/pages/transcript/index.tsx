/**
 * Transcript (Academics in the sidebar): the academic record the institute loaded, CGPA, credits and backlogs, then
 * every semester with its courses. It used to sit under the Profile. Read-only for the student; each passed course
 * has a review button beside its status (pages/profile/reviews.tsx), for the students choosing it next. Only an
 * admin corrects the record.
 */
import { useEffect, useState } from "react";
import AcademicRecord from "@/components/academic-record";
import { profileApi, type StudentProfile } from "@/lib/api";
import { useCourseReviews } from "@/pages/profile/use-course-reviews";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

export default function TranscriptPage() {
	const [student, setStudent] = useState<StudentProfile | null>(null);
	const [error, setError] = useState<string | null>(null);
	const { reviews, dialog } = useCourseReviews();

	useEffect(() => {
		profileApi.mine().then(setStudent, (err: unknown) => setError(message(err, "Could not load your transcript")));
	}, []);

	const profile = student?.profile;
	return (
		<div className="fork-container">
			<div className="fork-page fork-profile">
				<div className="view-header">
					<div>
						<div className="eyebrow">
							<span className="dot" />
							Academics
						</div>
						<h1 className="h1">Your transcript.</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							{profile ? `${profile.programme.name} · Semester ${profile.current_semester} · ${profile.roll_no}. ` : ""}
							From the institute. If something is wrong, ask the academic office: only they can correct it.
						</p>
					</div>
				</div>
				{error && (
					<p className="profile-note" role="alert">
						{error}
					</p>
				)}
				{!student && !error && <p className="sub">Loading…</p>}
				{student && (!profile || !student.record) && <p className="sub">No transcript yet. The academic office loads it.</p>}
				{profile && student.record && (
					<div className="profile-record">
						<AcademicRecord profile={profile} record={student.record} reviews={reviews} />
					</div>
				)}
				{dialog}
			</div>
		</div>
	);
}
