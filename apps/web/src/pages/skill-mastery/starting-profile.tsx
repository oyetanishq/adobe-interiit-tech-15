import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ArrowRight, ArrowUpRight, BookOpen, ChevronRight, ClipboardCheck, FolderGit2 } from "lucide-react";
import { CalmDialog } from "@/components/calm";
import { Markdown } from "@/components/learn";
import Illustration from "@/components/fork/illustration";
import { learnApi, type DiagView, type TopicPractice } from "@/lib/learn";
import { shortSkillName, type Catalogue, type Track } from "@/lib/skill-mastery/catalogue";
import { topicIdsFor } from "@/lib/skill-mastery/progress";
import { EXPERIENCE_TYPES, experienceUrl, type Experience, type ExperienceKind, type StartingPoint } from "@/lib/skill-mastery/sources";
import "@/styles/skill-profile.css";

export type SetupStep = "study" | "experience" | "check";
export type SetupRequest = { step: SetupStep; skill?: string };
type UpdateExperience = (edit: (rows: Experience[]) => Experience[]) => void;

const STEPS = [
	{ id: "study", title: "Review your academic history", description: "Start with your coursework and transfer credits.", Icon: BookOpen },
	{ id: "experience", title: "Add your experience", description: "Bring in projects, résumé experience, and previous learning.", Icon: FolderGit2 },
	{ id: "check", title: "Check your proficiency", description: "Try a short check to see what you can already demonstrate.", Icon: ClipboardCheck },
] as const;

export function StartingProfile({ track, starting, experienceCount, onStart }: {
	track: Track; starting?: StartingPoint; experienceCount: number; onStart: (step: SetupStep) => void;
}) {
	const courses = starting?.courses.length ?? 0;
	const hasStudy = courses > 0 || !!starting?.transfers.length;
	return (
		<section className="ms-start" aria-labelledby="ms-start-title">
			<div className="ms-start-hero">
				<div>
					<h2 id="ms-start-title">{experienceCount ? "Build on what you know." : "You’re bringing skills with you."}</h2>
					<p>Bring the things you’ve studied and built into Mastery. A short skill check helps you see where to go next.</p>
					<button className="ms-primary" type="button" onClick={() => onStart(experienceCount ? "check" : "study")}>
						{experienceCount ? "Check my skills" : "Build my mastery profile"} <ArrowRight size={17} aria-hidden />
					</button>
				</div>
				<div className="ms-start-art" aria-hidden="true"><img src={`/fork/journey/${track.art}.webp`} alt="" decoding="async" /></div>
			</div>
			<ol className="ms-start-steps">
				{STEPS.map(({ id, title, description, Icon }) => (
					<li key={id}>
						<button type="button" onClick={() => onStart(id)}>
							<span className="ms-start-step-icon"><Icon size={19} aria-hidden /></span>
							<span><strong>{title}</strong><small>{id === "study" && hasStudy
								? [courses > 0 && `${courses} course ${courses === 1 ? "record" : "records"}`, !!starting?.transfers.length && `${starting.transfers.length} transfer ${starting.transfers.length === 1 ? "entry" : "entries"}`].filter(Boolean).join(" · ")
								: id === "experience" && experienceCount ? `${experienceCount} ${experienceCount === 1 ? "entry" : "entries"} saved on this device`
									: description}</small></span>
							<ChevronRight size={16} aria-hidden />
						</button>
					</li>
				))}
			</ol>
		</section>
	);
}

