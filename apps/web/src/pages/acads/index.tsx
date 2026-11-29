/**
 * Acads: the template's `acads` screen (template/fork-react acads.js: hero, credit card, course and elective cards,
 * pathway rows), on our record and catalogue, in tabs instead of one long page (docs/fork-redesign, Phase 5):
 * Your courses · Electives (This term, All electives) · Minors & double majors. No credit transfer or Semester
 * Planning. Styled by styles/acads.css.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Decision } from "@/components/buddy/chat";
import { CalmObject } from "@/components/calm";
import { acadsApi, meetingTimes, type AcadsView, type ElectiveOption, type ElectiveSlot, type Pathway, type TermCourse } from "@/lib/acads";
import { learnApi, type Proposal } from "@/lib/learn";

type Tab = "courses" | "electives" | "minors";
const TABS: [Tab, string][] = [
	["courses", "Your courses"],
	["electives", "Electives"],
	["minors", "Minors & double majors"],
];

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);
const unique = <T,>(xs: T[]) => [...new Set(xs)];

export default function Acads() {
	const [view, setView] = useState<AcadsView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [params, setParams] = useSearchParams();
	const tab = (TABS.find(([id]) => id === params.get("tab"))?.[0] ?? "courses") as Tab;
	const go = (next: Tab) => setParams(next === "courses" ? {} : { tab: next }, { replace: true });

	const load = useCallback(() => acadsApi.view().then(setView, (err: unknown) => setError(message(err, "Couldn’t load your courses"))), []);
	useEffect(() => {
		void load();
		const changed = () => void load();
		window.addEventListener("plan-changed", changed);
		return () => window.removeEventListener("plan-changed", changed);
	}, [load]);

	return (
		<div className="fork-container">
			<div className="fork-page acads">
				{error && <p className="practice-note" role="alert">{error}</p>}
				{!view && !error && <p className="practice-note">Loading your courses…</p>}
				{view && (
					<>
						<Hero view={view} />
						<nav className="acads-jump" role="tablist" aria-label="Acads">
							{TABS.map(([id, label]) => (
								<button key={id} type="button" role="tab" id={`acads-tab-${id}`} aria-selected={tab === id} aria-controls={`acads-panel-${id}`} className="acads-jump-item" onClick={() => go(id)}>
									{label}
								</button>
							))}
						</nav>
						<section className="acads-panel" role="tabpanel" id={`acads-panel-${tab}`} aria-labelledby={`acads-tab-${tab}`}>
							{tab === "courses" && <Courses view={view} onChoose={() => go("electives")} />}
							{tab === "electives" && <Electives view={view} />}
							{tab === "minors" && <Minors view={view} />}
						</section>
					</>
				)}
			</div>
		</div>
	);
}

/** The template's hero: the term, the programme, and the credit card (credits only: no institute limit on file) */
function Hero({ view }: { view: AcadsView }) {
	const open = view.electives.this_term.filter((s) => !s.chosen).length;
	return (
		<header className="acads-hero">
			<div className="acads-intro">
				<p className="acads-kicker">{view.semester ? `Semester ${view.semester} · ${view.term.season === "even" ? "Even" : "Odd"} term` : "Semester details needed"}</p>
				<h1>Acads</h1>
				<p>See this semester’s courses, choose your electives and check where your credits can take you.</p>
				<div className="acads-profile-line">
					<span>{view.programme.name}</span>
					<Link to="/profile" className="acads-profile-button">
						Academic record
					</Link>
				</div>
			</div>
			<section className="acads-budget" aria-label="Credits this semester">
				<div className="acads-budget-top">
					<span>Credits this semester</span>
					<strong>{view.credits}</strong>
				</div>
				<div className="acads-budget-bottom">
					<span>{view.courses.length} courses</span>
					<b>{open ? `${open} elective${open === 1 ? "" : "s"} to choose` : "Every elective chosen"}</b>
				</div>
			</section>
		</header>
	);
}

// ---------------------------------------------------------------- Your courses

function Courses({ view, onChoose }: { view: AcadsView; onChoose: () => void }) {
	const [topicsOf, setTopicsOf] = useState<TermCourse | null>(null);
	return (
		<>
			<section className="acads-pathways" style={{ marginTop: 0 }}>
				<header className="acads-section-header">
					<div>
						<h2>Your courses this semester</h2>
						<p>
							{view.courses.length} courses · {view.credits} credits. Open a course to see the topics it teaches.
						</p>
					</div>
				</header>
				{view.courses.map((c) => (
					<CourseRow key={c.course_id} c={c} onTopics={() => setTopicsOf(c)} onChoose={onChoose} />
				))}
			</section>
			{topicsOf && (
				<Dialog title={`${topicsOf.name}: topics`} onClose={() => setTopicsOf(null)}>
					<p className="acads-department" style={{ marginBottom: 10 }}>
						What this course teaches, from the course–topic map. Topics that count toward your goal are marked.
					</p>
					<ul className="acads-topic-list">
						{topicsOf.topics.map((t) => (
							<li key={t.topic_id}>
								<span>
									{t.name}
									<br />
									<small>
										{t.skill} · level {t.level}
									</small>
								</span>
								{t.in_goal && <span className="acads-chip is-plan">Counts toward your goal</span>}
							</li>
						))}
					</ul>
				</Dialog>
			)}
		</>
	);
}

