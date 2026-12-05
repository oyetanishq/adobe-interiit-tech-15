/**
 * Practice (/practice, in "Your space"): every question in the bank, with search and filters (docs/assessment/practice-library.md).
 * The filters live in the URL, so a filtered view can be linked to and Back works. Results come grouped by topic in
 * course order, 50 at a time.
 *
 * Hands-on and written tasks open straight away. A quiz question the student hasn't met is listed but not opened: it
 * comes up in a check, so their first answer can count. Once answered it opens for review (the question page).
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import { Link, useSearchParams } from "react-router";
import { ChevronDown, Search } from "lucide-react";
import { Input, Select } from "@/components/fork/ui";
import { ITEM_LABEL } from "@/lib/crumbs";
import { learnApi, type Library, type LibraryItem, type StoryCase } from "@/lib/learn";

const LIMIT = 50;
const MULTI = ["kind", "software", "language", "level", "mine"] as const;
type Multi = (typeof MULTI)[number];

const KIND_CHIPS: [string, string][] = [
	["practical", "Hands-on"],
	["written", "Written"],
	["mcq", "Quiz"],
];
// The Type menu: every kind of hands-on task the bank can hold, in this order, whether it has any yet or not.
// "SQL case rooms" are the SQL case files again, each opened in its case room instead of on its own page.
const CASE_ROOM = "case_room";
const TYPES: [string, string][] = [
	["code", "Code"],
	["sql", "SQL"],
	[CASE_ROOM, "SQL case rooms"],
	["notebook", "Notebook"],
	["dwsim", "DWSIM"],
	["freecad", "FreeCAD"],
	["openfoam", "OpenFOAM"],
];
const LANGUAGES: [string, string][] = [
	["cpp", "C++"],
	["python", "Python"],
];
const LEVEL_CHIPS: [string, string][] = [
	["1", "1"],
	["2", "2"],
	["3", "3"],
];
const MINE_CHIPS: [string, string][] = [
	["new", "Not tried"],
	["tried", "Tried"],
	["passed", "Passed"],
];
const LANGUAGE_NAME: Record<string, string> = Object.fromEntries(LANGUAGES);
const pct = (score: number | null) => (score == null ? "" : `${Math.round(score * 100)}%`);

/** The API's query: the page's own filters, plus where the page starts */
function apiQuery(params: URLSearchParams, offset: number): URLSearchParams {
	const out = new URLSearchParams();
	for (const key of ["q", "scope", "skill", "topic", ...MULTI]) for (const v of params.getAll(key)) if (v) out.append(key, v);
	out.set("offset", String(offset));
	// SQL case rooms show a case per row, folded from its case files: those come all at once (the API's most)
	out.set("limit", String(params.get("software") === CASE_ROOM ? 100 : LIMIT));
	return out;
}