export default function ProfileSetup({ initial, track, catalogue, starting, experience, updateExperience, canCheckGoal, onClose, onRefresh, mapHref }: {
	initial: SetupRequest; track: Track; catalogue: Catalogue; starting: StartingPoint; experience: Experience[];
	updateExperience: UpdateExperience; canCheckGoal: boolean; onClose: () => void; onRefresh: () => void; mapHref: string;
}) {
	const [step, setStep] = useState(initial.step);
	const panel = useRef<HTMLHeadingElement>(null);
	const choose = (next: SetupStep) => {
		setStep(next);
		panel.current?.focus();
	};
	const trackEntries = experience.filter((entry) => entry.track === track.id);
	return (
		<CalmDialog open title="Build your mastery profile" onClose={onClose}>
			<div className="ms-setup">
				<nav className="ms-setup-nav" aria-label="Build profile steps">
					{STEPS.map(({ id, Icon }, i) => <button key={id} type="button" aria-current={step === id ? "step" : undefined} onClick={() => choose(id)}><Icon size={16} aria-hidden />{["Study", "Experience", "Skill check"][i]}</button>)}
				</nav>
				<h3 tabIndex={-1} ref={panel}>{STEPS.find(({ id }) => id === step)?.title}</h3>
				{step === "study" && (
					<>
						<StudyReview starting={starting} />
						<div className="ms-setup-actions"><Link className="ms-overview-link" to="/profile" onClick={onClose}>Open academic record <ArrowUpRight size={14} aria-hidden /></Link>
							<button className="ms-primary" type="button" onClick={() => choose("experience")}>Continue <ArrowRight size={16} aria-hidden /></button>
						</div>
					</>
				)}
				{step === "experience" && (
					<>
						{starting.projects.length > 0 && <details className="ms-imported-projects"><summary>Outcomes from Opportunities <span>{starting.projects.length}</span></summary>
							<ul>{starting.projects.map((project) => <li key={project.id}><a href={project.url} target="_blank" rel="noreferrer">{project.title} <ArrowUpRight size={12} aria-hidden /></a></li>)}</ul>
						</details>}
						<ExperienceForm track={track} catalogue={catalogue} initialSkill={initial.skill} entries={trackEntries} update={updateExperience} />
						<div className="ms-setup-actions"><button className="ms-overview-link" type="button" onClick={() => choose("study")}>Back to study</button>
							<button className="ms-primary" type="button" onClick={() => choose("check")}>Continue to skill check <ArrowRight size={16} aria-hidden /></button>
						</div>
					</>
				)}
				{step === "check" && (
					<>
						<SkillCheck canCheckGoal={canCheckGoal} track={track} catalogue={catalogue} refresh={onRefresh} />
						<div className="ms-setup-actions"><button className="ms-overview-link" type="button" onClick={() => choose("experience")}>Back to experience</button>
							<Link className="ms-quiet-button" to={mapHref} onClick={onClose}>Open my skill map <ArrowRight size={16} aria-hidden /></Link>
						</div>
					</>
				)}
			</div>
		</CalmDialog>
	);
}

function StudyReview({ starting }: { starting: StartingPoint }) {
	const semesters = [...new Set(starting.courses.map((course) => course.semester))];
	return (
		<div className="ms-study-review">
			<p>Coursework and transfer credits indicate previous study. Your onboarding answers indicate what you’re familiar with.</p>
			{semesters.map((semester, index) => (
				<details key={semester} open={index === 0}>
					<summary>Semester {semester}</summary>
					<ul>{starting.courses.filter((course) => course.semester === semester).map((course) => <li key={course.id}><strong>{course.title}</strong><small>{course.detail}</small></li>)}</ul>
				</details>
			))}
			{!!starting.transfers.length && <details open><summary>Transfer credits</summary><ul>{starting.transfers.map((course) => <li key={course.id}><strong>{course.title}</strong><small>{course.detail}</small></li>)}</ul></details>}
			{!!starting.onboarding.length && <details><summary>Onboarding familiarity</summary><ul>{starting.onboarding.map((item) => <li key={item.id}>{item.title}</li>)}</ul></details>}
			{!semesters.length && !starting.transfers.length && !starting.onboarding.length && <p className="ms-setup-note">You can add study or experience in the next step.</p>}
		</div>
	);
}

