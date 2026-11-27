import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { GapChip, McqCard, ShareBar, Stat } from "@/components/learn";
import { Chip, ErrorNote, Loading } from "@/components/ui";
import { IMPORTANCE_TONE, fmtDate, fmtDay, hm, learnApi, WEEKDAYS, type DatePreview, type DiagView, type MasteryView, type OnboardingState, type Rating, type TodayView } from "@/lib/learn";
import { buttonClass, inputClass, labelClass, primaryButtonClass } from "@/lib/styles";
import { useAuthStore } from "@/store/auth";

const STEPS = ["Your record", "Goal", "College courses", "Weekly time", "Target date", "What you know", "Gap check", "Your roadmap"];

/** First login: a few questions, a short gap check, then roadmap version 1. Answers are saved as you go. */
export default function Onboarding() {
	const [state, setState] = useState<OnboardingState | null>(null);
	const [step, setStep] = useState(0);
	const [error, setError] = useState<string | null>(null);
	const user = useAuthStore((s) => s.user);

	useEffect(() => {
		learnApi
			.onboarding()
			.then((s) => {
				setState(s);
				setStep(Math.min(s.step, 6));
			})
			.catch((e: Error) => setError(e.message));
	}, []);

	const go = useCallback(async (next: number, save: Parameters<typeof learnApi.saveSettings>[0] = {}) => {
		setError(null);
		try {
			await learnApi.saveSettings({ ...save, step: next });
			setState((s) => (s ? { ...s, settings: { ...s.settings, ...save } as OnboardingState["settings"] } : s));
			setStep(next);
			window.scrollTo({ top: 0 });
		} catch (e) {
			setError(e instanceof Error ? e.message : "Could not save");
		}
	}, []);

	return (
		<div className="min-h-dvh bg-map-sea px-4 py-8 font-map-mono text-sm text-map-ink sm:px-8">
			<div className="mx-auto flex max-w-3xl flex-col gap-6">
				<header>
					<p className="text-[11px] uppercase tracking-[0.18em] text-map-muted">Welcome{user ? `, ${user.name.split(" ")[0]}` : ""}</p>
					<h1 className="mt-1 font-map-display text-5xl leading-[0.9] font-black text-map-route uppercase sm:text-6xl">Let's plan your route</h1>
					<ol className="mt-5 flex flex-wrap gap-1.5" aria-label="Steps">
						{STEPS.map((label, i) => (
							<li key={label} aria-current={i === step ? "step" : undefined} className={`flex items-center gap-1.5 border-2 px-2 py-1 text-[10px] font-bold uppercase tracking-wider ${i === step ? "border-map-ink bg-map-route text-map-paper" : i < step ? "border-map-done text-map-done" : "border-map-ink/30 text-map-muted"}`}>
								{i < step ? <Check size={11} /> : <span>{i + 1}</span>}
								<span className={i === step ? "" : "max-sm:hidden"}>{label}</span>
							</li>
						))}
					</ol>
				</header>
				{error && <ErrorNote>{error}</ErrorNote>}
				{!state ? (
					!error && <Loading />
				) : !state.has_profile ? (
					<Card title="Waiting for your record">
						<p>Your institute hasn't added your academic record yet. Ask your admin to add it, then log in again.</p>
					</Card>
				) : (
					<>
						{step === 0 && <RecordStep state={state} onNext={() => void go(1)} />}
						{step === 1 && <GoalStep state={state} onBack={() => setStep(0)} onNext={(goal) => void go(2, { goal_variant_id: goal })} />}
						{step === 2 && <CoursesStep state={state} onBack={() => setStep(1)} onNext={(include) => void go(3, { include_semester: include })} />}
						{step === 3 && <HoursStep state={state} onBack={() => setStep(2)} onNext={(mins) => void go(4, { weekday_minutes: mins })} />}
						{step === 4 && <DateStep state={state} setError={setError} onBack={() => setStep(3)} onNext={(save) => void go(5, save)} />}
						{step === 5 && <RatingStep state={state} onBack={() => setStep(4)} onNext={(rating) => void go(6, { self_rating: rating })} />}
						{step === 6 && <DiagnosticStep onBack={() => setStep(5)} onDone={() => void go(7)} />}
						{step === 7 && <ResultStep />}
					</>
				)}
			</div>
		</div>
	);
}