export default function PracticeLibrary() {
	const [params, setParams] = useSearchParams();
	const [data, setData] = useState<Library | null>(null);
	const [items, setItems] = useState<LibraryItem[]>([]);
	const [error, setError] = useState<string | null>(null);
	const [shows, setShows] = useState<string | null>(null); // the query the list on screen answers
	const [more, setMore] = useState(false);
	const search = useRef<HTMLLabelElement>(null);
	const asked = useRef(0); // the latest request: an older answer that arrives late is dropped
	const key = params.toString();
	const loading = shows !== key;

	// the search box: typed text goes to the URL a moment after typing stops (below); a search changed from outside
	// (Back, Clear filters) comes into the box
	const urlQ = params.get("q") ?? "";
	const [draft, setDraft] = useState(urlQ);
	const [lastQ, setLastQ] = useState(urlQ);
	if (urlQ !== lastQ) {
		setLastQ(urlQ);
		if (draft.trim() !== urlQ) setDraft(urlQ);
	}

	useEffect(() => {
		const n = ++asked.current;
		learnApi.library(apiQuery(new URLSearchParams(key), 0)).then(
			(d) => {
				if (n !== asked.current) return;
				setData(d);
				setItems(d.items);
				setError(null);
				setShows(key);
			},
			(e: Error) => {
				if (n !== asked.current) return;
				setError(e.message);
				setShows(key);
			},
		);
	}, [key]);

	const showMore = () => {
		if (!data) return;
		const n = ++asked.current;
		setMore(true);
		learnApi.library(apiQuery(params, items.length)).then(
			(d) => {
				if (n !== asked.current) return;
				setData((old) => (old ? { ...d, topics: { ...old.topics, ...d.topics } } : d));
				setItems((old) => [...old, ...d.items]);
				setMore(false);
			},
			(e: Error) => {
				setError(e.message);
				setMore(false);
			},
		);
	};

	// one change to the URL: replace while typing, so Back skips each keystroke
	const update = useCallback(
		(change: (p: URLSearchParams) => void, replace = false) =>
			setParams(
				(old) => {
					const p = new URLSearchParams(old);
					change(p);
					return p;
				},
				{ replace },
			),
		[setParams],
	);

	useEffect(() => {
		const v = draft.trim();
		if (v === urlQ) return;
		const t = setTimeout(() => update((p) => (v ? p.set("q", v) : p.delete("q")), true), 250);
		return () => clearTimeout(t);
	}, [draft, urlQ, update]);

	// "/" puts the cursor in the search box, unless the student is already typing somewhere
	useEffect(() => {
		const focus = (e: KeyboardEvent) => {
			const t = e.target as HTMLElement;
			if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || t.closest("input, textarea, select, [contenteditable]")) return;
			e.preventDefault();
			search.current?.querySelector("input")?.focus();
		};
		window.addEventListener("keydown", focus);
		return () => window.removeEventListener("keydown", focus);
	}, []);

	const toggle = (name: Multi, value: string) =>
		update((p) => {
			const now = p.getAll(name);
			p.delete(name);
			for (const v of now.includes(value) ? now.filter((x) => x !== value) : [...now, value]) p.append(name, v);
			// hands-on types and languages only mean something with hands-on tasks in view
			if (name === "kind" && !p.getAll("kind").includes("practical") && p.getAll("kind").length) {
				p.delete("software");
				p.delete("language");
			}
		});
	const on = (name: Multi, value: string) => params.getAll(name).includes(value);
	const filtered = ["q", "skill", "topic", ...MULTI].some((k) => params.getAll(k).some(Boolean));
	const clear = () => {
		setDraft("");
		update((p) => {
			for (const k of ["q", "skill", "topic", ...MULTI]) p.delete(k);
		});
	};

	const scope = data?.scope ?? (params.get("scope") === "all" ? "all" : "goal");
	const type = params.get("software") ?? "";
	const rooms = type === CASE_ROOM;
	// each case's progress (the SQL cases page's data), loaded once the case rooms are asked for
	const [cases, setCases] = useState<StoryCase[] | null>(null);
	useEffect(() => {
		if (rooms && !cases) learnApi.cases().then(setCases, () => setCases([]));
	}, [rooms, cases]);
	const caseCount = rooms ? new Set(items.map((i) => i.story?.case_id ?? i.id)).size : 0;
	const topicCount = data ? data.facets.topic.filter((t) => t.count > 0).length : 0;

	// consecutive rows of one topic share a header
	const groups = useMemo(() => {
		const out: { topic: string; rows: LibraryItem[] }[] = [];
		for (const item of items) {
			const last = out[out.length - 1];
			if (last && last.topic === item.topic_id) last.rows.push(item);
			else out.push({ topic: item.topic_id, rows: [item] });
		}
		return out;
	}, [items]);

	return (
		<div className="fork-container">
			<div className="fork-page practice-page practice-library">
				<div className="view-header">
					<div>
						<h1 className="h1">Practice</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Every question we have. Hands-on and written tasks open straight away. A quiz question comes up in a check first, so your first answer can count; after that you can review it here.
						</p>
					</div>
					<div className="work-switch lib-scope" role="radiogroup" aria-label="Which topics">
						<button
							type="button"
							role="radio"
							aria-checked={scope === "goal"}
							disabled={data ? !data.has_goal : false}
							title={data && !data.has_goal ? "Pick a goal first" : undefined}
							onClick={() => update((p) => p.delete("scope"))}
						>
							My goal
						</button>
						<button type="button" role="radio" aria-checked={scope === "all"} onClick={() => update((p) => p.set("scope", "all"))}>
							All topics
						</button>
					</div>
				</div>

				<div className="lib-bar" role="search">
					<label className="lib-search" ref={search}>
						<Search size={16} aria-hidden />
						<Input type="search" value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Search questions, topics and skills" placeholder="Search questions, topics, skills" maxLength={200} />
						<kbd aria-hidden>/</kbd>
					</label>
					<Menu
						aria-label="Skill"
						value={params.get("skill") ?? ""}
						onChange={(e) =>
							update((p) => {
								if (e.target.value) p.set("skill", e.target.value);
								else p.delete("skill");
								p.delete("topic");
							})
						}
					>
						<option value="">Every skill</option>
						{data?.facets.skill.map((s) => (
							<option key={s.id} value={s.id}>
								{s.name} ({s.count})
							</option>
						))}
					</Menu>
					<Menu aria-label="Topic" value={params.get("topic") ?? ""} onChange={(e) => update((p) => (e.target.value ? p.set("topic", e.target.value) : p.delete("topic")))}>
						<option value="">Every topic</option>
						{data?.facets.topic.map((t) => (
							<option key={t.id} value={t.id}>
								{t.name} ({t.count})
							</option>
						))}
					</Menu>
					<Menu
						aria-label="Type"
						value={type}
						onChange={(e) =>
							update((p) => {
								p.delete("software");
								if (e.target.value) p.set("software", e.target.value);
							})
						}
					>
						<option value="">Every type</option>
						{TYPES.map(([value, label]) => {
							const n = data?.facets.software[value] ?? 0;
							return (
								<option key={value} value={value} disabled={data !== null && n === 0 && value !== type}>
									{data ? `${label} (${n.toLocaleString()})` : label}
								</option>
							);
						})}
					</Menu>
				</div>

				<div className="lib-filters">
					<Chips label="Kind" name="kind" choices={KIND_CHIPS} data={data} on={on} toggle={toggle} />
					<Chips label="Language" name="language" choices={LANGUAGES} data={data} on={on} toggle={toggle} />
					<Chips label="Level" name="level" choices={LEVEL_CHIPS} data={data} on={on} toggle={toggle} />
					<Chips label="Mine" name="mine" choices={MINE_CHIPS} data={data} on={on} toggle={toggle} />
				</div>

				<div className="spaced lib-status">
					<p className="muted small" role="status">
						{!data
							? "Loading the questions…"
							: rooms
								? `${caseCount} SQL ${caseCount === 1 ? "case" : "cases"} (${data.total} case ${data.total === 1 ? "file" : "files"}) in ${topicCount} ${topicCount === 1 ? "topic" : "topics"}`
								: `${data.total.toLocaleString()} ${data.total === 1 ? "question" : "questions"} in ${topicCount} ${topicCount === 1 ? "topic" : "topics"}`}
					</p>
					{filtered && (
						<button type="button" className="link" onClick={clear}>
							Clear filters
						</button>
					)}
				</div>

				{error && (
					<p className="practice-note" role="alert">
						{error}
					</p>
				)}

				{data && data.total === 0 && (
					<div className="card lib-empty">
						{scope === "goal" && !filtered ? (
							<>
								<p>Your goal has no questions yet.</p>
								<button type="button" className="btn ghost sm" onClick={() => update((p) => p.set("scope", "all"))}>
									Show all topics
								</button>
							</>
						) : (
							<>
								<p>No questions match.</p>
								<button type="button" className="btn ghost sm" onClick={clear}>
									Clear filters
								</button>
							</>
						)}
					</div>
				)}

				<div className="lib-results" aria-busy={loading}>
					{groups.map((g, i) => (
						<section className="card lib-group" key={`${g.topic}-${i}`} aria-label={g.rows[0].topic_name}>
							<TopicHead item={g.rows[0]} info={data?.topics[g.topic]} />
							<ul>
								{rooms
									? [...new Map(g.rows.map((item) => [item.story?.case_id ?? item.id, item])).values()].map((item) => (
											<CaseRow key={item.story?.case_id ?? item.id} item={item} files={g.rows.filter((i) => i.story?.case_id === item.story?.case_id).length} info={cases?.find((c) => c.case_id === item.story?.case_id)} />
										))
									: g.rows.map((item) => <Row key={item.id} item={item} back={`/practice${key ? `?${key}` : ""}`} />)}
							</ul>
						</section>
					))}
				</div>

				{data && items.length < data.total && (
					<div className="lib-more">
						<button type="button" className="btn ghost sm" disabled={more} onClick={showMore}>
							{more ? "Loading…" : `Show more (${(data.total - items.length).toLocaleString()} left)`}
						</button>
					</div>
				)}
			</div>
		</div>
	);
}

