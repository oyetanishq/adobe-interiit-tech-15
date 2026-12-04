/**
 * Mastery's "Skill tree" tab: the goal's topics drawn by Mermaid as a top-down flowchart, one box per skill, each
 * topic with the share of the level the goal needs that is shown, and the prerequisite links GET /api/me/mastery
 * sends (solid when what it needs is shown, dotted when not). A topic is
 *   mastered    the level the goal needs is shown (a due re-check is marked on it),
 *   in progress there is evidence or finished work, short of that level,
 *   ready       nothing yet, and everything it needs is shown up to the level the link asks,
 *   locked      something it needs is not.
 * Mermaid loads only when this tab opens, and draws again when the theme changes. Hovering a topic lights up all it
 * needs and all it opens; clicking one opens a panel that says why it is where it is and what to do about it.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { Maximize2, Minus, Plus, X } from "lucide-react";
import { fmtDate, type MasteryView, type SkillMastery, type TopicMastery } from "@/lib/learn";

type Status = "mastered" | "refresh" | "progress" | "ready" | "locked";
type Topic = { id: string; key: string; topic: TopicMastery; skill: SkillMastery; status: Status };
type Edge = { from: string; to: string; level: number };

const LABEL: Record<Status, string> = { mastered: "Mastered", refresh: "Re-check due", progress: "In progress", ready: "Ready to start", locked: "Locked" };
const TONE: Record<Status, string> = { mastered: "done", refresh: "soon", progress: "here", ready: "here", locked: "faint" };

// box colours for each status, as the page's pills: [fill, border, text], light then dark
const COLOURS: Record<Status, [string, string, string][]> = {
	mastered: [["#ecf6ef", "#b9d9c3", "#22583a"], ["#1a201c", "#2f4a37", "#8cc9a0"]],
	refresh: [["#faf4ea", "#e2cfb0", "#6b4a1a"], ["#201d17", "#4a3c28", "#d4b07c"]],
	progress: [["#edf2ff", "#b7c8ea", "#2f4677"], ["#1c1f27", "#34405a", "#a3bcef"]],
	ready: [["#ffffff", "#6f8fcf", "#2f4677"], ["#161616", "#6d93d8", "#a3bcef"]],
	locked: [["#f6f7fa", "#cfd6e2", "#7a8394"], ["#1b1b1d", "#33373e", "#7d8697"]],
};

function statusOf(t: TopicMastery, needs: Edge[], byId: Map<string, TopicMastery>): Status {
	if (t.state === "refresh") return "refresh";
	if (t.state === "mastered" || t.shown_level >= t.required_level) return "mastered";
	if (t.items > 0 || t.modules_finished > 0 || t.state !== "unknown") return "progress";
	return needs.every((p) => (byId.get(p.from)?.shown_level ?? 0) >= p.level) ? "ready" : "locked";
}

/** How much of the level the goal needs is shown */
const percent = (t: TopicMastery) => Math.round((Math.min(t.shown_level, t.required_level) / t.required_level) * 100);