function Card({ title, intro, children, footer }: { title: ReactNode; intro?: ReactNode; children: ReactNode; footer?: ReactNode }) {
	return (
		<section className="border-[3px] border-map-ink bg-map-paper shadow-[5px_5px_0_var(--color-map-ink)]">
			<div className="border-b-2 border-dashed border-map-ink/40 px-5 py-4">
				<h2 className="font-map-display text-3xl leading-none font-black text-map-ink uppercase">{title}</h2>
				{intro && <p className="mt-2 text-xs leading-relaxed text-map-muted">{intro}</p>}
			</div>
			<div className="flex flex-col gap-4 px-5 py-5">{children}</div>
			{footer && <div className="flex flex-wrap items-center justify-between gap-3 border-t-2 border-dashed border-map-ink/40 px-5 py-3">{footer}</div>}
		</section>
	);
}

function Nav({ onBack, next, disabled, label = "Next" }: { onBack?: () => void; next: () => void; disabled?: boolean; label?: string }) {
	return (
		<>
			{onBack ? (
				<button type="button" onClick={onBack} className={buttonClass}>
					<ArrowLeft size={14} /> Back
				</button>
			) : (
				<span />
			)}
			<button type="button" onClick={next} disabled={disabled} className={`${primaryButtonClass} flex items-center gap-2`}>
				{label} <ArrowRight size={14} />
			</button>
		</>
	);
}

// ── 1. Record ────────────────────────────────────────────────────────────────

function RecordStep({ state, onNext }: { state: OnboardingState; onNext: () => void }) {
	const p = state.programme;
	const r = state.record;
	return (
		<Card
			title="Your record"
			intro="This is what your institute has on file. Grades are strong evidence: they set where your roadmap starts. Something wrong? Tell your admin; any fix updates your roadmap straight away."
			footer={<Nav next={onNext} label="Looks right" />}
		>
			<div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
				<Stat label="Programme" value={<span className="text-xl">{p?.programme.name}</span>} hint={p?.roll_no} />
				<Stat label="Semester" value={p?.current_semester} hint={`batch of ${p?.admission_year}`} />
				<Stat label="CPI" value={r?.cpi?.toFixed(2) ?? "—"} hint={`${r?.credits_earned ?? 0} credits earned`} />
				<Stat label="Backlogs" value={r?.active_backlogs.length ?? 0} tone={r?.active_backlogs.length ? "route" : undefined} hint={r?.active_backlogs.map((b) => b.course_id).join(", ") || "none active"} />
			</div>
			<p className="text-[11px] text-map-muted">The app's calendar date is {fmtDate(state.today)}.</p>
		</Card>
	);
}

// ── 2. Goal ──────────────────────────────────────────────────────────────────

function GoalStep({ state, onBack, onNext }: { state: OnboardingState; onBack: () => void; onNext: (goal: string) => void }) {
	const [goal, setGoal] = useState(state.settings.goal_variant_id ?? "");
	return (
		<Card title="What are you aiming for?" intro="Pick the goal your roadmap should get you ready for. You can change it later in the chat; the buddy will show you what changes first." footer={<Nav onBack={onBack} next={() => onNext(goal)} disabled={!goal} />}>
			<div className="grid gap-3 sm:grid-cols-3">
				{state.goals.map((g) => (
					<button
						key={g.variant_id}
						type="button"
						aria-pressed={goal === g.variant_id}
						onClick={() => setGoal(g.variant_id)}
						className={`flex cursor-pointer flex-col gap-3 border-[3px] p-4 text-left transition-[translate,box-shadow] ${goal === g.variant_id ? "-translate-0.5 border-map-route bg-white/60 shadow-[5px_5px_0_var(--color-map-route)]" : "border-map-ink bg-white/30 hover:bg-white/50"}`}
					>
						<span className="font-map-display text-2xl leading-none font-black uppercase">{g.name}</span>
						<span className="flex flex-wrap gap-1">
							{g.skills
								.filter((s) => s.importance === "MUST")
								.map((s) => (
									<Chip key={s.skill_id} tone="plain" className="!normal-case !tracking-normal">
										{s.name}
									</Chip>
								))}
						</span>
						<span className="text-[11px] text-map-muted">{g.skills.length} skills · must-haves shown</span>
					</button>
				))}
			</div>
		</Card>
	);
}

