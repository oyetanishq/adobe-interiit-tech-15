/**
 * Interview Studio (docs/assessment/ai-interviewer.md): choose a kind of mock interview and start it. A resume or job
 * description is read first and shown back to be checked (pages/interview-studio/session.tsx). The DSA round is
 * chosen here, topic by topic, level and time: the student's estimates play no part in it. Past interviews are
 * listed under, each with its report. Styled by styles/interview.css and the fork page look.
 */
import { FileText, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { CalmObject } from "@/components/calm";
import { type DsaCatalogue, DSA_LEVEL_LABEL, type DsaLevel, type DsaOptions, type InterviewCatalogue, interviewApi, type Mode, MODES, pct } from "@/lib/interview";

const MODE_LABEL: Record<Mode, string> = { resume: "Resume grill", hr: "HR round", jd: "Job description", opportunity: "Opportunity", dsa: "DSA round" };
const MINUTES = [15, 20, 25, 30, 45]; // the choices offered for each problem's time
const MAX_UPLOAD_MB = 4; // the server's limit (routes/interview.py, MAX_UPLOAD)

export default function InterviewStudio() {
	const [cat, setCat] = useState<InterviewCatalogue | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [mode, setMode] = useState<Mode | null>(null);
	useEffect(() => {
		interviewApi.catalogue().then(setCat, (e: Error) => setError(e.message));
	}, []);

	return (
		<div className="fork-container">
			<div className="fork-page interview-page">
				<header className="soon-hero interview-hero">
					<p className="soon-kicker">Interview practice</p>
					<h1 className="h1">Interview Studio</h1>
					<p className="soon-lede">
						A mock interview, one question at a time. Every answer is marked against a guide written before your interview, and your report says what each mark was
						for, quoting your own words.
					</p>
				</header>
				{error && (
					<p className="practice-note" role="alert">
						{error}
					</p>
				)}
				{cat && !cat.llm && (
					<p className="interview-warn">The language model isn’t configured, so answers can’t be marked. Multiple-choice and hands-on questions still work.</p>
				)}
				<section className="soon-section" aria-labelledby="iv-kinds">
					<h2 id="iv-kinds">Choose an interview</h2>
					<div className="room-card-grid interview-modes" role="radiogroup" aria-label="Kind of interview">
						{MODES.map((m) => {
							const off = m.id === "dsa" && cat !== null && cannotCode(cat) !== null;
							return (
								<button
									key={m.id}
									type="button"
									role="radio"
									aria-checked={mode === m.id}
									aria-disabled={off || undefined}
									className={`room-card ${mode === m.id ? "is-picked" : ""} ${off ? "is-off" : ""}`}
									onClick={() => !off && setMode(m.id)}
								>
									<span className="room-card-art">
										<CalmObject name={m.icon} />
									</span>
									<strong>{m.title}</strong>
									<span>{off && cat ? cannotCode(cat) : m.text}</span>
								</button>
							);
						})}
					</div>
				</section>
				{cat && mode && <StartForm key={mode} mode={mode} cat={cat} />}
				{cat && cat.history.length > 0 && <History cat={cat} />}
			</div>
		</div>
	);
}

/** Why the DSA round can't be started here, if it can't */
function cannotCode(cat: InterviewCatalogue): string | null {
	if (!cat.grader) return "Needs the code grader, which isn’t running here. Start it to practise timed coding problems.";
	if (!cat.dsa) return "There are no coding problems in the question bank yet.";
	return null;
}

const fileSize = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
const isPdf = (f: File) => f.type === "application/pdf" || /\.pdf$/i.test(f.name);

/** The resume's file: chosen with the button, by clicking the box, or dropped on it. Checked here for type and size
 * (the server checks again), then shown with a way to remove it. */
function ResumeFile({ file, onFile }: { file: File | null; onFile: (f: File | null) => void }) {
	const input = useRef<HTMLInputElement>(null);
	const [over, setOver] = useState(false);
	const [problem, setProblem] = useState<string | null>(null);
	const take = (f: File | undefined) => {
		if (!f) return;
		if (!isPdf(f) && f.type !== "text/plain" && !/\.txt$/i.test(f.name)) return setProblem(`“${f.name}” isn’t a PDF or a text file.`);
		if (f.size > MAX_UPLOAD_MB * 1024 * 1024) return setProblem(`“${f.name}” is ${fileSize(f.size)}: the most is ${MAX_UPLOAD_MB} MB.`);
		setProblem(null);
		onFile(f);
	};
	const choose = () => input.current?.click();
	return (
		<>
			{/* the button inside is the keyboard way in; the box around it is a bigger target to click, and the drop zone */}
			<div
				className={`iv-drop ${over ? "is-over" : ""} ${file ? "has-file" : ""}`}
				onClick={file ? undefined : choose}
				onDragOver={(e) => {
					e.preventDefault();
					setOver(true);
				}}
				onDragLeave={() => setOver(false)}
				onDrop={(e) => {
					e.preventDefault();
					setOver(false);
					take(e.dataTransfer.files[0]);
				}}
			>
				<input
					ref={input}
					type="file"
					accept=".pdf,.txt,application/pdf,text/plain"
					hidden
					onChange={(e) => {
						take(e.target.files?.[0]);
						e.target.value = ""; // the same file can be chosen again after removing it
					}}
				/>
				<span className="iv-drop-icon" aria-hidden="true">
					{file ? <FileText size={18} /> : <Upload size={18} />}
				</span>
				{file ? (
					<span className="iv-drop-text">
						<b title={file.name}>{file.name}</b>
						<small>
							{fileSize(file.size)} · {isPdf(file) ? "PDF" : "Text file"}
						</small>
					</span>
				) : (
					<span className="iv-drop-text">
						<b>{over ? "Drop it to upload" : "Upload your resume"}</b>
						<small>PDF or text file, up to {MAX_UPLOAD_MB} MB. You can also drop it here.</small>
					</span>
				)}
				{file ? (
					// keyed: a different button, not the same one changing colour
					<button key="remove" type="button" className="btn ghost sm" onClick={() => onFile(null)}>
						<X size={13} /> Remove
					</button>
				) : (
					<button
						key="choose"
						type="button"
						className="btn sm"
						onClick={(e) => {
							e.stopPropagation(); // the box would open the picker a second time
							choose();
						}}
					>
						Choose a file
					</button>
				)}
			</div>
			{problem && (
				<p className="iv-drop-problem" role="alert">
					{problem}
				</p>
			)}
		</>
	);
}

function StartForm({ mode, cat }: { mode: Mode; cat: InterviewCatalogue }) {
	const navigate = useNavigate();
	const [track, setTrack] = useState(mode === "hr" ? cat.default_track : "");
	const [text, setText] = useState("");
	const [file, setFile] = useState<File | null>(null);
	const [opp, setOpp] = useState("");
	const [dsa, setDsa] = useState<DsaOptions | null>(cat.dsa ? { ...cat.dsa.defaults, explain: cat.dsa.defaults.explain && cat.llm } : null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	const ready =
		mode === "dsa"
			? Boolean(dsa) && !cannotCode(cat)
			: mode === "hr"
				? Boolean(track)
				: mode === "opportunity"
					? Boolean(opp)
					: mode === "resume"
						? Boolean(file || text.trim().length > 80)
						: text.trim().length > 80;
	const read = mode === "resume" || mode === "jd"; // read by the model first, then checked by the student
	const reads = read && !cat.llm;

	const go = async () => {
		setBusy(true);
		setError(null);
		try {
			const v = await interviewApi.start({
				mode,
				track: track || undefined,
				opportunity_id: mode === "opportunity" ? opp : undefined,
				text: read ? text || undefined : undefined,
				file: mode === "resume" ? (file ?? undefined) : undefined,
				dsa: mode === "dsa" ? (dsa ?? undefined) : undefined,
			});
			navigate(`/interview-studio/${v.id}`);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t start the interview");
			setBusy(false);
		}
	};

	const picked = cat.opportunities.find((o) => o.id === opp);
	return (
		<section className="card practice-card interview-start" aria-label="Start">
			{(mode === "hr" || mode === "resume" || mode === "jd") && (
				<div className="iv-field">
					<span className="caption">{mode === "hr" ? "Your track" : "Track (worked out from what you upload if left empty)"}</span>
					<div className="iv-chips" role="radiogroup" aria-label="Track">
						{mode !== "hr" && (
							<button type="button" role="radio" aria-checked={track === ""} className={`pill ${track === "" ? "is-on" : ""}`} onClick={() => setTrack("")}>
								Work it out
							</button>
						)}
						{cat.tracks.map((t) => (
							<button key={t.id} type="button" role="radio" aria-checked={track === t.id} className={`pill ${track === t.id ? "is-on" : ""}`} onClick={() => setTrack(t.id)}>
								{t.name}
							</button>
						))}
					</div>
				</div>
			)}

			{mode === "resume" && (
				<div className="iv-field">
					<span className="caption">Your resume: a PDF, or paste it below</span>
					<ResumeFile file={file} onFile={setFile} />
					{!file && <textarea className="work-textarea" rows={8} maxLength={12000} placeholder="…or paste the text of your resume here" value={text} onChange={(e) => setText(e.target.value)} />}
					<p className="annot">The file is read on our server. Only its text goes to the model, to pick out your projects and claims, and you check what it found before anything is asked.</p>
				</div>
			)}

			{mode === "jd" && (
				<div className="iv-field">
					<label className="caption" htmlFor="iv-jd">
						The job description
					</label>
					<textarea id="iv-jd" className="work-textarea" rows={10} maxLength={12000} placeholder="Paste the job description" value={text} onChange={(e) => setText(e.target.value)} />
				</div>
			)}

			{mode === "opportunity" && (
				<div className="iv-field">
					<label className="caption" htmlFor="iv-opp">
						The opportunity
					</label>
					<select id="iv-opp" className="iv-input" value={opp} onChange={(e) => setOpp(e.target.value)}>
						<option value="">Choose one…</option>
						{cat.opportunities.map((o) => (
							<option key={o.id} value={o.id}>
								{o.name} · {o.type}
							</option>
						))}
					</select>
					{picked && (
						<p className="annot">
							Its selection round: <b>{picked.format}</b>.
							{picked.format === "Timed coding screen" && !cat.grader && " The grader isn’t running, so you’ll get a standard interview on its skills instead."}
						</p>
					)}
				</div>
			)}

			{mode === "dsa" && cat.dsa && dsa && <DsaChoices dsa={cat.dsa} value={dsa} onChange={setDsa} llm={cat.llm} />}

			{reads && <p className="interview-warn">Reading a resume or a job description needs the language model, which isn’t configured.</p>}
			{error && (
				<p className="practice-note" role="alert">
					{error}
				</p>
			)}
			<div className="spaced" style={{ marginTop: 18 }}>
				<span className="muted small">
					{read
						? "Reading takes a few seconds."
						: mode === "dsa" && dsa
							? `Up to ${dsa.count * dsa.minutes + (dsa.explain ? dsa.count * 3 : 0)} minutes. You can stop at any time.`
							: "About 20–30 minutes. You can stop at any time."}
				</span>
				<button type="button" className="btn" disabled={!ready || busy || reads} onClick={() => void go()}>
					{busy ? (read ? "Reading…" : "Starting…") : read ? "Read it" : "Start the interview"} <span aria-hidden>↗</span>
				</button>
			</div>
		</section>
	);
}

/** The DSA round's choices: any of the topics (none picked: all of them), a level or getting harder, how many problems,
 * the minutes for each, and explaining each solution out loud. Each choice shows how many problems it leaves. */
function DsaChoices({ dsa, value, onChange, llm }: { dsa: DsaCatalogue; value: DsaOptions; onChange: (v: DsaOptions) => void; llm: boolean }) {
	const set = (patch: Partial<DsaOptions>) => onChange({ ...value, ...patch });
	const chosen = value.topics.length ? dsa.topics.filter((t) => value.topics.includes(t.id)) : dsa.topics;
	const at = (lv: Exclude<DsaLevel, "rising">) => chosen.reduce((n, t) => n + t.levels[lv], 0);
	const total = at("easy") + at("medium") + at("hard");
	const available = (lv: DsaLevel) => (lv === "rising" ? total : at(lv));
	const toggle = (id: string) => set({ topics: value.topics.includes(id) ? value.topics.filter((x) => x !== id) : [...value.topics, id] });
	const short = value.level !== "rising" && available(value.level) < value.count;
	const minutes = MINUTES.filter((m) => m >= dsa.minutes[0] && m <= dsa.minutes[1]);
	return (
		<>
			<div className="iv-field">
				<span className="caption" id="iv-dsa-topics">
					Topics <span className="muted">(pick any number; none picked means every topic)</span>
				</span>
				<div className="iv-chips" role="group" aria-labelledby="iv-dsa-topics">
					<button type="button" aria-pressed={value.topics.length === 0} className={`pill ${value.topics.length === 0 ? "is-on" : ""}`} onClick={() => set({ topics: [] })}>
						Any topic
					</button>
					{dsa.topics.map((t) => {
						const n = t.levels.easy + t.levels.medium + t.levels.hard;
						return (
							<button key={t.id} type="button" aria-pressed={value.topics.includes(t.id)} className={`pill ${value.topics.includes(t.id) ? "is-on" : ""}`} onClick={() => toggle(t.id)}>
								{t.name} <span className="iv-chip-n">{n}</span>
							</button>
						);
					})}
				</div>
			</div>
			<div className="iv-field">
				<span className="caption" id="iv-dsa-level">
					Level
				</span>
				<div className="iv-chips" role="radiogroup" aria-labelledby="iv-dsa-level">
					{dsa.levels.map((lv) => (
						<button
							key={lv}
							type="button"
							role="radio"
							aria-checked={value.level === lv}
							disabled={available(lv) === 0}
							className={`pill ${value.level === lv ? "is-on" : ""}`}
							onClick={() => set({ level: lv })}
						>
							{DSA_LEVEL_LABEL[lv]} <span className="iv-chip-n">{available(lv)}</span>
						</button>
					))}
				</div>
				{value.level === "rising" && <p className="annot">Each problem a step harder than the one before: {value.count === 3 ? "easy, medium, then hard" : value.count === 2 ? "medium, then hard" : "one medium problem"}.</p>}
				{short && (
					<p className="annot">
						Only {available(value.level)} {value.level} {available(value.level) === 1 ? "problem" : "problems"} on these topics, so the rest come from the nearest level.
					</p>
				)}
			</div>
			<div className="iv-field-row">
				<div className="iv-field">
					<span className="caption" id="iv-dsa-count">
						Problems
					</span>
					<div className="iv-chips" role="radiogroup" aria-labelledby="iv-dsa-count">
						{dsa.counts.map((n) => (
							<button key={n} type="button" role="radio" aria-checked={value.count === n} disabled={n > total} className={`pill ${value.count === n ? "is-on" : ""}`} onClick={() => set({ count: n })}>
								{n}
							</button>
						))}
					</div>
				</div>
				<div className="iv-field">
					<span className="caption" id="iv-dsa-minutes">
						Minutes for each
					</span>
					<div className="iv-chips" role="radiogroup" aria-labelledby="iv-dsa-minutes">
						{minutes.map((m) => (
							<button key={m} type="button" role="radio" aria-checked={value.minutes === m} className={`pill ${value.minutes === m ? "is-on" : ""}`} onClick={() => set({ minutes: m })}>
								{m}
							</button>
						))}
					</div>
				</div>
			</div>
			<div className="iv-field">
				<label className="iv-check">
					<input type="checkbox" checked={value.explain} disabled={!llm} onChange={(e) => set({ explain: e.target.checked })} />
					<span>
						Explain each solution out loud after it: the idea, its cost, an edge case
						{!llm && <span className="muted"> (needs the language model, which isn’t configured)</span>}
					</span>
				</label>
				<p className="annot">
					Write in C++ or Python, in an editor inside the call. Run the sample tests as often as you like; each submit runs the hidden tests, and your best submit
					counts. When the time runs out, what you’ve written is submitted for you.
					{llm && " Stuck? Ask Russell for a hint, out loud or with the button: up to three on each problem, costing 10%, 15% and 25% of its score."}
				</p>
			</div>
		</>
	);
}

function History({ cat }: { cat: InterviewCatalogue }) {
	return (
		<section className="soon-section" aria-labelledby="iv-past">
			<h2 id="iv-past">Your interviews</h2>
			<div className="card practice-card iv-history">
				{cat.history.map((h) => (
					<div className="listline set-task" key={h.id}>
						<span className={`check ${h.signal?.key === "ready" ? "is-right" : ""}`}>{h.status === "finished" ? "✓" : "…"}</span>
						<div>
							<b>
								{MODE_LABEL[h.mode]}
								{h.opportunity ? `: ${h.opportunity}` : h.track_label ? ` · ${h.track_label}` : ""}
							</b>
							<div className="tiny muted">
								{new Date(h.created_at).toLocaleDateString()} · {h.status === "finished" ? `${pct(h.score)} · ${h.signal?.label ?? ""}` : h.status === "review" ? "waiting for you to check what was read" : "in progress"}
							</div>
						</div>
						<Link to={`/interview-studio/${h.id}`} className="btn ghost sm">
							{h.status === "finished" ? "Report" : "Continue"} <span className="arrow">↗</span>
						</Link>
					</div>
				))}
			</div>
		</section>
	);
}
