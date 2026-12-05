/** The case room's other views, in the template's markup: the dossier, the evidence board, the suspects, the
 * records, the verdict and the final report. Everything shown is what the server has released for this student. */
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { Markdown } from "@/components/markdown";
import { learnApi, type BoardItem, type CaseRoom, type RoomPerson, type RoomTable } from "@/lib/learn";
import { Portrait, ResultTable, Rich } from "./ui";
import { fmtTime, pad, parseCsv } from "./util";

const BOARD_W = 1280,
	BOARD_H = 760;

export type OpenModal = (title: string, body: ReactNode) => void;

const afterLabel = (room: CaseRoom, after: number | "v") => {
	if (after === "v") return "Added at the verdict.";
	if (!after) return "On file from the start.";
	const ch = room.chapters.find((c) => c.chapter === after);
	return ch ? `Recovered in case file ${pad(after)} · ${ch.short_title} (${ch.concept})` : "";
};

// ── the dossier ──────────────────────────────────────────────────────────────

export function Dossier({ room, full, go }: { room: CaseRoom; full: boolean; go(key: string): void }) {
	const b = room.brief;
	const subject = room.people[0];
	const next = room.chapters.find((c) => c.id === room.next);
	const open = room.tables.filter((t) => t.open).map((t) => t.name);
	return (
		<div className={`dossier ${full ? "rise" : ""}`}>
			<span className="tab">CASE FILE #{b.case_no ?? "—"}</span>
			<span className="stamp" style={{ position: "absolute", right: "clamp(16px,3vw,36px)", top: "clamp(16px,3vw,32px)" }}>
				{room.closed ? "Closed" : (b.stamp ?? "Open")}
			</span>
			<div className="fileno">
				CASE FILE #{b.case_no ?? "—"}
				{b.org ? ` · ${b.org}` : ""}
			</div>
			<h2>{room.title}</h2>
			<div className="dossier-grid">
				<div>
					{b.facts && (
						<dl className="facts">
							{b.facts.map(([k, v]) => (
								<FactRow key={k} k={k} v={v} />
							))}
							<dt>Status</dt>
							<dd>{room.closed ? "Closed" : "Open — assigned to you"}</dd>
						</dl>
					)}
					<Markdown>{room.intro_md}</Markdown>
					{b.objective && <div className="objective">Objective: {b.objective}</div>}
					<p className="records">
						How it works: read the case note, write one SQL query, test it on the sample records as often as you like, then file it. A filed query is checked on the sample and on
						hidden records from the same story; only one that returns the right rows on both closes the case file. Notes cost {room.score.rules.hint} points and a missed filing{" "}
						{room.score.rules.miss}.
					</p>
					<p className="records">Records released now: {open.join(" · ") || "none"}</p>
				</div>
				<figure className="polaroid">
					<Portrait person={subject} keyName="subject" />
					<figcaption>{subject?.name ?? "Unknown"}</figcaption>
				</figure>
			</div>
			<div className="next">
				{full ? (
					<button type="button" className="btn primary" onClick={() => go(next ? `ch-${next.chapter}` : "report")}>
						Enter the investigation
					</button>
				) : next ? (
					<button type="button" className="btn primary" onClick={() => go(`ch-${next.chapter}`)}>
						Return to case file {pad(next.chapter)} · {next.short_title}
					</button>
				) : (
					<button type="button" className="btn primary" onClick={() => go("report")}>
						Open the final report
					</button>
				)}
			</div>
		</div>
	);
}

function FactRow({ k, v }: { k: string; v: string }) {
	return (
		<>
			<dt>{k}</dt>
			<dd>{v}</dd>
		</>
	);
}

// ── the evidence board ───────────────────────────────────────────────────────

