/**
 * Semester Planning's tabs for the term being planned:
 *
 * - Semester courses: the compulsory courses, with credits, L-T-P, class times and the topics they teach.
 * - Open electives / Departmental electives: one card per elective slot (OE-2, DE-2; Flexi core sits with the
 *   departmental ones), with what is registered or planned for it. A slot not yet registered opens the ranking
 *   pop-up (ranking.tsx) to put every course on offer in order; the top of the saved ranking shows on the card.
 * - Overloads: the student's active backlogs, which they may take again this semester. One can be added only while
 *   planning is open, when it runs this term, and when it keeps the semester within the institute's credit limit.
 *   Each shows the API's precheck (api/eligibility.py): met, not met or unknown per rule. With no overload rule on
 *   file the CGPA and term rules stay unknown, so the precheck never passes; permission is a separate step.
 * - Minors & double majors: shown only between semester 4 and 5, when they are applied for (api/pathways.py). Each
 *   one's rule, CGPA 8.0 or higher, checked against the record (unknown where it can't say yet), and its goal fit as
 *   a percentage, from the courses it was worked out from.
 *
 * Every rule and limit carries where it comes from (verified, assumed, placeholder), from the seed files' own notes.
 * No search or filters. While planning is closed everything is read-only.
 */
import { Check, Plus } from "lucide-react";
import { formatDate } from "@/lib/dashboard";
import {
	clashText,
	fitPercent,
	hoursLabel,
	meetingTimes,
	provenanceLabel,
	provenanceNote,
	type AcadsView,
	type Backlog,
	type ClassSession,
	type CourseStudy,
	type CourseTopic,
	type ElectiveSlot,
	type Pathway,
	type PlanCheck,
	type Provenance,
	type RuleCheck,
	type TermCourse,
} from "@/lib/acads";
import { slotLabel, tabContent, tabCount, visibleTabs, type Tab } from "@/lib/semester/sections";

function Times({ sessions }: { sessions: ClassSession[] }) {
	return <span>{sessions.length ? meetingTimes(sessions).join(" · ") : "Class times not out yet"}</span>;
}

/** Where a rule comes from, as a tag: its note on hover */
export function Source({ source }: { source: Provenance | null }) {
	if (!source) return null;
	return (
		<span className={source.label === "verified" && source.official_status !== "STALE" ? undefined : "sp-unknown"} title={provenanceNote(source)}>
			{provenanceLabel(source)}
		</span>
	);
}

const VERDICT = { pass: "Met", fail: "Not met", unknown: "Unknown: verify with the office" } as const;
const verdictOf = (pass: boolean | null) => (pass === true ? "pass" : pass === false ? "fail" : "unknown");

/** Each rule met, not met, or unknown (the record or the rules can't say yet) */
function Rules({ rules }: { rules: (RuleCheck & { source?: Provenance | null })[] }) {
	return (
		<ul className="sp-rule-list">
			{rules.map((rule) => {
				const verdict = verdictOf(rule.pass);
				return (
					<li key={rule.label} className={`is-${verdict}`}>
						<span>
							{rule.label}
							<small>{rule.detail}</small>
						</span>
						<b>{VERDICT[verdict]}</b>
					</li>
				);
			})}
		</ul>
	);
}

function Topics({ topics }: { topics: CourseTopic[] }) {
	if (!topics.length) return null;
	const goal = topics.filter((topic) => topic.in_goal).length;
	return (
		<details>
			<summary>
				{topics.length} {topics.length === 1 ? "topic" : "topics"}
				{goal ? ` · ${goal} for your goal` : ""}
			</summary>
			<ul className="sp-topic-list">
				{topics.map((topic) => (
					<li key={topic.topic_id} className={topic.in_goal ? "in-goal" : undefined}>
						{topic.name}
						<small>{topic.skill}</small>
					</li>
				))}
			</ul>
		</details>
	);
}

