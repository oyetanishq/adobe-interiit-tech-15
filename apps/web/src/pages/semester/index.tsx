/**
 * Semester Planning (it replaced the Acads page), after the template's pages/semester. It opens only inside a term's
 * registration window from the academic calendar (api/planning_window.py), before that semester begins, so the
 * student can choose electives and overloads. Outside the window the page stays, read-only, and says when it opens.
 *
 * The left side is the template's planner sidebar (timetable.tsx). The right side is the template's banner, then the
 * semester's tabs (tabs.tsx): its courses, open and departmental elective slots, overloads (backlogs taken again,
 * within the credit limit) and minors. The draft is checked by the API (POST /planning/check) for clashes and overload
 * prechecks, three-valued: unknown while a rule or a class time is missing. The elective explorer, course pages and preference ranking are not ported yet. Drafts (shortlist, hidden classes) are
 * kept on this device (lib/semester/storage.ts). Styled by styles/semester.css.
 */
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { ArrowRight, CalendarClock } from "lucide-react";
import { acadsApi, type PlanCheck, type PlanningView, type Workload } from "@/lib/acads";
import { profileApi, type StudentProfile } from "@/lib/api";
import { learnApi } from "@/lib/learn";
import { dateLabel } from "@/lib/opportunity-view";
import { academicTerms } from "@/lib/semester/academic";
import { firstChoice, makeDraft, timetableCourses, toggleCourse, toggleOverload, type Course, type Draft, type Term } from "@/lib/semester/model";
import { visibleTabs, type Tab } from "@/lib/semester/sections";
import { draftId, useSemesterStore } from "@/lib/semester/storage";
import { toast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";
import RankingDialog from "./ranking";
import SemesterTabs from "./tabs";
import PlannerSidebar from "./timetable";
import "@/styles/semester.css";

const ROOT = "/semester";
type Account = { planning?: PlanningView; profile?: StudentProfile; goal?: string; error?: string };

function useAccount() {
	const [account, setAccount] = useState<Account>();
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		let active = true;
		Promise.allSettled([acadsApi.planning(), profileApi.mine(), learnApi.onboarding()]).then(([planning, profile, setup]) => {
			if (!active) return;
			const goal = setup.status === "fulfilled" ? setup.value.goals.find(({ variant_id }) => variant_id === setup.value.settings.goal_variant_id)?.name : undefined;
			setAccount({
				planning: planning.status === "fulfilled" ? planning.value : undefined,
				profile: profile.status === "fulfilled" ? profile.value : undefined,
				goal,
				error: planning.status === "rejected" ? (planning.reason instanceof Error ? planning.reason.message : "Couldn’t load your semester") : undefined,
			});
		});
		return () => {
			active = false;
		};
	}, [attempt]);
	return { account, retry: () => setAttempt((value) => value + 1) };
}

export default function SemesterPlanning() {
	const user = useAuthStore((state) => state.user);
	return user ? <Workspace key={user.id} userId={user.id} name={user.name.split(" ")[0]} /> : null;
}

function Workspace({ userId, name }: { userId: number; name: string }) {
	const [params] = useSearchParams();
	const termParam = params.get("term");
	const { account, retry } = useAccount();

	useEffect(() => {
		window.scrollTo({ top: 0, behavior: "instant" });
	}, [termParam]);

	if (!account)
		return (
			<p className="sp-loading" role="status">
				Loading your semester…
			</p>
		);
	const planning = account.planning;
	if (!planning)
		return (
			<div className="sp-shell sp-shell-blank">
				<section className="sp-term-record">
					<header>
						<small>Semester Planning</small>
						<h1>Your semester isn’t ready yet</h1>
					</header>
					<p>{account.error ?? "Your academic record is needed to plan a semester."}</p>
					<div className="sp-actions">
						<button type="button" onClick={retry}>
							Try again
						</button>
					</div>
				</section>
			</div>
		);

	return <Planner userId={userId} name={name} account={account} planning={planning} retry={retry} />;
}

