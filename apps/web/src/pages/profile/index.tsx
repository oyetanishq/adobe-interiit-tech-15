/**
 * Profile & settings: the template's `profile` screen (template/fork-react react/profile-view.jsx and the
 * profile tools in onboarding.js / app.js renderStudentProfile), on our data. Styled by styles/profile.css.
 *
 * Changed from the template (docs/fork-redesign, Phase 2): no "Change learning goal" (preview only there),
 * no Discovery interests (no Project Studio yet), no Calm Waters settings, semester reflection, learning setup
 * (skill-check score and answers) or skill evidence card. Learning
 * formats, practice preferences and the time for each day are edited in dialogs here; a new time for each day
 * re-plans the roadmap from tomorrow, with Undo. Added: choosing your buddy, where you're logged in, the academic
 * record, a profile photo (the avatar opens its dialog), and at the bottom a danger zone to clear what My Buddy
 * remembers (typed confirmation).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Camera } from "lucide-react";
import { Link } from "react-router";
import AcademicRecord from "@/components/academic-record";
import Avatar from "@/components/avatar";
import SessionsCard from "@/components/sessions-card";
import { CalmButton, CalmDialog, Choice } from "@/components/calm";
import { ANIMALS, buddySrc, COMPANIONS, type Animal } from "@/lib/buddy";
import { domainFor, practiceOptions, preferenceOptions } from "@/lib/calm-catalog";
import { dashboardApi } from "@/lib/dashboard";
import { isStale, learnApi, type OnboardingState, type SettingsUpdate } from "@/lib/learn";
import { notificationsApi, VOICE_CHANGED, VOICES, type Voice } from "@/lib/notifications";
import { profileApi, type ExamPause, type ExamPausePreview, type StudentProfile, type WeekChange, type WeekPreview } from "@/lib/api";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { DayTargets } from "@/pages/onboarding/week";
import { useAuthStore } from "@/store/auth";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

/** 180 → "3 h", 90 → "1 h 30 min", 45 → "45 min" */
function duration(minutes: number): string {
	const h = Math.floor(minutes / 60);
	const m = minutes % 60;
	return (h && m ? `${h} h ${m} min` : h ? `${h} h` : `${m} min`).replace(/ (h|min)\b/g, "\u00a0$1"); // "5 h" never breaks
}

/** The week as the template's "Weekly capacity": a total, then the days in groups that share a time */
function capacity(mins: number[]): [string, string] {
	const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
	const groups: { from: number; to: number; m: number }[] = [];
	mins.forEach((m, i) => {
		const last = groups[groups.length - 1];
		if (last && last.m === m && last.to === i - 1) last.to = i;
		else groups.push({ from: i, to: i, m });
	});
	const detail = groups.map((g) => `${g.from === g.to ? days[g.from] : `${days[g.from]}–${days[g.to]}`} ${g.m ? duration(g.m) : "off"}`).join(" · ");
	return [`${duration(mins.reduce((a, b) => a + b, 0))} a week`, detail];
}

export default function Profile() {
	const [student, setStudent] = useState<StudentProfile | null>(null);
	const [state, setState] = useState<OnboardingState | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		Promise.all([profileApi.mine(), learnApi.onboarding()]).then(
			([s, o]) => {
				setStudent(s);
				setState(o);
			},
			(err: unknown) => setError(message(err, "Could not load your profile")),
		);
	}, []);

	return (
		<div className="fork-container">
			<div className="fork-page fork-profile">
				<div className="view-header">
					<div>
						<div className="eyebrow">
							<span className="dot" />
							Your profile
						</div>
						<h1 className="h1">A little about you.</h1>
						<p className="sub" style={{ margin: "4px 0 8px" }}>
							Review the details and choices Kibo uses when it suggests a plan.
						</p>
					</div>
				</div>
				{error && (
					<p className="profile-note" role="alert">
						{error}
					</p>
				)}
				{student && state && <Body student={student} state={state} onSettings={(settings) => setState({ ...state, settings: { ...state.settings, ...settings } })} />}
			</div>
		</div>
	);
}

