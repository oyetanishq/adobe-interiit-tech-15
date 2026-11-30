import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ArrowRight, Award, BookOpen, ChevronDown, GitFork, Grid2X2, History, LayoutDashboard, List, Map as MapIcon, Waypoints } from "lucide-react";
import type { Plan } from "@/components/journey-map/plan";
import { useOpportunityState } from "@/lib/opportunities/decisions";
import { hasLockedSemester, useSemesterStore } from "@/lib/semester/storage";
import { connectedIds, loadCatalogue, shortSkillName, TRACKS, type Catalogue, type Skill, type Track } from "@/lib/skill-mastery/catalogue";
import { capabilityDomains, domainTone } from "@/lib/skill-mastery/domains";
import { layoutSkills } from "@/lib/skill-mastery/graph";
import { STATUS_TONE } from "@/lib/skill-mastery/presentation";
import { achievementsFor, buildProgress, progressFor, STATUS_LABEL, type EvidenceMode, type ProgressBySkill, type SkillStatus } from "@/lib/skill-mastery/progress";
import { semesterView } from "@/lib/skill-mastery/snapshots";
import { buildStartingPoint, type StartingPoint } from "@/lib/skill-mastery/sources";
import { useMasterySources, useStartingRecords } from "@/lib/skill-mastery/use-sources";
import { useAuthStore } from "@/store/auth";
import Achievements from "./achievements";
import { DomainProgress } from "./domains";
import SkillInspector from "./inspector";
import SkillMap from "./map";
import Overview from "./overview";
import { MasteryLabel, MasteryRing } from "./skill-visual";
import SkillSearch from "./search";
import ProfileSetup, { type SetupRequest } from "./starting-profile";
import "@/styles/skill-mastery.css";

const ROUTE = "/skill-mastery";

function trackForGoal(goal?: string | null) {
	if (!goal) return;
	if (/^sde(?:_|$)/i.test(goal)) return "sde";
	if (/^(?:aiml|ai_ml|machine_learning|ml|ai)(?:_|$)/i.test(goal)) return "aiml";
}

type CatalogueResult = { track: string; data?: Catalogue; error?: boolean };
export default function SkillMastery() {
	const userId = useAuthStore((state) => state.user?.id);
	return <Workspace key={userId} userId={userId} />;
}

