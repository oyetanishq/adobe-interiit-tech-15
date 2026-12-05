/**
 * Course reviews on the Transcript page (pages/transcript, routes/reviews.py): a button beside each passed
 * course's status opens the review form. A review is a 1-5 rating, the independent study hours a week, why they took it, the
 * attendance policy and how quizzes were run, and an optional tip. It counts at once in the course's details on
 * Semester Planning (pages/semester/course-details.tsx), shown without the student's name.
 *
 * The form is laid out like the Profile's other dialogs (Exams and breaks): rows of a label with its hint and the
 * control, the same stepper, and choices as chips in the same colours.
 */
import { useState, type ReactNode } from "react";
import { Star } from "lucide-react";
import { CalmButton, CalmDialog } from "@/components/calm";
import { reviewsApi, type MyReviews, type Reason, type Review, type ReviewableCourse } from "@/lib/reviews";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);
const BLANK: Review = { rating: 0, hours: 4, reasons: [], attendance: "relaxed", quizzes: "announced", comment: "" };
const MAX_HOURS = 40;

function Chips<T extends string>({ label, options, picked, onPick }: { label: string; options: Record<T, string>; picked: (k: T) => boolean; onPick: (k: T) => void }) {
	return (
		<div className="review-chips" role="group" aria-label={label}>
			{(Object.keys(options) as T[]).map((k) => (
				<button key={k} type="button" aria-pressed={picked(k)} onClick={() => onPick(k)}>
					{options[k]}
				</button>
			))}
		</div>
	);
}

function Row({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
	return (
		<div className="review-row">
			<span>
				<strong>{title}</strong>
				<small>{hint}</small>
			</span>
			{children}
		</div>
	);
}

export default function ReviewDialog({ course, options, onClose, onDone }: { course: ReviewableCourse; options: MyReviews["options"]; onClose: () => void; onDone: (text: string) => void }) {
	const [r, setR] = useState<Review>(course.review ?? BLANK);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string>();
	const set = (patch: Partial<Review>) => setR((v) => ({ ...v, ...patch }));
	const hours = (h: number) => set({ hours: Math.max(0, Math.min(MAX_HOURS, Math.round(h) || 0)) });
	const ready = r.rating > 0 && !busy;

	async function run(action: () => Promise<unknown>, done: string, fallback: string) {
		setBusy(true);
		setError(undefined);
		try {
			await action();
			onDone(done);
		} catch (err) {
			setError(message(err, fallback));
			setBusy(false);
		}
	}

	return (
		<CalmDialog open onClose={onClose} title={course.review ? "Edit your review" : "Review this course"}>
			<form
				className="review-form"
				onSubmit={(e) => {
					e.preventDefault();
					if (ready) void run(() => reviewsApi.save(course.course_id, r), "Review saved. Thank you.", "Couldn’t save your review");
				}}
			>
				<p className="cw-muted">
					<b>{course.name}</b> · {course.course_id} · Semester {course.semester} · grade {course.grade}. Your review is shown on Semester Planning to the students choosing it next, without your name.
				</p>
				<div className="review-group">
					<Row title="Rating" hint="How good was the course overall?">
						<span className="review-stars" role="radiogroup" aria-label="Rating out of 5">
							{[1, 2, 3, 4, 5].map((n) => (
								<button key={n} type="button" role="radio" aria-checked={r.rating === n} aria-label={`${n} of 5`} className={n <= r.rating ? "is-on" : undefined} onClick={() => set({ rating: n })}>
									<Star size={20} aria-hidden />
								</button>
							))}
						</span>
					</Row>
					<Row title="Study outside class" hint="Hours a week, on average.">
						<span className="exam-pause-stepper">
							<button type="button" aria-label="One hour less" onClick={() => hours(r.hours - 1)}>
								−
							</button>
							<input type="number" min={0} max={MAX_HOURS} value={r.hours} onChange={(e) => hours(Number(e.target.value))} aria-label="Hours a week" />
							<button type="button" aria-label="One hour more" onClick={() => hours(r.hours + 1)}>
								+
							</button>
							<em>h/wk</em>
						</span>
					</Row>
				</div>
				<div className="review-block">
					<strong>Why you took it</strong>
					<small>Pick any that apply.</small>
					<Chips<Reason>
						label="Why you took it"
						options={options.reasons}
						picked={(k) => r.reasons.includes(k)}
						onPick={(k) => set({ reasons: r.reasons.includes(k) ? r.reasons.filter((x) => x !== k) : [...r.reasons, k] })}
					/>
				</div>
				<div className="review-block">
					<strong>Attendance policy</strong>
					<Chips label="Attendance policy" options={options.attendance} picked={(k) => r.attendance === k} onPick={(attendance) => set({ attendance })} />
				</div>
				<div className="review-block">
					<strong>Quizzes</strong>
					<Chips label="Quizzes" options={options.quizzes} picked={(k) => r.quizzes === k} onPick={(quizzes) => set({ quizzes })} />
				</div>
				<label className="review-block" htmlFor="review-comment">
					<strong>A tip for the next students</strong>
					<small>Optional. What helped, what to watch out for. {600 - r.comment.length} characters left.</small>
					<textarea id="review-comment" rows={3} maxLength={600} value={r.comment} onChange={(e) => set({ comment: e.target.value })} />
				</label>
				{error && (
					<p className="cw-muted" role="alert">
						{error}
					</p>
				)}
				<div className="cw-actions">
					<CalmButton type="submit" arrow={false} disabled={!ready}>
						{busy ? "Saving…" : course.review ? "Save changes" : "Save review"}
					</CalmButton>
					{course.review && (
						<CalmButton kind="text" disabled={busy} onClick={() => void run(() => reviewsApi.remove(course.course_id), "Review deleted.", "Couldn’t delete your review")}>
							Delete review
						</CalmButton>
					)}
				</div>
			</form>
		</CalmDialog>
	);
}