function Body({ student, state, onSettings }: { student: StudentProfile; state: OnboardingState; onSettings: (s: Partial<OnboardingState["settings"]>) => void }) {
	const { settings } = state;
	const domain = domainFor(settings.goal_variant_id);
	const goal = state.goals.find((g) => g.variant_id === settings.goal_variant_id);
	const names = (kind: "learning" | "practice", ids: string[]) => {
		const all = preferenceOptions(kind, domain);
		return ids.map((id) => all.find((o) => o.id === id)?.name ?? id).join(", ");
	};
	const [weekly, detail] = capacity(settings.weekday_minutes);
	const profile = student.profile;

	return (
		<>
			<div className="split cw-student-profile">
				<div className="vstack">
					<div className="card">
						<div className="row cw-profile-identity">
							<PhotoButton />
							<div>
								<h2>{student.name}</h2>
								{profile && (
									<>
										<p className="sub">{`${profile.programme.name} · Semester ${profile.current_semester}`}</p>
										<span className="pill">{`${profile.roll_no} · ${profile.admission_year} batch`}</span>
									</>
								)}
							</div>
						</div>
						<div className="rule" />
						<dl className="cw-profile-facts">
							<div>
								<dt>Direction</dt>
								<dd>{goal?.name ?? "Not chosen yet"}</dd>
							</div>
							<div>
								<dt>Weekly capacity</dt>
								<dd>
									{weekly}
									<small>{detail}</small>
								</dd>
							</div>
							<div>
								<dt>Learning preferences</dt>
								<dd>{names("learning", settings.learning_formats) || "Flexible"}</dd>
							</div>
							<div>
								<dt>Practice preferences</dt>
								<dd>{names("practice", settings.practice_types) || "Flexible"}</dd>
							</div>
						</dl>
					</div>
					{/* where the template has Discovery interests (no Project Studio yet) */}
					<SessionsCard />
				</div>
				<div className="vstack">
					<Tools state={state} onSettings={onSettings} />
					<BuddyChoice />
				</div>
			</div>
			{profile && student.record && (
				<div className="profile-record">
					<AcademicRecord profile={profile} record={student.record} />
				</div>
			)}
			<DangerZone />
		</>
	);
}

type Editing = "learning" | "practice" | "week" | "exams" | null;

/** The template's "Make Kibo work for you" (onboarding.js profileTools), its buttons opening dialogs here */
function Tools({ state, onSettings }: { state: OnboardingState; onSettings: (s: Partial<OnboardingState["settings"]>) => void }) {
	const [editing, setEditing] = useState<Editing>(null);
	const [note, setNote] = useState<ReactNode>(null);
	const [change, setChange] = useState<{ id: string; summary: string } | null>(null);

	const save = async (update: SettingsUpdate, local: Partial<OnboardingState["settings"]>, done: string) => {
		await learnApi.saveSettings(update);
		onSettings(local);
		setEditing(null);
		setChange(null);
		setNote(done);
	};
	const undo = async (c: { id: string }) => {
		try {
			await dashboardApi.undo(c.id);
			const o = await learnApi.onboarding();
			onSettings({ weekday_minutes: o.settings.weekday_minutes, exam_pause: o.settings.exam_pause });
			setChange(null);
			setNote("Your previous times and roadmap are back.");
		} catch (err) {
			setNote(message(err, "Couldn’t undo that change"));
		}
	};

	return (
		<div className="card cw-profile-tools">
			<h3>Make Kibo work for you</h3>
			<p className="sub">
				Review setup or adjust the information Kibo uses to suggest a plan. <Link className="link" to="/profile/knows">See everything Kibo knows about you</Link>
			</p>
			<div className="cw-actions">
				<CalmButton kind="secondary" onClick={() => setEditing("learning")}>
					Learning formats
				</CalmButton>
				<CalmButton kind="secondary" onClick={() => setEditing("practice")}>
					Practice preferences
				</CalmButton>
				<CalmButton kind="secondary" onClick={() => setEditing("week")}>
					Weekly availability
				</CalmButton>
				<CalmButton kind="secondary" onClick={() => setEditing("exams")}>
					Exams and breaks
				</CalmButton>
			</div>
			{change ? (
				<p className="profile-note" role="status">
					{change.summary}
					<button type="button" className="link" onClick={() => void undo(change)}>
						Undo
					</button>
				</p>
			) : (
				note && (
					<p className="profile-note" role="status">
						{note}
					</p>
				)
			)}
			{(editing === "learning" || editing === "practice") && (
				<PreferenceDialog
					kind={editing}
					state={state}
					onClose={() => setEditing(null)}
					onSave={(picked, style) =>
						editing === "learning"
							? save({ learning_formats: picked }, { learning_formats: picked }, "Learning formats saved.")
							: save({ practice_types: picked, practice_style: style }, { practice_types: picked, practice_style: style }, "Practice preferences saved.")
					}
				/>
			)}
			{editing === "exams" && (
				<ExamPauseDialog
					pause={state.settings.exam_pause}
					breaks={state.settings.breaks}
					today={state.today}
					onClose={() => setEditing(null)}
					onChanged={(c) => {
						onSettings({ exam_pause: c.exam_pause });
						setEditing(null);
						setNote(null);
						setChange(c);
					}}
				/>
			)}
			{editing === "week" && (
				<WeekDialog
					mins={state.settings.weekday_minutes}
					onClose={() => setEditing(null)}
					onChanged={(c) => {
						onSettings({ weekday_minutes: c.weekday_minutes });
						setEditing(null);
						setNote(null);
						setChange(c);
					}}
				/>
			)}
		</div>
	);
}