function Workspace({ userId }: { userId?: number }) {
	const [params, setParams] = useSearchParams();
	const requestedEvidence = params.get("evidence");
	const evidenceMode: EvidenceMode = requestedEvidence === "example" || requestedEvidence === "empty" ? requestedEvidence : "account";
	const requestedTab = params.get("tab");
	const tab = requestedTab === "map" || requestedTab === "achievements" ? requestedTab : "overview";
	const [result, setResult] = useState<CatalogueResult>();
	const [attempt, setAttempt] = useState(0);
	const [profileSetup, setProfileSetup] = useState<SetupRequest>();
	const context = useMasterySources(evidenceMode === "account");
	const { mastery, profile, setup, plan, pending } = context;
	const goalTrack = trackForGoal(setup?.settings.goal_variant_id ?? mastery?.goal.variant_id);
	const preferredTrack = params.get("track") ?? (evidenceMode === "account" ? goalTrack : undefined);
	const track = TRACKS.find(({ id }) => preferredTrack === id) ?? TRACKS[0];
	const records = useStartingRecords(userId);
	const [opportunities] = useOpportunityState(userId ?? 0);
	const semesterPlans = useSemesterStore(userId ?? 0).stored;
	const semesterAward = evidenceMode === "account" && hasLockedSemester(semesterPlans);

	useEffect(() => {
		let cancelled = false;
		loadCatalogue(track).then(
			(data) => { if (!cancelled) setResult({ track: track.id, data }); },
			() => { if (!cancelled) setResult({ track: track.id, error: true }); },
		);
		return () => { cancelled = true; };
	}, [track, attempt]);

	const activeResult = result?.track === track.id ? result : undefined;
	const catalogue = activeResult?.data;
	const starting = useMemo(() => catalogue && evidenceMode === "account"
		? buildStartingPoint(catalogue, track.id, profile, setup, records.credits, records.experience, opportunities.decisions) : undefined,
	[catalogue, evidenceMode, track.id, profile, setup, records.credits, records.experience, opportunities.decisions]);
	const progress = useMemo(() => catalogue && buildProgress(catalogue, track.id, evidenceMode, mastery, starting?.bySkill),
		[catalogue, track.id, evidenceMode, mastery, starting]);
	const achievements = useMemo(() => {
		if (!catalogue || !progress) return [];
		const items = achievementsFor(catalogue, track.id, progress, evidenceMode === "example");
		if (semesterAward) items.push({ id: "semester-plan", title: "The Realistic Planner", archetype: "Strategist", art: "plan",
			criterion: "Review and lock a semester plan.", current: 1, target: 1, earned: true, semester: undefined });
		return items;
	}, [catalogue, track.id, progress, evidenceMode, semesterAward]);
	const recordKey = evidenceMode === "account" && catalogue && mastery && userId !== undefined ? `fork:mastery-milestones:${userId}:${track.id}` : undefined;
	const ready = evidenceMode !== "account" || !pending;
	const canCheckGoal = !!setup?.settings.goal_variant_id && track.id === goalTrack;
	const semester = profile?.profile?.current_semester ?? setup?.programme?.current_semester;

	useEffect(() => {
		if (!recordKey) return;
		try {
			if (localStorage.getItem(recordKey) !== null) return;
			const ids = achievements.filter(({ earned }) => earned).map(({ id }) => id).sort();
			localStorage.setItem(recordKey, JSON.stringify({ ids, seen: {} }));
		} catch { /* Collection still works when storage is unavailable. */ }
	}, [recordKey, achievements]);

	function queryWith(patch: Record<string, string | null>) {
		const next = new URLSearchParams(params);
		for (const [key, value] of Object.entries(patch)) {
			if (value === null) next.delete(key);
			else next.set(key, value);
		}
		return next;
	}

	function href(patch: Record<string, string | null>) {
		const values = queryWith(patch);
		return values.size > 0 ? `${ROUTE}?${values}` : ROUTE;
	}

	function update(patch: Record<string, string | null>) {
		setParams(queryWith(patch), { replace: true });
	}

	function mapHref(skill?: Skill, term?: string, domain?: string) {
		return href({ tab: "map", skill: skill?.id ?? null, domain: skill?.domain ?? domain ?? null, semester: term ?? null, path: null });
	}

	return (
		<div className="fork-container ms-container">
			<div className="fork-page ms-page">
				<header className="ms-page-title"><h1>Mastery</h1><p>See what you’ve learned, what you can do, and what’s ahead.</p></header>
				<div className="ms-navigation">
					<nav aria-label="Mastery sections">
						<Link to={href({ tab: null })} replace aria-current={tab === "overview" ? "page" : undefined}><LayoutDashboard size={16} aria-hidden /> Overview</Link>
						<Link to={href({ tab: "map" })} replace aria-current={tab === "map" ? "page" : undefined}><Waypoints size={17} aria-hidden /> Skill map</Link>
						<Link to={href({ tab: "achievements" })} replace aria-current={tab === "achievements" ? "page" : undefined}><Award size={17} aria-hidden /> Achievements</Link>
					</nav>
				</div>
				{evidenceMode === "example" && <p className="ms-evidence-banner" role="status">Example learner. These results are illustrative.</p>}
				{evidenceMode === "account" && context.evidenceFailed && <p className="ms-evidence-banner" role="status">Assessment evidence couldn’t load. <button type="button" onClick={context.refresh}>Try again</button></p>}
				{activeResult?.error && (
					<div className="ms-message" role="alert">
						<p>Couldn’t load this skill catalogue.</p>
						<button type="button" onClick={() => { setResult(undefined); setAttempt((value) => value + 1); }}>Try again</button>
					</div>
				)}
				{!activeResult && <p className="ms-message" role="status">Loading {track.label} skills…</p>}
				{catalogue && !ready && <p className="ms-message" role="status">Checking your study and assessment records…</p>}
				{catalogue && progress && ready && tab === "overview" && (
					<Overview
						key={`${track.id}:${evidenceMode}`}
						track={track}
						catalogue={catalogue}
						progress={progress}
						mode={evidenceMode}
						mastery={evidenceMode === "account" ? mastery : undefined}
						profile={evidenceMode === "account" ? profile : undefined}
						setup={evidenceMode === "account" ? setup : undefined}
						plan={evidenceMode === "account" ? plan : undefined}
						starting={starting}
						experienceCount={evidenceMode === "account" ? records.experience.filter((item) => item.track === track.id).length + (starting?.projects.length ?? 0) : 0}
						showSetup={(step) => {
							setProfileSetup({ step });
							if (evidenceMode !== "account") update({ evidence: null });
						}}
						mapHref={mapHref}
					/>
				)}
				{catalogue && progress && ready && tab === "map" && <Explore key={track.id} catalogue={catalogue} track={track} progress={progress} mode={evidenceMode}
					starting={starting} currentSemester={evidenceMode === "account" ? semester : undefined} plan={evidenceMode === "account" ? plan : undefined} params={params} update={update}
					addExperience={(skill) => setProfileSetup({ step: "experience", skill: skill.id })} />}
				{catalogue && progress && ready && tab === "achievements" && <Achievements key={`${track.id}:${evidenceMode}:${!!mastery}`} achievements={achievements} mapHref={mapHref()}
					recordKey={recordKey} />}
				{profileSetup && catalogue && starting && <ProfileSetup initial={profileSetup} track={track} catalogue={catalogue} starting={starting}
					experience={records.experience} updateExperience={records.update} canCheckGoal={canCheckGoal} onClose={() => setProfileSetup(undefined)}
					onRefresh={context.refresh} mapHref={mapHref()} />}
			</div>
		</div>
	);
}

