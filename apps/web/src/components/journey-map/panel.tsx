/**
 * The details panel at the top right. The map draws islands and topics; everything below a topic is
 * here: a skill lists its topics and their modules, a topic lists its modules, and a module shows
 * what the roadmap says about it.
 */
import { ResourceList } from "@/components/resource-list";
import type { ReactNode } from "react";
import { formatDay, formatDays, formatHours, formatMinutes, statusLabel, type ModuleStatus, type PlanModule } from "./plan";
import { Icon } from "./icons";
import type { Entry, Island, Topic, World } from "./world";

const sentence = (word: string) => word.charAt(0) + word.slice(1).toLowerCase();
const STATE: Record<ModuleStatus, string> = { done: "Done", current: "In progress", upcoming: "Upcoming" };

type Moves = {
	onClose(): void;
	onIsland(island: Island): void;
	onTopic(topic: Topic): void;
	onModule(module: PlanModule): void;
};

/** A module's place in the study order, dressed as a pin: ticked when done, filled for the one being studied. */
function ModuleNumber({ module }: { module: PlanModule }) {
	return <span className={`key-number is-${module.status}`}>{module.order}</span>;
}

/** A topic's modules, each opening its details. */
export function ModuleRows({ modules, selected, onModule }: { modules: PlanModule[]; selected?: string | null; onModule(module: PlanModule): void }) {
	return (
		<ol className="journey-stop-list">
			{modules.map((module) => (
				<li key={module.module_id}>
					<button type="button" aria-current={module.module_id === selected ? "true" : undefined} onClick={() => onModule(module)}>
						<ModuleNumber module={module} />
						<span>{module.title}</span>
						{module.kind === "known" ? (
							// proved by the student's answers: ticked, its time faded because it was never scheduled
							<small className="is-proved" title={module.grade ? `From your grade (${module.grade}): not scheduled` : "Proved by your answers: not scheduled"}>
								<Icon name="check" />
								{formatMinutes(module.minutes)}
							</small>
						) : (
							<small>{module.kind === "test" ? "Test" : module.kind === "course" ? `Course · ${formatMinutes(module.minutes)}` : formatMinutes(module.minutes)}</small>
						)}
					</button>
				</li>
			))}
		</ol>
	);
}

function Shell({ label, over, title, onClose, steps, children }: { label: string; over: string; title: string; onClose(): void; steps: ReactNode; children: ReactNode }) {
	return (
		<aside aria-label={label} className="journey-dialog">
			<header>
				<div>
					<span className="journey-overline">{over}</span>
					<h2>{title}</h2>
				</div>
				<button type="button" className="journey-dialog-close" onClick={onClose} aria-label="Close">
					<Icon name="close" />
				</button>
			</header>
			<div className="journey-dialog-body">{children}</div>
			<div className="journey-panel-steps">{steps}</div>
		</aside>
	);
}

function State({ status, here }: { status: ModuleStatus; here?: boolean }) {
	return (
		<span className={`journey-state is-${here ? "current" : status === "current" ? "upcoming" : status}`}>
			{status === "done" && <Icon name="check" />}
			{here ? "You are here" : STATE[status]}
		</span>
	);
}

/** A skill: how much it matters, how far along it is, and its topics with their modules. */
export function SkillPanel({ world, island, onClose, onIsland, onTopic, onModule }: Moves & { world: World; island: Island }) {
	const { skill } = island;
	const previous = world.islands[island.index - 1];
	const next = world.islands[island.index + 1];
	return (
		<Shell
			label="Skill details"
			over={`Island ${island.index + 1} of ${world.islands.length}`}
			title={island.name}
			onClose={onClose}
			steps={
				<>
					<button type="button" disabled={!previous} onClick={() => previous && onIsland(previous)}>
						<Icon name="back" /> Previous
					</button>
					<button type="button" disabled={!next} onClick={() => next && onIsland(next)}>
						Next island <Icon name="arrow" />
					</button>
				</>
			}
		>
			<State status={island.status} here={world.current?.island === island} />
			<span className="journey-state is-plain">{sentence(skill.importance)}</span>

			<dl className="journey-facts">
				<dt>Topics</dt>
				<dd>
					{island.topics.filter((topic) => topic.status === "done").length} of {island.topics.length} done
				</dd>
				<dt>Modules</dt>
				<dd>
					{island.done} of {island.total} done
				</dd>
				<dt>Time</dt>
				<dd>
					{formatHours(island.minutesDone)} of {formatHours(island.minutes)}
				</dd>
				<dt>Scheduled</dt>
				<dd>{formatDays(island.firstDay, island.lastDay)}</dd>
				<dt>Level needed</dt>
				<dd>{skill.required_level}</dd>
			</dl>

			<div className="journey-panel-section">
				{island.topics.map((topic) => (
					<div key={topic.id}>
						<button type="button" className="journey-topic-name" onClick={() => onTopic(topic)}>
							{topic.topic.name}
						</button>
						<ModuleRows modules={topic.modules} onModule={onModule} />
					</div>
				))}
			</div>
		</Shell>
	);
}

