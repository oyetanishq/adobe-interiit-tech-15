import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ArrowUpRight, Send } from "lucide-react";
import { Button, ButtonLink, Field, Input, Select } from "@/components/fork/ui";
import { SKILLS, type Opportunity } from "@/lib/opportunities/catalogue";
import { planLoad, readinessAfter, type PlanOption, type Preview } from "@/lib/opportunities/preview";
import {
	dateLabel,
	dateRange,
	effortLabel,
	free,
	fullDate,
	hours,
	openCriteria,
	OUTCOMES,
	sum,
	totalUsed,
	windowLabel,
	type Match,
	type Outcome,
	type Profile,
} from "@/lib/opportunities/radar";
import { LoadLegend, ModeBadge, OpportunityModal, SourceLine, WeekBar } from "./parts";

export function WhyDialog({ match, details, onClose }: { match: Match; details: string; onClose: () => void }) {
	return (
		<OpportunityModal title="Why not Act now?" onClose={onClose}>
			<div className="opp-card-top">
				<ModeBadge mode={match.mode} />
				<strong>{match.item.name}</strong>
			</div>
			{match.reasons.length ? (
				<ul className="opp-bullets">
					{match.reasons.map((reason) => (
						<li key={reason}>{reason}</li>
					))}
				</ul>
			) : (
				<p>FORK is tracking this opportunity for a future window.</p>
			)}
			{match.next.length > 0 && (
				<>
					<h3>What would change it</h3>
					<ul className="opp-bullets">
						{match.next.map((reason) => (
							<li key={reason}>{reason}</li>
						))}
					</ul>
				</>
			)}
			<div className="opp-modal-actions">
				<ButtonLink to={details} onClick={onClose} variant="secondary">
					See the full breakdown <ArrowUpRight size={14} aria-hidden />
				</ButtonLink>
				<Button className="opp-primary" onClick={onClose}>
					Done
				</Button>
			</div>
		</OpportunityModal>
	);
}

export function TradeOffDialog({
	preview,
	profile,
	confirm,
	onClose,
}: {
	preview: Preview;
	profile: Profile;
	confirm: (option: PlanOption) => void;
	onClose: () => void;
}) {
	const [selected, setSelected] = useState<string>();
	const choice = [...preview.options, ...preview.alternatives].find((option, index) => `${option.id}-${index}` === selected);
	const shown = choice ?? preview.options.find((option) => option.schedule);
	const schedule = shown?.schedule;
	const { match } = preview;
	const changes = schedule?.milestone.shifts ?? [];
	const readiness = readinessAfter(profile, changes);
	const current = preview.before[0];
	const allocated = schedule?.milestone.weeks ?? [];
	const prep = sum(allocated.map((week) => week.prep));
	const participation = sum(allocated.map((week) => week.participation));
	const rows = planLoad(preview, shown);
	const options = (rows: PlanOption[], start: number) =>
		rows.map((option, index) => {
			const id = `${option.id}-${start + index}`;
			return (
				<label key={id} className={`opp-plan-option${option.reason ? " is-disabled" : ""}`}>
					<input
						type="radio"
						name="opportunity-choice"
						value={id}
						checked={selected === id}
						disabled={!!option.reason}
						onChange={() => setSelected(id)}
					/>
					<span>
						<strong>{option.label}</strong>
						{option.reason && <small>{option.reason}</small>}
						{option.schedule && <small>{dateRange(option.schedule.milestone.start, option.schedule.milestone.end)}</small>}
					</span>
				</label>
			);
		});
	return (
		<OpportunityModal title={`Make room for ${match.item.name}?`} wide onClose={onClose}>
			<p>{preview.reason ?? "This uses the last of your free time in at least one week. Review the plan before confirming."}</p>
			<div className="opp-trade-summary">
				<section>
					<h3>What you gain</h3>
					<ul className="opp-bullets">
						{shown?.id === "lighter" ? (
							<li>{match.item.lighter?.title}</li>
						) : (
							<>
								<li>
									{openCriteria(match)
										.map((criterion) => criterion.contribution)
										.join(" · ") || match.item.evidence}
								</li>
								<li>
									{match.item.evidence} · {match.item.strength} evidence
								</li>
							</>
						)}
						<li>Practise {match.item.exercises.map((id) => SKILLS[id].short).join(", ")}.</li>
					</ul>
				</section>
				<section>
					<h3>What it costs</h3>
					<ul className="opp-bullets">
						{schedule ? (
							<>
								<li>
									{[prep && `${hours(prep)} prep`, participation && `${hours(participation)} participation`]
										.filter(Boolean)
										.join(" · ")}
								</li>
								<li>
									Free buffer {hours(current ? free(current) : 0)} this week → {hours(schedule.tightest)} in the tightest
									scheduled week
								</li>
							</>
						) : (
							<li>{preview.preparing ? `${hours(match.prep)} prep` : effortLabel(match.item, match.prep)}</li>
						)}
						{changes.length > 0 && (
							<li>
								{changes[0].title} moves from {dateRange(changes[0].from, changes.at(-1)!.from)} to{" "}
								{dateRange(changes[0].to, changes.at(-1)!.to)}.
							</li>
						)}
						{readiness && (
							<li>
								Goal readiness {profile.finish && readiness !== profile.finish ? `${fullDate(profile.finish)} → ` : ""}
								{fullDate(readiness)}
							</li>
						)}
					</ul>
				</section>
			</div>
			{schedule && (
				<section className="opp-trade-load">
					<h3>Before and after</h3>
					<p>Planned hours each week</p>
					{rows.map(({ before, after }) => (
						<div
							key={before.date}
							className={`opp-compare-row${before !== after && (after.opportunity !== before.opportunity || totalUsed(before) !== totalUsed(after)) ? " is-changed" : ""}`}
						>
							<span>{dateLabel(before.date)}</span>
							<div>
								<WeekBar week={before} />
								<WeekBar week={after} added={Math.max(0, after.opportunity - before.opportunity)} />
							</div>
							<b>{before.exam ? "Exams" : `${hours(totalUsed(before))} → ${hours(totalUsed(after))}`}</b>
						</div>
					))}
					<LoadLegend withAdded />
				</section>
			)}
			<fieldset className="opp-plan-options">
				<legend>Choose an option</legend>
				{options(preview.options, 0)}
				{preview.alternatives.length > 0 && (
					<details>
						<summary>Choose what moves instead</summary>
						{options(preview.alternatives, preview.options.length)}
					</details>
				)}
			</fieldset>
			{!profile.demo && !schedule && (
				<Link to="/buddy" className="opp-text-link" onClick={onClose}>
					Review study time in My Buddy <ArrowUpRight size={13} aria-hidden />
				</Link>
			)}
			<div className="opp-modal-actions">
				<Button variant="secondary" onClick={onClose}>
					Keep current plan
				</Button>
				<Button className="opp-primary" disabled={!choice || !!choice.reason} onClick={() => choice && confirm(choice)}>
					Confirm choice
				</Button>
			</div>
		</OpportunityModal>
	);
}