/** Learning formats or practice activities, as on their onboarding screens (pages/onboarding/preferences.tsx) */
export function PreferenceDialog({ kind, state, onClose, onSave }: { kind: "learning" | "practice"; state: OnboardingState; onClose: () => void; onSave: (picked: string[], style: Record<string, string>) => Promise<void> }) {
	const learn = kind === "learning";
	const options = preferenceOptions(kind, domainFor(state.settings.goal_variant_id));
	const [picked, setPicked] = useState<string[]>(learn ? state.settings.learning_formats : state.settings.practice_types);
	const [style, setStyle] = useState<Record<string, string>>(state.settings.practice_style ?? {});
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
	return (
		<CalmDialog open onClose={onClose} title={learn ? "Learning formats" : "Practice preferences"}>
			<form
				className="cw-form"
				onSubmit={(e) => {
					e.preventDefault();
					setBusy(true);
					setError(null);
					onSave(picked, style).catch((err: unknown) => {
						setError(message(err, "Couldn’t save that"));
						setBusy(false);
					});
				}}
			>
				<p className="cw-muted">{learn ? "Pick the formats you’d like to learn with." : "Pick the kinds of practice you’d like."}</p>
				<div className="cw-preference-bar">
					<span aria-live="polite">{picked.length} selected</span>
				</div>
				<div className="cw-toolkit" role="group" aria-label={learn ? "Learning formats" : "Practice activities"}>
					{options.map((o) => (
						<Choice key={o.id} compact icon={o.icon} label={o.name} description={o.description} pressed={picked.includes(o.id)} onClick={() => toggle(o.id)} />
					))}
				</div>
				{!learn && (
					<div className="cw-settings-grid">
						{practiceOptions.map(([id, label, values]) => (
							<label key={id}>
								{label}
								<select value={style[id] ?? ""} onChange={(e) => setStyle({ ...style, [id]: e.target.value })}>
									<option value="">No preference</option>
									{values.map((v) => (
										<option key={v}>{v}</option>
									))}
								</select>
							</label>
						))}
					</div>
				)}
				{error && <p role="alert">{error}</p>}
				<CalmButton type="submit" disabled={busy}>
					Save
				</CalmButton>
			</form>
		</CalmDialog>
	);
}

const day = (d: string | null) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "no finish date");

const PAUSE_FIELDS: { key: "before" | "rest" | "ramp"; label: string; hint: string; max: number }[] = [
	{ key: "before", label: "Stop before an exam", hint: "No roadmap tasks in these days, so you can revise.", max: 30 },
	{ key: "rest", label: "Rest after it", hint: "No study at all, to recover.", max: 14 },
	{ key: "ramp", label: "Come back over", hint: "Starts at about a third of your usual time and grows to full.", max: 21 },
];