/** A topic: one stop on the map. Its modules are listed here, not drawn. */
export function TopicPanel({ world, topic, onClose, onIsland, onTopic, onModule, actions }: Moves & { world: World; topic: Topic; actions?: ReactNode }) {
	const { island } = topic;
	const previous = world.topics[topic.number - 2];
	const next = world.topics[topic.number];
	return (
		<Shell
			label="Topic details"
			over={`Topic ${topic.number} of ${world.topics.length}`}
			title={topic.topic.name}
			onClose={onClose}
			steps={
				<>
					<button type="button" disabled={!previous} onClick={() => previous && onTopic(previous)}>
						<Icon name="back" /> Previous
					</button>
					<button type="button" disabled={!next} onClick={() => next && onTopic(next)}>
						Next topic <Icon name="arrow" />
					</button>
				</>
			}
		>
			<State status={topic.status} here={topic.here} />
			<p>
				<button type="button" className="journey-text-action" onClick={() => onIsland(island)}>
					{island.skill.name}
				</button>
			</p>

			<dl className="journey-facts">
				<dt>Modules</dt>
				<dd>
					{topic.done} of {topic.total} done
				</dd>
				<dt>Time</dt>
				<dd>
					{formatMinutes(topic.minutesDone)} of {formatMinutes(topic.minutes)}
				</dd>
				<dt>Scheduled</dt>
				<dd>{formatDays(topic.firstDay, topic.lastDay)}</dd>
				<dt>Level</dt>
				<dd>
					{topic.topic.level} <span>(skill needs level {island.skill.required_level})</span>
				</dd>
			</dl>

			<div className="journey-panel-section">
				<p>Modules</p>
				<ModuleRows modules={topic.modules} onModule={onModule} />
			</div>
			{actions && <div className="journey-panel-section journey-dialog-actions">{actions}</div>}
		</Shell>
	);
}

/** Everything the roadmap says about one module, with the modules before and after it in study order. */
export function ModulePanel({ world, entry, onClose, onIsland, onTopic, onModule, actions }: Moves & { world: World; entry: Entry; actions?: ReactNode }) {
	const { module, topic, island } = entry;
	const { skill } = island;
	const position = world.order.indexOf(entry);
	const previous = world.order[position - 1];
	const next = world.order[position + 1];
	const byId = new Map(world.topics.map((item) => [item.id, item]));

	return (
		<Shell
			label="Module details"
			over={`Module ${position + 1} of ${world.order.length}`}
			title={module.title}
			onClose={onClose}
			steps={
				<>
					<button type="button" disabled={!previous} onClick={() => previous && onModule(previous.module)}>
						<Icon name="back" /> Previous
					</button>
					<button type="button" disabled={!next} onClick={() => next && onModule(next.module)}>
						Next module <Icon name="arrow" />
					</button>
				</>
			}
		>
			<span className={`journey-state is-${module.status}`}>
				{module.status === "done" && <Icon name="check" />}
				{module.grade ? "From your grade" : statusLabel(module.kind, module.status)}
			</span>
			{module.kind === "practice" && <span className="journey-state is-plain">Optional</span>}
			{module.kind === "test" && <span className="journey-state is-plain">Test</span>}
			{module.kind === "course" && module.course && <span className="journey-state is-plain">{module.course}</span>}
			<p>
				<button type="button" className="journey-text-action" onClick={() => onIsland(island)}>
					{skill.name}
				</button>{" "}
				<span aria-hidden>›</span>{" "}
				<button type="button" className="journey-text-action" onClick={() => onTopic(topic)}>
					{topic.topic.name}
				</button>
			</p>

			{module.note && <p className="journey-note">{module.note}</p>}

			<dl className="journey-facts">
				{module.facts ? (
					module.facts.map(([label, value]) => (
						<div key={label} className="contents">
							<dt>{label}</dt>
							<dd>{value}</dd>
						</div>
					))
				) : (
					<>
						<dt>Time</dt>
						<dd>{module.kind === "known" ? `${formatMinutes(module.minutes)}, not scheduled` : formatMinutes(module.minutes)}</dd>
						<dt>{module.grade ? "Covered by" : module.kind === "known" ? "Proved" : module.kind === "course" ? "In the course" : "Scheduled"}</dt>
						<dd>{module.grade ? module.grade : module.kind === "known" ? formatDay(module.first_day) : formatDays(module.first_day, module.last_day)}</dd>
						<dt>Level</dt>
						<dd>
							{module.level} <span>(skill needs level {skill.required_level})</span>
						</dd>
						<dt>Skill is a</dt>
						<dd>{sentence(skill.importance)}</dd>
						<dt>Topic</dt>
						<dd>
							{topic.done} of {topic.total} modules done
						</dd>
					</>
				)}
			</dl>

			{actions && <div className="journey-panel-section journey-dialog-actions">{actions}</div>}

			{module.resources && module.resources.length > 0 && (
				<div className="journey-panel-section">
					<p>Where to learn it</p>
					<ResourceList resources={module.resources} limit={3} />
				</div>
			)}

			{module.also_topics && module.also_topics.length > 0 && (
				<div className="journey-panel-section">
					<p>Also counts toward</p>
					<ul className="journey-chapters">
						{module.also_topics.map((id) => {
							const other = byId.get(id);
							// A topic outside this roadmap has nowhere to fly to; show its id as it is
							return (
								<li key={id}>
									{other ? (
										<button type="button" onClick={() => onTopic(other)}>
											{other.topic.name}
										</button>
									) : (
										<span className="journey-chip-fixed">{id}</span>
									)}
								</li>
							);
						})}
					</ul>
				</div>
			)}
		</Shell>
	);
}