export function OutcomeDialog({
	item,
	latest,
	lighter,
	today,
	onSave,
	onClose,
}: {
	item: Opportunity;
	latest?: Outcome;
	lighter?: boolean;
	today: string;
	onSave: (outcome: Outcome) => void;
	onClose: () => void;
}) {
	const [status, setStatus] = useState<Outcome["status"]>(latest?.status ?? "registered");
	const [link, setLink] = useState(latest?.link ?? "");
	const [external, setExternal] = useState(!!latest?.external);
	const [error, setError] = useState("");
	const credit = status !== "registered" && !lighter;
	const canValidate = credit && item.criteria.includes("external");
	const submit = (event: FormEvent<HTMLFormElement>) => {
		event.preventDefault();
		const url = link.trim();
		if (url && !/^https?:\/\//i.test(url)) {
			setError("Enter a link that starts with https:// or http://.");
			return;
		}
		onSave({ status, link: url || undefined, external: canValidate && external, at: today });
	};
	return (
		<OpportunityModal title="Log an outcome" onClose={onClose}>
			<p>{item.name}</p>
			<form className="opp-outcome-form" onSubmit={submit}>
				<Field label="Outcome">
					<Select value={status} onChange={(event) => setStatus(event.target.value as Outcome["status"])}>
						{Object.entries(OUTCOMES).map(([value, label]) => (
							<option key={value} value={value}>
								{label}
							</option>
						))}
					</Select>
				</Field>
				<Field
					label="Evidence link"
					hint={
						credit
							? "A link to your work counts as medium evidence in Opportunities."
							: "Add a link to keep a record of your progress."
					}
				>
					<Input
						type="url"
						maxLength={2048}
						placeholder="https://…"
						value={link}
						onChange={(event) => {
							setLink(event.target.value);
							setError("");
						}}
					/>
				</Field>
				{canValidate && (
					<label className="opp-checkbox">
						<input type="checkbox" checked={external} onChange={(event) => setExternal(event.target.checked)} /> My link shows an
						official result or a merged contribution.
					</label>
				)}
				{error && (
					<p className="opp-form-error" role="alert">
						{error}
					</p>
				)}
				<div className="opp-modal-actions">
					<Button variant="secondary" onClick={onClose}>
						Cancel
					</Button>
					<Button className="opp-primary" type="submit">
						Save outcome
					</Button>
				</div>
			</form>
		</OpportunityModal>
	);
}