/** The exam pause (docs/exam-pause.md): on/off and its three day counts, previewed and applied like new times. */
function ExamPauseDialog({ pause, breaks, today, onClose, onChanged }: { pause: ExamPause; breaks: OnboardingState["settings"]["breaks"]; today: string; onClose: () => void; onChanged: (c: { id: string; summary: string; exam_pause: ExamPause }) => void }) {
	const [draft, setDraft] = useState<ExamPause>(pause);
	const [preview, setPreview] = useState<ExamPausePreview | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const same = (["on", "before", "rest", "ramp"] as const).every((k) => draft[k] === pause[k]);
	const set = (k: "before" | "rest" | "ramp", v: number, max: number) => setDraft({ ...draft, [k]: Math.max(0, Math.min(max, Math.round(v) || 0)) });
	const ask = () => {
		setBusy(true);
		setError(null);
		profileApi.previewExamPause(draft).then(
			(p) => {
				setBusy(false);
				if (p.status === "pending") setPreview(p);
				else setError(p.message ?? "These settings don’t work with your roadmap");
			},
			(err: unknown) => {
				setBusy(false);
				setError(message(err, "Couldn’t work out the change"));
			},
		);
	};
	const apply = (p: ExamPausePreview) => {
		setBusy(true);
		setError(null);
		profileApi.changeExamPause(p.proposal_id).then(onChanged, (err: unknown) => {
			setBusy(false);
			if (isStale(err)) {
				setPreview(null);
				ask();
			} else setError(message(err, "Couldn’t save these settings"));
		});
	};
	const own = breaks.filter((b) => b.to >= today);
	return (
		<CalmDialog open onClose={onClose} title="Exams and breaks">
			{preview ? (
				<>
					<p className="cw-muted">
						{preview.finish_date === preview.previous_finish ? `You’d still finish on ${day(preview.finish_date)}.` : `You’d finish on ${day(preview.finish_date)} instead of ${day(preview.previous_finish)}.`} Your roadmap is re-planned from tomorrow, keeping all its work. Today stays as it is, and you can undo it.
					</p>
					<div className="cw-actions">
						<CalmButton disabled={busy} onClick={() => apply(preview)}>
							Apply
						</CalmButton>
						<CalmButton kind="text" disabled={busy} onClick={() => setPreview(null)}>
							Change settings
						</CalmButton>
					</div>
				</>
			) : (
				<div className="exam-pause">
					<label className="exam-pause-switch">
						<input type="checkbox" role="switch" checked={draft.on} onChange={(e) => setDraft({ ...draft, on: e.target.checked })} />
						<span>
							<strong>Pause roadmap tasks around exams</strong>
							<small>Mid-sem and end-sem exams, and your own exams. Semester study, if you plan it here, goes on.</small>
						</span>
					</label>
					<fieldset className="exam-pause-days" disabled={!draft.on}>
						{PAUSE_FIELDS.map((f) => (
							<div key={f.key} className="exam-pause-row">
								<span>
									<strong>{f.label}</strong>
									<small>{f.hint}</small>
								</span>
								<span className="exam-pause-stepper">
									<button type="button" aria-label={`${f.label}: one day less`} onClick={() => set(f.key, draft[f.key] - 1, f.max)}>
										−
									</button>
									<input type="number" min={0} max={f.max} value={draft[f.key]} onChange={(e) => set(f.key, Number(e.target.value), f.max)} aria-label={`${f.label}, in days`} />
									<button type="button" aria-label={`${f.label}: one day more`} onClick={() => set(f.key, draft[f.key] + 1, f.max)}>
										+
									</button>
									<em>{draft[f.key] === 1 ? "day" : "days"}</em>
								</span>
							</div>
						))}
					</fieldset>
					<div className="exam-pause-own">
						<strong>Your own exams and breaks</strong>
						{own.length ? (
							<ul>
								{own.map((b) => (
									<li key={b.from}>
										<span className={`exam-pause-tag${b.kind === "exam" ? " exam" : ""}`}>{b.kind === "exam" ? "Exam" : "Break"}</span>
										{b.from === b.to ? day(b.from) : `${day(b.from)} – ${day(b.to)}`}
										{b.reason && <small> · {b.reason}</small>}
									</li>
								))}
							</ul>
						) : (
							<small>None yet.</small>
						)}
						<small>
							Tell <Link className="link" to="/buddy">My Buddy</Link>, like “I have a class test on 12 Feb” or “I’m on vacation from 20 to 27 Dec”. A vacation of 3 days or more comes back gradually too.
						</small>
					</div>
					<div className="cw-actions">
						<CalmButton disabled={busy || same} onClick={ask}>
							See what changes
						</CalmButton>
					</div>
				</div>
			)}
			{error && (
				<p className="cw-muted" role="alert">
					{error}
				</p>
			)}
		</CalmDialog>
	);
}