/** Text Mermaid shows as is: no quotes, brackets or markup of its own */
const plain = (s: string) => s.replace(/["<>[\]{}|#;`]/g, " ").replace(/\s+/g, " ").trim();

function graph(view: MasteryView) {
	const all = view.skills.flatMap((s) => s.topics.map((t) => ({ t, s })));
	const byId = new Map(all.map(({ t }) => [t.topic_id, t]));
	const edges: Edge[] = (view.prerequisites ?? []).filter((p) => p.in_goal && byId.has(p.from) && byId.has(p.to) && p.from !== p.to);
	const into = new Map<string, Edge[]>();
	const out = new Map<string, Edge[]>();
	for (const e of edges) {
		into.set(e.to, [...(into.get(e.to) ?? []), e]);
		out.set(e.from, [...(out.get(e.from) ?? []), e]);
	}
	const topics = new Map<string, Topic>(all.map(({ t, s }, i) => [t.topic_id, { id: t.topic_id, key: `t${i}`, topic: t, skill: s, status: statusOf(t, into.get(t.topic_id) ?? [], byId) }]));
	return { topics, edges, into, out };
}

function source(view: MasteryView, topics: Map<string, Topic>, edges: Edge[], dark: boolean): string {
	const lines = ["flowchart TD"];
	view.skills.forEach((s, i) => {
		lines.push(`  subgraph s${i}["${plain(s.name)}"]`, "    direction TB");
		for (const t of s.topics) {
			const n = topics.get(t.topic_id)!;
			lines.push(`    ${n.key}["<b>${plain(t.name)}</b><br/><b>${percent(t)}%</b> · ${LABEL[n.status]}"]`, `    class ${n.key} ${n.status}`);
		}
		lines.push("  end");
	});
	edges.forEach((e) => {
		const a = topics.get(e.from)!;
		const met = a.topic.shown_level >= e.level;
		lines.push(`  ${a.key} ${met ? "-->" : "-.->"} ${topics.get(e.to)!.key}`);
	});
	for (const [status, pair] of Object.entries(COLOURS)) {
		const [fill, stroke, color] = pair[dark ? 1 : 0];
		const dash = status === "locked" ? ",stroke-dasharray:4 3" : "";
		const width = status === "ready" ? "1.6px" : "1px";
		lines.push(`  classDef ${status} fill:${fill},stroke:${stroke},stroke-width:${width},color:${color}${dash}`);
	}
	return lines.join("\n");
}

/** Everything reachable from a topic one way: all it needs, all the way back, or all it opens, all the way on */
function reach(id: string, step: Map<string, Edge[]>, next: (e: Edge) => string): Set<string> {
	const seen = new Set<string>();
	const stack = [id];
	while (stack.length) {
		for (const e of step.get(stack.pop()!) ?? []) {
			const n = next(e);
			if (!seen.has(n)) {
				seen.add(n);
				stack.push(n);
			}
		}
	}
	return seen;
}

const TITLE_INSET = 8;
const isDark = () => document.documentElement.dataset.theme === "dark";
let drawn = 0;

export default function SkillTree({ view }: { view: MasteryView }) {
	const { topics, edges, into, out } = useMemo(() => graph(view), [view]);
	const byKey = useMemo(() => new Map([...topics.values()].map((t) => [t.key, t])), [topics]);
	const host = useRef<HTMLDivElement>(null);
	const [dark, setDark] = useState(isDark);
	const [svg, setSvg] = useState<string | null>(null);
	const [failed, setFailed] = useState<string | null>(null);
	const [picked, setPicked] = useState<string | null>(null);
	const [hover, setHover] = useState<string | null>(null);
	const [natural, setNatural] = useState<[number, number] | null>(null);
	const [zoom, setZoom] = useState<number | null>(null); // null: the opening size, readable and as wide as fits
	const [room, setRoom] = useState(0);
	useEffect(() => {
		const el = host.current;
		if (!el) return;
		const watch = new ResizeObserver(() => setRoom(el.clientWidth));
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	const drag = useRef<{ x: number; y: number; left: number; top: number; moved: boolean } | null>(null);

	useEffect(() => {
		const watch = new MutationObserver(() => setDark(isDark()));
		watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
		const close = (e: KeyboardEvent) => e.key === "Escape" && setPicked(null);
		window.addEventListener("keydown", close);
		return () => {
			watch.disconnect();
			window.removeEventListener("keydown", close);
		};
	}, []);

	useEffect(() => {
		let live = true;
		(async () => {
			const { default: mermaid } = await import("mermaid");
			const font = getComputedStyle(document.body).fontFamily;
			mermaid.initialize({
				startOnLoad: false,
				securityLevel: "strict",
				theme: "base",
				fontFamily: font,
				themeVariables: dark
					? { fontFamily: font, fontSize: "13px", background: "#161616", primaryColor: "#1b1b1d", primaryTextColor: "#c7d2e7", lineColor: "#4b5566", clusterBkg: "#141518", clusterBorder: "#2a2f37", titleColor: "#929caf" }
					: { fontFamily: font, fontSize: "13px", background: "#ffffff", primaryColor: "#f6f7fa", primaryTextColor: "#202838", lineColor: "#9aa8bd", clusterBkg: "#f7f9fd", clusterBorder: "#dce4f0", titleColor: "#5d6678" },
				flowchart: { htmlLabels: true, curve: "basis", nodeSpacing: 22, rankSpacing: 44, padding: 9, useMaxWidth: false, wrappingWidth: 170, subGraphTitleMargin: { top: TITLE_INSET, bottom: 12 } },
			});
			const { svg } = await mermaid.render(`mst-tree-${++drawn}`, source(view, topics, edges, dark));
			if (live) {
				setSvg(svg);
				setFailed(null);
			}
		})().catch((e: unknown) => live && setFailed(e instanceof Error ? e.message : String(e)));
		return () => {
			live = false;
		};
	}, [view, topics, edges, dark]);

	// the drawn boxes and lines: which topic or link each one is
	const keyOf = (el: Element | null) => {
		const node = el?.closest("g.node");
		const m = node?.id.match(/flowchart-(t\d+)-/);
		return m ? byKey.get(m[1])?.id ?? null : null;
	};
	useEffect(() => {
		const root = host.current;
		if (!root || !svg) return;
		const drawing = root.querySelector("svg");
		// each skill's name in its box's top left corner, as far from the top as from the left (Mermaid keeps that strip free)
		root.querySelectorAll("g.cluster").forEach((c) => {
			const rect = c.querySelector(":scope > rect");
			const label = c.querySelector(":scope > g.cluster-label");
			if (rect && label) label.setAttribute("transform", `translate(${Number(rect.getAttribute("x")) + TITLE_INSET}, ${Number(rect.getAttribute("y")) + TITLE_INSET})`);
		});
		const box = drawing?.viewBox.baseVal;
		if (box) setNatural([box.width, box.height]);
		root.querySelectorAll<SVGGElement>("g.node").forEach((g) => {
			const id = keyOf(g);
			if (!id) return;
			g.setAttribute("tabindex", "0");
			g.setAttribute("role", "button");
			g.setAttribute("aria-label", `${topics.get(id)!.topic.name}, ${topics.get(id)!.skill.name}: ${percent(topics.get(id)!.topic)}%, ${LABEL[topics.get(id)!.status]}`);
		});
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [svg]);

	// light up the path through the hovered or picked topic
	const active = hover ?? picked;
	useEffect(() => {
		const root = host.current;
		if (!root || !svg) return;
		const needs = active ? reach(active, into, (e) => e.from) : new Set<string>();
		const opens = active ? reach(active, out, (e) => e.to) : new Set<string>();
		const lit = (id: string) => !active || id === active || needs.has(id) || opens.has(id);
		root.querySelectorAll<SVGGElement>("g.node").forEach((g) => {
			const id = keyOf(g);
			if (!id) return;
			g.classList.toggle("is-dim", !lit(id));
			g.classList.toggle("is-picked", id === picked);
		});
		root.querySelectorAll<SVGPathElement>("path.flowchart-link, .edgePaths path").forEach((p) => {
			const m = p.id.match(/L_(t\d+)_(t\d+)_/);
			if (!m) return;
			const a = byKey.get(m[1])?.id;
			const b = byKey.get(m[2])?.id;
			if (!a || !b) return;
			const on = !!active && (((b === active || needs.has(b)) && (a === active || needs.has(a))) || ((a === active || opens.has(a)) && opens.has(b)));
			p.classList.toggle("is-on", on);
			p.classList.toggle("is-dim", !!active && !on);
		});
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [svg, active, picked]);

	const counts = { done: 0, todo: 0, locked: 0 };
	topics.forEach((t) => (t.status === "mastered" || t.status === "refresh" ? counts.done++ : t.status === "locked" ? counts.locked++ : counts.todo++));
	const next = [...topics.values()].find((t) => t.status === "ready");
	const spot = picked ? topics.get(picked) : undefined;
	const pick = (id: string | null) => {
		setPicked((cur) => (cur === id ? null : id));
		// bring it to the middle of what the panel leaves visible
		const root = host.current;
		const key = id && topics.get(id)?.key;
		const g = key ? root?.querySelector(`g.node[id*="flowchart-${key}-"]`) : null;
		if (!root || !g) return;
		const box = g.getBoundingClientRect();
		const frame = root.getBoundingClientRect();
		const wide = root.clientWidth - (root.clientWidth > 700 ? 340 : 0);
		root.scrollTo({ left: root.scrollLeft + box.left - frame.left + box.width / 2 - wide / 2, top: root.scrollTop + box.top - frame.top + box.height / 2 - root.clientHeight / 2, behavior: "smooth" });
	};

	// zoom: the svg is drawn at its natural size and scaled by its width
	const fit = natural && room ? Math.min(1, (room - 36) / natural[0]) : 1;
	const scale = zoom ?? Math.max(fit, 0.72);
	const zoomBy = (f: number) => setZoom(Math.min(1.6, Math.max(0.3, Math.round(scale * f * 100) / 100)));
	useEffect(() => {
		const el = host.current?.querySelector("svg");
		if (el && natural) {
			el.setAttribute("width", String(natural[0] * scale));
			el.setAttribute("height", String(natural[1] * scale));
		}
	}, [svg, natural, scale]);

	return (
		<section className="mst-card mst-tree" aria-labelledby="mst-tree-title">
			<div className="mst-card-heading">
				<div>
					<h2 id="mst-tree-title">Skill tree</h2>
					<p>Topics unlock top to bottom: each needs the ones whose arrows run into it. A dotted arrow is a need not yet met.</p>
				</div>
				{next && (
					<button type="button" className="mst-button mst-tree-next" onClick={() => pick(next.id)}>
						Next up: {next.topic.name}
					</button>
				)}
			</div>
			<p className="mst-tree-counts">
				<span className="mst-pill is-done">{counts.done} mastered</span>
				<span className="mst-pill is-here">{counts.todo} to do</span>
				<span className="mst-pill is-faint">{counts.locked} locked</span>
			</p>

			<div className="mst-tree-frame">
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
					onClick={(e) => {
						if (drag.current?.moved) return;
						const id = keyOf(e.target as Element);
						if (id) pick(id);
					}}
					onKeyDown={(e) => {
						const id = keyOf(e.target as Element);
						if (id && (e.key === "Enter" || e.key === " ")) {
							e.preventDefault();
							pick(id);
						}
					}}
					onMouseOver={(e) => setHover(keyOf(e.target as Element))}
					onMouseLeave={() => {
						setHover(null);
						drag.current = null;
					}}
					dangerouslySetInnerHTML={svg ? { __html: svg } : undefined}
				/>
				{!svg && <p className="mst-note mst-tree-wait">{failed ? `The tree could not be drawn: ${failed}` : "Drawing your tree…"}</p>}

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
										<span className={`mst-pill is-${TONE[t.status]}`}>
											{percent(t.topic)}% · {LABEL[t.status]}
										</span>
										{level !== null && ` needs level ${level}`}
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
