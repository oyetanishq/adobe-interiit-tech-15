/**
 * Mastery's "Skill tree" tab, a skill atlas with three levels you move between by clicking:
 *   1 Overview  the skill families as cards with their combined mastery and how they lead into each other,
 *   2 Domain    one family's topics in stages, left to right (stage 1 needs nothing, later ones need earlier ones),
 *   3 Skill     a side panel: how well the student knows it, why it is where it is, what it needs and opens, what to do.
 * "All skills" in the sidebar draws every topic at once for those who want the whole map.
 * A topic is
 *   mastered    the level the goal needs is shown (a due re-check is marked on it),
 *   in progress there is evidence or finished work, short of that level,
 *   ready       nothing yet, and everything it needs is shown up to the level the link asks,
 *   locked      something it needs is not.
 * "Ready" is not "zero knowledge": a ready topic with no evidence reads "Not assessed". Links stay quiet until a topic is
 * hovered or picked (Focus), when its whole chain lights up and the rest fades; "All" keeps every link in view.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { Check, ChevronRight, Lock, Maximize2, Minimize2, Minus, Play, Plus, RefreshCw, Search, X } from "lucide-react";
import { fmtDate, type MasteryView, type SkillMastery, type TopicMastery } from "@/lib/learn";

type Status = "mastered" | "refresh" | "progress" | "ready" | "locked";
type Topic = { id: string; si: number; topic: TopicMastery; skill: SkillMastery; hue: number; status: Status; assessed: boolean };
type Edge = { from: string; to: string; level: number };
type Link2 = { from: string; to: string; met: boolean };
type Place = { x: number; y: number; stage: number };
type Scope = "overview" | "all" | number; // a number is a skill family's index

const LABEL: Record<Status, string> = { mastered: "Mastered", refresh: "Re-check due", progress: "In progress", ready: "Ready to start", locked: "Locked" };
const TONE: Record<Status, string> = { mastered: "done", refresh: "soon", progress: "here", ready: "here", locked: "faint" };
const ICON: Record<Status, typeof Check> = { mastered: Check, refresh: RefreshCw, progress: Play, ready: Play, locked: Lock };
const HUES = [212, 158, 28, 282, 340, 188, 96, 14];

// card and grid sizes, in px at 100%
type Dims = { w: number; h: number; gx: number; gy: number };
const TOPIC_DIMS: Dims = { w: 224, h: 72, gx: 64, gy: 14 };
const DOMAIN_DIMS: Dims = { w: 264, h: 112, gx: 76, gy: 18 };
const HEAD = 44;
const PAD = 20;

function statusOf(t: TopicMastery, needs: Edge[], byId: Map<string, TopicMastery>): Status {
	if (t.state === "refresh") return "refresh";
	if (t.state === "mastered" || t.shown_level >= t.required_level) return "mastered";
	if (t.items > 0 || t.modules_finished > 0 || t.state !== "unknown") return "progress";
	return needs.every((p) => (byId.get(p.from)?.shown_level ?? 0) >= p.level) ? "ready" : "locked";
}

/** How much of the level the goal needs is shown */
const percent = (t: TopicMastery) => Math.round((Math.min(t.shown_level, t.required_level) / t.required_level) * 100);