/** Time for each day, in two steps: the new times give a preview of the roadmap re-planned from tomorrow (refused if
 * the goal would no longer fit), and only that preview is applied. If the roadmap changed in between, the
 * server refuses and the preview is made again. */
function WeekDialog({ mins, onClose, onChanged }: { mins: number[]; onClose: () => void; onChanged: (c: WeekChange) => void }) {
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [preview, setPreview] = useState<WeekPreview | null>(null);
	const [draft, setDraft] = useState(mins);
	const ask = (m: number[]) => {
		setDraft(m);
		setBusy(true);
		setError(null);
		profileApi.previewWeek(m).then(
			(p) => {
				setBusy(false);
				if (p.status === "pending") setPreview(p);
				else setError(p.message ?? "These times don’t work with your roadmap");
			},
			(err: unknown) => {
				setError(message(err, "Couldn’t work out the change"));
				setBusy(false);
			},
		);
	};
	const apply = (p: WeekPreview) => {
		if (busy) return;
		setBusy(true);
		setError(null);
		profileApi.changeWeek(p.proposal_id).then(onChanged, (err: unknown) => {
			setBusy(false);
			if (isStale(err)) {
				setPreview(null);
				ask(p.weekday_minutes);
			} else setError(message(err, "Couldn’t change your times"));
		});
	};
	return (
		<CalmDialog open onClose={onClose} title="Time for each day">
			{preview ? (
				<>
					<p className="cw-muted">
						{preview.finish_date === preview.previous_finish ? `You’d still finish on ${day(preview.finish_date)}.` : `You’d finish on ${day(preview.finish_date)} instead of ${day(preview.previous_finish)}.`} Your roadmap is re-planned from tomorrow, keeping all its work. Today stays as it is, and you can undo it.
					</p>
					<div className="cw-actions">
						<CalmButton disabled={busy} onClick={() => apply(preview)}>
							Apply new times
						</CalmButton>
						<CalmButton kind="text" disabled={busy} onClick={() => setPreview(null)}>
							Change times
						</CalmButton>
					</div>
				</>
			) : (
				<>
					<p className="cw-muted">You’ll see how your roadmap changes before anything is saved. It is re-planned from tomorrow, keeping all its work; today stays as it is.</p>
					<DayTargets mins={draft} onSave={(m) => !busy && ask(m)} />
				</>
			)}
			{error && (
				<p className="cw-muted" role="alert">
					{error}
				</p>
			)}
		</CalmDialog>
	);
}

/** The bottom of the page: actions that can't be undone, each confirmed by typing a phrase */
function DangerZone() {
	const [open, setOpen] = useState(false);
	const [done, setDone] = useState(false);
	return (
		<section className="card danger-zone" aria-labelledby="danger-zone-title">
			<h3 id="danger-zone-title">Danger zone</h3>
			<div className="danger-row">
				<div>
					<strong>Clear buddy memory</strong>
					<p className="sub">My Buddy forgets what it has learned about you, and every conversation is deleted. Your roadmap and progress stay.</p>
				</div>
				<button type="button" className="btn sm danger" onClick={() => setOpen(true)}>
					Clear buddy memory
				</button>
			</div>
			{done && (
				<p className="profile-note" role="status">
					My Buddy’s memory and your conversations are cleared.
				</p>
			)}
			{open && (
				<ForgetDialog
					onClose={() => setOpen(false)}
					onDone={() => {
						setOpen(false);
						setDone(true);
					}}
				/>
			)}
		</section>
	);
}

const FORGET_PHRASE = "clear memory";