// ── 3. College courses ───────────────────────────────────────────────────────

function CoursesStep({ state, onBack, onNext }: { state: OnboardingState; onBack: () => void; onNext: (include: boolean) => void }) {
	const [include, setInclude] = useState(state.settings.include_semester);
	const term = state.term;
	const credits = term?.courses.reduce((a, c) => a + c.credits, 0) ?? 0;
	return (
		<Card
			title="Plan your college courses too?"
			intro="With courses in, your daily time is shared between this semester's courses and your goal, and exam weeks go to the courses. Without them, every planned minute goes to the goal."
			footer={<Nav onBack={onBack} next={() => onNext(include)} />}
		>
			<div className="grid gap-3 sm:grid-cols-2">
				{[
					{ v: true, title: "Yes, plan both", text: "Recommended: protects your grades and keeps the goal realistic." },
					{ v: false, title: "Only my goal", text: "You'll handle course study on your own time." },
				].map((o) => (
					<button key={String(o.v)} type="button" aria-pressed={include === o.v} onClick={() => setInclude(o.v)} className={`cursor-pointer border-[3px] p-3 text-left ${include === o.v ? "border-map-route bg-white/60 shadow-[4px_4px_0_var(--color-map-route)]" : "border-map-ink bg-white/30"}`}>
						<p className="font-bold uppercase">{o.title}</p>
						<p className="mt-1 text-xs text-map-muted">{o.text}</p>
					</button>
				))}
			</div>
			{term && (
				<div>
					<p className={labelClass}>
						{term.term_id} · {credits} credits · exams end {fmtDate(term.endsem_end)}
					</p>
					<ul className="mt-2 divide-y divide-dashed divide-map-ink/30 border-2 border-map-ink/40">
						{term.courses.map((c) => (
							<li key={c.course_id || c.name} className="flex justify-between gap-3 px-3 py-1.5 text-xs">
								<span>
									<span className="font-bold">{c.course_id}</span> {c.name}
								</span>
								<span className="text-map-muted">{c.credits} cr</span>
							</li>
						))}
					</ul>
				</div>
			)}
		</Card>
	);
}

// ── 4. Hours ─────────────────────────────────────────────────────────────────

function HoursStep({ state, onBack, onNext }: { state: OnboardingState; onBack: () => void; onNext: (mins: number[]) => void }) {
	const [mins, setMins] = useState<number[]>(state.settings.weekday_minutes);
	const week = mins.reduce((a, b) => a + b, 0);
	return (
		<Card
			title="How much time can you give?"
			intro="Self-study time outside classes, for each day of the week. Be honest: a plan you can keep beats an ambitious one. During exams the time goes to your courses automatically."
			footer={<Nav onBack={onBack} next={() => onNext(mins)} disabled={week === 0} />}
		>
			<div className="flex flex-col gap-3">
				{WEEKDAYS.map((d, i) => (
					<label key={d} className="grid grid-cols-[3rem_1fr_4.5rem] items-center gap-3">
						<span className="text-xs font-bold uppercase">{d}</span>
						<input type="range" min={0} max={600} step={15} value={mins[i]} onChange={(e) => setMins(mins.map((m, j) => (j === i ? Number(e.target.value) : m)))} className="accent-[var(--color-map-route)]" aria-label={`${d} minutes`} />
						<span className="text-right text-xs tabular-nums">{hm(mins[i]) || "0m"}</span>
					</label>
				))}
			</div>
			<p className="border-t-2 border-dashed border-map-ink/30 pt-3 text-xs">
				<span className="font-bold">{hm(week)}</span> a week
			</p>
		</Card>
	);
}

// ── 5. Date ──────────────────────────────────────────────────────────────────

