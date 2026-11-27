import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { formatDays, formatMinutes } from "./format";
import type { MapLayout, MapModule, MapTopic } from "./layout";
import type { ModuleStatus } from "./types";

type Props = {
	layout: MapLayout;
	stop: MapModule;
	onClose(): void;
	/** Go to another stop on the route */
	onStop(stop: MapModule): void;
	onTopic(topic: MapTopic): void;
	/** Buttons for this stop, on a student's live roadmap */
	actions?: ReactNode;
};

const STATUS: Record<ModuleStatus, { label: string; className: string }> = {
	done: { label: "Done", className: "bg-map-done text-map-paper" },
	current: { label: "You are here", className: "bg-map-here text-map-paper" },
	upcoming: { label: "Upcoming", className: "border-2 border-map-route text-map-route" },
};

/** Semester islands name their stops differently: practice is optional, self-study is the course's own work. */
function labelFor(kind: string | undefined, status: ModuleStatus): string {
	if (kind === "practice") return status === "done" ? "Ready" : status === "current" ? "Suggested first" : "Suggested";
	if (kind === "study") return status === "done" ? "All done" : "Self-study";
	return STATUS[status].label;
}

/** Everything the plan says about one module, with the stops before and after it on the route. */
export function DetailPanel({ layout, stop, onClose, onStop, onTopic, actions }: Props) {
	const { module } = stop;
	const skill = layout.skills.find((item) => item.id === stop.skillId)!;
	const topic = skill.topics.find((item) => item.id === stop.topicId)!;
	const position = layout.modules.indexOf(stop);
	const previous = layout.modules[position - 1];
	const next = layout.modules[position + 1];
	const status = { ...STATUS[module.status], label: labelFor(module.kind, module.status) };

	return (
		<aside
			aria-label="Module details"
			className="flex max-h-full flex-col border-[3px] border-map-ink bg-map-paper font-map-mono text-xs text-map-ink shadow-[4px_4px_0_var(--color-map-ink)]"
		>
			<div className="flex items-center justify-between gap-2 border-b-2 border-dashed border-map-ink/40 px-4 py-2">
				<span className="font-bold uppercase tracking-wider text-map-route">
					Stop {position + 1} of {layout.modules.length}
				</span>
				<button type="button" onClick={onClose} aria-label="Close" className="-mr-1 cursor-pointer rounded p-1 hover:bg-map-could">
					<X size={16} />
				</button>
			</div>

			<div className="overflow-y-auto px-4 py-3">
				<span className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${status.className}`}>{status.label}</span>
				{module.kind === "practice" && <span className="ml-1.5 inline-block rounded-full border-2 border-dashed border-map-ink px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">Optional</span>}
				{module.kind === "test" && <span className="ml-1.5 inline-block rounded-full border-2 border-map-ink px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider">Test</span>}
				<h2 className="mt-2 font-map-display text-3xl leading-[1.05]">{module.title}</h2>
				<p className="mt-1.5 text-map-muted">
					{skill.skill.name} <span aria-hidden>›</span> {topic.topic.name}
				</p>

				{module.note && <p className="mt-3 border-l-[3px] border-map-here pl-2 leading-relaxed">{module.note}</p>}

				{module.facts ? (
					<dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
						{module.facts.map(([label, value]) => (
							<div key={label} className="contents">
								<dt className="text-map-muted">{label}</dt>
								<dd>{value}</dd>
							</div>
						))}
					</dl>
				) : (
				<dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
					<dt className="text-map-muted">Time</dt>
					<dd>{formatMinutes(module.minutes)}</dd>
					<dt className="text-map-muted">Scheduled</dt>
					<dd>{formatDays(module.first_day, module.last_day)}</dd>
					<dt className="text-map-muted">Level</dt>
					<dd>
						{module.level} <span className="text-map-muted">(skill needs level {skill.skill.required_level})</span>
					</dd>
					<dt className="text-map-muted">Skill is a</dt>
					<dd>{skill.skill.importance}</dd>
					<dt className="text-map-muted">Topic</dt>
					<dd>
						{topic.done} of {topic.total} modules done
					</dd>
				</dl>
				)}

				{actions && <div className="mt-4 flex flex-wrap gap-2 border-t-2 border-dashed border-map-ink/40 pt-3">{actions}</div>}

				{module.also_topics && module.also_topics.length > 0 && (
					<div className="mt-4 border-t-2 border-dashed border-map-ink/40 pt-3">
						<p className="text-map-muted">Also counts toward</p>
						<ul className="mt-1.5 flex flex-wrap gap-1.5">
							{module.also_topics.map((id) => {
								const other = layout.topics.find((item) => item.id === id);
								// A topic outside this plan has nowhere to fly to; show its id as it is
								if (!other) {
									return (
										<li key={id} className="rounded-full border-2 border-map-ink/40 px-2.5 py-0.5">
											{id}
										</li>
									);
								}
								return (
									<li key={id}>
										<button type="button" onClick={() => onTopic(other)} className="cursor-pointer rounded-full border-2 border-map-ink px-2.5 py-0.5 text-left hover:bg-map-could">
											{other.topic.name}
										</button>
									</li>
								);
							})}
						</ul>
					</div>
				)}
			</div>

			<div className="mt-auto grid grid-cols-2 border-t-2 border-dashed border-map-ink/40">
				<button
					type="button"
					disabled={!previous}
					onClick={() => previous && onStop(previous)}
					className="flex cursor-pointer items-center gap-1 px-3 py-2.5 hover:bg-map-could disabled:cursor-default disabled:opacity-35 disabled:hover:bg-transparent"
				>
					<ChevronLeft size={15} /> Previous
				</button>
				<button
					type="button"
					disabled={!next}
					onClick={() => next && onStop(next)}
					className="flex cursor-pointer items-center justify-end gap-1 border-l-2 border-dashed border-map-ink/40 px-3 py-2.5 hover:bg-map-could disabled:cursor-default disabled:opacity-35 disabled:hover:bg-transparent"
				>
					Next stop <ChevronRight size={15} />
				</button>
			</div>
		</aside>
	);
}