function Explore({ catalogue, track, progress, mode, starting, currentSemester, plan, params, update, addExperience }: {
	catalogue: Catalogue;
	track: Track;
	progress: ProgressBySkill;
	mode: EvidenceMode;
	starting?: StartingPoint;
	currentSemester?: number;
	plan?: Plan;
	params: URLSearchParams;
	update: (patch: Record<string, string | null>) => void;
	addExperience: (skill: Skill) => void;
}) {
	const defaultSkill = catalogue.byId.get(track.defaultSkill) ?? catalogue.skills[0];
	const requestedSkill = catalogue.byId.get(params.get("skill") ?? "");
	const domain = catalogue.domains.find((name) => name === params.get("domain")) ?? requestedSkill?.domain ?? defaultSkill.domain;
	const local = useMemo(() => catalogue.byDomain.get(domain) ?? [], [catalogue, domain]);
	const skill = requestedSkill?.domain === domain ? requestedSkill : domain === defaultSkill.domain ? defaultSkill : local[0];
	const path = params.get("path") === "1";
	const list = params.get("view") === "list";
	const related = useMemo(() => connectedIds(catalogue, skill.id), [catalogue, skill.id]);
	const visible = useMemo(() => path ? catalogue.skills.filter((entry) => related.has(entry.id)) : local, [catalogue, local, path, related]);
	const layout = useMemo(() => layoutSkills(visible, catalogue.edges), [visible, catalogue.edges]);
	const inspector = useRef<HTMLElement>(null);
	const snapshot = semesterView({ catalogue, track: track.id, mode, progress, starting, current: currentSemester, plan, requested: params.get("semester") });
	const { selected, present } = snapshot;
	const past = mode === "account" && selected.kind === "past" && selected.semester !== undefined ? selected.semester : undefined;
	const hints = past === undefined ? starting?.byDomain : new Map([...starting?.byDomain ?? []].map(([name, entries]) =>
		[name, entries.filter((entry) => entry.semester !== undefined && entry.semester <= past)] as const));
	const domains = capabilityDomains(catalogue, snapshot.progress, hints, mode === "example" ? track.id : undefined, selected.semester);
	const domainEvidence = domains.find((item) => item.name === domain)?.sources ?? [];

	useLayoutEffect(() => { if (inspector.current) inspector.current.scrollTop = 0; }, [skill.id]);

	function choose(next: Skill, fromInspector = false) {
		update({ domain: next.domain, skill: next.id });
		if (!fromInspector && window.matchMedia("(max-width: 820px)").matches) {
			const panel = inspector.current;
			panel?.focus({ preventScroll: true });
			panel?.scrollIntoView({ block: "nearest", behavior: "instant" });
		}
	}

	const chooseDomain = (next: string) => update({ domain: next, skill: null, path: null });
	const togglePath = () => update({ path: path ? null : "1" });
	const count = layout.points.size;
	const setSemester = (id: string) => update({ semester: id === present.id ? null : id });
	const returnToPresent = () => setSemester(present.id);
	const statusLegend: SkillStatus[] = mode === "empty" ? ["unknown"] : ["unknown", "self-reported", "studied", "assessed", "demonstrated"];

	return (
		<section className="ms-explore" aria-label="Explore skills">
			<div className="ms-explore-tools">
				<label className="ms-mobile-domain">
					<span>Domain</span>
					<span className="ms-select">
						<select aria-label="Skill domain" value={domain} onChange={(event) => chooseDomain(event.target.value)}>
							{catalogue.domains.map((entry) => <option value={entry} key={entry}>{entry}</option>)}
						</select>
						<ChevronDown size={14} aria-hidden />
					</span>
				</label>
				<SkillSearch skills={catalogue.skills} onSelect={(next) => choose(next)} />
			</div>
			<div className="ms-grid">
				<aside className="ms-domains" aria-label="Skill domains">
					<h2><Grid2X2 size={15} aria-hidden /> Domains</h2>
					<ul>
						{domains.map((item) => (
							<li key={item.name}>
								<button type="button" aria-pressed={item.name === domain} style={item.style} onClick={() => chooseDomain(item.name)}>
									<DomainProgress item={item} compact />
								</button>
							</li>
						))}
					</ul>
				</aside>
				<section className="ms-stage" aria-labelledby="ms-stage-title" style={domainTone(catalogue, domain)}>
					<header className="ms-stage-head">
						<div>
							<h2 id="ms-stage-title">{path ? "Connected path" : domain}</h2>
							<div className="ms-stage-meta">
								<span>{count} {count === 1 ? "skill" : "skills"}</span>
								{path && <button type="button" onClick={togglePath}>Back to {domain}</button>}
							</div>
						</div>
						<div className="ms-view-switch" role="group" aria-label="Skill map display">
							<button type="button" aria-pressed={!list} onClick={() => update({ view: null })}><MapIcon size={15} aria-hidden /> Map</button>
							<button type="button" aria-pressed={list} onClick={() => update({ view: "list" })}><List size={15} aria-hidden /> List</button>
						</div>
					</header>
					{snapshot.options.length > 1 && <div className="ms-semester-replay">
						<div className="ms-replay-head"><span><History size={15} aria-hidden /> Skill map by semester</span><small aria-live="polite">{selected.name}</small></div>
						<div className="ms-replay-points" role="group" aria-label="Skill map semester">
							{snapshot.options.map((option) => <button type="button" key={option.id} aria-pressed={selected.id === option.id}
								className={`is-${option.kind}`} onClick={() => setSemester(option.id)}>{option.label}</button>)}
						</div>
					</div>}
					{list
						? <SkillList layers={layout.layers} domain={path ? undefined : domain} active={skill.id} progress={snapshot.progress} onSelect={(next) => choose(next)} />
						: <>
							<SkillMap layout={layout} active={skill.id} progress={snapshot.progress} related={related} path={path} onSelect={(next) => choose(next)} />
							<div className="ms-map-legend">
								{mode === "example" ? <>
									<span className="ms-legend-state ms-tone-unassessed"><b /> Unassessed</span>
									<span className="ms-legend-state ms-tone-learning"><b /> Developing</span>
									<span className="ms-legend-state ms-tone-proficient"><b /> Proficient</span>
									<span className="ms-legend-state ms-tone-mastered"><b /> Mastered</span>
								</> : statusLegend.map((status) => <span key={status} className={`ms-legend-state ms-tone-${STATUS_TONE[status]}`}><b /> {STATUS_LABEL[status]}</span>)}
								{selected.kind === "target" && <span className="ms-legend-state ms-tone-target"><b /> Planned target</span>}
								{path && <><span><i aria-hidden="true" /> Required</span><span><i className="is-advisory" aria-hidden="true" /> Advisory</span></>}
							</div>
						</>}
					{domainEvidence.length > 0 && <details className="ms-domain-evidence">
						<summary>Domain evidence <span>{domainEvidence.length}</span></summary>
						<ul>{domainEvidence.map((source) => <li key={source.id}>{source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <strong>{source.title}</strong>}<small>{source.detail}</small></li>)}</ul>
					</details>}
				</section>
				<aside className="ms-inspector" ref={inspector} tabIndex={-1} aria-labelledby="ms-inspector-title" style={domainTone(catalogue, skill.domain)}>
					<SkillInspector key={skill.id} catalogue={catalogue} skill={skill} progress={snapshot.progress} mode={mode} path={path}
						snapshot={selected.kind === "present" ? undefined : selected.label} onPresent={returnToPresent}
						onExperience={mode === "account" ? () => addExperience(skill) : undefined} onPath={togglePath} onSelect={(next) => choose(next, true)} />
				</aside>
			</div>
		</section>
	);
}

function SkillList({ layers, domain, active, progress, onSelect }: {
	layers: Skill[][];
	domain?: string;
	active: string;
	progress: ProgressBySkill;
	onSelect: (skill: Skill) => void;
}) {
	return (
		<div className="ms-skill-list">
			{layers.map((layer, index) => (
				<div key={index} className="ms-skill-layer">
					<h3><GitFork size={14} aria-hidden /> {index === 0 ? "Entry points" : `Step ${index + 1}`}</h3>
					<ul>
						{layer.map((skill) => (
							<li key={skill.id}>
								<button type="button" aria-pressed={active === skill.id} onClick={() => onSelect(skill)}>
									<MasteryRing skill={skill} progress={progressFor(progress, skill.id)} small />
									<div>
										<strong>{shortSkillName(skill)}</strong>
										<span>Level {skill.level}{!domain && ` · ${skill.domain}`}{skill.resources.length > 0 && <><BookOpen size={12} aria-hidden /> {skill.resources.length}</>}</span>
									</div>
									<MasteryLabel progress={progressFor(progress, skill.id)} />
									<ArrowRight size={15} aria-hidden />
								</button>
							</li>
						))}
					</ul>
				</div>
			))}
		</div>
	);
}
