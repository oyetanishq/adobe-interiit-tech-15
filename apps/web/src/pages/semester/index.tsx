import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { ArrowRight } from "lucide-react";
import { acadsApi, type AcadsView } from "@/lib/acads";
import { profileApi, type StudentProfile } from "@/lib/api";
import { learnApi } from "@/lib/learn";
import { academicTerms } from "@/lib/semester/academic";
import { EXAMPLE_GOAL, exampleTerms, exampleWindowOpen } from "@/lib/semester/example";
import { addPreference, arrangePreference, byCode, CATEGORIES, lockDraft, makeDraft, toggleCourse, type Draft, type Filters } from "@/lib/semester/model";
import { draftId, useSemesterStore } from "@/lib/semester/storage";
import { toast } from "@/lib/toast";
import { useAuthStore } from "@/store/auth";
import CourseDetails from "./course";
import ElectiveExplorer from "./explore";
import Preferences from "./preferences";
import PlannerSidebar from "./timetable";
import "@/styles/semester.css";

const ROOT = "/semester";
type Account = { academics?: AcadsView; profile?: StudentProfile; goal?: string };

function useAccount(enabled: boolean) {
	const [account, setAccount] = useState<Account>();
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		if (!enabled) return;
		let active = true;
		let latest = 0;
		const load = async () => {
			const request = ++latest;
			const [academics, profile, setup] = await Promise.allSettled([acadsApi.view(), profileApi.mine(), learnApi.onboarding()]);
			if (!active || request !== latest) return;
			const goal = setup.status === "fulfilled" ? setup.value.goals.find(({ variant_id }) => variant_id === setup.value.settings.goal_variant_id)?.name : undefined;
			setAccount((current) => ({
				academics: academics.status === "fulfilled" ? academics.value : current?.academics,
				profile: profile.status === "fulfilled" ? profile.value : current?.profile,
				goal: setup.status === "fulfilled" ? goal : current?.goal,
			}));
		};
		const onVisible = () => { if (document.visibilityState === "visible") void load(); };
		void load();
		window.addEventListener("plan-changed", load);
		document.addEventListener("visibilitychange", onVisible);
		return () => {
			active = false;
			window.removeEventListener("plan-changed", load);
			document.removeEventListener("visibilitychange", onVisible);
		};
	}, [enabled, attempt]);
	return { account, retry: () => setAttempt((value) => value + 1) };
}

export default function SemesterPlanning() {
	const user = useAuthStore((state) => state.user);
	return user ? <Workspace key={user.id} userId={user.id} name={user.name.split(" ")[0]} /> : null;
}