function graph(view: MasteryView) {
	const all = view.skills.flatMap((s, si) => s.topics.map((t) => ({ t, s, si })));
	const byId = new Map(all.map(({ t }) => [t.topic_id, t]));
	const edges: Edge[] = (view.prerequisites ?? []).filter((p) => p.in_goal && byId.has(p.from) && byId.has(p.to) && p.from !== p.to);
	const into = new Map<string, Edge[]>();
	const out = new Map<string, Edge[]>();
	for (const e of edges) {
		into.set(e.to, [...(into.get(e.to) ?? []), e]);
		out.set(e.from, [...(out.get(e.from) ?? []), e]);
	}
	const topics = new Map<string, Topic>(
		all.map(({ t, s, si }) => [t.topic_id, { id: t.topic_id, si, topic: t, skill: s, hue: HUES[si % HUES.length], status: statusOf(t, into.get(t.topic_id) ?? [], byId), assessed: t.items > 0 || t.modules_finished > 0 || t.state !== "unknown" }]),
	);
	const order = new Map(all.map(({ t, si }, i) => [t.topic_id, si * 1000 + i]));

	// the skill families: combined mastery and the links between them
	const domains = view.skills.map((skill, si) => {
		const mine = skill.topics.map((t) => topics.get(t.topic_id)!);
		return {
			id: `d${si}`,
			si,
			skill,
			hue: HUES[si % HUES.length],
			count: mine.length,
			mastered: mine.filter((t) => t.status === "mastered" || t.status === "refresh").length,
			ready: mine.filter((t) => t.status === "ready" || t.status === "progress").length,
			pct: mine.length ? Math.round(mine.reduce((n, t) => n + percent(t.topic), 0) / mine.length) : 0,
			next: mine.find((t) => t.status === "progress") ?? mine.find((t) => t.status === "ready"),
		};
	});
	const across = new Map<string, Link2>();
	for (const e of edges) {
		const a = topics.get(e.from)!;
		const b = topics.get(e.to)!;
		if (a.si === b.si) continue;
		const key = `d${a.si}>d${b.si}`;
		const met = a.topic.shown_level >= e.level;
		const have = across.get(key);
		across.set(key, { from: `d${a.si}`, to: `d${b.si}`, met: (have?.met ?? true) && met });
	}
	return { topics, edges, into, out, order, domains, domainLinks: [...across.values()] };
}

/** Stages by the longest chain of needs behind each node, rows by where what they need sits (so links cross as little as they can) */
function lay(ids: string[], links: { from: string; to: string }[], order: Map<string, number>, d: Dims) {
	const set = new Set(ids);
	const into = new Map<string, string[]>();
	for (const l of links) if (set.has(l.from) && set.has(l.to)) into.set(l.to, [...(into.get(l.to) ?? []), l.from]);
	const stageOf = new Map<string, number>();
	const walking = new Set<string>();
	const stage = (id: string): number => {
		const known = stageOf.get(id);
		if (known !== undefined) return known;
		if (walking.has(id)) return 0;
		walking.add(id);
		const n = Math.max(-1, ...(into.get(id) ?? []).map(stage)) + 1;
		walking.delete(id);
		stageOf.set(id, n);
		return n;
	};
	ids.forEach(stage);
	const stages = Math.max(0, ...stageOf.values()) + 1;
	const columns: string[][] = Array.from({ length: stages }, () => []);
	ids.forEach((id) => columns[stageOf.get(id)!].push(id));
	const rows = new Map<string, number>();
	const places = new Map<string, Place>();
	columns.forEach((col, c) => {
		const key = (id: string) => {
			const ps = (into.get(id) ?? []).map((f) => rows.get(f)).filter((n): n is number => n !== undefined);
			return ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : Infinity;
		};
		col.sort((a, b) => (c === 0 ? 0 : key(a) - key(b)) || (order.get(a) ?? 0) - (order.get(b) ?? 0));
		col.forEach((id, r) => {
			rows.set(id, r);
			places.set(id, { stage: c, x: PAD + c * (d.w + d.gx), y: PAD + HEAD + r * (d.h + d.gy) });
		});
	});
	const tallest = Math.max(1, ...columns.map((c) => c.length));
	const size: [number, number] = [PAD * 2 + stages * d.w + (stages - 1) * d.gx, PAD * 2 + HEAD + tallest * d.h + (tallest - 1) * d.gy];
	return { places, stages, size };
}