/** The draft's course sections (each with the elective slot it's taken in) for the API's clash check */
function draftSections(view: PlanningView["view"], term: Term, draft: Draft, overloads: Course[]) {
	const slotOf = new Map<string, string | null>(view.courses.map((course) => [course.course_id, course.slot_id]));
	for (const group of term.groups) {
		const first = firstChoice(group, draft);
		if (first && group.options.has(first) && group.id !== "overload") slotOf.set(first, group.id);
	}
	const { controls } = timetableCourses({ ...term, pinned: [...term.pinned, ...overloads] }, draft);
	return controls.map((course) => ({ course_id: course.code, slot_id: slotOf.get(course.code) ?? null }));
}

/** The draft's weekly class load against the student's study hours (api/fit.py `workload`, 20% margin included):
 * the check returned it, but nothing showed it (B24) */
function workloadText(w: Workload): string | null {
	if (w.status === "NONE") return null;
	if (w.missing.length) return `${w.missing.join(", ")} ${w.missing.length === 1 ? "has" : "have"} no class hours on file, so this semester’s weekly load isn’t known yet.`;
	if (w.capacity_hours === null) return `These courses take about ${w.hours} hours a week. Set your study hours to see whether that fits.`;
	const verdict = { "LOW LOAD": "that fits", WATCH: "that’s tight", "OVER CAPACITY": "that’s more than you have", UNKNOWN: "" }[w.status];
	return `These courses take about ${w.hours} hours a week, with your ${w.capacity_hours} hours of study time: ${verdict}.`;
}

/** The API's check of the draft (clashes, overload prechecks), fetched again whenever the draft changes */
function usePlanCheck(enabled: boolean, sections: { course_id: string; slot_id: string | null }[], overloads: string[]) {
	const key = enabled ? JSON.stringify([sections, overloads]) : "";
	const [result, setResult] = useState<{ key: string; check: PlanCheck }>();
	useEffect(() => {
		if (!key) return;
		let active = true;
		const [s, o] = JSON.parse(key) as [typeof sections, string[]];
		acadsApi.check(s, o).then(
			(check) => active && setResult({ key, check }),
			() => undefined,
		);
		return () => {
			active = false;
		};
	}, [key]);
	return result?.key === key ? result.check : undefined;
}

