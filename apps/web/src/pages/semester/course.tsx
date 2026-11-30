import { useState, type CSSProperties } from "react";
import { Link } from "react-router";
import { ArrowLeft, CalendarClock } from "lucide-react";
import { meetingTimes } from "@/lib/acads";
import { EXAMPLE_EVIDENCE } from "@/lib/semester/example";
import { courseFit, type Course, type Draft, type Term } from "@/lib/semester/model";

function extent(value: number): CSSProperties {
	return { "--extent": `${value}%` } as CSSProperties;
}

function Distribution({ labels, counts, vertical = false }: { labels: string[]; counts: number[]; vertical?: boolean }) {
	const total = counts.reduce((sum, count) => sum + count, 0);
	const peak = Math.max(...counts);
	const ceiling = Math.ceil(peak / total * 10) * 10;
	return (
		<div className={`sp-plot ${vertical ? "sp-columns" : "sp-strips"}`}>
			<ol>{counts.map((count, index) => {
				const percent = count / total * 100;
				return <li key={labels[index]} className={count === peak ? "peak" : undefined} title={`${count} of ${total} students`} style={extent(percent / ceiling * 100)}>
					<span className="bin">{labels[index]}</span><i aria-hidden /><strong>{Math.round(percent)}%</strong>
				</li>;
			})}</ol>
			<div className="sp-plot-scale" aria-hidden><span>0%</span><span>{ceiling / 2}%</span><span>{ceiling}%</span></div>
		</div>
	);
}

export default function CourseDetails({ course, term, draft, goal, exploreHref, courseHref, preview, togglePreview, shortlist, editable }: {
	course: Course; term: Term; draft: Draft; goal?: string; exploreHref: string; courseHref: (code: string) => string;
	preview: boolean; togglePreview: () => void; shortlist: () => void; editable: boolean;
}) {
	const [query, setQuery] = useState("");
	const sample = term.example ? EXAMPLE_EVIDENCE[course.code] : undefined;
	const hours = ["Under 3", "3–5", "5–8", "Over 8"];
	const workload = sample && hours[sample[0].indexOf(Math.max(...sample[0]))];
	const fit = courseFit(course, term);
	const saved = draft.shortlist.includes(course.code);
	const reviews = term.example ? [
		"Starting the project early helped me keep up with the weekly assignments.",
		`I found the practice with ${course.skills[0].toLowerCase()} useful. Allow extra time in the final week.`,
	] : [];
	const visible = reviews.filter((review) => review.toLowerCase().includes(query.trim().toLowerCase()));
	const unlocks = term.courses.filter((next) => next.prerequisite === course.code);
	const related = term.courses.filter((next) => next.code !== course.code && (
		term.example ? next.interests?.some((interest) => course.interests?.includes(interest)) : next.skills.some((skill) => course.skills.includes(skill))
	)).slice(0, 3);
	const unavailable = <p className="sp-note">No previous-offering data is available for this course.</p>;
	const slotNames = term.groups.filter((group) => !group.optional && group.options.has(course.code)).map((group) => group.name);
	return (
		<>
			<Link to={exploreHref} className="sp-text-link"><ArrowLeft size={15} aria-hidden /> Elective explorer</Link>
			<header className="sp-course-head">
				<div className="sp-course-id"><b>{course.code}</b> {course.kind} · {course.credits} credits</div>
				<div className="sp-title-row"><h1>{course.name}</h1>
					<button type="button" className="sp-primary" aria-pressed={saved} disabled={!editable} onClick={shortlist}>{saved ? "Remove from shortlist" : "+ Shortlist"}</button>
				</div>
				<div className="sp-course-foot"><strong>{meetingTimes(course.sessions).join(" · ") || "Not timetabled"}</strong>
					<span className={fit.clash ? "sp-clash" : undefined}>{fit.text}</span>
					{course.sessions.length > 0 && <button type="button" aria-controls="sp-timetable" aria-pressed={preview} onClick={togglePreview}>
						<CalendarClock size={14} aria-hidden /> {preview ? "End timetable preview" : "Preview timetable"}
					</button>}
				</div>
			</header>
			<div className="sp-dossier">
				<section><h2>At a glance</h2><p>{course.description || "A course description is not available in the catalogue."}</p>
					<dl className="sp-facts">
						<div><dt>Academic session</dt><dd>{term.label}</dd></div>
						<div><dt>Instructor</dt><dd>To be announced</dd></div>
						<div><dt>{term.example ? "Assessment" : "Lecture / tutorial / practical"}</dt><dd>{term.example ? "Assignments, project and exam" : course.ltp || "Details unavailable"}</dd></div>
						<div><dt>Prerequisites</dt><dd>{course.prerequisite ? `Requires ${course.prerequisite}` : term.example ? "Met" : "Check with your department"}</dd></div>
					</dl>
					{course.skills.length > 0 && <div className="sp-skill"><strong>{course.skills.join(", ")}</strong>
						<span>{course.goalFit > 0 && goal ? `Supports ${goal}` : "Exploratory skill"}</span></div>}
					{slotNames.length > 0 && !term.example && <p className="sp-note">Offered for {slotNames.join(", ")}</p>}
					{course.placeholder && <p className="sp-note">Provisional catalogue information</p>}
				</section>
				<section><h2>Why students took it</h2>{sample ? <><p className="sp-note">120 sample respondents · multiple answers allowed</p>
					<div className="sp-motives">{sample[2].map((count, index) => {
						const label = ["Personal interest", "Career relevance", "Requirement"][index];
						const percent = count / 120 * 100;
						return <div key={label}><span>{label}</span><i style={extent(percent)} aria-hidden /><b>{Math.round(percent)}%</b></div>;
					})}</div></> : unavailable}</section>
				<section><h2>Performance</h2>{sample ? <><p className="sp-note">Letter grades · 160 sample outcomes</p>
					<Distribution labels={["A+", "A", "B+", "B", "C", "D/F"]} counts={sample[1]} vertical /></> : unavailable}</section>
				<section><h2>Course reviews</h2>{reviews.length ? <>
					<label className="sp-review-search">Filter sample reviews <input type="search" placeholder="e.g. project" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
					<div className="sp-quotes">{visible.map((review) => <blockquote key={review}>“{review}”</blockquote>)}</div>
					<p className="sp-note" aria-live="polite">{visible.length} of {reviews.length} sample reviews</p>
				</> : <p className="sp-note">No reviews are available in this catalogue.</p>}</section>
				<section><h2>Course intensity</h2>{sample ? <><p className="sp-note">Independent study · 80 sample responses</p>
					<div className="sp-reading"><b>{workload} h</b><span>most reported per week</span></div>
					<Distribution labels={hours.map((label) => label + " h")} counts={sample[0]} /></> : unavailable}</section>
				<section><h2>Course pathways</h2><dl className="sp-pathways">
					<dt>Required beforehand</dt>
					<dd>{course.prerequisite ? <Link to={courseHref(course.prerequisite)} className="sp-button">{course.prerequisite}</Link> : term.example ? "No listed prerequisite" : "Check the institute catalogue"}</dd>
					<dt>Courses this unlocks</dt><dd>{unlocks.length ? unlocks.map(({ code }) => <Link key={code} to={courseHref(code)} className="sp-button">{code}</Link>) : "None listed in this catalogue"}</dd>
					<dt>Similar interests</dt><dd>{related.length ? related.map(({ code, name }) => <Link key={code} to={courseHref(code)} className="sp-button">{code} · {name}</Link>) : "None listed"}</dd>
				</dl></section>
			</div>
		</>
	);
}
