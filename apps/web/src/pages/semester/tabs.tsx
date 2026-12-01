/**
 * Semester Planning's tabs for the term being planned:
 *
 * - Semester courses: the compulsory courses, with credits, L-T-P, class times and the topics they teach.
 * - Open electives / Departmental electives: one card per elective slot (OE-2, DE-2; Flexi core sits with the
 *   departmental ones), with what is registered or planned for it. A slot not yet registered opens the ranking
 *   pop-up (ranking.tsx) to put every course on offer in order; the top of the saved ranking shows on the card.
 * - Overloads: the student's active backlogs, which they may take again this semester. One can be added only while
 *   planning is open, when it runs this term, and when it keeps the semester within the institute's credit limit.
 *
 * No search or filters. While planning is closed everything is read-only.
 */
import { Check, Plus } from "lucide-react";
import { meetingTimes, type AcadsView, type Backlog, type ClassSession, type CourseTopic, type ElectiveSlot, type TermCourse } from "@/lib/acads";
import { TABS, clashesWith, slotLabel, tabContent, tabCount, type Tab } from "@/lib/semester/sections";

function Times({ sessions }: { sessions: ClassSession[] }) {
	return <span>{sessions.length ? meetingTimes(sessions).join(" · ") : "Class times not out yet"}</span>;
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
				</div>
				<Topics topics={course.topics} />
			</div>
		</article>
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

function Overloads({
	view,
	backlogs,
	added,
	editable,
	load,
	toggle,
}: {
	view: AcadsView;
	backlogs: Backlog[];
	added: string[];
	editable: boolean;
	load: { total: number; max: number | null };
	toggle: (code: string) => void;
}) {
	if (!backlogs.length) return <p className="sp-empty-note">No overloads: you have no active backlogs.</p>;
	return (
		<>
			<p className="sp-note">An active backlog can be taken again this semester as an overload, within the credit limit.</p>
			{backlogs.map((course) => {
				const on = added.includes(course.course_id);
				const clash = course.offered ? clashesWith(course.sessions, view) : [];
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
								{clash.length > 0 && <span className="sp-clash">Clashes with {clash.join(", ")}</span>}
							</div>
							{!on && load.max !== null && course.offered && !course.in_term && (
								<p className="sp-note">
									Adds {course.credits} credits: {after} of {load.max}.
								</p>
							)}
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

export default function SemesterTabs({
	view,
	tab,
	changeTab,
	added,
	editable,
	load,
	toggleOverload,
	onRank,
}: {
	view: AcadsView;
	tab: Tab;
	changeTab: (tab: Tab) => void;
	added: string[];
	editable: boolean;
	load: { total: number; max: number | null };
	toggleOverload: (code: string) => void;
	onRank: (slot: ElectiveSlot) => void;
}) {
	const content = tabContent(view);
	const credits = content.courses.reduce((sum, course) => sum + course.credits, 0);
	return (
		<section className="sp-semester" aria-label="This semester">
			<div className="sp-tabs" role="tablist" aria-label="Semester sections">
				{TABS.map(([key, label]) => (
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
					<Overloads view={view} backlogs={content.overloads} added={added} editable={editable} load={load} toggle={toggleOverload} />
				) : (
					<Electives slots={content[tab].slots} registered={content[tab].registered} kind={tab} editable={editable} onRank={onRank} />
				)}
			</div>
		</section>
	);
}