function Workspace({ userId, name }: { userId: number; name: string }) {
	const location = useLocation();
	const navigate = useNavigate();
	const [params, setParams] = useSearchParams();
	const [back] = useState(() => {
		const from: unknown = location.state?.semesterFrom;
		return typeof from === "string" && /^\/(?![/\\])/.test(from) && !from.startsWith(ROOT) ? from : "/";
	});
	const [filters, setFilters] = useState<Omit<Filters, "category">>({ query: "", department: "", credits: "", eligible: false, fit: false });
	const [exampleOpen] = useState(exampleWindowOpen);
	const [hiddenPreview, setHiddenPreview] = useState<string>();
	const explicitExample = params.get("view") === "example";
	const { account, retry } = useAccount(!explicitExample);
	const store = useSemesterStore(userId);
	const example = explicitExample || !account?.academics;
	const terms = example || !account?.academics ? exampleTerms() : academicTerms(account.academics, account.profile);
	const current = terms.find((term) => term.time === "current")!;
	const term = terms.find(({ id }) => id === params.get("term")) ?? current;
	const id = draftId(example, term.id);
	const fallback = makeDraft(term);
	const draft = store.stored.drafts[id] ?? fallback;
	const canEdit = term.time === "current" && (!example || exampleOpen);
	const editable = canEdit && !draft.locked;
	const route = location.pathname.slice(ROOT.length).replace(/^\/|\/$/g, "");
	const ranking = route === "preferences";
	const detail = route.startsWith("course/");
	let code = detail ? route.slice("course/".length) : "";
	try { code = decodeURIComponent(code); } catch { /* Match a literal course code if it exists. */ }
	const course = code ? byCode(term, code) : undefined;
	const previewKey = course && `${location.key}:${id}:${course.code}`;
	const preview = course && hiddenPreview !== previewKey ? course : undefined;
	const defaultCategory = route === "electives" ? "all" : "recommended";
	const category = CATEGORIES.find(([key]) => key === params.get("category"))?.[0] ?? defaultCategory;
	const goal = example ? EXAMPLE_GOAL : account?.goal;

	useEffect(() => {
		window.scrollTo({ top: 0, behavior: "instant" });
	}, [location.pathname, term.id, example]);

	function href(path = "", nextTerm = term, nextExample = example, nextCategory = category) {
		const query = new URLSearchParams();
		if (nextExample) query.set("view", "example");
		if (nextTerm.time !== "current") query.set("term", nextTerm.id);
		if (nextCategory !== "recommended") query.set("category", nextCategory);
		return ROOT + path + (query.size ? `?${query}` : "");
	}
	const courseHref = (value: string) => href(`/course/${encodeURIComponent(value)}`);
	function update(edit: (latest: Draft) => Draft, message?: string) {
		const result = store.update(id, fallback, edit);
		if (result === "failed") toast("This change couldn’t be saved on this device.");
		else if (message) toast(message);
		return result;
	}
	function shortlist(value: string) {
		if (!canEdit || (example && !exampleWindowOpen())) return;
		update((latest) => toggleCourse(term, latest, "shortlist", value));
	}
	function changePreview() {
		if (!previewKey) return;
		setHiddenPreview(preview ? previewKey : undefined);
		if (!preview && window.matchMedia("(max-width: 760px)").matches) {
			const panel = document.querySelector<HTMLDetailsElement>("#sp-timetable");
			if (!panel) return;
			panel.open = true;
			panel.scrollIntoView({ block: "nearest", behavior: "instant" });
		}
	}
	function changeCategory(next: Filters["category"]) {
		const query = new URLSearchParams(params);
		if (next === defaultCategory) query.delete("category");
		else query.set("category", next);
		setParams(query, { replace: true });
	}

	if (!explicitExample && !account) return <p className="sp-loading" role="status">Loading your semester…</p>;

	return (
		<div className="sp-shell">
			<PlannerSidebar terms={terms} term={term} draft={draft} preview={preview} back={back} courseHref={courseHref}
				changeTerm={(next) => { setHiddenPreview(undefined); void navigate(href("", terms.find(({ id }) => id === next) ?? current)); }}
				toggleVisibility={(value) => update((latest) => toggleCourse(term, latest, "hidden", value))} />
			<div className="sp-main">
				<div className="sp-context">
					<span>{example ? explicitExample ? "Example learner · Illustrative academic data" : "Academic data unavailable · Showing example learner" : account?.academics?.programme.name}</span>
					{example ? <><Link className="sp-text-link" to={ROOT}>My semester</Link>
						{!explicitExample && !account?.academics && <button type="button" className="sp-text-link" onClick={retry}>Retry academic data</button>}</>
						: <Link className="sp-text-link" to={`${ROOT}?view=example`}>View example learner</Link>}
				</div>
				{example && term.time === "current" && !exampleOpen && <p className="sp-note sp-window">Example planning window: 1 November 2026 to 30 April 2027.</p>}
				{term.time !== "current"
					? <section className="sp-term-record"><header><small>Academic session</small><h1>{term.label}</h1></header>
						{term.pinned.length ? <ul className="sp-pinned">{term.pinned.map((item) => <li key={item.code}><b>{item.code}</b><span>{item.name}</span><span>{item.credits} credits</span></li>)}</ul>
							: <p>{term.time === "past" ? "No confirmed courses are on file for this semester." : "This semester’s course offerings have yet to be released."}</p>}
						<Link to={href("", current)} className="sp-button">Back to current semester <ArrowRight size={15} aria-hidden /></Link>
					</section>
					: ranking ? <Preferences key={id} term={term} draft={draft} editable={editable} exploreHref={href()} courseHref={courseHref}
						add={(group, value) => { if (editable) update((latest) => addPreference(term, latest, group, value)); }}
						arrange={(group, index, action) => { if (editable) update((latest) => arrangePreference(term, latest, group, index, action)); }}
						save={() => update((latest) => ({ ...latest }), "Preference draft saved on this device.")}
						confirm={() => {
							if (!editable || (example && !exampleWindowOpen())) return false;
							const at = new Date().toISOString();
							return update((latest) => lockDraft(term, latest, at)) === "saved";
						}} />
						: detail ? course
							? <CourseDetails key={course.code} course={course} term={term} draft={draft} goal={goal} exploreHref={href()} courseHref={courseHref}
								preview={!!preview} editable={editable} shortlist={() => shortlist(course.code)} togglePreview={changePreview} />
							: <section className="sp-term-record"><h1>Course unavailable</h1><p>This course isn’t in the selected semester’s catalogue.</p><Link to={href()} className="sp-button">Back to the elective explorer</Link></section>
							: <ElectiveExplorer term={term} draft={draft} editable={editable} name={example ? "Aditi" : name} goal={goal} category={category}
								changeCategory={changeCategory} courseHref={courseHref} preferencesHref={href("/preferences")} shortlist={shortlist} filters={filters} setFilters={setFilters} />}
				<footer className="sp-footer">
					<span>{example ? "FORK · Illustrative catalogue, academic rules, estimates and student feedback." : "FORK · Preference drafts are saved on this device."}</span>
					<Link to="/calendar">Open Calendar <ArrowRight size={13} aria-hidden /></Link>
				</footer>
			</div>
		</div>
	);
}