/** One filter's choices as chips, each with how many questions it would give */
/**
 * A SQL case under Type "SQL case rooms": one row for the whole case, folded from its case files that match the
 * filters, opening its case room. `info` is the case's progress, once loaded.
 */
function CaseRow({ item, files, info }: { item: LibraryItem; files: number; info?: StoryCase }) {
	const id = item.story?.case_id ?? item.id;
	const total = info?.chapters.length ?? files;
	const solved = info?.solved ?? 0;
	const title = info?.title ?? item.story?.case_title ?? item.title;
	return (
		<li className={`lib-row is-${info?.closed ? "passed" : solved ? "tried" : "new"}`}>
			<span className={info?.closed ? "check is-right" : "opencheck"} aria-hidden>
				{info?.closed ? "✓" : ""}
			</span>
			<span className="lib-level">–</span>
			<div className="lib-row-body">
				<b>{title}</b>
				<div className="tiny muted">{[info?.case_no ? `SQL case room #${info.case_no}` : "SQL case room", `${total} case ${total === 1 ? "file" : "files"}`, files < total ? `${files} match your filters` : null].filter(Boolean).join(" · ")}</div>
			</div>
			<span className="lib-row-status small muted">{!info ? "" : info.closed ? "Case closed" : solved ? `${solved} of ${total} solved` : "Not started"}</span>
			<span className="lib-row-action">
				<Link to={`/practice/cases/${encodeURIComponent(id)}`} className="btn ghost sm" aria-label={`Open the case room: ${title}`}>
					{info?.closed ? "Case file" : solved ? "Continue" : "Open case"} <span className="arrow">↗</span>
				</Link>
			</span>
		</li>
	);
}