function DateStep({ state, onBack, onNext, setError }: { state: OnboardingState; onBack: () => void; onNext: (save: { hard_date: string; mode: "full" | "compress"; weekday_minutes?: number[] }) => void; setError: (e: string | null) => void }) {
	const [date, setDateRaw] = useState(state.settings.hard_date ?? state.date_presets[1]?.date ?? "");
	const [preview, setPreview] = useState<DatePreview | null>(null);
	const [loading, setLoading] = useState(Boolean(date));
	const [choice, setChoice] = useState<"full" | "compress" | "minutes" | null>(null);
	const setDate = (d: string) => {
		setDateRaw(d);
		setLoading(Boolean(d));
		setChoice(null);
	};

	useEffect(() => {
		if (!date) return;
		let live = true;
		const t = setTimeout(() => {
			learnApi
				.previewDate(date)
				.then((p) => {
					if (!live) return;
					setPreview(p);
					setError(null);
					if (p.full.status === "fits") setChoice("full");
				})
				.catch((e: Error) => live && setError(e.message))
				.finally(() => live && setLoading(false));
		}, 300);
		return () => {
			live = false;
			clearTimeout(t);
		};
	}, [date, setError]);

	const fits = preview?.full.status === "fits";
	const extra = preview?.fit_options?.more_minutes_per_day ?? null;
	const compressFits = preview?.compress?.status === "fits";

	const submit = () => {
		if (!choice) return;
		if (choice === "minutes" && extra) onNext({ hard_date: date, mode: "full", weekday_minutes: state.settings.weekday_minutes.map((m) => m + extra) });
		else onNext({ hard_date: date, mode: choice === "compress" ? "compress" : "full" });
	};

	return (
		<Card
			title="By when?"
			intro="Pick a date to be ready by, such as the start of placement season. We check right away whether everything fits in the time you gave, around your semester and exams."
			footer={<Nav onBack={onBack} next={submit} disabled={!choice || loading} />}
		>
			<div className="flex flex-wrap items-end gap-3">
				<label className={`${labelClass} w-48`}>
					Target date
					<input type="date" value={date} min={state.today} onChange={(e) => setDate(e.target.value)} className={inputClass} />
				</label>
				{state.date_presets.map((p) => (
					<button key={p.date} type="button" onClick={() => setDate(p.date)} className={`${buttonClass} ${date === p.date ? "bg-map-could" : ""}`}>
						{p.label}
					</button>
				))}
			</div>
			{loading && <Loading />}
			{preview && !loading && (
				fits ? (
					<div className="border-2 border-map-done bg-map-done/10 p-3 text-xs leading-relaxed">
						<p className="font-bold uppercase text-map-done">It fits</p>
						<p className="mt-1">
							{preview.full.goal_hours} hours of goal work, finishing on <b>{fmtDate(preview.full.finish_date)}</b>, with {preview.full.slack_hours} hours spare before {fmtDate(date)}.
						</p>
					</div>
				) : (
					<div className="flex flex-col gap-3">
						<div className="border-2 border-map-route bg-map-route/10 p-3 text-xs leading-relaxed">
							<p className="font-bold uppercase text-map-route">Not everything fits</p>
							<p className="mt-1">
								Your goal needs {preview.full.goal_hours} hours; by {fmtDate(date)} you're short by <b>{preview.full.shortfall_hours} hours</b>. Choose one:
							</p>
						</div>
						<div className="grid gap-2">
							{extra !== null && (
								<Option active={choice === "minutes"} onClick={() => setChoice("minutes")} title={`Study ${hm(extra)} more each day`} text="Keeps your date and all the work." />
							)}
							{preview.fit_options?.later_date && (
								<Option active={false} onClick={() => setDate(preview.fit_options!.later_date!)} title={`Move the date to ${fmtDate(preview.fit_options.later_date)}`} text="The earliest date where everything fits with your hours." />
							)}
							{preview.compress &&
								(compressFits ? (
									<Option
										active={choice === "compress"}
										onClick={() => setChoice("compress")}
										title="Keep the date, trim optional work"
										text={`All must-have topics stay. ${preview.compress.dropped} optional modules dropped and ${preview.compress.shortened} shortened (${preview.compress.goal_hours} h left), e.g. ${preview.compress.cut_titles.slice(0, 3).join(", ")}.`}
									/>
								) : (
									<p className="text-[11px] text-map-muted">Trimming won't help: even the must-have topics alone don't fit by this date.</p>
								))}
						</div>
					</div>
				)
			)}
		</Card>
	);
}