/** A course in the Minors tab's row layout: icon, what it is, when it meets, and its status */
function CourseRow({ c, onTopics, onChoose }: { c: TermCourse; onTopics: () => void; onChoose: () => void }) {
	const [, , practical] = c.ltp.split("-").map(Number);
	const lab = c.ltp.startsWith("0-") && practical > 0;
	const skills = unique(c.topics.map((t) => t.skill));
	const times = meetingTimes(c.sessions);
	const status = !c.chosen ? ["Not chosen yet", "is-open"] : c.source === "registered" ? ["Registered", "is-registered"] : c.source === "plan" ? ["In your roadmap", "is-plan"] : [`${c.topics.length} topic${c.topics.length === 1 ? "" : "s"}`, c.topics.length ? "" : "is-muted"];
	return (
		<article className="acads-pathway-row acads-course-row">
			<div className="acads-pathway-icon">
				<CalmObject name={!c.chosen || c.slot_id ? "signpost" : lab ? "flask" : "document"} />
			</div>
			<div>
				<p className="acads-kicker">
					{c.course_id} · {c.kind} · {c.credits} credits
				</p>
				<h3>{c.chosen ? c.name : `${c.name}: not chosen yet`}</h3>
				<p>{skills.length ? `${c.department} · ${skills.join(", ")}` : c.department}</p>
			</div>
			<div className="acads-pathway-requirements">
				<strong>Class times</strong>
				<p>{times.length ? times.join(" · ") : "Not timetabled"}</p>
			</div>
			<div className="acads-pathway-status">
				<span className={`acads-chip ${status[1]}`}>{status[0]}</span>
				{c.chosen ? (
					c.topics.length > 0 && (
						<button type="button" className="acads-link" onClick={onTopics}>
							View topics <span aria-hidden>↗</span>
						</button>
					)
				) : (
					<button type="button" className="acads-link" onClick={onChoose}>
						Choose in Electives <span aria-hidden>↗</span>
					</button>
				)}
			</div>
		</article>
	);
}

// ---------------------------------------------------------------- Electives

function Electives({ view }: { view: AcadsView }) {
	const [sub, setSub] = useState<"term" | "all">("term");
	// the template's filter chips ("All terms · Fits this term"), on the right of the section heading
	const tools = (
		<div className="acads-filter" role="group" aria-label="Which electives">
			<button type="button" className="acads-filter-button" aria-pressed={sub === "term"} onClick={() => setSub("term")}>
				This term
			</button>
			<button type="button" className="acads-filter-button" aria-pressed={sub === "all"} onClick={() => setSub("all")}>
				All electives
			</button>
		</div>
	);
	return sub === "term" ? <ThisTerm view={view} tools={tools} /> : <AllElectives view={view} tools={tools} />;
}