function CourseCard({ course }: { course: TermCourse }) {
	return (
		<article className="sp-card">
			<div className="sp-card-main">
				<small>
					<b>{course.course_id}</b> · {course.credits} credits{course.ltp ? ` · L-T-P ${course.ltp}` : ""} · {course.kind}
				</small>
				<h3>{course.name}</h3>
				<div className="sp-tags">
					<span>{course.department}</span>
					<Times sessions={course.sessions} />
					{course.source === "registered" && <span>Registered</span>}
					{course.guidance && (
						<span className="sp-goal" title={`${course.guidance.why}. Matched from the course name: check the syllabus.`}>
							For {course.guidance.goal}
						</span>
					)}
				</div>
				{course.study && <Study study={course.study} />}
				<Topics topics={course.topics} />
			</div>
		</article>
	);
}

/** The course's modules, before and after the mid-sem: the roadmap studies the term's courses side by side, each due
 * the day before its half's exams (docs/roadmap/semester-and-roadmap.md) */
function Study({ study }: { study: CourseStudy }) {
	const halves = (["before", "after"] as const).filter((half) => study[half].modules > 0);
	if (!halves.length) return null;
	return (
		<ul className="sp-topic-list" aria-label="Study in your roadmap">
			{halves.map((half) => {
				const h = study[half];
				return (
					<li key={half}>
						{half === "before" ? "Before the mid-sem" : "After the mid-sem"}: {h.done} of {h.modules} {h.modules === 1 ? "module" : "modules"} done
						<small>
							{hoursLabel(h.minutes)} · by {formatDate(h.due, { day: "numeric", month: "short" })}
						</small>
					</li>
				);
			})}
		</ul>
	);
}

function SlotCard({ slot, editable, onRank }: { slot: ElectiveSlot; editable: boolean; onRank: (slot: ElectiveSlot) => void }) {
	const rankable = slot.source !== "registered" && slot.options.length > 0;
	const names = new Map(slot.options.map((option) => [option.course_id, option.name]));
	const ranking = slot.preference?.filter((id) => names.has(id)) ?? [];
	return (
		<article className="sp-card sp-slot">
			<div className="sp-slot-badge" aria-hidden>
				{slotLabel(slot)}
			</div>
			<div className="sp-card-main">
				<small>
					<b>{slot.slot_id}</b> · {slot.credits} credits · {slot.type}
				</small>
				<h3>{slot.name}</h3>
				<div className="sp-tags">
					{slot.chosen ? (
						<span className="sp-chosen">
							<Check size={12} aria-hidden /> {slot.source === "registered" ? "Registered" : "Planned"}: {slot.chosen.name}
						</span>
					) : (
						<span>Not chosen yet</span>
					)}
					<span>
						{slot.options.length} {slot.options.length === 1 ? "course" : "courses"} on offer
					</span>
					<Times sessions={slot.sessions} />
				</div>
				{ranking.length > 0 && (
					<ol className="sp-rank-summary" aria-label="Your ranking">
						{ranking.slice(0, 3).map((id, index) => (
							<li key={id}>
								<b>{index + 1}</b> {names.get(id)}
							</li>
						))}
						{ranking.length > 3 && <li className="sp-rank-more">+{ranking.length - 3} more</li>}
					</ol>
				)}
			</div>
			{rankable && (
				<div className="sp-card-tools">
					<button type="button" className={editable && !ranking.length ? "sp-primary" : undefined} onClick={() => onRank(slot)}>
						{!editable ? (ranking.length ? "View ranking" : "See courses") : ranking.length ? "Edit ranking" : "Rank courses"}
					</button>
					<span className="sp-note">{ranking.length ? "Ranking saved" : editable ? `Rank all ${slot.options.length}` : "Ranking opens with planning"}</span>
				</div>
			)}
		</article>
	);
}

function Electives({
	slots,
	registered,
	kind,
	editable,
	onRank,
}: {
	slots: ElectiveSlot[];
	registered: TermCourse[];
	kind: "open" | "department";
	editable: boolean;
	onRank: (slot: ElectiveSlot) => void;
}) {
	if (!slots.length && !registered.length) return <p className="sp-empty-note">No {kind === "open" ? "open" : "departmental"} electives in this semester.</p>;
	return (
		<>
			{slots.map((slot) => (
				<SlotCard key={slot.slot_id} slot={slot} editable={editable} onRank={onRank} />
			))}
			{registered.map((course) => (
				<CourseCard key={course.course_id} course={course} />
			))}
		</>
	);
}