function ExperienceForm({ track, catalogue, initialSkill, entries, update }: {
	track: Track; catalogue: Catalogue; initialSkill?: string; entries: Experience[]; update: UpdateExperience;
}) {
	const [kind, setKind] = useState<ExperienceKind>("project");
	const [message, setMessage] = useState<{ error?: boolean; detail: string }>();
	function remove(id: string) {
		try {
			update((rows) => rows.filter((row) => row.id !== id));
			setMessage({ detail: "Entry removed." });
		} catch { setMessage({ error: true, detail: "Your change couldn’t be saved on this device." }); }
	}
	function add(event: FormEvent<HTMLFormElement>) {
		event.preventDefault();
		const form = event.currentTarget;
		const values = new FormData(form);
		const title = String(values.get("title") ?? "").trim();
		const skill = String(values.get("skill") ?? "");
		const raw = String(values.get("url") ?? "").trim();
		const url = raw ? experienceUrl(raw) : undefined;
		if (!title || !catalogue.byId.has(skill) || (raw && !url)) {
			setMessage({ error: true, detail: raw && !url ? "Enter a web link beginning with https:// or http://." : "Enter a title and choose a skill." });
			return;
		}
		try {
			update((rows) => [...rows, { id: crypto.randomUUID(), track: track.id, skill, kind, title, url }]);
			form.reset();
			setKind("project");
			setMessage({ detail: "Experience saved on this device." });
		} catch { setMessage({ error: true, detail: "Your experience couldn’t be saved on this device." }); }
	}
	return (
		<>
			<p className="ms-setup-note">Choose the skill this relates to. Entries are saved on this device.</p>
			<form className="ms-experience-form" onSubmit={add}>
				<label>Type<select value={kind} onChange={(event) => setKind(event.target.value as ExperienceKind)}>
					{Object.entries(EXPERIENCE_TYPES).map(([id, title]) => <option key={id} value={id}>{title}</option>)}
				</select></label>
				<label>Related skill<select name="skill" defaultValue={initialSkill ?? ""} required><option value="" disabled>Choose a skill</option>
					{catalogue.domains.map((domain) => <optgroup key={domain} label={domain}>{catalogue.byDomain.get(domain)?.map((skill) => <option key={skill.id} value={skill.id}>{shortSkillName(skill)}</option>)}</optgroup>)}
				</select></label>
				<label className="ms-experience-wide">Title<input name="title" placeholder={kind === "project" ? "e.g. A website you built" : "What did you study or do?"} maxLength={120} required /></label>
				<label className="ms-experience-wide">Link <span>(optional)</span><input name="url" type="url" placeholder="https://" maxLength={1000} /></label>
				<button className="ms-quiet-button" type="submit">Save experience</button>
			</form>
			{message && <p className="ms-setup-note" role={message.error ? "alert" : "status"}>{message.detail}</p>}
			{!!entries.length && <ul className="ms-local-evidence">
				{entries.map((entry) => {
					const skill = catalogue.byId.get(entry.skill);
					return <li key={entry.id}><div><strong>{entry.title}</strong><small>{EXPERIENCE_TYPES[entry.kind]}{skill && ` · ${shortSkillName(skill)}`}</small></div><button type="button" className="ms-overview-link" aria-label={`Remove ${entry.title}`} onClick={() => remove(entry.id)}>Remove</button></li>;
				})}
			</ul>}
		</>
	);
}

