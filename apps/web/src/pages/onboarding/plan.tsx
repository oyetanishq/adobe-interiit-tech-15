import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Actions, CalmButton, CalmObject, Heading, Note, Why } from "@/components/calm";
import { fmtDate, fmtDay, goalOf, learnApi, type MasteryView, type PlanEntry, type TodayView } from "@/lib/learn";
import { useAuthStore } from "@/store/auth";
import { Frame } from "./parts";
import type { ScreenProps } from "./types";

function minutes(value: number): string {
	return value < 60 ? `${value} min` : `${Math.floor(value / 60)} h${value % 60 ? ` ${value % 60} min` : ""}`;
}

// ── plan-build: roadmap version 1 ───────────────────────────────────────────

// The template's build stages and their objects (onboardingViews `phases`)
const STAGES: [string, string][] = [
	["Understanding your starting point", "notebook"],
	["Mapping your goals", "compass"],
	["Checking prerequisites", "map"],
	["Finding room in your week", "calendar"],
	["Building your first week", "boat"],
];

export function PlanBuild({ go, back, setError }: ScreenProps) {
	const [phase, setPhase] = useState(0); // stages done
	const [built, setBuilt] = useState(false);
	const [failed, setFailed] = useState<string | null>(null);
	const started = useRef(false);

	const build = () => {
		setFailed(null);
		learnApi
			.finish()
			.then(() => setBuilt(true))
			.catch((e: Error) => {
				setFailed("We couldn’t build your week just now. Try again or review your availability.");
				setError(e.message);
			});
	};
	useEffect(() => {
		if (started.current) return; // StrictMode runs effects twice: build once
		started.current = true;
		build();
		// eslint-disable-next-line react-hooks/exhaustive-deps -- once, on arrival
	}, []);

	// One stage at a time, with a brief beat so each checkpoint animation reads clearly; the last waits for the real build
	useEffect(() => {
		if (failed || phase >= STAGES.length || (phase === STAGES.length - 1 && !built)) return;
		const t = setTimeout(() => setPhase(phase + 1), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 380);
		return () => clearTimeout(t);
	}, [phase, built, failed]);
	const ready = built && phase >= STAGES.length;

	return (
		<Frame
			screen="plan-build"
			actions={
				ready ? (
					<Actions>
						<CalmButton onClick={() => void go("first-week")}>See my first week</CalmButton>
					</Actions>
				) : failed ? (
					<Actions>
						<CalmButton onClick={build}>Try again</CalmButton>
						<CalmButton kind="secondary" arrow={false} onClick={back}>
							Review availability
						</CalmButton>
					</Actions>
				) : null
			}
		>
			<Heading id="plan-build" title="Finding your way forward." intro={ready ? "Your first week is ready to review." : "Your buddy is putting your goals, evidence and available time together."} />
			<ol className="cw-build-list" aria-label="Plan status">
				{STAGES.map(([label, icon], i) => {
					const stage = i < phase ? "done" : i === phase ? "current" : "next";
					return (
						<li key={label} data-stage={stage}>
							<CalmObject name={icon} />
							<span>{label}</span>
							<small className="cw-build-status">
								<span className="cw-build-badge" aria-hidden="true">
									{stage === "done" && (
										<svg viewBox="0 0 14 14" fill="none">
											<path d="M3.2 7.4 5.8 10l5-5.8" />
										</svg>
									)}
								</span>
								<span>{stage === "done" ? "Done" : stage === "current" ? "In progress" : "Next"}</span>
							</small>
						</li>
					);
				})}
			</ol>
			{failed && <Note icon="brokenBridge">{failed}</Note>}
		</Frame>
	);
}

// ── first-week ───────────────────────────────────────────────────────────────

/** The first goal task that isn't done yet, today or soon after. */
function firstStep(t: TodayView): (PlanEntry & { date: string }) | null {
	for (const d of [t.day, ...t.upcoming]) {
		if (!d) continue;
		const e = d.entries.find((x) => x.kind !== "semester" && !x.done);
		if (e) return { ...e, date: d.date };
	}
	return null;
}

function usePlanViews(setError: (m: string | null) => void) {
	const [today, setToday] = useState<TodayView | null>(null);
	const [mastery, setMastery] = useState<MasteryView | null>(null);
	useEffect(() => {
		Promise.all([learnApi.today(), learnApi.mastery()])
			.then(([t, m]) => {
				setToday(t);
				setMastery(m);
			})
			.catch((e: Error) => setError(e.message));
	}, [setError]);
	return { today, mastery };
}