const PRECHECK = { PASS: "Precheck passed", FAIL: "Precheck: not possible", UNKNOWN: "Precheck: unknown" } as const;

function Overloads({
	view,
	backlogs,
	added,
	editable,
	load,
	check,
	toggle,
}: {
	view: AcadsView;
	backlogs: Backlog[];
	added: string[];
	editable: boolean;
	load: { total: number; max: number | null };
	check?: PlanCheck;
	toggle: (code: string) => void;
}) {
	if (!backlogs.length) return <p className="sp-empty-note">No overloads: you have no active backlogs.</p>;
	const together = new Map(check?.overloads.items.map((item) => [item.course_id, item]));
	return (
		<>
			<p className="sp-note">
				An active backlog can be taken again this semester as an overload, within the credit limit. Kibo only prechecks it: the academic office gives permission.
			</p>
			<div className="sp-tags">
				<span title={view.credit_limit.provenance.note}>Credit limit: {view.credit_limit.max ?? "none on file"}</span>
				<Source source={view.credit_limit.provenance} />
				<span className="sp-unknown" title={view.provenance.overload.note}>
					Overload rule: {provenanceLabel(view.provenance.overload).toLowerCase()}
				</span>
			</div>
			{backlogs.map((course) => {
				const on = added.includes(course.course_id);
				const precheck = (on && together.get(course.course_id)) || course.precheck;
				const after = load.total + (on ? 0 : course.credits);
				const tooMany = !on && load.max !== null && after > load.max;
				const blocked = course.in_term
					? "Already in this semester"
					: !course.offered
						? `Runs in ${course.semester && course.semester % 2 ? "odd" : "even"} semesters only`
						: tooMany
							? `Would take you to ${after} credits, over the ${load.max}-credit limit`
							: !editable
								? "You can add it while planning is open"
								: null;
				return (
					<article key={course.course_id} className={`sp-card${on ? " is-added" : ""}`}>
						<div className="sp-card-main">
							<small>
								<b>{course.course_id}</b> · {course.credits} credits{course.ltp ? ` · L-T-P ${course.ltp}` : ""}
								{course.semester ? ` · from Semester ${course.semester}` : ""}
							</small>
							<h3>{course.name}</h3>
							<div className="sp-tags">
								<span className="sp-clash">Active backlog</span>
								<span>{course.offered ? "Runs this term" : "Not offered this term"}</span>
								<Times sessions={course.sessions} />
								{course.offered &&
									course.clash.pairs.map((pair) => (
										<span key={pair.courses.join()} className="sp-clash" title={clashText(pair)}>
											Clashes with {pair.courses.find((id) => id !== course.course_id)}: {pair.minutes} min a week
										</span>
									))}
								{course.offered && !course.clash.pairs.length && course.clash.status === "UNKNOWN" && <span className="sp-unknown">Clashes unknown: class times not out</span>}
								<span className={precheck.status === "PASS" ? "sp-chosen" : precheck.status === "FAIL" ? "sp-clash" : "sp-unknown"}>{PRECHECK[precheck.status]}</span>
							</div>
							{!on && load.max !== null && course.offered && !course.in_term && (
								<p className="sp-note">
									Adds {course.credits} credits: {after} of {load.max}.
								</p>
							)}
							<details>
								<summary>Overload precheck{on && together.has(course.course_id) ? " with everything you added" : ""}</summary>
								<Rules rules={precheck.checks} />
								<p>{precheck.next_step}</p>
								<p>{precheck.permission}</p>
							</details>
							<Topics topics={course.topics} />
						</div>
						<div className="sp-card-tools">
							<button type="button" aria-pressed={on} disabled={!on && !!blocked} onClick={() => toggle(course.course_id)} title={blocked && !on ? blocked : undefined}>
								{on ? <Check size={13} aria-hidden /> : <Plus size={13} aria-hidden />}
								{on ? "Added" : "Add to this semester"}
							</button>
							{blocked && !on && <span className="sp-note">{blocked}</span>}
						</div>
					</article>
				);
			})}
		</>
	);
}

const PATHWAY = { pass: "You meet the rules", fail: "Not eligible yet", unknown: "Unknown: verify with the office" } as const;