function SkillCheck({ canCheckGoal, track, catalogue, refresh }: { canCheckGoal: boolean; track: Track; catalogue: Catalogue; refresh: () => void }) {
	const [view, setView] = useState<DiagView>();
	const [answer, setAnswer] = useState("");
	const [gradedView, setGradedView] = useState<DiagView>();
	const [showTopics, setShowTopics] = useState(!canCheckGoal);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(false);
	const start = useRef(0);
	const question = view?.progress.finished ? null : view?.question;
	const feedback = gradedView?.graded;

	function show(next: DiagView) {
		setView(next);
		setGradedView(undefined);
		setAnswer("");
		start.current = performance.now();
	}

	async function run(action: () => Promise<DiagView>, answerSubmitted = false) {
		if (busy) return;
		setBusy(true);
		setError(false);
		try {
			const next = await action();
			if (next.progress.finished || !next.question) refresh();
			if (answerSubmitted && next.graded) setGradedView(next);
			else show(next);
		} catch { setError(true); } finally { setBusy(false); }
	}

	return (
		<div className="ms-check">
			{canCheckGoal && !view && <div className="ms-check-intro"><Illustration name="practice" size={50} /><div><strong>Adaptive goal check</strong><p>Your answers guide the questions FORK asks next.</p></div>
				<button className="ms-primary" disabled={busy} type="button" onClick={() => void run(learnApi.diagStart)}>{busy ? "Loading…" : "Start check"}</button>
			</div>}
			{question && (
				<form className="ms-check-question" onSubmit={(event) => {
					event.preventDefault();
					if (answer && !gradedView) void run(() => learnApi.diagAnswer(question.id, answer, Math.round(performance.now() - start.current)), true);
				}}>
					<p className="ms-setup-note">Question {(view?.progress.asked ?? 0) + 1} · Up to {view?.progress.max}</p>
					<Markdown>{question.statement_md}</Markdown>
					<fieldset disabled={busy || !!gradedView}>
						<legend className="sr-only">Choose one answer</legend>
						{question.options.map((option) => <label key={option.id}><input type="radio" name="check-answer" value={option.id} checked={answer === option.id} onChange={() => setAnswer(option.id)} />{option.text}</label>)}
					</fieldset>
					{feedback && <p className="ms-check-feedback" role="status">{feedback.counted === false ? "This answer didn’t count toward your result. " : feedback.correct ? "Correct. " : "Answer recorded. "}{feedback.explanation}</p>}
					{gradedView
						? <button className="ms-primary" type="button" onClick={() => show(gradedView)}>{gradedView.progress.finished || !gradedView.question ? "Finish check" : "Next question"} <ArrowRight size={15} aria-hidden /></button>
						: <div className="ms-check-actions"><button className="ms-primary" type="submit" disabled={busy || !answer}>Check answer</button>
							<button type="button" className="ms-overview-link" disabled={busy} onClick={() => void run(() => learnApi.diagAnswer(question.id, "not_sure", Math.round(performance.now() - start.current)), true)}>I’m not sure yet</button></div>}
				</form>
			)}
			{view && !question && <p className="ms-setup-note" role="status">{view.progress.asked > 0 ? "Your goal check results are available in your evidence." : "There are no questions for this goal check at the moment."}</p>}
			{error && <p className="ms-setup-note" role="alert">The goal check couldn’t load. Try again or choose a topic quiz.</p>}
			{!question && (showTopics
				? <TopicChecks catalogue={catalogue} track={track} />
				: <button className="ms-overview-link" type="button" onClick={() => setShowTopics(true)}>Choose a topic quiz <ChevronRight size={14} aria-hidden /></button>)}
		</div>
	);
}

function TopicChecks({ catalogue, track }: { catalogue: Catalogue; track: Track }) {
	const [topics, setTopics] = useState<TopicPractice[]>();
	useEffect(() => {
		let active = true;
		const ids = [...new Set(catalogue.skills.flatMap((skill) => topicIdsFor(track.id, skill.id)))].slice(0, 6);
		Promise.allSettled(ids.map(learnApi.practiceTopic)).then((results) => {
			if (active) setTopics(results.flatMap((result) => result.status === "fulfilled" && result.value.mcq_count > 0 ? [result.value] : []));
		});
		return () => { active = false; };
	}, [catalogue, track.id]);
	if (!topics) return <p className="ms-setup-note" role="status">Looking for available quizzes…</p>;
	if (!topics.length) return <p className="ms-setup-note">There are no topic quizzes here right now. <Link className="ms-overview-link" to="/journey">Open My Journey</Link></p>;
	return <ul className="ms-topic-checks">{topics.map((topic) => (
		<li key={topic.topic_id}><Link to={`/practice/quiz/${encodeURIComponent(topic.topic_id)}?count=${Math.min(5, topic.mcq_count)}&from=mastery&track=${track.id}`}>{topic.name}<ArrowRight size={15} aria-hidden /></Link></li>
	))}</ul>;
}