function Planner({ userId, name, account, planning, retry }: { userId: number; name: string; account: Account; planning: PlanningView; retry: () => void }) {
	const navigate = useNavigate();
	const [params, setParams] = useSearchParams();
	const [rankingSlot, setRankingSlot] = useState<string>();
	const store = useSemesterStore(userId);
	const { window: win, view } = planning;
	const terms = academicTerms(view, account.profile);
	const current = terms.find((term) => term.time === "current")!;
	const term = terms.find(({ id }) => id === params.get("term")) ?? current;
	const id = draftId(term.id);
	const fallback = makeDraft(term);
	const draft = store.stored.drafts[id] ?? fallback;

	const tab: Tab = visibleTabs(view).find(([key]) => key === params.get("tab"))?.[0] ?? "courses";
	const changeTab = (next: Tab) => {
		const query = new URLSearchParams(params);
		if (next === "courses") query.delete("tab");
		else query.set("tab", next);
		setParams(query, { replace: true });
	};
	// Overloads: the backlogs added on this device that can still run this term
	const addable = new Map(view.backlogs.filter((course) => course.offered && !course.in_term).map((course) => [course.course_id, course]));
	const added = (draft.overloads ?? []).filter((code) => addable.has(code));
	const overloadCourses: Course[] = added.map((code) => {
		const course = addable.get(code)!;
		return {
			code,
			name: `${course.name} (overload)`,
			credits: course.credits,
			department: course.department,
			kind: "Overload",
			category: "other",
			sessions: course.sessions,
			description: "",
			skills: [],
			goalFit: 0,
		};
	});
	const load = {
		curriculum: view.credits,
		overload: overloadCourses.reduce((sum, course) => sum + course.credits, 0),
		max: view.credit_limit.max,
	};
	const sidebarTerm = term.time === "current" ? { ...term, pinned: [...term.pinned, ...overloadCourses] } : term;
	const check = usePlanCheck(term.time === "current", term.time === "current" ? draftSections(view, term, draft, overloadCourses) : [], added);

	const href = (next: Term) => (next.time === "current" ? ROOT : `${ROOT}?term=${encodeURIComponent(next.id)}`);
	function update(edit: (latest: Draft) => Draft) {
		if (store.update(id, fallback, edit) === "failed") toast("This change couldn’t be saved on this device.");
	}

	return (
		<div className="sp-shell">
			<PlannerSidebar
				terms={terms}
				term={sidebarTerm}
				draft={draft}
				load={load}
				changeTerm={(next) => void navigate(href(terms.find((item) => item.id === next) ?? current))}
				toggleVisibility={(code) => update((latest) => toggleCourse(sidebarTerm, latest, "hidden", code))}
				clashes={check?.clashes}
				sources={view.provenance}
			/>
			<div className="sp-main">
				<div className="sp-context">
					<span>{view.programme.name}</span>
					<Link className="sp-text-link" to="/calendar">
						Academic calendar
					</Link>
				</div>
				{term.time !== "current" ? (
					<section className="sp-term-record">
						<header>
							<small>Academic session</small>
							<h1>{term.label}</h1>
						</header>
						{term.pinned.length ? (
							<ul className="sp-pinned">
								{term.pinned.map((item) => (
									<li key={item.code}>
										<b>{item.code}</b>
										<span>{item.name}</span>
										<span>{item.credits} credits</span>
									</li>
								))}
							</ul>
						) : (
							<p>{term.time === "past" ? "No confirmed courses are on file for this semester." : "This semester’s course offerings have yet to be released."}</p>
						)}
						<Link to={href(current)} className="sp-button">
							Back to {current.label} <ArrowRight size={15} aria-hidden />
						</Link>
					</section>
				) : (
					<header className="sp-explorer-header">
						<small>Semester Planning / {term.label}</small>
						<h1>{name ? `Hey, ${name}.` : "Plan your semester."}</h1>
						<p>
							{win.open
								? `Choose your electives and overloads before ${term.label} begins.`
								: win.opens
									? `Planning for ${term.label} opens on ${dateLabel(win.opens)}.`
									: "No planning window is on the academic calendar yet."}
						</p>
						<div className="sp-row">
							<div className="sp-tags">
								{account.goal && <span>{account.goal}</span>}
								{term.cgpa !== undefined && <span>{term.cgpa.toFixed(2)} CGPA</span>}
								{term.semester && <span>Semester {term.semester}</span>}
							</div>
							<WindowChip window={win} teachingStart={view.term.teaching_start} />
						</div>
						{check && workloadText(check.workload) && <p>{workloadText(check.workload)}</p>}
					</header>
				)}
				{term.time === "current" && (
					<SemesterTabs
						view={view}
						tab={tab}
						changeTab={changeTab}
						added={added}
						editable={win.open}
						load={{ total: load.curriculum + load.overload, max: load.max }}
						check={check}
						toggleOverload={(code) => {
							if (win.open) update((latest) => toggleOverload(term, latest, code));
						}}
						onRank={(slot) => setRankingSlot(slot.slot_id)}
					/>
				)}
				{(() => {
					const slot = view.electives.this_term.find((item) => item.slot_id === rankingSlot);
					return (
						slot && (
							<RankingDialog key={slot.slot_id} slot={slot} view={view} editable={win.open && slot.source !== "registered"} onClose={() => setRankingSlot(undefined)} onSaved={retry} />
						)
					);
				})()}
				<footer className="sp-footer">
					<span>Kibo · Elective rankings are saved to your account; overloads and class visibility on this device.</span>
					<Link to="/calendar">
						Open Calendar <ArrowRight size={13} aria-hidden />
					</Link>
				</footer>
			</div>
		</div>
	);
}

/** When the window opens or closes, and when teaching starts */
function WindowChip({ window: win, teachingStart }: { window: PlanningView["window"]; teachingStart: string }) {
	if (!win.opens || !win.closes) return null;
	const text = win.open
		? `Open until ${dateLabel(win.closes)}${win.days_left === 0 ? " · last day" : win.days_left === 1 ? " · 1 day left" : ` · ${win.days_left} days left`}`
		: `Opens ${dateLabel(win.opens)} · closes ${dateLabel(win.closes)}`;
	return (
		<p className={`sp-window-chip${win.open ? " is-open" : ""}`}>
			<CalendarClock size={14} aria-hidden />
			<span>{text}</span>
			<span className="sp-window-start">Teaching starts {dateLabel(teachingStart)}</span>
		</p>
	);
}