function Option({ active, onClick, title, text }: { active: boolean; onClick: () => void; title: string; text: string }) {
	return (
		<button type="button" onClick={onClick} aria-pressed={active} className={`cursor-pointer border-[3px] p-3 text-left ${active ? "border-map-route bg-white/60 shadow-[4px_4px_0_var(--color-map-route)]" : "border-map-ink bg-white/30 hover:bg-white/50"}`}>
			<p className="text-xs font-bold uppercase">{title}</p>
			<p className="mt-1 text-[11px] text-map-muted">{text}</p>
		</button>
	);
}

// ── 6. Self-rating ───────────────────────────────────────────────────────────

const RATINGS: { v: Rating; label: string }[] = [
	{ v: "new", label: "New to me" },
	{ v: "some", label: "Some" },
	{ v: "confident", label: "Confident" },
];

function RatingStep({ state, onBack, onNext }: { state: OnboardingState; onBack: () => void; onNext: (r: Record<string, Rating>) => void }) {
	const goal = state.goals.find((g) => g.variant_id === state.settings.goal_variant_id);
	const [rating, setRating] = useState<Record<string, Rating>>(() => Object.fromEntries((goal?.skills ?? []).map((s) => [s.skill_id, state.settings.self_rating[s.skill_id] ?? "some"])));
	return (
		<Card
			title="How well do you know these?"
			intro="A rough guess is fine. It only decides where the gap check starts: 'New to me' skips the check for that skill. Your roadmap is decided by what you show, not by this."
			footer={<Nav onBack={onBack} next={() => onNext(rating)} />}
		>
			<div className="flex flex-col divide-y divide-dashed divide-map-ink/30">
				{goal?.skills.map((s) => (
					<div key={s.skill_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
						<span className="flex items-center gap-2 text-xs">
							<Chip tone={IMPORTANCE_TONE[s.importance]}>{s.importance}</Chip>
							{s.name}
						</span>
						<span className="flex gap-1">
							{RATINGS.map((r) => (
								<button key={r.v} type="button" aria-pressed={rating[s.skill_id] === r.v} onClick={() => setRating({ ...rating, [s.skill_id]: r.v })} className={`cursor-pointer border-2 px-2 py-1 text-[10px] font-bold uppercase ${rating[s.skill_id] === r.v ? "border-map-ink bg-map-ink text-map-paper" : "border-map-ink/40"}`}>
									{r.label}
								</button>
							))}
						</span>
					</div>
				))}
			</div>
		</Card>
	);
}

// ── 7. Diagnostic ────────────────────────────────────────────────────────────

function DiagnosticStep({ onBack, onDone }: { onBack: () => void; onDone: () => void }) {
	const [view, setView] = useState<DiagView | null>(null);
	const [pending, setPending] = useState<DiagView | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		learnApi.diagStart().then(setView).catch((e: Error) => setError(e.message));
	}, []);

	if (error) return <ErrorNote>{error}</ErrorNote>;
	if (!view) return <Loading />;
	const { progress, question } = view;
	const pct = progress.max ? progress.asked / progress.max : 1;

	if (progress.finished || !question) {
		const tested = progress.results.filter((r) => r.asked > 0);
		return (
			<Card title="Gap check done" intro="Each topic below now counts as tested evidence. Topics you aced are skipped in your roadmap; weak ones get a review of what comes before them." footer={<Nav next={onDone} label="Build my roadmap" />}>
				{tested.length === 0 ? (
					<p className="text-xs">Nothing to check: your grades and answers already cover it, or you marked the skills as new.</p>
				) : (
					<ul className="flex flex-col gap-2">
						{progress.results.map((r) => (
							<li key={r.topic_id} className="grid grid-cols-[1fr_auto] items-center gap-3 text-xs">
								<span>{r.name}</span>
								{r.asked ? (
									<Chip tone={r.correct / r.asked >= 0.8 ? "done" : r.correct / r.asked < 0.5 ? "alert" : "here"}>
										{r.correct}/{r.asked}
									</Chip>
								) : (
									<Chip tone="faint">{r.stopped ? "not tested" : "skipped"}</Chip>
								)}
							</li>
						))}
					</ul>
				)}
			</Card>
		);
	}

	return (
		<Card
			title="Quick gap check"
			intro={`About ${progress.max} questions, around 10 minutes. It adapts: miss a topic and we stop testing that skill, so you won't be asked things that are clearly ahead.`}
			footer={
				<>
					<button type="button" onClick={onBack} className={buttonClass}>
						<ArrowLeft size={14} /> Back
					</button>
					<span className="text-[11px] text-map-muted">Answers are saved as you go</span>
				</>
			}
		>
			<div className="flex items-center gap-3">
				<ShareBar value={pct} tone="here" />
				<span className="shrink-0 text-[11px] tabular-nums">
					{progress.asked}/{progress.max}
				</span>
			</div>
			<p className="text-[11px] font-bold uppercase tracking-wider text-map-route">{progress.topic?.name}</p>
			<McqCard
				key={question.id}
				question={question}
				onAnswer={async (opt, ms) => {
					const res = await learnApi.diagAnswer(question.id, opt, ms);
					setPending(res);
					return res.graded!;
				}}
				onNext={() => {
					if (pending) setView(pending);
					setPending(null);
				}}
			/>
		</Card>
	);
}

