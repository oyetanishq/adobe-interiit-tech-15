/**
 * The ranking pop-up's right side: what past students found in the selected course (GET
 * /api/me/acads/courses/{id}/insights, api/course_insights.py). Every figure is worked out from the records and reviews
 * in the database on each request: why students took it, the grades they got, the hours a week they spent, the
 * attendance policy and how quizzes were run, their comments, and the course's pathways. A section with fewer answers
 * than the minimum says how many there are instead of a chart.
 *
 * The charts are single-series bars (shares of one measure), in the page's one blue, each with its value beside it and
 * a tooltip (title) with the count behind it.
 */
import { useEffect, useState } from "react";
import { Star } from "lucide-react";
import { acadsApi, fitLabel, meetingTimes, type CourseInsights, type ElectiveOption, type Share } from "@/lib/acads";

const PREREQ = { passed: "Passed", taking: "Taking now", failed: "Not passed yet", missing: "Not taken" } as const;

/** Fetched once per course while the pop-up is open */
function useInsights(courseId: string) {
	const [cache, setCache] = useState<Record<string, CourseInsights | Error>>({});
	useEffect(() => {
		if (cache[courseId]) return;
		let live = true;
		acadsApi.insights(courseId).then(
			(data) => live && setCache((c) => ({ ...c, [courseId]: data })),
			(err) => live && setCache((c) => ({ ...c, [courseId]: err instanceof Error ? err : new Error("Couldn’t load this course") })),
		);
		return () => {
			live = false;
		};
	}, [courseId, cache]);
	return cache[courseId];
}

const pct = (share: number) => `${Math.round(share * 100)}%`;

/** Horizontal bars: one row per answer, its share as the bar and the number */
function Bars({ rows, label }: { rows: { label: string; share: number; count: number }[]; label: string }) {
	const top = Math.max(...rows.map((r) => r.share), 0.01);
	return (
		<ul className="sp-bars" aria-label={label}>
			{rows.map((r) => (
				<li key={r.label} title={`${r.label}: ${r.count} ${r.count === 1 ? "student" : "students"} (${pct(r.share)})`}>
					<span>{r.label}</span>
					<span className="sp-bar-track" aria-hidden>
						<span className={`sp-bar${r.share === top ? " is-top" : ""}`} style={{ width: `${(r.share / top) * 100}%` }} />
					</span>
					<b>{pct(r.share)}</b>
				</li>
			))}
		</ul>
	);
}

function Few({ n, min, what }: { n: number; min: number; what: string }) {
	return (
		<p className="sp-note">
			{n === 0 ? `No ${what} yet.` : `Only ${n} ${what} so far: shown from ${min} up, so no one student can be singled out.`}
		</p>
	);
}

const top = (rows?: Share[]) => rows?.reduce((a, b) => (b.share > a.share ? b : a));