/** A menu in the filter bar, with its own arrow: the browser's sits hard against the edge */
function Menu(props: ComponentProps<typeof Select>) {
	return (
		<div className="lib-select">
			<Select {...props} />
			<ChevronDown size={15} aria-hidden />
		</div>
	);
}

function Chips({ label, name, choices, data, on, toggle }: { label: string; name: Multi; choices: [string, string][]; data: Library | null; on(name: Multi, value: string): boolean; toggle(name: Multi, value: string): void }) {
	return (
		<div className="lib-chips" role="group" aria-label={label}>
			<span className="lib-chips-label">{label}</span>
			{choices.map(([value, text]) => {
				const n = data?.facets[name][value] ?? 0;
				const pressed = on(name, value);
				return (
					<button key={value} type="button" className="lib-chip" aria-pressed={pressed} disabled={!pressed && data !== null && n === 0} onClick={() => toggle(name, value)}>
						{text}{" "}
						{/* the count's slot is as wide as the most it can show, so a changing count never moves the chips after it */}
						<span className="lib-count">
							<span aria-hidden className="lib-count-most">
								{(data?.most[name][value] ?? n).toLocaleString()}
							</span>
							<span>{data ? n.toLocaleString() : ""}</span>
						</span>
					</button>
				);
			})}
		</div>
	);
}