// ── 8. Result ────────────────────────────────────────────────────────────────

function ResultStep() {
	const [mastery, setMastery] = useState<MasteryView | null>(null);
	const [today, setToday] = useState<TodayView | null>(null);
	const [error, setError] = useState<string | null>(null);
	const navigate = useNavigate();
	const markOnboarded = useAuthStore((s) => s.markOnboarded);
	const started = useRef(false);

	useEffect(() => {
		if (started.current) return; // StrictMode runs effects twice; finish once
		started.current = true;
		learnApi
			.finish()
			.then(() => Promise.all([learnApi.mastery(), learnApi.today()]))
			.then(([m, t]) => {
				setMastery(m);
				setToday(t);
			})
			.catch((e: Error) => setError(e.message));
	}, []);

	const days = useMemo(() => (today ? [today.day, ...today.upcoming].filter(Boolean).slice(0, 4) : []), [today]);

	if (error) return <ErrorNote>{error}</ErrorNote>;
	if (!mastery || !today) return <Loading />;
	return (
		<Card
			title="Your roadmap is ready"
			intro={`Goal: ${mastery.goal.name}. Version 1, built from your record, your time and the gap check.`}
			footer={
				<>
					<span />
					<button
						type="button"
						onClick={() => {
							markOnboarded();
							navigate("/", { replace: true });
						}}
						className={`${primaryButtonClass} flex items-center gap-2`}
					>
						Start <ArrowRight size={14} />
					</button>
				</>
			}
		>
			<div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
				<Stat label="Finishes" value={<span className="text-2xl">{fmtDate(today.summary.finish_date)}</span>} hint={`target ${fmtDate(today.summary.hard_date)}`} tone={today.summary.status === "fits" ? "done" : "route"} />
				<Stat label="Goal work" value={`${today.summary.goal_hours}h`} hint={`${today.summary.modules} modules`} />
				<Stat label="Spare" value={`${today.summary.slack_hours}h`} hint="before your date" />
				<Stat label="Overall gap" value={<GapChip band={mastery.gap_band} />} hint={mastery.unknown_skills.length ? `${mastery.unknown_skills.length} skills not tested yet` : undefined} />
			</div>
			<div>
				<p className={labelClass}>Where you stand</p>
				<ul className="mt-2 flex flex-col gap-1.5">
					{mastery.skills.slice(0, 8).map((s) => (
						<li key={s.skill_id} className="grid grid-cols-[minmax(0,1fr)_7rem_auto] items-center gap-3 text-xs">
							<span className="truncate">{s.name}</span>
							<ShareBar value={s.shown} />
							<GapChip band={s.gap_band} />
						</li>
					))}
				</ul>
			</div>
			<div>
				<p className={labelClass}>The first days</p>
				<div className="mt-2 grid gap-2 sm:grid-cols-2">
					{days.map((d) => (
						<div key={d!.date} className="border-2 border-map-ink/40 p-2 text-[11px]">
							<p className="font-bold">{fmtDay(d!.date)}</p>
							<ul className="mt-1">
								{d!.entries.map((e, i) => (
									<li key={i} className="flex justify-between gap-2">
										<span className={e.kind === "semester" ? "text-map-muted" : ""}>{e.title}</span>
										<span className="shrink-0 text-map-muted">{hm(e.minutes)}</span>
									</li>
								))}
							</ul>
						</div>
					))}
				</div>
			</div>
		</Card>
	);
}