/** Clear buddy memory: what My Buddy remembers about you, and every conversation. Typing the phrase arms it. */
function ForgetDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
	const [typed, setTyped] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const armed = typed.trim().toLowerCase() === FORGET_PHRASE;
	return (
		<CalmDialog open onClose={onClose} title="Clear buddy memory?">
			<form
				className="cw-form danger-form"
				onSubmit={(e) => {
					e.preventDefault();
					if (!armed || busy) return;
					setBusy(true);
					setError(null);
					learnApi.forgetChat().then(onDone, (err: unknown) => {
						setError(message(err, "Couldn’t clear the memory"));
						setBusy(false);
					});
				}}
			>
				<p className="cw-muted">My Buddy forgets everything it has learned about you, and every conversation is deleted. Your roadmap and progress stay. This can’t be undone.</p>
				<label htmlFor="forget-confirm">
					Type <b>{FORGET_PHRASE}</b> to confirm
				</label>
				<input id="forget-confirm" autoComplete="off" spellCheck={false} value={typed} onChange={(e) => setTyped(e.target.value)} />
				{error && <p role="alert">{error}</p>}
				<div className="cw-actions">
					<CalmButton type="submit" className="danger" arrow={false} disabled={!armed || busy}>
						Clear everything
					</CalmButton>
					<CalmButton kind="text" onClick={onClose}>
						Cancel
					</CalmButton>
				</div>
			</form>
		</CalmDialog>
	);
}

/** The learner card's avatar: the photo or initials, with a camera badge; it opens the photo dialog */
function PhotoButton() {
	const user = useAuthStore((s) => s.user);
	const [open, setOpen] = useState(false);
	if (!user) return null;
	return (
		<>
			<button type="button" className="avatar-edit" aria-label={user.avatar ? "Change your profile photo" : "Add a profile photo"} onClick={() => setOpen(true)}>
				<Avatar user={user} />
				<span className="avatar-badge" aria-hidden>
					<Camera size={12} strokeWidth={2} />
				</span>
			</button>
			{open && <PhotoDialog onClose={() => setOpen(false)} />}
		</>
	);
}

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

/** The middle square of a photo at 256 px, upright, as WebP (JPEG where the browser can't make WebP). Drawing
 * it on a canvas also leaves out the file's metadata, such as where a phone photo was taken. */
async function squarePhoto(file: File, size = 256): Promise<Blob> {
	const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
	const side = Math.min(bitmap.width, bitmap.height);
	const canvas = document.createElement("canvas");
	canvas.width = canvas.height = size;
	const ctx = canvas.getContext("2d");
	if (!ctx) throw new Error("no canvas");
	ctx.imageSmoothingQuality = "high";
	ctx.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, size, size);
	bitmap.close();
	const encode = (type: string) => new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, 0.9));
	const webp = await encode("image/webp");
	if (webp?.type === "image/webp") return webp;
	const jpeg = await encode("image/jpeg");
	if (!jpeg) throw new Error("couldn't encode");
	return jpeg;
}

/** Add, change or remove the profile photo: pick a file, see the square that will be used, then save it */
function PhotoDialog({ onClose }: { onClose: () => void }) {
	const user = useAuthStore((s) => s.user);
	const setAvatar = useAuthStore((s) => s.setAvatar);
	const input = useRef<HTMLInputElement>(null);
	const [picked, setPicked] = useState<{ blob: Blob; url: string } | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => () => void (picked && URL.revokeObjectURL(picked.url)), [picked]);
	if (!user) return null;

	const choose = async (file: File | undefined) => {
		if (!file) return;
		setError(null);
		if (!PHOTO_TYPES.includes(file.type)) return setError("Use a JPEG, PNG or WebP photo.");
		if (file.size > 20 * 1024 * 1024) return setError("Use a photo under 20 MB.");
		try {
			const blob = await squarePhoto(file);
			setPicked({ blob, url: URL.createObjectURL(blob) });
		} catch {
			setError("Couldn’t read that photo. Try a JPEG, PNG or WebP.");
		}
	};
	const run = (action: () => Promise<number | null>) => {
		setBusy(true);
		setError(null);
		action().then(
			(avatar) => {
				setAvatar(avatar);
				onClose();
			},
			(err: unknown) => {
				setError(message(err, "Couldn’t save your photo"));
				setBusy(false);
			},
		);
	};

	return (
		<CalmDialog open onClose={onClose} title="Profile photo">
			<div className="photo-dialog">
				{picked ? <img className="avatar photo-preview" src={picked.url} alt="Your new profile photo" /> : <Avatar user={user} className="avatar photo-preview" />}
				<p className="cw-muted">{picked ? "This square from the middle of your photo will be used." : "A JPEG, PNG or WebP photo. The square in its middle is used."}</p>
				<input ref={input} type="file" accept={PHOTO_TYPES.join(",")} hidden onChange={(e) => void choose(e.target.files?.[0]).finally(() => (e.target.value = ""))} />
				{error && <p role="alert">{error}</p>}
				<div className="cw-actions">
					{picked ? (
						<>
							<CalmButton disabled={busy} onClick={() => run(() => profileApi.uploadAvatar(picked.blob).then((r) => r.avatar))}>
								Use this photo
							</CalmButton>
							<CalmButton kind="secondary" disabled={busy} onClick={() => input.current?.click()}>
								Choose another
							</CalmButton>
						</>
					) : (
						<>
							<CalmButton disabled={busy} onClick={() => input.current?.click()}>
								{user.avatar ? "Choose a new photo" : "Choose a photo"}
							</CalmButton>
							{user.avatar && (
								<CalmButton kind="secondary" disabled={busy} onClick={() => run(() => profileApi.removeAvatar().then(() => null))}>
									Remove photo
								</CalmButton>
							)}
						</>
					)}
					<CalmButton kind="text" onClick={onClose}>
						Cancel
					</CalmButton>
				</div>
			</div>
		</CalmDialog>
	);
}