function TopicHead({ item, info }: { item: LibraryItem; info?: Library["topics"][string] }) {
	return (
		<header className="lib-topic">
			<div>
				<h2>{item.topic_name}</h2>
				<p className="muted small">
					{item.skill_name}
					{info && info.state !== "unknown" ? <span className={`pill lib-state is-${info.state}`}>{info.state_label}</span> : null}
				</p>
			</div>
			{info && info.mcq > 0 && (
				<div className="lib-topic-quiz">
					<span className="muted small">
						{info.mcq} quiz {info.mcq === 1 ? "question" : "questions"}, {info.mcq_new} new
					</span>
					<Link to={`/practice/quiz/${encodeURIComponent(item.topic_id)}`} className="btn ghost sm">
						Take a check <span className="arrow">↗</span>
					</Link>
				</div>
			)}
		</header>
	);
}

function Row({ item, back }: { item: LibraryItem; back: string }) {
	const m = item.mine;
	const mcq = item.kind === "mcq";
	const mark = m.grading ? "…" : m.state === "passed" ? "✓" : m.state === "tried" && !m.example ? "✗" : "";
	const status = m.grading
		? "Grading…"
		: m.example
			? "Seen as a worked example"
			: m.state === "passed"
				? mcq
					? "Answered right"
					: `Passed${m.score != null ? `, ${pct(m.score)}` : ""}`
				: m.state === "tried"
					? mcq
						? "Answered wrong"
						: `Tried${m.score != null ? `, ${pct(m.score)}` : ""}`
					: mcq
						? ""
						: "Not tried";
	const kind = [ITEM_LABEL[item.software] ?? item.software, item.software === "code" && item.languages.length ? item.languages.map((l) => LANGUAGE_NAME[l] ?? l).join(", ") : null].filter(Boolean).join(" · ");
	const story = item.story ? `${item.story.case_title}${item.story.chapter ? `, case file ${item.story.chapter}` : " · debrief"}` : null;
	return (
		<li className={`lib-row is-${m.state}${item.action === "check" ? " is-quiet" : ""}`}>
			<span className={mark ? `check ${m.state === "passed" ? "is-right" : m.grading ? "is-grading" : "is-wrong"}` : "opencheck"} aria-hidden>
				{mark}
			</span>
			<span className="lib-level" title={item.level ? `Level ${item.level} of 3` : undefined}>
				{item.level ? `L${item.level}` : "–"}
			</span>
			<div className="lib-row-body">
				<b>{item.title}</b>
				<div className="tiny muted">
					{[kind, story].filter(Boolean).join(" · ")}
				</div>
			</div>
			<span className="lib-row-status small muted">{status}</span>
			<span className="lib-row-action">
				{item.action === "open" ? (
					<Link to={`/practice/q/${encodeURIComponent(item.id)}`} state={{ from: back }} className="btn ghost sm" aria-label={`${m.state === "new" ? "Open" : "Open again"}: ${item.title}`}>
						{m.state === "new" ? "Open" : "Open again"} <span className="arrow">↗</span>
					</Link>
				) : item.action === "review" ? (
					<Link to={`/practice/q/${encodeURIComponent(item.id)}`} state={{ from: back }} className="btn ghost sm" aria-label={`Review: ${item.title}`}>
						Review <span className="arrow">↗</span>
					</Link>
				) : item.action === "sealed" ? (
					<span className="tiny muted">Shows when your check ends</span>
				) : (
					<span className="tiny muted">Comes up in a check</span>
				)}
			</span>
		</li>
	);
}
