/**
 * Profile & settings: the template's `profile` screen (template/fork-react react/profile-view.jsx and the
 * profile tools in onboarding.js / app.js renderStudentProfile), on our data. Styled by styles/profile.css.
 * The guided goal (UPSC, a startup, MS / PhD, MBA) shows under Direction and links to the Goal page (pages/goal).
 *
 * Changed from the template (docs/fork-redesign, Phase 2): no "Change learning goal" (preview only there),
 * no Discovery interests (no Project Studio yet), no Calm Waters settings, semester reflection, learning setup
 * (skill-check score and answers) or skill evidence card. Learning
 * formats and the time for each day are edited in dialogs here (practice preferences on What Kibo knows); a new
 * time for each day re-plans the roadmap from tomorrow, with Undo. Added: choosing your buddy, an Account card (the
 * login email, change password), connected assistants (components/assistants-card.tsx, docs/mcp/README.md), where
 * you're logged in, a profile photo (the avatar opens its dialog), and at the bottom a link to What Kibo knows and a
 * danger zone to clear what My Buddy remembers or delete the profile (typed confirmation; Delete profile also asks
 * for the password). The academic record is the Transcript page under Academics (pages/transcript).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Camera } from "lucide-react";
import { Link } from "react-router";
import AssistantsCard from "@/components/assistants-card";
import Avatar from "@/components/avatar";
import SessionsCard from "@/components/sessions-card";
import { CalmButton, CalmDialog, Choice } from "@/components/calm";
import { ANIMALS, buddySrc, COMPANIONS, type Animal } from "@/lib/buddy";
import { domainFor, practiceOptions, preferenceOptions } from "@/lib/calm-catalog";
import { dashboardApi } from "@/lib/dashboard";
import { isStale, learnApi, type OnboardingState, type SettingsUpdate } from "@/lib/learn";
import { notificationsApi, VOICE_CHANGED, VOICES, type Voice } from "@/lib/notifications";
import { authApi, profileApi, type ExamPause, type ExamPausePreview, type StudentProfile, type WeekChange, type WeekPreview } from "@/lib/api";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { REWARD_ART, rewardsApi, useEquipped, useRewardsStore } from "@/lib/rewards";
import "@/styles/streak-rewards.css";
import { shortDayNote } from "@/lib/short-days";
import { DayTargets, WeekPaper } from "@/pages/onboarding/week";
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
	const guided = (state.guidance_goals ?? []).find((g) => g.goal_id === settings.guidance_goal);
	const names = (kind: "learning" | "practice", ids: string[]) => {
		const all = preferenceOptions(kind, domain);
		return ids.map((id) => all.find((o) => o.id === id)?.name ?? id).join(", ");
	};
	const [weekly, detail] = capacity(settings.weekday_minutes);
	const profile = student.profile;

	return (
		<>
			<div className="split cw-student-profile">
				{/* the identity card and the tools share the first row, so the two are the same height */}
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
							<dd>{goal?.name ?? (guided ? "None: guided goal only" : "Not chosen yet")}</dd>
						</div>
						<div>
							<dt>Guided goal</dt>
							<dd>
								{guided ? guided.name : "None"}
								{/* guided, not tracked (docs/guidance-goals/README.md): chosen, changed and removed on the Goal page */}
								<small>
									<Link to="/goal">{guided ? "Open the Goal page" : "See goals I guide"}</Link>
								</small>
							</dd>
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
					</dl>
				</div>
				<Tools state={state} onSettings={onSettings} />
				<div className="vstack">
					<AccountCard />
					{/* Kibo as an MCP server (docs/mcp/README.md) */}
					<AssistantsCard />
					{/* where the template has Discovery interests (no Project Studio yet) */}
					<SessionsCard />
				</div>
				<div className="vstack">
					<BuddyChoice />
				</div>
			</div>
			<KnowsCard />
			<DangerZone />
		</>
	);
}