/** Choose your buddy: the template's mascot picker (my-buddy.js settingsPanel) */
function BuddyChoice() {
	const mine = useMyBuddy();
	const setBuddy = useAuthStore((s) => s.setBuddy);
	const [error, setError] = useState<string | null>(null);
	const choose = (a: Animal) => {
		setError(null);
		setBuddy(a).catch((err: unknown) => setError(message(err, "Couldn’t change your buddy")));
	};
	return (
		<div className="card">
			<h3>Choose your mascot</h3>
			<p className="sub">{`${COMPANIONS[mine].name} is your buddy. ${COMPANIONS[mine].line}`}</p>
			<div className="buddy-mascots">
				{ANIMALS.map((a) => (
					<button key={a} type="button" className="buddy-mascot-option" aria-pressed={a === mine} onClick={() => choose(a)}>
						<img src={buddySrc("idle", a)} alt="" loading="lazy" />
						<span>{COMPANIONS[a].name}</span>
					</button>
				))}
			</div>
			<BuddyVoice name={COMPANIONS[mine].name} />
			{error && (
				<p className="profile-note" role="alert">
					{error}
				</p>
			)}
		</div>
	);
}

/** How often the buddy may speak up first, in the bell (docs/proactive-buddy.md) */
function BuddyVoice({ name }: { name: string }) {
	const [voice, setVoice] = useState<Voice | null>(null);
	const [error, setError] = useState<string | null>(null);
	useEffect(() => {
		notificationsApi.list().then(
			(i) => setVoice(i.voice),
			() => setVoice("normal"),
		);
	}, []);
	const choose = (v: Voice) => {
		const before = voice;
		setVoice(v);
		setError(null);
		notificationsApi.setVoice(v).then(
			() => window.dispatchEvent(new CustomEvent(VOICE_CHANGED, { detail: v })),
			(err: unknown) => {
				setVoice(before);
				setError(message(err, "Couldn’t save that"));
			},
		);
	};
	return (
		<div className="mt-5 border-t border-fork-line pt-4">
			<h4 className="m-0 text-[13px] font-semibold text-fork-ink">How often should {name} check in?</h4>
			<p className="sub">{name} speaks up in the bell when something needs you: missed work, a re-check, a tough topic or a win. Never while you sleep.</p>
			<div className="mt-2 grid grid-cols-3 gap-2" role="group" aria-label={`How often ${name} checks in`}>
				{VOICES.map((v) => (
					<button
						key={v.id}
						type="button"
						aria-pressed={voice === v.id}
						disabled={voice === null}
						onClick={() => choose(v.id)}
						className={`rounded-[12px] border px-3 py-2.5 text-left ${voice === v.id ? "border-[color:light-dark(#9296a2,#676a76)] bg-[color:light-dark(#f1f1f3,#1f1f21)]" : "border-fork-line bg-white hover:bg-[color:light-dark(#f7f7f8,#1b1b1c)]"}`}
					>
						<span className="block text-[12.5px] font-semibold text-fork-ink">{v.label}</span>
						<span className="block text-[11px] text-fork-muted">{v.hint}</span>
					</button>
				))}
			</div>
			{error && (
				<p className="profile-note" role="alert">
					{error}
				</p>
			)}
		</div>
	);
}