/** This term's elective slots, each with what's chosen and a dropdown: picking shows the roadmap change first */
function ThisTerm({ view, tools }: { view: AcadsView; tools: ReactNode }) {
	const [proposal, setProposal] = useState<{ slot: ElectiveSlot; p: Proposal } | null>(null);
	// whether the open preview was applied: closing it without applying keeps the current plan
	const decided = useRef(false);
	const close = () => {
		if (proposal && !decided.current && proposal.p.status === "pending") void learnApi.decide(proposal.p.id, false).catch(() => undefined);
		setProposal(null);
	};
	const [busy, setBusy] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const pick = async (slot: ElectiveSlot, courseId: string) => {
		if (!courseId || courseId === slot.chosen?.course_id) return;
		setBusy(slot.slot_id);
		setError(null);
		try {
			const p = await acadsApi.choose(slot.slot_id, courseId);
			decided.current = false;
			setProposal({ slot, p });
		} catch (err) {
			setError(message(err, "Couldn’t prepare that change"));
		} finally {
			setBusy(null);
		}
	};
	if (!view.electives.this_term.length) return <p className="acads-empty">No elective slots this semester.</p>;
	return (
		<>
			<Heading title="This term’s electives" tools={tools}>
				Semester {view.semester}. Choosing a course shows how your roadmap changes before anything is saved. A course already registered in your record is fixed.
			</Heading>
			{error && <p className="practice-note" role="alert">{error}</p>}
			<div className="acads-grid">
				{view.electives.this_term.map((slot) => {
					const chosen = slot.options.find((o) => o.course_id === slot.chosen?.course_id);
					return (
						<article key={slot.slot_id} className="acads-course-card acads-elective-card">
							<div className="acads-card-top">
								<span>
									{slot.slot_id} · {slot.type}
								</span>
								<strong className="acads-credits">
									{slot.credits} <small>credits</small>
								</strong>
							</div>
							<div className="acads-score-row">
								<span className={`acads-chip ${slot.source === "registered" ? "is-registered" : slot.source === "plan" ? "is-plan" : "is-open"}`}>{slot.source === "registered" ? "Registered" : slot.source === "plan" ? "In your roadmap" : "Not chosen yet"}</span>
								{chosen && chosen.goal_topics > 0 && <small>{`${chosen.goal_topics} topic${chosen.goal_topics === 1 ? "" : "s"} toward your goal`}</small>}
							</div>
							<h3>{slot.chosen?.name ?? slot.name}</h3>
							<p className="acads-department">{chosen ? chosen.department : `${slot.options.length} course${slot.options.length === 1 ? "" : "s"} to choose from`}</p>
							<dl className="acads-offering">
								<div>
									<dt>Meets</dt>
									<dd>{meetingTimes(slot.sessions).join(" · ") || "Not timetabled"}</dd>
								</div>
								<div>
									<dt>Slot</dt>
									<dd>{slot.name}</dd>
								</div>
							</dl>
							<label className="acads-field">
								Course for this slot
								<select className="acads-select" value={slot.chosen?.course_id ?? ""} disabled={slot.source === "registered" || busy === slot.slot_id || !slot.options.length} onChange={(e) => void pick(slot, e.target.value)}>
									<option value="" disabled>
										{slot.options.length ? "Choose a course…" : "No options in the catalogue yet"}
									</option>
									{slot.options.map((o) => (
										<option key={o.course_id} value={o.course_id}>
											{o.name}
											{o.goal_topics ? ` · ${o.goal_topics} goal topic${o.goal_topics === 1 ? "" : "s"}` : ""}
										</option>
									))}
								</select>
							</label>
						</article>
					);
				})}
			</div>
			{proposal && (
				<Dialog title={`${proposal.slot.name}: change your roadmap?`} onClose={close}>
					<Decision key={proposal.p.id} proposal={proposal.p} applyOnly onDecided={() => (decided.current = true)} />
				</Dialog>
			)}
		</>
	);
}

/** Every elective course, with search and filters */
function AllElectives({ view, tools }: { view: AcadsView; tools: ReactNode }) {
	const [query, setQuery] = useState("");
	const [type, setType] = useState("");
	const [semester, setSemester] = useState("");
	const [notTaken, setNotTaken] = useState(false);
	const all = view.electives.all;
	const types = useMemo(() => unique(all.map((o) => o.type)).sort(), [all]);
	const semesters = useMemo(() => unique(all.flatMap((o) => o.semesters)).sort((a, b) => a - b), [all]);
	const q = query.trim().toLowerCase();
	const shown = all.filter(
		(o) =>
			(!q || `${o.name} ${o.course_id} ${o.department} ${o.topics.map((t) => t.name).join(" ")}`.toLowerCase().includes(q)) &&
			(!type || o.type === type) &&
			(!semester || o.semesters.includes(Number(semester))) &&
			(!notTaken || !o.taken),
	);
	return (
		<>
			<Heading title="All electives" tools={tools}>
				Every elective in your programme’s catalogue. Courses whose topics count toward your goal say how many.
			</Heading>
			<div className="acads-toolbar">
				<input type="search" placeholder="Search by name, code, department or topic" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search electives" />
				<select value={type} onChange={(e) => setType(e.target.value)} aria-label="Elective type">
					<option value="">Every type</option>
					{types.map((t) => (
						<option key={t}>{t}</option>
					))}
				</select>
				<select value={semester} onChange={(e) => setSemester(e.target.value)} aria-label="Semester">
					<option value="">Every semester</option>
					{semesters.map((s) => (
						<option key={s} value={s}>
							Semester {s}
						</option>
					))}
				</select>
				<label className="acads-check">
					<input type="checkbox" checked={notTaken} onChange={(e) => setNotTaken(e.target.checked)} /> Not taken yet
				</label>
				<span className="acads-count" aria-live="polite">
					{shown.length} of {all.length}
				</span>
			</div>
			{shown.length ? (
				<div className="acads-grid">
					{shown.map((o) => (
						<ElectiveCard key={o.course_id} o={o} />
					))}
				</div>
			) : (
				<p className="acads-empty">No electives match. Try another search or clear a filter.</p>
			)}
		</>
	);
}