export function FirstWeek({ state, setError }: ScreenProps) {
	const { today, mastery } = usePlanViews(setError);
	const navigate = useNavigate();
	const markOnboarded = useAuthStore((s) => s.markOnboarded);
	const step = today ? firstStep(today) : null;
	const days = today ? [today.day, ...today.upcoming].filter((d): d is NonNullable<typeof d> => Boolean(d)).slice(0, 7) : [];

	// Minutes this week by skill, and for this semester's courses (template `allocations`)
	const skills = Object.fromEntries((goalOf(state.goals, state.settings.goal_variant_id)?.skills ?? []).map((s) => [s.skill_id, s.name]));
	const allocations = new Map<string, number>();
	for (const d of days)
		for (const e of d.entries) {
			const key = e.kind === "semester" ? "This semester’s courses" : (e.skill_id && skills[e.skill_id]) || "Your goal";
			allocations.set(key, (allocations.get(key) ?? 0) + e.minutes);
		}
	const s = today?.summary;
	const tested = mastery ? mastery.unknown_skills.length < mastery.skills.length : false;

	return (
		<Frame
			screen="first-week"
			actions={
				<Actions>
					<CalmButton
						onClick={() => {
							markOnboarded();
							navigate("/", { replace: true });
						}}
					>
						Begin my journey
					</CalmButton>
					<CalmButton
						kind="secondary"
						arrow={false}
						onClick={() => {
							markOnboarded();
							navigate("/journey", { replace: true });
						}}
					>
						Open My Journey
					</CalmButton>
				</Actions>
			}
		>
			<Heading id="first-week" kicker="Your first week" title="One step at a time." intro="Here’s your starting plan. You can change your week or your goal any time with your buddy." />
			{step && (
				<article className="cw-first-task cw-fold">
					<CalmObject name="stones" />
					<div>
						<p className="cw-overline">Your first step</p>
						<h2>{step.title}</h2>
						<p>{step.part ?? "A short session to get going."}</p>
						<small>
							{minutes(step.minutes)} · {fmtDay(step.date)}
						</small>
					</div>
				</article>
			)}
			{allocations.size ? (
				<ul className="cw-allocations">
					{[...allocations].map(([name, value]) => (
						<li key={name}>
							<span>{name}</span>
							<strong>{minutes(value)}</strong>
						</li>
					))}
				</ul>
			) : (
				today && <p className="cw-muted">No sessions are scheduled yet. Your first action is still available.</p>
			)}
			{s && (
				<Why title="Why this plan?">
					<p>
						{s.goal_hours} hours of goal work over {s.modules} modules, finishing {fmtDate(s.finish_date)}
						{s.status === "fits" ? `, ${s.slack_hours} hours before your date (${fmtDate(s.hard_date)}).` : `; your date is ${fmtDate(s.hard_date)}.`}
					</p>
					<p>
						{tested ? "The quick check helped choose a starting point: topics you showed are skipped, shaky ones start with a review." : "Your skill check is still open, so this starting point is provisional."}{" "}
						{s.mode === "compress" ? "Optional work was trimmed so the must-haves fit your date." : "Everything in the goal is included."}
					</p>
				</Why>
			)}
		</Frame>
	);
}

// ── first-action ─────────────────────────────────────────────────────────────

export function FirstAction({ back, setError }: ScreenProps) {
	const { today } = usePlanViews(setError);
	const navigate = useNavigate();
	const markOnboarded = useAuthStore((s) => s.markOnboarded);
	const [done, setDone] = useState(false);
	const leave = (to: string) => {
		markOnboarded();
		navigate(to, { replace: true });
	};
	const task = today ? firstStep(today) : null;

	const complete = async () => {
		if (!task) return;
		// a learning module is completed by its short check (on the dashboard), a test by taking it
		if (task.module_id) return leave(`/check/module/${encodeURIComponent(task.module_id)}`);
		if (task.task_id) return leave("/");
		const id = task.module_id ? { module_id: task.module_id } : task.task_id ? { task_id: task.task_id } : task.unit_id ? { unit_id: task.unit_id } : null;
		if (!id) return;
		try {
			await learnApi.done(id); // no spent_minutes: planned minutes are not a measurement of active time
			setDone(true);
		} catch (e) {
			setError(e instanceof Error ? e.message : "Couldn’t mark it done");
		}
	};

	return (
		<Frame
			screen="first-action"
			back={done ? undefined : back}
			exit={
				<CalmButton kind="text" onClick={() => leave("/")}>
					Back to Kibo
				</CalmButton>
			}
			actions={
				<Actions>
					{task && !done ? <CalmButton onClick={() => void complete()}>{task.module_id ? "Take a short check" : "Mark this step complete"}</CalmButton> : <CalmButton onClick={() => leave("/")}>Go to my dashboard</CalmButton>}
					<CalmButton kind="secondary" arrow={false} onClick={() => leave("/journey")}>
						Open My Journey
					</CalmButton>
				</Actions>
			}
		>
			<Heading id={`first-action:${task?.title ?? ""}`} kicker="Your first step" title={task ? task.title : "Pick one useful step."} intro={task ? (task.part ?? "Start with one activity you can finish in a short session.") : "Start with one activity you can finish in a short session."} />
			{task && <Note icon={done ? "review" : "stones"}>{done ? "You finished this step." : `${minutes(task.minutes)} · ${task.module_id ? "When you’ve worked through it, a short check completes it." : "When you have a moment, come back and mark this complete."}`}</Note>}
		</Frame>
	);
}
