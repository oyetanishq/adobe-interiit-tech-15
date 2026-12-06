/**
 * The admin's student page, below the academic record (docs/data-control/README.md): the student's scores (rescore,
 * void and restore an answer, add a simulated result), their plan settings (read, and offer a change the student
 * accepts in their bell), and the changes made to their data with what re-processing did.
 */
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { Button, Card, Chip, ErrorNote, Field, Input, Loading, Select } from "@/components/fork/ui";
import { dataApi, reprocessedLine, type Changes, type PlanSettings, type Scores } from "@/lib/admin";
import { toast } from "@/lib/toast";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);
const th = "px-4 py-2.5 text-[10px] font-bold uppercase tracking-[0.09em] text-fork-muted";
const td = "px-4 py-2.5 align-top";
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—");
const pct = (x: number | null) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

function Head({ title, sub, right }: { title: string; sub?: string; right?: React.ReactNode }) {
	return (
		<div className="flex flex-wrap items-baseline justify-between gap-3">
			<div>
				<h2 className="text-[17px] font-semibold tracking-[-0.02em]">{title}</h2>
				{sub && <p className="mt-1 text-[12px] text-fork-muted">{sub}</p>}
			</div>
			{right}
		</div>
	);
}

// ── Scores ───────────────────────────────────────────────────────────────────

export function ScoresCard({ studentId, onChanged }: { studentId: number; onChanged: () => void }) {
	const [data, setData] = useState<Scores | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [all, setAll] = useState(false);

	useEffect(() => {
		dataApi.scores(studentId).then(setData, (e: unknown) => setError(message(e, "Could not load the scores")));
	}, [studentId]);

	const run = async (action: () => Promise<Scores>, fallback: string) => {
		setBusy(true);
		setError(null);
		try {
			const out = await action();
			setData(out);
			toast(out.note ?? reprocessedLine(out.reprocessed));
			onChanged();
		} catch (e) {
			setError(message(e, fallback));
		} finally {
			setBusy(false);
		}
	};

	if (!data) return <Card>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</Card>;
	const shown = all ? data.attempts : data.attempts.slice(0, 25);

	return (
		<Card className="!p-0 overflow-hidden">
			<div className="border-b border-fork-line px-5 py-4">
				<Head
					title="Scores"
					sub="Every answer and each sitting's result. A voided answer stops counting everywhere (mastery, checks, the roadmap) and can be restored."
				/>
			</div>
			<SimulateForm topics={data.topics} busy={busy} onRun={(body, reason) => void run(() => dataApi.simulate(studentId, body, reason), "Could not add the result")} />
			{error && (
				<div className="px-5 pb-3">
					<ErrorNote>{error}</ErrorNote>
				</div>
			)}
			{data.results.length > 0 && (
				<div className="border-t border-fork-line px-5 py-4">
					<p className="text-[11px] font-bold uppercase tracking-[0.09em] text-fork-muted">Results by sitting</p>
					<ul className="mt-2 flex flex-wrap gap-2">
						{data.results.slice(0, 12).map((r) => (
							<li key={r.id}>
								<Chip tone={r.simulated ? "dark" : "plain"}>
									{day(r.at)} · {r.label ?? r.source} · {r.topic} · {pct(r.score)}
								</Chip>
							</li>
						))}
					</ul>
				</div>
			)}
			<div className="overflow-x-auto border-t border-fork-line">
				{data.attempts.length === 0 ? (
					<p className="px-5 py-4 text-[13px] text-fork-muted">No answers yet.</p>
				) : (
					<table className="w-full min-w-[56rem] text-left text-[12.5px]">
						<thead>
							<tr className="border-b border-fork-line">
								<th className={th}>When</th>
								<th className={th}>Question</th>
								<th className={th}>Topic</th>
								<th className={th}>Score</th>
								<th className={th}>Counts</th>
								<th className={th} />
							</tr>
						</thead>
						<tbody>
							{shown.map((a) => (
								<tr key={a.id} className={`border-t border-fork-line first:border-t-0 ${a.voided_at ? "opacity-55" : ""}`}>
									<td className={`${td} whitespace-nowrap`}>
										{day(a.at)}
										<p className="text-[10.5px] text-fork-muted">{a.context}</p>
									</td>
									<td className={td}>
										<span className="font-semibold">{a.title}</span>
										<p className="text-[10.5px] text-fork-muted">
											{a.kind}
											{a.simulated && " · simulated"}
											{a.voided_at && ` · voided${a.void_reason ? `: ${a.void_reason}` : ""}`}
										</p>
									</td>
									<td className={td}>{a.topic}</td>
									<td className={`${td} whitespace-nowrap`}>
										{a.kind === "mcq" ? (
											<button
												type="button"
												disabled={busy || !!a.voided_at}
												title="Mark it the other way"
												onClick={() => void run(() => dataApi.rescore(studentId, a.id, { correct: !a.correct }), "Could not rescore")}
												className="cursor-pointer rounded-full border border-fork-line px-2.5 py-0.5 text-[11px] font-semibold hover:bg-fork-soft disabled:cursor-default"
											>
												{a.correct ? "Right" : "Wrong"}
											</button>
										) : (
											<ScoreInput value={a.score} disabled={busy || !!a.voided_at} onSave={(score) => void run(() => dataApi.rescore(studentId, a.id, { score }), "Could not rescore")} />
										)}
									</td>
									<td className={td}>{a.counted ? <Chip tone="done">Counts</Chip> : <Chip>{a.why ?? "No"}</Chip>}</td>
									<td className={`${td} text-right whitespace-nowrap`}>
										{a.voided_at ? (
											<Button size="sm" variant="secondary" disabled={busy} onClick={() => void run(() => dataApi.restoreAttempt(studentId, a.id), "Could not restore")}>
												Restore
											</Button>
										) : (
											<Button
												size="sm"
												variant="ghost"
												disabled={busy}
												onClick={() => {
													const reason = window.prompt("Why void this answer? (kept with the change)", "");
													if (reason !== null) void run(() => dataApi.voidAttempt(studentId, a.id, reason), "Could not void");
												}}
											>
												Void
											</Button>
										)}
									</td>
								</tr>
							))}
						</tbody>
					</table>
				)}
			</div>
			{data.attempts.length > 25 && (
				<div className="border-t border-fork-line px-5 py-3">
					<Button size="sm" variant="ghost" onClick={() => setAll(!all)}>
						{all ? "Show fewer" : `Show all ${data.attempts.length}`}
					</Button>
				</div>
			)}
		</Card>
	);
}