type Editing = "learning" | "week" | "exams" | null;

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
			<p className="sub">Review setup or adjust the information Kibo uses to suggest a plan.</p>
			<div className="cw-actions">
				<CalmButton kind="secondary" onClick={() => setEditing("learning")}>
					Learning formats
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
			{editing === "learning" && (
				<PreferenceDialog kind="learning" state={state} onClose={() => setEditing(null)} onSave={(picked) => save({ learning_formats: picked }, { learning_formats: picked }, "Learning formats saved.")} />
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
					today={state.today}
					includeSemester={state.settings.include_semester}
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

/** Limits as the API and the engine have them (api/roadmap/daycap.py PAUSE_MAX, B9) */
const PAUSE_FIELDS: { key: "before" | "rest" | "ramp"; label: string; hint: string; max: number }[] = [
	{ key: "before", label: "Stop before an exam", hint: "No roadmap tasks in these days, so you can revise.", max: 30 },
	{ key: "rest", label: "Rest after it", hint: "No study at all, to recover.", max: 14 },
	{ key: "ramp", label: "Come back over", hint: "Starts at about a third of your usual time and grows to full.", max: 21 },
];

/** The exam pause (docs/roadmap/exam-pause.md): on/off and its three day counts, previewed and applied like new times. */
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
/** Time for each day: the onboarding week's bars (drag each day), or exact minutes typed in; then a preview of the
 * re-planned roadmap, applied only when the student says so */
function WeekDialog({ mins, today, includeSemester, onClose, onChanged }: { mins: number[]; today: string; includeSemester: boolean; onClose: () => void; onChanged: (c: WeekChange) => void }) {
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [preview, setPreview] = useState<WeekPreview | null>(null);
	const [draft, setDraft] = useState(mins);
	const [typing, setTyping] = useState(false);
	const unchanged = draft.every((m, i) => m === mins[i]);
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
					{typing ? (
						<DayTargets
							mins={draft}
							onSave={(m) => {
								setDraft(m);
								setTyping(false);
							}}
						/>
					) : (
						<>
							<WeekPaper today={today} mins={draft} onChange={(index, value) => setDraft(draft.map((m, i) => (i === index ? value : m)))} />
							<div className="cw-actions cw-week-actions">
								<CalmButton disabled={busy || unchanged} onClick={() => ask(draft)}>
									See the change
								</CalmButton>
								<CalmButton kind="text" onClick={() => setTyping(true)}>
									Type exact minutes
								</CalmButton>
							</div>
						</>
					)}
				</>
			)}
			{shortDayNote(preview?.weekday_minutes ?? draft, includeSemester) && <p className="cw-muted">{shortDayNote(preview?.weekday_minutes ?? draft, includeSemester)}</p>}
			{error && (
				<p className="cw-muted" role="alert">
					{error}
				</p>
			)}
		</CalmDialog>
	);
}

/** Account: the login email (read only) and "Change password" */
function AccountCard() {
	const email = useAuthStore((s) => s.user?.email);
	const [open, setOpen] = useState(false);
	const [done, setDone] = useState(false);
	return (
		<div className="card account-card">
			<h3>Account</h3>
			<ul className="account-list">
				<li className="listline">
					<div>
						<small>Email</small>
						<strong>{email}</strong>
					</div>
				</li>
				<li className="listline">
					<div>
						<small>Password</small>
						<strong aria-label="Hidden">••••••••</strong>
					</div>
					<button type="button" className="btn secondary sm" onClick={() => setOpen(true)}>
						Change password
					</button>
				</li>
			</ul>
			{done && (
				<p className="profile-note" role="status">
					Password changed. Other devices were logged out.
				</p>
			)}
			{open && (
				<PasswordDialog
					onClose={() => setOpen(false)}
					onDone={() => {
						setOpen(false);
						setDone(true);
					}}
				/>
			)}
		</div>
	);
}

/** Change password: the current one, then the new one twice */
function PasswordDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
	const [current, setCurrent] = useState("");
	const [next, setNext] = useState("");
	const [again, setAgain] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const problem = next.length > 0 && next.length < 8 ? "Use at least 8 characters." : again.length > 0 && again !== next ? "The two new passwords don’t match." : null;
	const ready = current.length > 0 && next.length >= 8 && again === next && !busy;
	return (
		<CalmDialog open onClose={onClose} title="Change password">
			<form
				className="cw-form"
				onSubmit={(e) => {
					e.preventDefault();
					if (!ready) return;
					setBusy(true);
					setError(null);
					authApi.changePassword(current, next).then(onDone, (err: unknown) => {
						setError(message(err, "Couldn’t change the password"));
						setBusy(false);
					});
				}}
			>
				<label htmlFor="pw-current">Current password</label>
				<input id="pw-current" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
				<label htmlFor="pw-new">New password</label>
				<input id="pw-new" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
				<label htmlFor="pw-again">New password again</label>
				<input id="pw-again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
				<p className="cw-muted">At least 8 characters. You stay logged in here; other devices are logged out.</p>
				{(error ?? problem) && <p role="alert">{error ?? problem}</p>}
				<div className="cw-actions">
					<CalmButton type="submit" arrow={false} disabled={!ready}>
						Change password
					</CalmButton>
					<CalmButton kind="text" onClick={onClose}>
						Cancel
					</CalmButton>
				</div>
			</form>
		</CalmDialog>
	);
}

/** The bottom of the page: actions that can't be undone, each confirmed by typing a phrase */
/** What Kibo knows: every fact it plans with, where it came from, and the privacy switches (pages/profile/knows.tsx) */
function KnowsCard() {
	return (
		<section className="card profile-knows" aria-labelledby="profile-knows-title">
			<div className="profile-knows-row">
				<div>
					<h3 id="profile-knows-title">What Kibo knows</h3>
					<p className="sub">Everything Kibo uses to plan for you: where it came from, when, and if it still holds. Fix what’s wrong, and choose what Kibo may keep.</p>
				</div>
				<Link className="btn secondary sm" to="/profile/knows">
					See everything Kibo knows about you
				</Link>
			</div>
		</section>
	);
}