interface Answer {
	text?: string;
	matches?: Match[];
	item?: Opportunity;
}
const aliases: Record<string, string> = { lfx: "OPP-017", mlh: "OPP-003", gsoc: "OPP-004", icpc: "OPP-006", dwsim: "OPP-033" };
const normalize = (value: string) =>
	value
		.toLowerCase()
		.replace(/[^a-z\d]+/g, " ")
		.trim();

function catalogueAnswer(question: string, items: Opportunity[], recommended: Match[]): Answer {
	const query = normalize(question);
	const item =
		items.find((entry) => query.includes(normalize(entry.name)) || query.includes(normalize(entry.id))) ??
		items.find((entry) => query.split(" ").some((word) => aliases[word] === entry.id));
	if (item) return { item };
	if (/^(what should i apply to|anything i should apply to|what fits my goal|show my recommendations)$/.test(query)) {
		return recommended.length
			? { matches: recommended }
			: { text: "There are no recommendations for your current goal and schedule. Browse the catalogue to see what’s available." };
	}
	if (query.includes("hackathon")) {
		const matches = recommended.filter((match) => match.item.type === "Hackathon" && (!query.includes("weekend") || match.mode === "act"));
		return matches.length && !query.includes("weekend")
			? { matches }
			: { text: "I don’t have a hackathon in the catalogue that I can recommend for that request." };
	}
	const checked = items
		.filter((entry) => !entry.demo)
		.map((entry) => entry.source.checked)
		.sort()
		.at(-1);
	return {
		text: `I can answer about entries in the Opportunities catalogue.${checked ? ` The latest source check was ${fullDate(checked)}.` : ""} Try a programme name or ask what fits your goal.`,
	};
}

export function BuddyDialog({
	item,
	items,
	recommended,
	to,
	onClose,
}: {
	item?: Opportunity;
	items: Opportunity[];
	recommended: Match[];
	to: (id: string) => string;
	onClose: () => void;
}) {
	const [text, setText] = useState("");
	const [turns, setTurns] = useState<{ question: string; answer: Answer }[]>(() =>
		item ? [{ question: `What is ${item.name}?`, answer: { item } }] : [],
	);
	const ask = (question: string) => {
		if (!question.trim()) return;
		setTurns((previous) => [...previous, { question: question.trim(), answer: catalogueAnswer(question, items, recommended) }]);
		setText("");
	};
	return (
		<OpportunityModal title="Ask My Buddy" onClose={onClose}>
			<p className="opp-meta">Ask about an opportunity in the catalogue or what fits your goal.</p>
			{!turns.length && (
				<div className="opp-actions">
					<Button variant="secondary" size="sm" onClick={() => ask("What should I apply to?")}>
						What should I apply to?
					</Button>
					<Button variant="secondary" size="sm" onClick={() => ask("What is LFX Mentorship?")}>
						What is LFX Mentorship?
					</Button>
				</div>
			)}
			<div className="opp-chat" role="log" aria-label="Opportunity conversation" aria-live="polite">
				{turns.map(({ question, answer }, index) => (
					<div className="opp-chat-turn" key={index}>
						<p className="opp-chat-question">{question}</p>
						<div className="opp-chat-answer">
							{answer.item && (
								<>
									<p>
										<Link className="opp-text-link" to={to(answer.item.id)} onClick={onClose}>
											{answer.item.name}
										</Link>{" "}
										· {answer.item.id}
									</p>
									<p>{answer.item.about}</p>
									<SourceLine item={answer.item} />
								</>
							)}
							{answer.text && <p>{answer.text}</p>}
							{answer.matches?.map((match) => (
								<section key={match.item.id}>
									<Link className="opp-text-link" to={to(match.item.id)} onClick={onClose}>
										{match.item.name}
									</Link>{" "}
									<span className="opp-meta">· {match.item.id}</span>
									<p>
										<ModeBadge mode={match.mode} /> {windowLabel(match.item, match.cycle)}
									</p>
									<SourceLine item={match.item} stale={match.stale} />
								</section>
							))}
						</div>
					</div>
				))}
			</div>
			<form
				className="opp-chat-form"
				onSubmit={(event) => {
					event.preventDefault();
					ask(text);
				}}
			>
				<Input
					value={text}
					maxLength={300}
					onChange={(event) => setText(event.target.value)}
					aria-label="Ask about an opportunity"
					placeholder="Ask about an opportunity…"
				/>
				<Button type="submit" className="opp-primary opp-icon-button" disabled={!text.trim()} aria-label="Send question">
					<Send size={16} aria-hidden />
				</Button>
			</form>
		</OpportunityModal>
	);
}