function ItemInner({ i, room }: { i: BoardItem; room: CaseRoom }) {
	if (i.kind === "photo") {
		const p = room.people.find((x) => x.key === i.person);
		return (
			<>
				<div className="ph">
					<Portrait person={p} keyName={i.person} />
					<div className="cap">{i.cap}</div>
					<div className="sub">{i.sub}</div>
				</div>
				{i.ring && <span className="ring" />}
				{i.stamp && (
					<div className="stamps">
						<span className={`stamp ${i.stamp.tone}`}>{i.stamp.text}</span>
					</div>
				)}
			</>
		);
	}
	if (i.kind === "doc")
		return (
			<div className="doc">
				<div className="hd">
					<Rich text={i.head} />
				</div>
				<div className="tt">
					<Rich text={i.title} />
				</div>
				<div className="bd">
					<Rich text={i.body} />
				</div>
				{i.hand && (
					<div className="hand">
						<Rich text={i.hand} />
					</div>
				)}
			</div>
		);
	if (i.kind === "note")
		return (
			<div className={`nt ${i.color ?? "yellow"}`}>
				<Rich text={i.hand} />
			</div>
		);
	if (i.kind === "log")
		return (
			<div className="lg">
				<div className="hd">
					<Rich text={i.head} />
				</div>
				<table>
					<tbody>
						{(i.rows ?? []).map((r, k) => (
							<tr key={k}>
								{r.map((x, j) => (
									<td key={j}>{x}</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
				{i.hand && (
					<div className="hand">
						<Rich text={i.hand} />
					</div>
				)}
			</div>
		);
	return (
		<>
			<div className="rc">
				<div className="hd">
					<Rich text={i.head} />
				</div>
				{(i.lines ?? []).map((l, k) => (
					<div key={k}>
						<Rich text={l} />
					</div>
				))}
			</div>
			{i.hand && (
				<div className="hand" style={{ color: "#f6e3b8", textShadow: "0 1px 2px #000" }}>
					<Rich text={i.hand} />
				</div>
			)}
		</>
	);
}

const itemLabel = (i: BoardItem) => (i.kind === "photo" ? `${i.cap}, ${i.sub ?? ""}` : (i.title || i.head || i.hand || "").replace(/\*\*/g, "").replace(/\n/g, " "));

/** The order things were found in: from the start, then by case file, the verdict last. */
const ORDER = (a: number | "v") => (a === "v" ? 999 : a);

export function PersonCard({ p, plain }: { p: RoomPerson; plain?: boolean }) {
	return (
		<article className="person" style={plain ? { boxShadow: "none" } : undefined}>
			<Portrait person={p} />
			<div>
				<h3>{p.name}</h3>
				<div className="occ">{p.role}</div>
				<span className={`st ${p.status.tone || "grey"}`}>{p.status.text}</span>
				{p.facts.length > 0 && (
					<ul>
						{p.facts.map((f, k) => (
							<li key={k}>{f}</li>
						))}
					</ul>
				)}
				{p.statement && <q>{p.statement}</q>}
			</div>
		</article>
	);
}

function openEvidence(room: CaseRoom, i: BoardItem, modal: OpenModal) {
	if (i.kind === "photo") {
		const p = room.people.find((x) => x.key === i.person);
		modal("Photograph", p ? <PersonCard p={p} plain /> : <p>{i.cap}</p>);
		return;
	}
	modal(
		"Evidence document",
		<div className="doc-full">
			{i.head && (
				<div style={{ fontWeight: 700, letterSpacing: ".08em", color: "var(--red)" }}>
					<Rich text={i.head} />
				</div>
			)}
			{i.title && (
				<h3 style={{ fontFamily: "var(--f-disp)", fontWeight: 400, fontSize: 24, margin: ".2em 0" }}>
					<Rich text={i.title} />
				</h3>
			)}
			{i.body && (
				<p>
					<Rich text={i.body} />
				</p>
			)}
			{i.rows && (
				<div className="rtbl">
					<table>
						<tbody>
							{i.rows.map((r, k) => (
								<tr key={k}>
									{r.map((x, j) => (
										<td key={j}>{x}</td>
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			)}
			{i.lines && (
				<p style={{ fontFamily: "var(--f-mono)", fontSize: 14 }}>
					{i.lines.map((l, k) => (
						<span key={k}>
							{k > 0 && <br />}
							<Rich text={l} />
						</span>
					))}
				</p>
			)}
			{i.kind === "note" && (
				<p className="hand">
					<Rich text={i.hand} />
				</p>
			)}
			{i.kind !== "note" && i.hand && (
				<p className="hand">
					<Rich text={i.hand} />
				</p>
			)}
			<p className="note-small">{afterLabel(room, i.after)}</p>
		</div>,
	);
}

export function Board({ room, modal, seen, reduce }: { room: CaseRoom; modal: OpenModal; seen: Set<string>; reduce: boolean }) {
	const [zoom, setZoom] = useState<"fit" | "1">("fit");
	const wrap = useRef<HTMLDivElement>(null);
	const size = useRef<HTMLDivElement>(null);
	const board = useRef<HTMLDivElement>(null);
	const { items, links } = room.board;
	const byId = Object.fromEntries(items.map((i) => [i.id, i]));

	useLayoutEffect(() => {
		const w = wrap.current;
		if (!w) return;
		const fit = () => {
			const W = w.clientWidth;
			let s = zoom === "1" ? 1 : Math.min(1, W / BOARD_W);
			if (zoom !== "1" && W < 700) s = Math.max(s, 0.62);
			if (board.current) board.current.style.transform = `scale(${s})`;
			if (size.current) {
				size.current.style.width = `${BOARD_W * s}px`;
				size.current.style.height = `${BOARD_H * s}px`;
			}
		};
		const ro = new ResizeObserver(fit);
		ro.observe(w);
		fit();
		return () => ro.disconnect();
	}, [zoom]);

	// what this visit pins for the first time comes in one by one, 180ms apart; then the strings are drawn
	const fresh = reduce ? [] : items.filter((i) => !seen.has(i.id) && i.after !== 0).map((i) => i.id);
	const delay = fresh.length * 180;
	const pin = (i: BoardItem) => [i.x + i.w / 2, i.y + 2];
	const order = [...items].sort((a, b) => ORDER(a.after) - ORDER(b.after));
	return (
		<>
			<div className="ch-head">
				<div>
					<div className="k">CASE FILE #{room.brief.case_no ?? "—"}</div>
					<h2>Evidence board</h2>
				</div>
				<span className="pill">
					{items.length} items · {links.length} strings
				</span>
			</div>
			<div className="board-tools">
				<span className="small muted">Select any item to inspect it. New evidence is pinned each time you close a case file.</span>
				<span className="sp" />
				<button type="button" className={`btn small ${zoom === "fit" ? "" : "ghost"}`} aria-pressed={zoom === "fit"} onClick={() => setZoom("fit")}>
					Fit
				</button>
				<button type="button" className={`btn small ${zoom === "1" ? "" : "ghost"}`} aria-pressed={zoom === "1"} onClick={() => setZoom("1")}>
					100%
				</button>
			</div>
			<div className="board-wrap" ref={wrap}>
				<div className="board-size" ref={size}>
					<div className="board" ref={board}>
						{items.map((i) => {
							const isNew = fresh.includes(i.id);
							const d = isNew ? (fresh.indexOf(i.id) + 1) * 180 : 0;
							return (
								<button
									type="button"
									key={i.id}
									className={`bi${isNew ? " new" : ""}`}
									style={{ left: i.x, top: i.y, width: i.w, ["--r" as string]: `${i.tilt ?? 0}deg`, transform: `rotate(${i.tilt ?? 0}deg)`, animationDelay: `${d}ms` }}
									aria-label={itemLabel(i)}
									onClick={() => openEvidence(room, i, modal)}
								>
									<span className="pin" />
									<ItemInner i={i} room={room} />
								</button>
							);
						})}
						<svg className="strings" viewBox={`0 0 ${BOARD_W} ${BOARD_H}`} aria-hidden="true">
							{links.map((l) => {
								const a = byId[l.from],
									b = byId[l.to];
								if (!a || !b) return null;
								const [x1, y1] = pin(a),
									[x2, y2] = pin(b);
								const dist = Math.hypot(x2 - x1, y2 - y1),
									sag = 18 + dist * 0.07;
								const isNew = !seen.has(`${l.from}>${l.to}`) && !reduce;
								return (
									<path
										key={`${l.from}>${l.to}`}
										d={`M${x1} ${y1} Q${(x1 + x2) / 2} ${(y1 + y2) / 2 + sag} ${x2} ${y2}`}
										className={`${l.style || ""} ${isNew ? "new" : ""}`}
										style={{ ["--len" as string]: Math.ceil(dist * 1.08), animationDelay: `${400 + delay}ms` }}
									/>
								);
							})}
						</svg>
						{items.length <= 1 && <div className="board-empty">Close case file 01 to start pinning evidence.</div>}
					</div>
				</div>
			</div>
			<h3 className="sect-h">Evidence in order of discovery</h3>
			<div className="evlist">
				{order.map((i) => (
					<button type="button" className="evcard" key={i.id} onClick={() => openEvidence(room, i, modal)}>
						<span className="k">{i.after === "v" ? "VERDICT" : i.after ? `CASE FILE ${pad(i.after)}` : "FROM THE START"}</span>
						<span className="t">{itemLabel(i).trim()}</span>
					</button>
				))}
			</div>
		</>
	);
}

// ── suspects ─────────────────────────────────────────────────────────────────

export function Suspects({ room }: { room: CaseRoom }) {
	return (
		<>
			<div className="ch-head">
				<div>
					<div className="k">CASE FILE #{room.brief.case_no ?? "—"}</div>
					<h2>Suspect dossier</h2>
				</div>
				<span className="pill">{room.people.length} on file</span>
			</div>
			<p className="lede">Everyone the records have pointed at so far. Entries grow as you close case files.</p>
			<div className="persons">
				{room.people.map((p) => (
					<PersonCard key={p.key} p={p} />
				))}
			</div>
			{room.people.length <= 1 && <p className="muted" style={{ marginTop: 18 }}>No suspects yet. The records come first.</p>}
		</>
	);
}

// ── the records ──────────────────────────────────────────────────────────────

const peeks = new Map<string, Promise<ReturnType<typeof parseCsv>>>();

/** The first rows of a table's sample CSV: read from the chapter that first uses it. Free; never an attempt. */
function peekTable(t: RoomTable) {
	const key = `${t.file_from}/${t.name}`;
	if (!peeks.has(key)) {
		const p = learnApi.fileText(t.file_from, `${t.name}.csv`).then((text) => parseCsv(text, 6));
		p.catch(() => peeks.delete(key));
		peeks.set(key, p);
	}
	return peeks.get(key)!;
}

export function PeekBody({ t }: { t: RoomTable }) {
	const [data, setData] = useState<ReturnType<typeof parseCsv> | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		let live = true;
		peekTable(t).then(
			(d) => live && setData(d),
			(e: Error) => live && setError(e.message),
		);
		return () => {
			live = false;
		};
	}, [t]);
	return (
		<>
			<div className="out-head">
				<span>SELECT * FROM {t.name} LIMIT 6</span>
				<span>{data ? `${data.total} rows in the sample · peek, not an attempt` : "peek · not an attempt"}</span>
			</div>
			{error ? <p>{error}</p> : data ? <ResultTable columns={data.columns} rows={data.rows} label={`First rows of ${t.name}`} /> : <p className="small muted">Fetching the records…</p>}
		</>
	);
}

export function Records({ room }: { room: CaseRoom }) {
	const [peek, setPeek] = useState<RoomTable | null>(null);
	const out = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (peek) out.current?.scrollIntoView({ block: "nearest" });
	}, [peek]);
	const open = room.tables.filter((t) => t.open).length;
	return (
		<>
			<div className="ch-head">
				<div>
					<div className="k">{room.brief.org ?? "THE RECORDS"}</div>
					<h2>The records</h2>
				</div>
				<span className="pill">
					{open} of {room.tables.length} record sets
				</span>
			</div>
			<p className="lede">
				DuckDB, read-only. Each case file releases the tables it needs. Peek shows the first six rows of the sample and never counts as an attempt.
			</p>
			<div className="dbgrid">
				{room.tables.map((t) =>
					t.open ? (
						<div className="dbcard" key={t.name}>
							<h3>{t.name}</h3>
							{t.about && <p className="about">{t.about}</p>}
							<ul className="meaning">
								{t.columns.map((c) => (
									<li key={c.name}>
										<code>{c.name}</code>
										{c.meaning}
									</li>
								))}
							</ul>
							<button type="button" className="btn small" onClick={() => setPeek(t)}>
								Peek
							</button>
						</div>
					) : (
						<div className="dbcard locked" key={t.name}>
							<h3>Sealed record set</h3>
							<p className="small muted" style={{ margin: 0 }}>
								Released when the investigation needs it.
							</p>
						</div>
					),
				)}
			</div>
			<div className="peekout" ref={out}>
				{peek && (
					<>
						<h3 className="sect-h">Peek · {peek.name}</h3>
						<PeekBody t={peek} />
					</>
				)}
			</div>
		</>
	);
}

// ── the verdict ──────────────────────────────────────────────────────────────

export function VerdictView({ room, go }: { room: CaseRoom; go(key: string): void }) {
	const v = room.verdict;
	if (!v) return <p className="muted">The verdict opens once every case file is closed.</p>;
	const culprit = room.people.find((p) => p.key === v.culprit);
	const concept = (n: number) => room.chapters.find((c) => c.chapter === n)?.concept ?? "";
	return (
		<div className="verdict">
			<div className="closed">
				<span className="stamp">Case closed</span>
				<span className="small muted">
					Case file #{room.brief.case_no} · {room.title}
				</span>
			</div>
			<section className="killer">
				<figure className="polaroid" style={{ margin: 0 }}>
					<Portrait person={culprit} keyName={v.culprit} />
					<figcaption>{v.short ?? v.name}</figcaption>
				</figure>
				<div>
					<div className="k">{v.question}</div>
					<h2>{v.name}</h2>
					{v.role && <p className="small muted" style={{ margin: "0 0 .6em" }}>{v.role}</p>}
					<p style={{ maxWidth: "60ch", color: "#d9cfbd" }}>
						<Rich text={v.intro} />
					</p>
				</div>
			</section>
			<h3 className="sect-h">How the records established it</h3>
			<ol className="chain">
				{v.chain.map((x, k) => (
					<li key={k}>
						<span>
							<Rich text={x.text} />
						</span>
						<span className="ref">
							File {pad(x.chapter)} · {concept(x.chapter)}
						</span>
					</li>
				))}
			</ol>
			<div className="two">
				<div>
					<h3 className="sect-h">Motive</h3>
					<div className="motive">
						<Rich text={v.motive} />
					</div>
				</div>
				<div>
					<h3 className="sect-h">Timeline</h3>
					<ol className="timeline">
						{v.timeline.map((t, k) => (
							<li key={k}>
								<time>{t.t}</time>
								<Rich text={t.e} />
							</li>
						))}
					</ol>
				</div>
			</div>
			<h3 className="sect-h">Your investigation</h3>
			<dl className="kv" style={{ maxWidth: 420 }}>
				<dt>Case score</dt>
				<dd>
					{room.score.xp} / {room.score.max}
				</dd>
				<dt>Rank</dt>
				<dd className="rank">{room.score.rank}</dd>
				<dt>Notes used</dt>
				<dd>{room.chapters.reduce((a, c) => a + c.hints_paid, 0)}</dd>
				<dt>Missed submits</dt>
				<dd>{room.chapters.reduce((a, c) => a + c.misses, 0)}</dd>
			</dl>
			<div className="next" style={{ marginTop: 22 }}>
				<button type="button" className="btn primary" onClick={() => go("report")}>
					File the final report
				</button>
			</div>
		</div>
	);
}

// ── the final report ─────────────────────────────────────────────────────────

export function Report({ room, go }: { room: CaseRoom; go(key: string): void }) {
	const v = room.verdict;
	const solved = room.chapters.filter((c) => c.state === "solved");
	const struggled = room.chapters.filter((c) => c.state === "solved" && (c.hints_paid >= 2 || c.misses >= 3));
	return (
		<>
			<div className="ch-head">
				<div>
					<div className="k">CASE CLOSURE</div>
					<h2>Final case report</h2>
				</div>
				<span className={`pill ${room.closed ? "done" : ""}`}>{room.closed ? "Case closed" : `${room.solved} of ${room.total} closed`}</span>
			</div>
			<article className="report">
				<div className="fileno" style={{ fontWeight: 700, letterSpacing: ".12em", color: "var(--red)" }}>
					CASE FILE #{room.brief.case_no}
					{room.brief.org ? ` · ${room.brief.org}` : ""} · {room.closed ? "CLOSED" : "OPEN"}
				</div>
				<h2>{room.title}</h2>
				<div className="sum">
					<div>
						<b>{room.score.xp}</b>
						<span>Case score / {room.score.max}</span>
					</div>
					<div>
						<b>{room.score.rank ?? "—"}</b>
						<span>Rank</span>
					</div>
					<div>
						<b>
							{room.solved}/{room.total}
						</b>
						<span>Case files closed</span>
					</div>
					<div>
						<b>{room.chapters.reduce((a, c) => a + c.hints_paid, 0)}</b>
						<span>Notes used</span>
					</div>
				</div>
				{room.brief.objective && (
					<>
						<h3>The question</h3>
						<p>{room.brief.objective}</p>
					</>
				)}
				{room.people.length > 0 && (
					<>
						<h3>People on file</h3>
						<div className="rtbl">
							<table>
								<thead>
									<tr>
										<th>Name</th>
										<th>Role</th>
										<th>Outcome</th>
									</tr>
								</thead>
								<tbody>
									{room.people.map((p) => (
										<tr key={p.key}>
											<td>{p.name}</td>
											<td>{p.role}</td>
											<td>{p.status.text}</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					</>
				)}
				{v && (
					<>
						<h3>Finding</h3>
						<p>
							<b>{v.name}</b>
							{v.role ? `, ${v.role}` : ""}. <Rich text={v.motive_short ?? v.motive} />
						</p>
						<h3>How the records established it</h3>
						<ol>
							{v.chain.map((x, k) => (
								<li key={k}>
									<Rich text={x.text} />
								</li>
							))}
						</ol>
					</>
				)}
				<h3>Investigation record</h3>
				<div className="rtbl">
					<table>
						<thead>
							<tr>
								<th>Case file</th>
								<th>SQL</th>
								<th>Result</th>
								<th>Score</th>
								<th>Notes</th>
								<th>Missed</th>
								<th>Time</th>
							</tr>
						</thead>
						<tbody>
							{room.chapters.map((c) => (
								<tr key={c.id}>
									<td>
										{pad(c.chapter)} · {c.short_title}
									</td>
									<td>{c.concept}</td>
									<td>{c.state === "solved" ? "Closed" : c.state === "tried" ? "In progress" : "Not started"}</td>
									<td className="n">{c.state === "solved" ? c.xp : "—"}</td>
									<td className="n">{c.hints_paid}</td>
									<td className="n">{c.misses}</td>
									<td className="n">{fmtTime(c.seconds)}</td>
								</tr>
							))}
						</tbody>
					</table>
				</div>
				<h3>Evidence recovered</h3>
				{solved.length ? (
					<ul>
						{solved.map((c) => (
							<li key={c.id}>
								<b>File {pad(c.chapter)}:</b> {c.clue?.text}
							</li>
						))}
					</ul>
				) : (
					<p>Nothing yet.</p>
				)}
				<h3>SQL shown</h3>
				<p>{solved.map((c) => c.concept).join(" · ") || "—"}</p>
				{struggled.length > 0 && (
					<p className="note-small">Worth more practice: {struggled.map((c) => c.concept).join(", ")} (two or more notes, or three or more missed submits).</p>
				)}
				{room.debriefs.length > 0 && (
					<>
						<h3>Written debriefs</h3>
						<p className="note-small">The report's written part: explain in your own words what the queries showed. Each is marked against a written guide.</p>
						<ul className="debrief-list">
							{room.debriefs.map((d) => (
								<li key={d.id}>
									<Link to={`/practice/q/${encodeURIComponent(d.id)}`}>{d.title}</Link> {d.state === "done" ? "· written" : `· after case file ${pad(d.after_chapter ?? 0)}`}
								</li>
							))}
						</ul>
					</>
				)}
				<p className="note-small">
					The case score is for this room only. Your Mastery counts each case file's first full submit, as for any SQL task.
				</p>
				{!room.closed && (
					<div className="next">
						<button type="button" className="btn primary" onClick={() => go(`ch-${room.chapters.find((c) => c.id === room.next)?.chapter ?? 1}`)}>
							Back to the open case file
						</button>
					</div>
				)}
			</article>
		</>
	);
}
