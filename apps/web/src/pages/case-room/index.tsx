/**
 * The SQL case room (docs/assessment/sql-game/sql-case-room.md): a case's chapters played in the look of the template "The
 * Last Statement" (template/the-last-semester). Three screens: the intro (the investigator's office), the case
 * dossier, and the work screen: a rail of case files on the left, the open view under a window whose sky moves from
 * dusk to dawn as files close, and the case's intelligence on the right.
 *
 * The server decides everything shown (api/stories.room): which files are open, which tables are released, what
 * solving them has revealed. Queries are graded by the grader, as on the task page.
 *
 * /practice/cases/:caseId           the intro on a first visit, else the open case file
 * /practice/cases/:caseId/:view     brief | board | suspects | records | verdict | report | ch-N
 */
import "@fontsource/special-elite/latin-400.css";
import "@fontsource/courier-prime/latin-400.css";
import "@fontsource/courier-prime/latin-700.css";
import "@fontsource/caveat/latin-500.css";
import "@fontsource/caveat/latin-700.css";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "@/styles/case-room.css";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { store } from "@/lib/code-drafts";
import { learnApi, type CaseRoom, type RoomChapter } from "@/lib/learn";
import { campus, office, setStage, STAGES, stageFor } from "./art";
import { ChapterView } from "./chapter";
import { Icon } from "./icons";
import { Modal, Portrait } from "./ui";
import { pad } from "./util";
import { Board, Dossier, PeekBody, Records, Report, Suspects, VerdictView, type OpenModal } from "./views";

type Screen = "intro" | "brief" | "work";

const introKey = (caseId: string) => `case-room:intro:${caseId}`;
const seenKey = (caseId: string) => `case-room:seen:${caseId}`;

function useReducedMotion() {
	const [reduce, setReduce] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
	useEffect(() => {
		const m = window.matchMedia("(prefers-reduced-motion: reduce)");
		const on = () => setReduce(m.matches);
		m.addEventListener("change", on);
		return () => m.removeEventListener("change", on);
	}, []);
	return reduce;
}