function ScoreInput({ value, disabled, onSave }: { value: number | null; disabled: boolean; onSave: (score: number) => void }) {
	const [text, setText] = useState(value === null ? "" : String(Math.round(value * 100)));
	const changed = text !== (value === null ? "" : String(Math.round(value * 100)));
	return (
		<form
			className="flex items-center gap-1.5"
			onSubmit={(e) => {
				e.preventDefault();
				const n = Number(text);
				if (Number.isFinite(n) && n >= 0 && n <= 100) onSave(n / 100);
			}}
		>
			<Input aria-label="Score in percent" type="number" min={0} max={100} value={text} disabled={disabled} onChange={(e) => setText(e.target.value)} className="!h-8 !w-[4.5rem] !px-2 text-[12px]" />
			<span className="text-fork-muted">%</span>
			{changed && (
				<Button size="sm" type="submit" disabled={disabled}>
					Save
				</Button>
			)}
		</form>
	);
}

function SimulateForm({ topics, busy, onRun }: { topics: Scores["topics"]; busy: boolean; onRun: (body: { topic_id: string; score: number; questions: number; label: string }, reason: string) => void }) {
	const [topic, setTopic] = useState("");
	const [score, setScore] = useState(40);
	const [questions, setQuestions] = useState(5);
	const [label, setLabel] = useState("Mid-sem quiz");
	const bySkill = useMemo(() => {
		const out = new Map<string, Scores["topics"]>();
		for (const t of topics) out.set(t.skill, [...(out.get(t.skill) ?? []), t]);
		return [...out.entries()];
	}, [topics]);

	return (
		<form
			className="grid gap-x-4 gap-y-3 px-5 py-4 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1.4fr_auto]"
			onSubmit={(e) => {
				e.preventDefault();
				if (topic) onRun({ topic_id: topic, score: score / 100, questions, label }, `Simulated result: ${label}, ${score}%`);
			}}
		>
			<Field label="Add a simulated result: topic" hint="Shows how the plan adapts to a strong or a weak result">
				<Select required value={topic} onChange={(e) => setTopic(e.target.value)}>
					<option value="">Choose a topic…</option>
					{bySkill.map(([skill, ts]) => (
						<optgroup key={skill} label={skill}>
							{ts.map((t) => (
								<option key={t.topic_id} value={t.topic_id}>
									{t.name} ({t.mcq} questions)
								</option>
							))}
						</optgroup>
					))}
				</Select>
			</Field>
			<Field label="Score" hint={`${score}%`}>
				<input type="range" min={0} max={100} step={5} value={score} onChange={(e) => setScore(Number(e.target.value))} className="mt-3 w-full accent-fork-ink" />
			</Field>
			<Field label="Questions">
				<Input type="number" min={1} max={20} value={questions} onChange={(e) => setQuestions(Number(e.target.value))} />
			</Field>
			<Field label="Label">
				<Input maxLength={80} value={label} onChange={(e) => setLabel(e.target.value)} />
			</Field>
			<Button type="submit" disabled={busy || !topic} className="self-end">
				Add result
			</Button>
		</form>
	);
}

// ── Plan settings ────────────────────────────────────────────────────────────