function Ring({ pct, size, children }: { pct: number; size: number; children?: React.ReactNode }) {
	const r = (size - 6) / 2;
	const c = 2 * Math.PI * r;
	return (
		<span className="mst-ring" style={{ width: size, height: size }}>
			<svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
				<circle cx={size / 2} cy={size / 2} r={r} className="mst-ring-track" />
				<circle cx={size / 2} cy={size / 2} r={r} className="mst-ring-fill" strokeDasharray={c} strokeDashoffset={c * (1 - pct / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
			</svg>
			<span>{children}</span>
		</span>
	);
}

export default function SkillTree({ view }: { view: MasteryView }) {
	const { topics, edges, into, out, order, domains, domainLinks } = useMemo(() => graph(view), [view]);
	const host = useRef<HTMLDivElement>(null);
	const [scope, setScope] = useState<Scope>("overview");
	const [picked, setPicked] = useState<string | null>(null);
	const [hover, setHover] = useState<string | null>(null);
	const [q, setQ] = useState("");
	const [mode, setMode] = useState<"focus" | "all">("focus");
	const [full, setFull] = useState(false);
	const [want, setWant] = useState<string | null>(null);
	const [zoom, setZoom] = useState<number | null>(null); // null: the opening size, readable and as wide as fits
	const [room, setRoom] = useState(0);
	const drag = useRef<{ x: number; y: number; left: number; top: number; moved: boolean } | null>(null);
	useEffect(() => {
		const el = host.current;
		if (!el) return;
		const watch = new ResizeObserver(() => setRoom(el.clientWidth));
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	useEffect(() => {
		const close = (e: KeyboardEvent) => {
			if (e.key !== "Escape") return;
			if (full) setFull(false);
			else setPicked(null);
		};
		window.addEventListener("keydown", close);
		return () => window.removeEventListener("keydown", close);
	}, [full]);

	const overview = scope === "overview";
	const dims = overview ? DOMAIN_DIMS : TOPIC_DIMS;
	const shown = useMemo(() => [...topics.values()].filter((t) => scope === "all" || t.si === scope), [topics, scope]);
	const links: Link2[] = useMemo(
		() => (overview ? domainLinks : edges.filter((e) => scope === "all" || (topics.get(e.from)!.si === scope && topics.get(e.to)!.si === scope)).map((e) => ({ from: e.from, to: e.to, met: topics.get(e.from)!.topic.shown_level >= e.level }))),
		[overview, domainLinks, edges, topics, scope],
	);
	const ids = useMemo(() => (overview ? domains.map((d) => d.id) : shown.map((t) => t.id)), [overview, domains, shown]);
	const domainOrder = useMemo(() => new Map(domains.map((d) => [d.id, d.si])), [domains]);
	const { places, stages, size } = useMemo(() => lay(ids, links, overview ? domainOrder : order, dims), [ids, links, overview, domainOrder, order, dims]);

	// the chain through the hovered or picked card
	const active = hover ?? (overview ? null : picked);
	const chain = useMemo(() => {
		const a = new Map<string, string[]>();
		const b = new Map<string, string[]>();
		for (const l of links) {
			a.set(l.to, [...(a.get(l.to) ?? []), l.from]);
			b.set(l.from, [...(b.get(l.from) ?? []), l.to]);
		}
		const walk = (start: string, m: Map<string, string[]>) => {
			const seen = new Set<string>();
			const stack = [start];
			while (stack.length) for (const n of m.get(stack.pop()!) ?? []) if (!seen.has(n)) (seen.add(n), stack.push(n));
			return seen;
		};
		return active ? { needs: walk(active, a), opens: walk(active, b) } : { needs: new Set<string>(), opens: new Set<string>() };
	}, [active, links]);
	const lit = (id: string) => !active || id === active || chain.needs.has(id) || chain.opens.has(id);
	const edgeOn = (l: Link2) => !!active && (((l.to === active || chain.needs.has(l.to)) && (l.from === active || chain.needs.has(l.from))) || ((l.from === active || chain.opens.has(l.from)) && chain.opens.has(l.to)));

	// search: topics and families whose name has the text
	const needle = q.trim().toLowerCase();
	const hits = useMemo(() => {
		if (!needle) return null;
		const topicHits = [...topics.values()].filter((t) => t.topic.name.toLowerCase().includes(needle) || t.skill.name.toLowerCase().includes(needle));
		const set = new Set<string>(topicHits.map((t) => t.id));
		domains.forEach((d) => (d.skill.name.toLowerCase().includes(needle) || topicHits.some((t) => t.si === d.si)) && set.add(d.id));
		return { set, first: topicHits[0], firstDomain: domains.find((d) => set.has(d.id)) };
	}, [needle, topics, domains]);

	const counts = { done: 0, todo: 0, locked: 0 };
	topics.forEach((t) => (t.status === "mastered" || t.status === "refresh" ? counts.done++ : t.status === "locked" ? counts.locked++ : counts.todo++));
	const next = [...topics.values()].find((t) => t.status === "progress") ?? [...topics.values()].find((t) => t.status === "ready");
	const spot = picked ? topics.get(picked) : undefined;

	const open = (to: Scope, id?: string) => {
		setScope(to);
		setPicked(id ?? null);
		setHover(null);
		setZoom(null);
		const start = id ?? (to === "overview" ? undefined : [...topics.values()].find((t) => (to === "all" || t.si === to) && (t.status === "progress" || t.status === "ready"))?.id);
		setWant(start ?? null);
		host.current?.scrollTo({ left: 0, top: 0 });
	};
	const pick = (id: string) => {
		const t = topics.get(id);
		if (!t) return;
		if (typeof scope === "number" && t.si !== scope) return open(t.si, id);
		if (overview) return open(t.si, id);
		setPicked((cur) => (cur === id ? null : id));
		setWant(id);
	};

	const fit = room ? Math.min(1, (room - 4) / size[0]) : 1;
	const scale = zoom ?? Math.max(fit, overview ? 0.6 : 0.8);
	const zoomBy = (f: number) => setZoom(Math.min(1.5, Math.max(0.4, Math.round(scale * f * 100) / 100)));
	useEffect(() => {
		const root = host.current;
		const at = want ? places.get(want) : undefined;
		if (!root || !want || !at) return;
		root.scrollTo({ left: (at.x + dims.w / 2) * scale - root.clientWidth / 2, top: (at.y + dims.h / 2) * scale - root.clientHeight / 2, behavior: "smooth" });
		setWant(null);
	}, [want, places, scale, dims]);

	const curve = (l: Link2) => {
		const a = places.get(l.from);
		const b = places.get(l.to);
		if (!a || !b) return "";
		const x1 = a.x + dims.w;
		const y1 = a.y + dims.h / 2;
		const x2 = b.x;
		const y2 = b.y + dims.h / 2;
		const d = Math.max(36, (x2 - x1) / 2);
		return `M${x1},${y1} C${x1 + d},${y1} ${x2 - d},${y2} ${x2},${y2}`;
	};
	const scopeName = overview ? "Overview" : scope === "all" ? "All skills" : domains[scope].skill.name;

	return (
		<section className="mst-card mst-tree" aria-labelledby="mst-tree-title">
			<div className="mst-card-heading">
				<div>
					<h2 id="mst-tree-title">Skill atlas</h2>
					<p>Your skills by family. Pick a family to see its skills, and a skill to see how well you know it and what to do next.</p>
				</div>
				{next && (
					<button type="button" className="mst-button mst-tree-next" onClick={() => open(next.si, next.id)}>
						Next up: {next.topic.name}
					</button>
				)}
			</div>
			<div className="mst-tree-counts">
				<span className="mst-pill is-done">{counts.done} mastered</span>
				<span className="mst-pill is-here">{counts.todo} to do</span>
				<span className="mst-pill is-faint">{counts.locked} locked</span>
			</div>

			<div className={`mst-tree-frame${full ? " is-full" : ""}${spot ? " has-panel" : ""}`}>
				<nav className="mst-tree-nav" aria-label="Skill families">
					<h4>Atlas</h4>
					<button type="button" className={overview ? "is-on" : ""} onClick={() => open("overview")}>
						<span>Overview</span>
					</button>
					<button type="button" className={scope === "all" ? "is-on" : ""} onClick={() => open("all")}>
						<span>All skills</span>
						<small>{topics.size}</small>
					</button>
					<h4>Families</h4>
					{domains.map((d) => (
						<button key={d.id} type="button" className={scope === d.si ? "is-on" : ""} onClick={() => open(d.si)} style={{ ["--hue" as string]: d.hue }}>
							<i className="mst-dot" />
							<span>{d.skill.name}</span>
							<small>{d.pct}%</small>
						</button>
					))}
				</nav>

				<div className="mst-tree-main">
					<div className="mst-tree-tools">
						<div className="mst-tree-crumbs">
							<button type="button" onClick={() => open("overview")} disabled={overview}>Atlas</button>
							{!overview && (
								<>
									<ChevronRight size={14} />
									<strong>{scopeName}</strong>
								</>
							)}
						</div>
						<label className="mst-tree-search">
							<Search size={14} />
							<input
								type="search"
								value={q}
								placeholder="Search skills"
								aria-label="Search skills"
								onChange={(e) => setQ(e.target.value)}
								onKeyDown={(e) => {
									if (e.key !== "Enter" || !hits) return;
									if (hits.first) open(hits.first.si, hits.first.id);
									else if (hits.firstDomain) open(hits.firstDomain.si);
								}}
							/>
						</label>
						<div className="mst-tree-seg" role="group" aria-label="Links">
							<button type="button" className={mode === "focus" ? "is-on" : ""} aria-pressed={mode === "focus"} onClick={() => setMode("focus")} title="Show links only for the skill you point at">Focus</button>
							<button type="button" className={mode === "all" ? "is-on" : ""} aria-pressed={mode === "all"} onClick={() => setMode("all")} title="Always show every link">All links</button>
						</div>
						<button type="button" className="mst-tree-icon" aria-label={full ? "Exit full screen" : "Full screen"} onClick={() => setFull((f) => !f)}>
							{full ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
						</button>
					</div>

					<div className="mst-tree-stagewrap">
						<div className="mst-tree-zoom" role="group" aria-label="Zoom">
							<button type="button" aria-label="Zoom out" onClick={() => zoomBy(1 / 1.2)}>
								<Minus size={14} />
							</button>
							<button type="button" className="is-wide" aria-label="Fit to width" onClick={() => setZoom(fit)}>
								<Maximize2 size={12} /> {Math.round(scale * 100)}%
							</button>
							<button type="button" aria-label="Zoom in" onClick={() => zoomBy(1.2)}>
								<Plus size={14} />
							</button>
						</div>
						<ul className="mst-tree-legend" aria-label="Legend">
							<li><i className="is-line" /> need met</li>
							<li><i className="is-line is-dashed" /> not met yet</li>
						</ul>
						<div
							ref={host}
							className="mst-tree-diagram"
							onPointerDown={(e) => {
								if (e.pointerType === "mouse" && host.current) drag.current = { x: e.clientX, y: e.clientY, left: host.current.scrollLeft, top: host.current.scrollTop, moved: false };
							}}
							onPointerMove={(e) => {
								const d = drag.current;
								if (!d || !host.current) return;
								if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 5) d.moved = true;
								if (d.moved) {
									host.current.scrollLeft = d.left - (e.clientX - d.x);
									host.current.scrollTop = d.top - (e.clientY - d.y);
								}
							}}
							onPointerUp={() => setTimeout(() => (drag.current = null), 0)}
							onMouseLeave={() => {
								setHover(null);
								drag.current = null;
							}}
						>
							<div className="mst-tree-sizer" style={{ width: size[0] * scale, height: size[1] * scale }}>
								<div className="mst-tree-canvas" style={{ width: size[0], height: size[1], transform: `scale(${scale})` }}>
									{Array.from({ length: stages }, (_, c) => (
										<div key={c} className="mst-tree-stage" style={{ left: PAD + c * (dims.w + dims.gx) - 8, width: dims.w + 16, height: size[1] - PAD }}>
											<span>{c === 0 ? "Stage 1 · Start here" : `Stage ${c + 1}`}</span>
										</div>
									))}
									<svg className={`mst-tree-edges is-${mode}`} width={size[0]} height={size[1]} aria-hidden="true">
										{links.map((l) => (
											<path key={`${l.from}>${l.to}`} d={curve(l)} className={`${l.met ? "" : "is-unmet "}${edgeOn(l) ? "is-on" : active && mode === "focus" ? "is-dim" : ""}`} />
										))}
									</svg>

									{overview
										? domains.map((d) => {
												const at = places.get(d.id)!;
												const done = d.mastered === d.count;
												const idle = !done && d.ready === 0;
												return (
													<button
														key={d.id}
														type="button"
														className={`mst-tree-card is-domain ${done ? "is-mastered" : idle ? "is-locked" : "is-progress"}${hits && !hits.set.has(d.id) ? " is-dim" : mode === "focus" && !lit(d.id) ? " is-dim" : ""}`}
														style={{ left: at.x, top: at.y, width: dims.w, height: dims.h, ["--hue" as string]: d.hue }}
														aria-label={`${d.skill.name}: ${d.pct}% mastery, ${d.mastered} of ${d.count} skills mastered. Open`}
														onMouseEnter={() => setHover(d.id)}
														onFocus={() => setHover(d.id)}
														onBlur={() => setHover(null)}
														onClick={() => !drag.current?.moved && open(d.si)}
													>
														<Ring pct={d.pct} size={60}>{done ? <Check size={20} strokeWidth={2.6} /> : <b>{d.pct}%</b>}</Ring>
														<span className="mst-tree-body">
															<strong>{d.skill.name}</strong>
															<span className="mst-tree-sub">{d.mastered} of {d.count} skills mastered</span>
															<span className="mst-tree-sub">{d.next ? `Next: ${d.next.topic.name}` : done ? "All done" : "Needs other families first"}</span>
														</span>
														<ChevronRight className="mst-tree-go" size={16} />
													</button>
												);
											})
										: shown.map((n) => {
												const at = places.get(n.id)!;
												const Icon = ICON[n.status];
												const pct = percent(n.topic);
												const outside = (into.get(n.id) ?? []).filter((e) => topics.get(e.from)!.si !== n.si);
												return (
													<button
														key={n.id}
														type="button"
														className={`mst-tree-card is-${n.status}${n.id === picked ? " is-picked" : ""}${hits && !hits.set.has(n.id) ? " is-dim" : mode === "focus" && !lit(n.id) ? " is-dim" : ""}`}
														style={{ left: at.x, top: at.y, width: dims.w, height: dims.h, ["--hue" as string]: n.hue }}
														title={outside.length ? `Also needs: ${outside.map((e) => topics.get(e.from)!.topic.name).join(", ")}` : undefined}
														aria-label={`${n.topic.name}, ${n.skill.name}: ${n.assessed ? `${pct}%` : "not assessed"}, ${LABEL[n.status]}`}
														aria-pressed={n.id === picked}
														onMouseEnter={() => setHover(n.id)}
														onFocus={() => setHover(n.id)}
														onBlur={() => setHover(null)}
														onClick={() => !drag.current?.moved && pick(n.id)}
													>
														<Ring pct={pct} size={40}>{n.status === "locked" ? <Lock size={14} /> : n.status === "mastered" ? <Check size={16} strokeWidth={2.6} /> : n.assessed ? <b>{pct}%</b> : <b>–</b>}</Ring>
														<span className="mst-tree-body">
															<strong>{n.topic.name}</strong>
															<span className="mst-tree-sub">
																<Icon size={11} strokeWidth={2.6} /> {n.status === "ready" ? "Ready · not assessed" : LABEL[n.status]}
																{scope === "all" && <em> · {n.skill.name}</em>}
															</span>
														</span>
														{outside.length > 0 && <span className="mst-tree-ext">↗ {outside.length}</span>}
													</button>
												);
											})}
								</div>
							</div>
						</div>
					</div>
				</div>

				{spot && (
					<aside className="mst-tree-panel" aria-label={`${spot.topic.name} details`}>
						<button type="button" className="mst-tree-close" aria-label="Close" onClick={() => setPicked(null)}>
							<X size={16} />
						</button>
						<span className="mst-tree-eyebrow">{spot.skill.name}</span>
						<h3>{spot.topic.name}</h3>
						<p className="mst-pills">
							<span className="mst-tree-pct">{percent(spot.topic)}%</span>
							<span className={`mst-pill is-${TONE[spot.status]}`}>{LABEL[spot.status]}</span>
							{spot.topic.gateway && <span className="mst-pill">Gateway</span>}
						</p>
						<p className="mst-tree-reason">{spot.topic.reason}.</p>
						<dl className="mst-tree-facts">
							<div>
								<dt>Level</dt>
								<dd>
									{spot.topic.shown_level} of {spot.topic.required_level}
								</dd>
							</div>
							<div>
								<dt>Answers</dt>
								<dd>{spot.topic.items ? `${spot.topic.correct}/${spot.topic.items} right` : "None yet"}</dd>
							</div>
							<div>
								<dt>Modules</dt>
								<dd>
									{spot.topic.modules_finished}/{spot.topic.modules_total} done
								</dd>
							</div>
						</dl>
						{spot.topic.next_check && (spot.status === "mastered" || spot.status === "refresh") && <p className="mst-note">Next re-check: {fmtDate(spot.topic.next_check)}.</p>}
						<TopicList title="Needs first" items={(into.get(spot.id) ?? []).map((e) => [e.from, e.level] as const)} topics={topics} onPick={pick} empty="Nothing: start any time." />
						<TopicList title="Opens" items={(out.get(spot.id) ?? []).map((e) => [e.to, null] as const)} topics={topics} onPick={pick} />
						<div className="mst-tree-actions">
							{spot.topic.quiz_count > 0 && (
								<Link className="mst-button" to={`/practice/quiz/${encodeURIComponent(spot.id)}${spot.status === "refresh" ? "?purpose=recheck" : ""}`}>
									{spot.status === "refresh" ? "Re-check" : spot.status === "mastered" ? "Check again" : "Take a check"}
								</Link>
							)}
							{spot.topic.task_count > 0 && <Link to={`/practice/tasks/${encodeURIComponent(spot.id)}`}>Hands-on ({spot.topic.task_count})</Link>}
						</div>
					</aside>
				)}
			</div>
		</section>
	);
}

function TopicList({ title, items, topics, onPick, empty }: { title: string; items: (readonly [string, number | null])[]; topics: Map<string, Topic>; onPick(id: string): void; empty?: string }) {
	if (!items.length && !empty) return null;
	return (
		<div className="mst-tree-list">
			<h4>{title}</h4>
			{items.length ? (
				<ul>
					{items.map(([id, level]) => {
						const t = topics.get(id)!;
						return (
							<li key={id}>
								<button type="button" onClick={() => onPick(id)}>
									<span>{t.topic.name}</span>
									<small>
										<span className={`mst-pill is-${TONE[t.status]}`}>{t.assessed ? `${percent(t.topic)}% · ` : ""}{LABEL[t.status]}</span>
										{level !== null && ` needs level ${level}`}
										{` · ${t.skill.name}`}
									</small>
								</button>
							</li>
						);
					})}
				</ul>
			) : (
				<p className="mst-note">{empty}</p>
			)}
		</div>
	);
}