function ElectiveCard({ o }: { o: ElectiveOption }) {
	const goal = o.topics.filter((t) => t.in_goal);
	return (
		<article className="acads-course-card acads-elective-card">
			<div className="acads-card-top">
				<span>
					{o.course_id} · {o.type}
				</span>
				<strong className="acads-credits">
					{o.credits} <small>credits</small>
				</strong>
			</div>
			<div className="acads-score-row">
				<span className={`acads-chip ${o.goal_topics ? "is-plan" : "is-muted"}`}>{o.goal_topics ? `${o.goal_topics} goal topic${o.goal_topics === 1 ? "" : "s"}` : "No goal topics"}</span>
				<small>{o.taken ? "Taken" : o.chosen_for ? "In your roadmap" : ""}</small>
			</div>
			<h3>{o.name}</h3>
			<p className="acads-department">{o.department}</p>
			{o.description && <p className="acads-objective">{o.description}</p>}
			<dl className="acads-offering">
				<div>
					<dt>Semester</dt>
					<dd>{o.semesters.join(", ")}</dd>
				</div>
				<div>
					<dt>Fills</dt>
					<dd>{unique(o.slots.map((s) => s.name.replace(/\s+\d+$/, ""))).join(", ")}</dd>
				</div>
			</dl>
			{o.topics.length > 0 && (
				<details className="acads-relevance" style={{ marginTop: 10 }}>
					<summary>Topics it teaches</summary>
					<p>{o.topics.map((t) => `${t.name}${t.in_goal ? " (your goal)" : ""}`).join(" · ")}</p>
				</details>
			)}
			{!goal.length && !o.topics.length && <p className="acads-department" style={{ marginTop: 10 }}>No topics mapped yet.</p>}
		</article>
	);
}

// ---------------------------------------------------------------- Minors & double majors

function Minors({ view }: { view: AcadsView }) {
	return (
		<section className="acads-pathways" style={{ marginTop: 0 }}>
			<header className="acads-section-header">
				<div>
					<h2>Minors &amp; double majors</h2>
					<p>Each one’s rules, checked against your record today.</p>
				</div>
			</header>
			{view.minors.length ? view.minors.map((m) => <PathwayRow key={m.id} m={m} />) : <p className="acads-empty">No minors or double majors are on file yet.</p>}
		</section>
	);
}

function PathwayRow({ m }: { m: Pathway }) {
	return (
		<article className="acads-pathway-row acads-minor-row">
			<div className="acads-pathway-icon">
				<CalmObject name={m.kind === "minor" ? "branch" : "map"} />
			</div>
			<div>
				<p className="acads-kicker">{m.kind === "minor" ? "Minor" : "Double major"}</p>
				<h3>{m.name}</h3>
				<p>{m.description}</p>
			</div>
			<div className="acads-pathway-requirements">
				<strong>Rules{m.credits ? ` · ${m.credits} credits` : ""}</strong>
				<ul className="acads-rules">
					{m.rules.map((r) => (
						<li key={r.label} className={r.met ? "" : "is-unmet"}>
							<span>
								{r.label} <small>({r.detail})</small>
							</span>
						</li>
					))}
				</ul>
			</div>
			<div className="acads-pathway-status">
				<span className={`acads-chip ${m.eligible ? "is-eligible" : ""}`}>{m.eligible ? "You meet the rules" : "Not eligible yet"}</span>
				{m.apply_in_semester && <small>{m.window === "open now" ? `Apply this semester` : m.window === "passed" ? `Applications were in semester ${m.apply_in_semester}` : `Apply in semester ${m.apply_in_semester}`}</small>}
			</div>
		</article>
	);
}

// ---------------------------------------------------------------- shared

/** A section's heading with its tools on the right: the template's fork-carousel-heading */
function Heading({ title, tools, children }: { title: string; tools?: ReactNode; children: ReactNode }) {
	return (
		<header className="fork-carousel-heading">
			<div>
				<h2>{title}</h2>
				<p>{children}</p>
			</div>
			{tools && <div className="fork-carousel-tools">{tools}</div>}
		</header>
	);
}

/** The template's acads dialog */
function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
	const ref = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const d = ref.current;
		if (d && !d.open) d.showModal();
	}, []);
	return (
		<dialog ref={ref} className="acads-dialog" aria-label={title} onClose={(e) => e.target === e.currentTarget && onClose()} onClick={(e) => e.target === ref.current && onClose()}>
			<div className="acads-dialog-head">
				<h2>{title}</h2>
				<button type="button" className="acads-close" aria-label="Close" onClick={onClose}>
					×
				</button>
			</div>
			{children}
		</dialog>
	);
}