export function SettingsCard({ studentId, onChanged }: { studentId: number; onChanged: () => void }) {
	const [data, setData] = useState<PlanSettings | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [date, setDate] = useState("");
	const [hours, setHours] = useState<Record<string, string>>({});

	useEffect(() => {
		dataApi.settings(studentId).then(
			(d) => {
				setData(d);
				setDate(d.settings?.target_date ?? "");
				setHours(Object.fromEntries(Object.entries(d.settings?.hours ?? {}).map(([k, v]) => [k, String(v)])));
			},
			(e: unknown) => setError(message(e, "Could not load the plan settings")),
		);
	}, [studentId]);

	const offer = async (tool: "set_hours" | "change_deadline", args: Record<string, unknown>) => {
		setBusy(true);
		setError(null);
		try {
			const out = await dataApi.proposeSettings(studentId, tool, args, `Offered: ${tool === "set_hours" ? "study hours" : "target date"}`);
			toast(out.status === "pending" ? `Offered to the student: ${out.label}. It waits in their bell.` : `Not possible as asked: ${out.note ?? out.label}`);
			onChanged();
		} catch (e) {
			setError(message(e, "Could not offer the change"));
		} finally {
			setBusy(false);
		}
	};

	if (!data) return <Card>{error ? <ErrorNote>{error}</ErrorNote> : <Loading />}</Card>;
	const s = data.settings;

	return (
		<Card>
			<Head title="Plan settings" sub="The student's own choices. A change you make here is offered as a preview; their roadmap changes only when they accept it." />
			{!s ? (
				<p className="mt-3 text-[13px] text-fork-muted">This student hasn't set up a plan yet.</p>
			) : (
				<div className="mt-4 flex flex-col gap-5">
					<dl className="grid gap-x-6 gap-y-2 text-[13px] sm:grid-cols-3">
						<div>
							<dt className="text-[11px] text-fork-muted">Goal</dt>
							<dd className="font-semibold">{s.goal ?? (s.guidance_goal ? `Guided: ${s.guidance_goal}` : "—")}</dd>
						</div>
						<div>
							<dt className="text-[11px] text-fork-muted">Roadmap</dt>
							<dd className="font-semibold">{data.plan ? `Version ${data.plan.version} · ${data.plan.reason}` : "None yet"}</dd>
						</div>
						<div>
							<dt className="text-[11px] text-fork-muted">College courses in the roadmap</dt>
							<dd className="font-semibold">{s.include_semester ? "Yes" : "No"}</dd>
						</div>
					</dl>
					<form
						className="flex flex-wrap items-end gap-3"
						onSubmit={(e) => {
							e.preventDefault();
							void offer("change_deadline", { date });
						}}
					>
						<Field label="Target date">
							<Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
						</Field>
						<Button type="submit" variant="secondary" disabled={busy || !date || date === s.target_date}>
							Offer this date
						</Button>
					</form>
					<form
						className="flex flex-wrap items-end gap-3"
						onSubmit={(e) => {
							e.preventDefault();
							const changed = Object.fromEntries(DAYS.filter((d) => hours[d] !== String(s.hours[d])).map((d) => [d, Number(hours[d])]));
							if (Object.keys(changed).length) void offer("set_hours", changed);
						}}
					>
						{DAYS.map((d) => (
							<Field key={d} label={d[0].toUpperCase() + d.slice(1)}>
								<Input type="number" min={0} max={8} step={0.25} value={hours[d] ?? ""} onChange={(e) => setHours({ ...hours, [d]: e.target.value })} className="!w-[4.5rem]" />
							</Field>
						))}
						<Button type="submit" variant="secondary" disabled={busy || DAYS.every((d) => hours[d] === String(s.hours[d]))}>
							Offer these hours
						</Button>
					</form>
				</div>
			)}
			{error && (
				<div className="mt-3">
					<ErrorNote>{error}</ErrorNote>
				</div>
			)}
		</Card>
	);
}

// ── This student's changes ───────────────────────────────────────────────────

export function StudentChanges({ studentId, version }: { studentId: number; version: number }) {
	const [data, setData] = useState<Changes | null>(null);
	useEffect(() => {
		dataApi.changes({ student_id: studentId }).then(setData, () => setData(null));
	}, [studentId, version]);
	if (!data) return null;
	return (
		<Card>
			<Head
				title="Changes to this student"
				sub="Every edit to their data, wherever it was made (here, the API or Adminer), and what was redone after it."
				right={
					<Link to={`/admin/changes?student_id=${studentId}`} className="text-[12px] font-semibold underline decoration-fork-line underline-offset-4">
						All changes
					</Link>
				}
			/>
			{data.changes.length === 0 ? (
				<p className="mt-3 text-[13px] text-fork-muted">No changes recorded yet.</p>
			) : (
				<ul className="mt-3 flex flex-col divide-y divide-fork-line text-[13px]">
					{data.changes.slice(0, 10).map((c) => (
						<li key={c.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
							<span>
								{c.summary}
								{c.reason && <span className="text-fork-muted"> · {c.reason}</span>}
							</span>
							<span className="flex items-center gap-2 text-[11px] text-fork-muted">
								{c.source === "adminer" ? "Adminer" : c.source === "reprocess" ? "catalogue" : (c.actor ?? "admin")} · {day(c.created_at)}
								<StatusChip status={c.status} />
							</span>
						</li>
					))}
				</ul>
			)}
		</Card>
	);
}

export function StatusChip({ status }: { status: string }) {
	const tone = status === "done" ? "done" : status === "failed" ? "alert" : "plain";
	return <Chip tone={tone}>{status}</Chip>;
}