export default function CaseRoomPage() {
	const { caseId = "", view } = useParams();
	const navigate = useNavigate();
	const reduce = useReducedMotion();
	const [room, setRoom] = useState<CaseRoom | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [screen, setScreen] = useState<Screen>(() => (view || store.get(introKey(caseId)) ? "work" : "intro"));
	const [drawer, setDrawer] = useState(false);
	const [modal, setModal] = useState<{ title: string; body: ReactNode } | null>(null);
	const [live, setLive] = useState("");
	const solvedBefore = useRef<Set<string> | null>(null);

	const announce = useCallback((t: string) => {
		setLive("");
		window.setTimeout(() => setLive(t), 30);
	}, []);

	const load = useCallback(
		() =>
			learnApi.caseRoom(caseId).then(
				(r) => {
					setRoom(r);
					setError(null);
					// a case file that has just closed: say so, for screen readers too
					const now = new Set(r.chapters.filter((c) => c.state === "solved").map((c) => c.id));
					const before = solvedBefore.current;
					if (before) {
						const fresh = r.chapters.find((c) => now.has(c.id) && !before.has(c.id));
						if (fresh) {
							announce(`Clue recovered. ${fresh.clue?.title || fresh.short_title}`);
							window.setTimeout(() => document.getElementById("clue")?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" }), 160);
						}
					}
					solvedBefore.current = now;
				},
				(e: Error) => setError(e.message),
			),
		[caseId, announce, reduce],
	);
	useEffect(() => {
		void load();
	}, [load]);

	const openModal: OpenModal = useCallback((title, body) => setModal({ title, body }), []);
	const closeModal = useCallback(() => setModal(null), []);

	const go = useCallback(
		(key: string) => {
			setDrawer(false);
			setModal(null);
			setScreen("work");
			store.set(introKey(caseId), "1");
			navigate(`/practice/cases/${encodeURIComponent(caseId)}/${key}`);
			window.scrollTo({ top: 0, behavior: "auto" });
		},
		[caseId, navigate],
	);

	// the address always names the view: a bare case address (or a locked file's) becomes the open file's, so a
	// solve doesn't move the student on before they have read the clue
	useEffect(() => {
		if (room && screen === "work" && (!view || !canGo(room, view)))
			navigate(`/practice/cases/${encodeURIComponent(caseId)}/${defaultView(room)}`, { replace: true });
	}, [room, screen, view, caseId, navigate]);

	useEffect(() => {
		const key = (e: KeyboardEvent) => {
			if (e.key === "Escape" && drawer && !modal) setDrawer(false);
		};
		window.addEventListener("keydown", key);
		return () => window.removeEventListener("keydown", key);
	}, [drawer, modal]);

	if (error && !room)
		return (
			<div className="case-room">
				<div className="loading">
					<div className="err">
						<p>{error}</p>
						<Link to="/practice/cases">Back to the cases</Link>
					</div>
				</div>
			</div>
		);
	if (!room)
		return (
			<div className="case-room">
				<div className="loading">Pulling the case file…</div>
			</div>
		);

	return (
		<div className="case-room">
			<div className="grain" aria-hidden="true" />
			<div className="sr" aria-live="polite">
				{live}
			</div>
			{screen === "intro" && <Intro room={room} reduce={reduce} onOpen={() => setScreen("brief")} />}
			{screen === "brief" && (
				<section id="brief" className={`screen ${reduce ? "" : "enter"}`} aria-label="Case briefing">
					<Dossier room={room} full go={go} />
				</section>
			)}
			{screen === "work" && (
				<Work room={room} view={view} go={go} reload={load} reduce={reduce} drawer={drawer} setDrawer={setDrawer} modal={openModal} />
			)}
			{modal && (
				<Modal title={modal.title} onClose={closeModal}>
					{modal.body}
				</Modal>
			)}
		</div>
	);
}

// ── the intro ────────────────────────────────────────────────────────────────

function Intro({ room, reduce, onOpen }: { room: CaseRoom; reduce: boolean; onOpen(): void }) {
	const scene = useRef<SVGSVGElement>(null);
	const b = room.brief;
	const html = useMemo(() => office(), []);
	useEffect(() => {
		const svg = scene.current;
		if (!svg) return;
		setStage(svg.querySelector<SVGSVGElement>("svg.hb"), stageFor(room.solved, room.total), true);
		const fit = () => {
			const narrow = window.innerWidth <= 860;
			svg.setAttribute("viewBox", narrow ? "700 60 820 700" : "0 0 1600 900");
			svg.setAttribute("preserveAspectRatio", narrow ? "xMidYMid slice" : "xMaxYMid slice");
		};
		fit();
		window.addEventListener("resize", fit);
		return () => window.removeEventListener("resize", fit);
	}, [room.solved, room.total]);
	const lines = b.lines?.length ? b.lines : room.intro_md.split(/\n\n+/).map((p) => p.replace(/\*\*/g, "").replace(/\n/g, " "));
	return (
		<section id="intro" className={`screen ${reduce ? "" : "enter"}`} aria-labelledby="intro-title">
			<svg ref={scene} className="scene" viewBox="0 0 1600 900" preserveAspectRatio="xMaxYMid slice" aria-hidden="true" dangerouslySetInnerHTML={{ __html: html }} />
			<div className="shade" aria-hidden="true" />
			<div className="intro-copy">
				<Link to="/practice/cases" className="back">
					← All cases
				</Link>
				{b.tag && <div className="case-tag">{b.tag}</div>}
				<h1 id="intro-title">{room.title}</h1>
				{b.tagline && <p className="sub">{b.tagline}</p>}
				{b.when && <p className="when">{b.when}</p>}
				{lines.map((l, i) => (
					<p key={i}>{l}</p>
				))}
				{b.last && <p className="last">{b.last}</p>}
				<div className="intro-actions">
					<button type="button" className="btn primary" onClick={onOpen}>
						{room.solved ? "Back to the case" : "Open the case"}
					</button>
					<div className="status">
						<span>
							<span className="dot" />
							Status: <b>{room.closed ? "Closed" : "Open"}</b>
						</span>
						<span>
							Assigned: <b>You</b>
						</span>
						<span>
							Case files: <b>{room.total}</b>
						</span>
					</div>
				</div>
			</div>
			{b.cards && b.cards.length > 0 && (
				<div className="intro-cards" aria-hidden="true">
					{b.cards.map((c, i) => (
						<div className="mini" key={i}>
							<span className="pin" />
							<div className="k">{c.k}</div>
							<q>{c.q}</q>
						</div>
					))}
				</div>
			)}
		</section>
	);
}

// ── the work screen ──────────────────────────────────────────────────────────

function canGo(room: CaseRoom, key: string): boolean {
	const m = /^ch-(\d+)$/.exec(key);
	if (m) return Boolean(room.chapters.find((c) => c.chapter === Number(m[1]))?.open);
	if (key === "verdict") return room.closed;
	return ["brief", "board", "suspects", "records", "report"].includes(key);
}

function defaultView(room: CaseRoom): string {
	const next = room.chapters.find((c) => c.id === room.next);
	return next ? `ch-${next.chapter}` : room.closed ? "verdict" : "brief";
}

function Work({
	room,
	view,
	go,
	reload,
	reduce,
	drawer,
	setDrawer,
	modal,
}: {
	room: CaseRoom;
	view?: string;
	go(key: string): void;
	reload(): Promise<void>;
	reduce: boolean;
	drawer: boolean;
	setDrawer(open: boolean): void;
	modal: OpenModal;
}) {
	const key = view && canGo(room, view) ? view : defaultView(room);
	const m = /^ch-(\d+)$/.exec(key);
	const ch = m ? room.chapters.find((c) => c.chapter === Number(m[1])) : undefined;
	const stage = stageFor(room.solved, room.total);
	const win = useRef<SVGSVGElement>(null);
	const first = useRef(true);
	const html = useMemo(() => campus("w"), []);

	useEffect(() => {
		setStage(win.current, stage, first.current || reduce);
		first.current = false;
	}, [stage, reduce]);

	// what the board has shown before: new items and strings are pinned with a little motion, once
	const [seen, setSeen] = useState<Set<string>>(() => new Set(JSON.parse(store.get(seenKey(room.case_id)) ?? "[]") as string[]));
	useEffect(() => {
		if (key !== "board") return;
		const all = [...room.board.items.map((i) => i.id), ...room.board.links.map((l) => `${l.from}>${l.to}`)];
		if (all.every((x) => seen.has(x))) return;
		// once the last new item and its strings have landed
		const t = window.setTimeout(() => {
			const next = new Set([...seen, ...all]);
			store.set(seenKey(room.case_id), JSON.stringify([...next]));
			setSeen(next);
		}, 1800 + all.length * 180);
		return () => window.clearTimeout(t);
	}, [key, room, seen]);

	const onGraded = useCallback(() => void reload(), [reload]);

	let body: ReactNode;
	if (ch) body = <ChapterView key={ch.id} room={room} ch={ch} go={go} onGraded={onGraded} reduce={reduce} />;
	else if (key === "brief") body = <Dossier room={room} full={false} go={go} />;
	else if (key === "board") body = <Board room={room} modal={modal} seen={seen} reduce={reduce} />;
	else if (key === "suspects") body = <Suspects room={room} />;
	else if (key === "records") body = <Records room={room} />;
	else if (key === "verdict") body = <VerdictView room={room} go={go} />;
	else body = <Report room={room} go={go} />;

	return (
		<section id="work" className={`screen ${key === "board" ? "wide" : ""}`}>
			<div className="topbar">
				<button type="button" className="btn small" aria-expanded={drawer} aria-controls="rail" onClick={() => setDrawer(!drawer)}>
					Case menu
				</button>
				<div style={{ textAlign: "right" }}>
					<div className="t">{room.title}</div>
					<div className="x">
						{room.score.xp} · {room.solved}/{room.total} closed
					</div>
				</div>
			</div>
			<Rail room={room} current={key} go={go} open={drawer} />
			{drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
			<main className="center">
				<div className="window" aria-hidden="true">
					<svg ref={win} className="hb" viewBox="0 0 1000 400" preserveAspectRatio="xMidYMid slice" dangerouslySetInnerHTML={{ __html: html }} />
					<div className="glass" />
					<div className="cap">
						{room.setting || "Campus"} · {STAGES[stage]}
					</div>
				</div>
				<Pips room={room} current={ch?.id} go={go} />
				<div key={key} className={`view ${reduce ? "" : "rise"}`}>
					{body}
				</div>
			</main>
			<Intel room={room} ch={ch} go={go} modal={modal} reload={reload} />
		</section>
	);
}

function Rail({ room, current, go, open }: { room: CaseRoom; current: string; go(key: string): void; open: boolean }) {
	const ref = useRef<HTMLElement>(null);
	useEffect(() => {
		if (open) ref.current?.querySelector<HTMLButtonElement>("button:not([aria-disabled=true])")?.focus();
	}, [open]);
	const item = (key: string, ic: ReactNode, label: ReactNode, st?: string, stc?: string) => {
		const ok = canGo(room, key);
		return (
			<li key={key}>
				<button
					type="button"
					aria-disabled={ok ? undefined : "true"}
					aria-current={current === key ? "true" : undefined}
					title={ok ? undefined : "Locked until the case file before it is closed"}
					onClick={() => ok && go(key)}
				>
					<span className="ic">{ic}</span>
					<span>{label}</span>
					<span className={`st ${stc ?? ""}`}>{st ?? ""}</span>
				</button>
			</li>
		);
	};
	const chItem = (c: RoomChapter) =>
		item(
			`ch-${c.chapter}`,
			c.open ? <span className="num">{pad(c.chapter)}</span> : Icon.lock,
			c.short_title,
			c.state === "solved" ? "SOLVED" : c.open ? "OPEN" : "LOCKED",
			c.state === "solved" ? "done" : c.open ? "now" : "",
		);
	const openTables = room.tables.filter((t) => t.open).length;
	return (
		<nav ref={ref} id="rail" className={`rail ${open ? "open" : ""}`} aria-label="Investigation">
			<div className="brand">
				<div className="t">{room.title}</div>
				<div className="s">A FORK case file</div>
				<Link to="/practice/cases" className="exit">
					← Leave the room
				</Link>
			</div>
			<ul className="nav">
				<li className="sec">CASE #{room.brief.case_no ?? "—"}</li>
				{item("brief", Icon.file, "Case overview")}
				{item("board", Icon.board, "Evidence board", room.board.items.length ? String(room.board.items.length) : "")}
				{item("suspects", Icon.people, "Suspect dossier", room.people.length ? String(room.people.length) : "")}
				{item("records", Icon.db, "The records", `${openTables}/${room.tables.length}`)}
				<li className="sec">INVESTIGATION</li>
				{room.chapters.map(chItem)}
				<li className="sec">CLOSURE</li>
				{item("verdict", Icon.gavel, "The verdict", room.closed ? "" : "LOCKED")}
				{item("report", Icon.report, "Final report", room.debriefs.length ? `${room.debriefs.filter((d) => d.state === "done").length}/${room.debriefs.length} ✎` : "")}
			</ul>
			<div className="rail-foot">
				Case score
				<b>
					{room.score.xp} / {room.score.max}
				</b>
				{room.closed ? `Rank: ${room.score.rank}` : `${room.solved} of ${room.total} case files closed`}
			</div>
		</nav>
	);
}

function Pips({ room, current, go }: { room: CaseRoom; current?: string; go(key: string): void }) {
	return (
		<div className="pips" aria-label="Case file progress">
			{room.chapters.map((c) => {
				const s = c.state === "solved";
				const now = current === c.id || (!s && c.id === room.next && !current);
				return (
					<button
						type="button"
						key={c.id}
						className={`pip ${s ? "done" : ""} ${now ? "now" : ""}`}
						disabled={!c.open}
						onClick={() => go(`ch-${c.chapter}`)}
						title={`${pad(c.chapter)} · ${c.short_title} · ${c.concept}`}
						aria-label={`Case file ${c.chapter}, ${c.short_title}, ${c.concept}, ${s ? "solved" : c.open ? "open" : "locked"}`}
					>
						<i />
						<span>
							{pad(c.chapter)} · {c.concept}
						</span>
					</button>
				);
			})}
		</div>
	);
}

// ── the case's intelligence (right) ──────────────────────────────────────────

function Intel({ room, ch, go, modal, reload }: { room: CaseRoom; ch?: RoomChapter; go(key: string): void; modal: OpenModal; reload(): Promise<void> }) {
	const [dbOpen, setDbOpen] = useState(true);
	const [revealing, setRevealing] = useState(false);
	const [hintError, setHintError] = useState<string | null>(null);
	const next = room.chapters.find((c) => c.id === room.next);
	const rules = room.score.rules;
	const solvedChs = room.chapters.filter((c) => c.state === "solved");
	const openTables = room.tables.filter((t) => t.open);
	const sealed = room.tables.length - openTables.length;

	const reveal = (c: RoomChapter) => {
		setRevealing(true);
		setHintError(null);
		learnApi
			.revealHint(c.id)
			.then(() => reload())
			.catch((e: Error) => setHintError(e.message))
			.finally(() => setRevealing(false));
	};

	const raw = ch ? rules.base - rules.hint * ch.hints_paid - rules.miss * ch.misses : 0;
	return (
		<aside className="intel" aria-label="Case intelligence">
			<section className="card">
				<div className="h">
					Case status <small>#{room.brief.case_no}</small>
				</div>
				<dl className="kv">
					<dt>Status</dt>
					<dd>{room.closed ? <span style={{ color: "var(--red2)" }}>Closed · {room.verdict?.name ?? "solved"}</span> : "Active"}</dd>
					<dt>Case files</dt>
					<dd>
						{room.solved} / {room.total} closed
					</dd>
					<dt>Open file</dt>
					<dd>{next ? `File ${pad(next.chapter)} · ${next.short_title}` : "None"}</dd>
					<dt>Outside</dt>
					<dd>{STAGES[stageFor(room.solved, room.total)]}</dd>
				</dl>
			</section>

			{ch && (
				<section className="card">
					<div className="h">
						Case file score <small>{ch.state === "solved" ? "final" : "live"}</small>
					</div>
					<div className="xpbig">
						<b>{ch.xp}</b>
						<span>
							/ {rules.base} · File {pad(ch.chapter)}
						</span>
					</div>
					<div className="meter">
						<i style={{ width: `${ch.xp}%` }} />
					</div>
					<ul className="ledger">
						<li className="plus">
							<span>Base</span>
							<b>+{rules.base}</b>
						</li>
						{Array.from({ length: ch.hints_paid }, (_, i) => (
							<li key={`h${i}`}>
								<span>Note {i + 1}</span>
								<b>−{rules.hint}</b>
							</li>
						))}
						{Array.from({ length: ch.misses }, (_, i) => (
							<li key={`m${i}`}>
								<span>Missed submit {i + 1}</span>
								<b>−{rules.miss}</b>
							</li>
						))}
						{raw < rules.floor && (
							<li className="plus">
								<span>Floor (never below {rules.floor})</span>
								<b>+{rules.floor - raw}</b>
							</li>
						)}
					</ul>
				</section>
			)}

			{ch && ch.hints_total > 0 && (
				<section className="card" id="hints-card">
					<div className="h">
						Investigator's notes{" "}
						<small>
							{ch.hints.length}/{ch.hints_total} read{ch.hints_paid ? ` · −${rules.hint * ch.hints_paid}` : ""}
						</small>
					</div>
					<div className="hints">
						{ch.hints.length === 0 && (
							<p className="small muted" style={{ margin: 0 }}>
								An old hand on the team will point you the right way, one note at a time. Each note costs {rules.hint} points until the file is closed.
							</p>
						)}
						{ch.hints.map((h, i) => (
							<div className="hint" key={i}>
								<span className="k">
									NOTE {i + 1}
									{i < ch.hints_paid ? ` · −${rules.hint}` : ""}
								</span>
								<div>{h}</div>
							</div>
						))}
						{ch.hints.length < ch.hints_total && (
							<button type="button" className={`btn small ${ch.state === "solved" ? "ghost" : ""}`} disabled={revealing} onClick={() => reveal(ch)}>
								{revealing ? "Reading…" : ch.state === "solved" ? `Read note ${ch.hints.length + 1} (no cost now)` : `Read note ${ch.hints.length + 1} · −${rules.hint}`}
							</button>
						)}
						{hintError && <p className="small" style={{ margin: 0, color: "var(--red2)" }}>{hintError}</p>}
					</div>
				</section>
			)}

			<section className="card">
				<div className="h">
					Case score <small>{room.total} case files</small>
				</div>
				<div className="xpbig">
					<b>{room.score.xp}</b>
					<span>/ {room.score.max}</span>
				</div>
				<div className="meter">
					<i style={{ width: `${(room.score.xp / room.score.max) * 100}%` }} />
				</div>
				<dl className="kv">
					<dt>{room.closed ? "Rank" : "Best rank still open"}</dt>
					<dd className="rank">{room.closed ? room.score.rank : room.score.best_rank}</dd>
				</dl>
				<p className="small muted" style={{ margin: "8px 0 0" }}>
					Each case file: {rules.base}, −{rules.hint} a note read before it's closed, −{rules.miss} a missed submit, never below {rules.floor}. Tests on the sample are free. The score is
					this room's own; Mastery counts your first full submit, as for any task.
				</p>
			</section>

			<section className="card">
				<div className="h">
					Persons of interest <small>{room.people.length}</small>
				</div>
				<ul className="people">
					{room.people.map((p) => (
						<li key={p.key}>
							<Portrait person={p} />
							<div>
								<div className="nm">{p.name}</div>
								<div className={`tg ${p.status.tone}`}>{p.status.text}</div>
							</div>
						</li>
					))}
					{room.people.length === 0 && (
						<li style={{ display: "block" }} className="small muted">
							No one on file yet. The records come first.
						</li>
					)}
				</ul>
				{room.people.length > 0 && (
					<button type="button" className="btn small ghost" style={{ marginTop: 10 }} onClick={() => go("suspects")}>
						Open the suspect dossier
					</button>
				)}
			</section>

			<section className="card">
				<div className="h">
					Evidence recovered <small>{solvedChs.length}</small>
				</div>
				<div className="chips">
					{solvedChs.map((c) => (
						<button
							type="button"
							className="chip"
							key={c.id}
							onClick={() =>
								modal(
									`Case file ${pad(c.chapter)} · ${c.short_title}`,
									<div className="doc-full">
										<h3 style={{ fontFamily: "var(--f-disp)", fontWeight: 400, fontSize: 24, margin: "0 0 .4em" }}>{c.clue?.title || c.short_title}</h3>
										<ul>
											<li>{c.clue?.text}</li>
										</ul>
										{c.clue?.note && <p className="hand">{c.clue.note}</p>}
									</div>,
								)
							}
						>
							{c.clue?.title || c.short_title}
						</button>
					))}
					{solvedChs.length === 0 && <span className="small muted">Nothing on file yet.</span>}
				</div>
				<button type="button" className="btn small ghost" style={{ marginTop: 10 }} onClick={() => go("board")}>
					Open the evidence board
				</button>
			</section>

			<section className="card schema">
				<button type="button" className="dbtoggle" aria-expanded={dbOpen} onClick={() => setDbOpen(!dbOpen)}>
					The records{" "}
					<span className="small muted" style={{ fontFamily: "var(--f-mono)", textTransform: "none", letterSpacing: 0 }}>
						{openTables.length} tables · {dbOpen ? "hide" : "show"}
					</span>
				</button>
				{dbOpen && (
					<div style={{ marginTop: 6 }}>
						{openTables.map((t) => (
							<details key={t.name}>
								<summary>
									<span>{t.name}</span>
									<button
										type="button"
										className="btn small ghost"
										onClick={(e) => {
											e.preventDefault();
											e.stopPropagation();
											modal(`Peek · ${t.name}`, <PeekBody t={t} />);
										}}
									>
										Peek
									</button>
								</summary>
								<div className="cols">
									{t.columns.map((c) => (
										<code key={c.name} title={c.meaning}>
											{c.name}
										</code>
									))}
								</div>
							</details>
						))}
						{sealed > 0 && (
							<div className="sealed">
								{sealed} record set{sealed > 1 ? "s" : ""} sealed until the investigation needs {sealed > 1 ? "them" : "it"}.
							</div>
						)}
						<p className="small muted" style={{ margin: "8px 0 0" }}>
							Peek shows the first rows of the sample. It's free and never counts as an attempt.
						</p>
					</div>
				)}
			</section>
		</aside>
	);
}