export default function CourseDetails({ course }: { course: ElectiveOption }) {
	const data = useInsights(course.course_id);
	const [filter, setFilter] = useState("");
	if (!data) return <p className="sp-note" role="status">Loading what past students found…</p>;
	if (data instanceof Error) return <p className="sp-rank-error">{data.message}</p>;
	const { grades, reviews, pathways, min_students: min } = data;
	const prereqMet = pathways.prerequisites.length === 0 ? "None listed" : pathways.prerequisites.every((p) => p.status === "passed") ? "Met" : "Not all met";
	const words = filter.trim().toLowerCase();
	const comments = words ? reviews.comments.filter((c) => c.text.toLowerCase().includes(words)) : reviews.comments;
	const mostGrade = grades.bins.length ? grades.bins.reduce((a, b) => (b.count > a.count ? b : a)) : undefined;
	const gradeTop = Math.max(...grades.bins.map((b) => b.share), 0.01);

	return (
		<div className="sp-details" aria-live="polite">
			<header className="sp-details-head">
				<small>
					{course.course_id} · {course.department}
				</small>
				<h3>{course.name}</h3>
				{course.description && <p>{course.description}</p>}
			</header>

			<section className="sp-card-panel">
				<h4>At a glance</h4>
				<dl className="sp-glance">
					<div>
						<dt>Credits</dt>
						<dd>
							{course.credits}
							{course.ltp ? ` · L-T-P ${course.ltp}` : ""}
						</dd>
					</div>
					<div>
						<dt>Class times</dt>
						<dd>{course.sessions.length ? meetingTimes(course.sessions).join(" · ") : "Not out yet"}</dd>
					</div>
					<div>
						<dt>Goal fit</dt>
						<dd>
							{fitLabel(course.fit)}
							{course.fit.score !== null && ` · ${Math.round(course.fit.score * 100)}%`}
						</dd>
					</div>
					{course.guidance && (
						<div>
							<dt>{course.guidance.goal}</dt>
							<dd>{course.guidance.why} (matched from the course name)</dd>
						</div>
					)}
					<div>
						<dt>Prerequisites</dt>
						<dd>{prereqMet}</dd>
					</div>
					<div>
						<dt>Attendance</dt>
						<dd>{reviews.enough ? `${top(reviews.attendance)?.label} (${pct(top(reviews.attendance)!.share)})` : "Not enough reviews"}</dd>
					</div>
					<div>
						<dt>Quizzes</dt>
						<dd>{reviews.enough ? `${top(reviews.quizzes)?.label} (${pct(top(reviews.quizzes)!.share)})` : "Not enough reviews"}</dd>
					</div>
				</dl>
				<p className="sp-fit-why">{course.fit.why}</p>
			</section>

			<section className="sp-card-panel">
				<h4>Why students took it</h4>
				{reviews.enough && reviews.reasons ? (
					<>
						<p className="sp-note">{reviews.n} reviews · more than one answer allowed</p>
						<Bars rows={reviews.reasons} label="Why students took it" />
					</>
				) : (
					<Few n={reviews.n} min={min} what="reviews" />
				)}
			</section>

			<section className="sp-card-panel">
				<h4>Performance</h4>
				{grades.bins.length ? (
					<>
						<p className="sp-note">
							Letter grades · {grades.n} students · mean {grades.mean_points} points
						</p>
						<ol className="sp-columns" aria-label="Grade distribution">
							{grades.bins.map((b) => (
								<li key={b.grade} title={`${b.grade}: ${b.count} ${b.count === 1 ? "student" : "students"} (${pct(b.share)})`}>
									<b>{pct(b.share)}</b>
									<span className="sp-column-track" aria-hidden>
										<span className={`sp-column${b === mostGrade ? " is-top" : ""}`} style={{ height: `${(b.share / gradeTop) * 100}%` }} />
									</span>
									<span>{b.grade}</span>
								</li>
							))}
						</ol>
					</>
				) : (
					<Few n={grades.n} min={min} what="graded students" />
				)}
			</section>

			<section className="sp-card-panel">
				<h4>Course intensity</h4>
				{reviews.enough && reviews.hours ? (
					<>
						<p className="sp-note">Independent study · {reviews.n} reviews</p>
						<p className="sp-hero-number">
							<strong>{reviews.hours.most}</strong> most reported a week
						</p>
						<Bars rows={reviews.hours.bins} label="Hours a week" />
					</>
				) : (
					<Few n={reviews.n} min={min} what="reviews" />
				)}
			</section>

			{reviews.enough && reviews.attendance && reviews.quizzes && (
				<section className="sp-card-panel">
					<h4>Attendance and quizzes</h4>
					<p className="sp-note">What {reviews.n} reviewers said</p>
					<Bars rows={reviews.attendance} label="Attendance policy" />
					<Bars rows={reviews.quizzes} label="Quizzes" />
				</section>
			)}

			<section className="sp-card-panel">
				<div className="sp-row">
					<h4>Course reviews</h4>
					{reviews.rating && (
						<span className="sp-rating" title={`Mean of ${reviews.n} ratings`}>
							<Star size={14} aria-hidden /> {reviews.rating.mean.toFixed(1)} / 5
						</span>
					)}
				</div>
				{reviews.comments.length ? (
					<>
						<label className="sp-review-filter">
							<span>Filter reviews</span>
							<input type="search" value={filter} placeholder="e.g. project" onChange={(e) => setFilter(e.target.value)} />
						</label>
						<ul className="sp-comments">
							{comments.map((c, i) => (
								<li key={i}>
									<q>{c.text}</q>
									<small>
										{"★".repeat(c.rating)}
										{"☆".repeat(5 - c.rating)} · {c.hours} h a week
									</small>
								</li>
							))}
						</ul>
						<p className="sp-note">
							{comments.length} of {reviews.comments_total ?? reviews.comments.length} comments
							{(reviews.comments_total ?? 0) > reviews.comments.length ? ` (the latest ${reviews.comments.length} are here)` : ""}
						</p>
					</>
				) : (
					<p className="sp-note">No written reviews yet.</p>
				)}
			</section>

			<section className="sp-card-panel">
				<h4>Course pathways</h4>
				<dl className="sp-pathways">
					<dt>Required beforehand</dt>
					<dd>
						{pathways.prerequisites.length
							? pathways.prerequisites.map((p) => (
									<span key={p.course_id} className={p.status === "passed" ? "sp-chosen" : "sp-unknown"}>
										{p.course_id} · {p.name} · {PREREQ[p.status]}
									</span>
								))
							: "No listed prerequisite"}
					</dd>
					<dt>Courses this unlocks</dt>
					<dd>{pathways.unlocks.length ? pathways.unlocks.map((u) => <span key={u.course_id}>{u.course_id} · {u.name}</span>) : "None listed in this catalogue"}</dd>
					<dt>Similar topics</dt>
					<dd>
						{pathways.similar.length
							? pathways.similar.map((s) => (
									<span key={s.course_id} title={`${s.shared_topics} topics in common`}>
										{s.course_id} · {s.name}
									</span>
								))
							: "No course on offer teaches the same topics"}
					</dd>
				</dl>
				{pathways.source && <p className="sp-note">Prerequisites: {pathways.source.split(":")[0]}, from the course names.</p>}
			</section>
		</div>
	);
}