function DangerZone() {
	const [open, setOpen] = useState(false);
	const [done, setDone] = useState(false);
	const [deleting, setDeleting] = useState(false);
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
			<div className="danger-row">
				<div>
					<strong>Delete profile</strong>
					<p className="sub">Start again from onboarding. Your roadmap, progress, answers, chats, saved items, photo and Study Circles are deleted. Your login and academic record stay.</p>
				</div>
				<button type="button" className="btn sm danger" onClick={() => setDeleting(true)}>
					Delete profile
				</button>
			</div>
			{deleting && <DeleteProfileDialog onClose={() => setDeleting(false)} />}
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

const DELETE_PHRASE = "delete my profile";

/** Delete profile: back to before onboarding. Typing the phrase and the password arms it; then onboarding opens. */
function DeleteProfileDialog({ onClose }: { onClose: () => void }) {
	const [typed, setTyped] = useState("");
	const [password, setPassword] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const armed = typed.trim().toLowerCase() === DELETE_PHRASE && password.length > 0;
	return (
		<CalmDialog open onClose={onClose} title="Delete your profile?">
			<form
				className="cw-form danger-form"
				onSubmit={(e) => {
					e.preventDefault();
					if (!armed || busy) return;
					setBusy(true);
					setError(null);
					profileApi.reset(typed, password).then(
						// a full reload, so nothing from the old profile stays in memory
						() => window.location.assign("/onboarding"),
						(err: unknown) => {
							setError(message(err, "Couldn’t delete the profile"));
							setBusy(false);
						},
					);
				}}
			>
				<p className="cw-muted">
					You go back to the start of onboarding. Deleted: your roadmap and goal, progress and answers, every chat and what My Buddy remembers, notifications, saved opportunities, your photo, and your Study Circles (a circle you own passes to its next member). Kept: your email, password, name and academic record. This can’t be undone.
				</p>
				<label htmlFor="delete-confirm">
					Type <b>{DELETE_PHRASE}</b> to confirm
				</label>
				<input id="delete-confirm" autoComplete="off" spellCheck={false} value={typed} onChange={(e) => setTyped(e.target.value)} />
				<label htmlFor="delete-password">Your password</label>
				<input id="delete-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
				{error && <p role="alert">{error}</p>}
				<div className="cw-actions">
					<CalmButton type="submit" className="danger" arrow={false} disabled={!armed || busy}>
						Delete profile
					</CalmButton>
					<CalmButton kind="text" onClick={onClose}>
						Cancel
					</CalmButton>
				</div>
			</form>
		</CalmDialog>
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
	const framed = useEquipped().frame; // the Prism ID Frame, a Streak Rewards item (lib/rewards.ts)
	if (!user) return null;
	return (
		<>
			<button type="button" className={`avatar-edit${framed ? " rw-framed-avatar" : ""}`} aria-label={user.avatar ? "Change your profile photo" : "Add a profile photo"} onClick={() => setOpen(true)}>
				<Avatar user={user} />
				{framed && <img className="rw-id-frame" src={`${REWARD_ART}/prism-id-frame.webp`} alt="" />}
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
	const wallet = useRewardsStore((s) => s.wallet);
	const change = useRewardsStore((s) => s.change);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	// Otto the Otter, bought in Streak Rewards, joins the picker. Picking him wears him (the chosen animal is kept underneath);
	// picking any other animal takes him off.
	const options: Animal[] = wallet?.shop.some((i) => i.id === "scout" && i.count > 0) ? [...ANIMALS, "otter"] : ANIMALS;
	const choose = async (a: Animal) => {
		if (busy || a === mine) return;
		setError(null);
		setBusy(true);
		try {
			if (a !== "otter") await setBuddy(a);
			if (a === "otter" || wallet?.equipped.scout) await change(() => rewardsApi.equip("scout", a === "otter"));
		} catch (err) {
			setError(message(err, "Couldn’t change your buddy"));
		} finally {
			setBusy(false);
		}
	};
	return (
		<div className="card">
			<h3>Choose your mascot</h3>
			<p className="sub">{`${COMPANIONS[mine].name} is your buddy. ${COMPANIONS[mine].line}`}</p>
			<div className="buddy-mascots">
				{options.map((a) => (
					<button key={a} type="button" className="buddy-mascot-option" aria-pressed={a === mine} disabled={busy} onClick={() => void choose(a)}>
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

/** How often the buddy may speak up first, in the bell (docs/community/proactive-buddy.md) */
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