/** Where a programme's goal fit comes from: its own courses, or its department's courses in the catalogue */
function fitFrom(m: Pathway): string {
	if (!m.fit_courses.length) return "";
	if (m.fit_basis === "listed") return `Its courses: ${m.fit_courses.map((c) => (c.credits ? `${c.name} (${c.credits})` : c.name)).join(", ")}.`;
	return `Estimated from the ${m.department} courses in the catalogue: ${m.fit_courses.map((c) => c.name).join(", ")}.`;
}

function Minors({ view }: { view: AcadsView }) {
	if (!view.minors.length) return <p className="sp-empty-note">No minors or double majors are on file yet.</p>;
	const closes = view.minors_window.closes;
	return (
		<>
			<p className="sp-note">
				Applications are open{closes ? ` until ${formatDate(closes, { day: "numeric", month: "short", year: "numeric" })}` : ""}, before Semester 5 starts. Each needs a CGPA of 8.0 or
				higher, checked against your record today; unknown means your record can’t say yet, so check it with the academic office. Best goal fit first.
			</p>
			{view.minors.map((m) => (
				<article key={m.id} className="sp-card">
					<div className="sp-card-main">
						<small>
							<b>{m.kind === "minor" ? "Minor" : "Double major"}</b> · {m.department}
							{m.credits ? ` · ${m.credits} credits` : ""}
						</small>
						<h3>{m.name}</h3>
						<div className="sp-tags">
							<span className={m.status === "pass" ? "sp-chosen" : m.status === "fail" ? "sp-clash" : "sp-unknown"}>{PATHWAY[m.status]}</span>
							<span className={m.fit.band === "HIGH" || m.fit.band === "MEDIUM" ? "sp-goal" : m.fit.band === "INSUFFICIENT_DATA" ? "sp-unknown" : undefined} title={m.fit.why}>
								{fitPercent(m.fit)}
							</span>
							<Source source={m.source} />
						</div>
						{m.description && <p className="sp-note">{m.description}</p>}
						<p className="sp-note">
							{m.fit.why} {fitFrom(m)}
						</p>
						<Rules rules={m.rules} />
					</div>
				</article>
			))}
		</>
	);
}

export default function SemesterTabs({
	view,
	tab,
	changeTab,
	added,
	editable,
	load,
	check,
	toggleOverload,
	onRank,
}: {
	view: AcadsView;
	tab: Tab;
	changeTab: (tab: Tab) => void;
	added: string[];
	editable: boolean;
	load: { total: number; max: number | null };
	check?: PlanCheck;
	toggleOverload: (code: string) => void;
	onRank: (slot: ElectiveSlot) => void;
}) {
	const content = tabContent(view);
	const credits = content.courses.reduce((sum, course) => sum + course.credits, 0);
	return (
		<section className="sp-semester" aria-label="This semester">
			<div className="sp-tabs" role="tablist" aria-label="Semester sections">
				{visibleTabs(view).map(([key, label]) => (
					<button key={key} type="button" role="tab" id={`sp-tab-${key}`} aria-selected={tab === key} aria-pressed={tab === key} aria-controls="sp-tab-panel" onClick={() => changeTab(key)}>
						{label}
						<span className="sp-tab-count">{tabCount(view, key)}</span>
					</button>
				))}
			</div>
			<div className="sp-tab-panel" role="tabpanel" id="sp-tab-panel" aria-labelledby={`sp-tab-${tab}`}>
				{tab === "courses" ? (
					content.courses.length ? (
						<>
							<p className="sp-note">
								{content.courses.length} compulsory {content.courses.length === 1 ? "course" : "courses"} · {credits} credits
							</p>
							{content.courses.map((course) => (
								<CourseCard key={course.course_id} course={course} />
							))}
						</>
					) : (
						<p className="sp-empty-note">No compulsory courses are listed for this semester yet.</p>
					)
				) : tab === "overloads" ? (
					<Overloads view={view} backlogs={content.overloads} added={added} editable={editable} load={load} check={check} toggle={toggleOverload} />
				) : tab === "minors" ? (
					<Minors view={view} />
				) : (
					<Electives slots={content[tab].slots} registered={content[tab].registered} kind={tab} editable={editable} onRank={onRank} />
				)}
			</div>
		</section>
	);
}
