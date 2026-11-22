import { ChevronDown, ChevronUp } from "lucide-react";
import type { MapLayout, MapModule, MapSkill, MapTopic } from "./layout";
import type { Focus } from "./plan-map";
import type { Level, ModuleStatus } from "./types";

type Props = {
	layout: MapLayout;
	level: Level;
	focus: Focus;
	selectedId: string | null;
	open: boolean;
	onToggle(): void;
	onSkill(skill: MapSkill): void;
	onTopic(topic: MapTopic): void;
	onModule(stop: MapModule): void;
};

const DOT: Record<ModuleStatus, string> = {
	done: "bg-map-done text-map-paper border-map-done",
	current: "bg-map-here text-map-paper border-map-here",
	upcoming: "bg-map-paper text-map-route border-map-route",
};

/**
 * The key, as on a printed map: what the marks mean, then the numbered stops for whatever the
 * view is showing. Skills when zoomed out, the topics of the skill in view, then the modules of
 * the topic in view. Every entry flies the map to its stop.
 */
export function MapKey({ layout, level, focus, selectedId, open, onToggle, onSkill, onTopic, onModule }: Props) {
	const skill = layout.skills.find((item) => item.id === focus.skillId);
	const topic = skill?.topics.find((item) => item.id === focus.topicId);

	let heading = layout.plan.goal.variant.name;
	let rows: { id: string; number: number; name: string; note: string; status: ModuleStatus; go(): void }[];
	if (level === "modules" && topic) {
		heading = topic.topic.name;
		rows = topic.modules.map((stop) => ({ id: stop.id, number: stop.module.order, name: stop.module.title, note: "", status: stop.module.status, go: () => onModule(stop) }));
	} else if ((level === "topics" || level === "modules") && skill) {
		heading = skill.skill.name;
		rows = skill.topics.map((item) => ({ id: item.id, number: item.index, name: item.topic.name, note: `${item.done}/${item.total}`, status: item.status, go: () => onTopic(item) }));
	} else {
		rows = layout.skills.map((item) => ({ id: item.id, number: item.index, name: item.skill.name, note: `${item.done}/${item.total}`, status: item.status, go: () => onSkill(item) }));
	}

	return (
		<aside className="w-64 border-[3px] border-map-route bg-map-paper font-map-mono text-[11px] leading-snug text-map-ink shadow-[4px_4px_0_var(--color-map-ink)]">
			<button type="button" onClick={onToggle} aria-expanded={open} className="flex w-full cursor-pointer items-center justify-between px-3 py-1.5">
				<span className="font-map-display text-2xl font-black tracking-wide text-map-route">KEY</span>
				{open ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
			</button>

			{open && (
				<div className="border-t-2 border-dashed border-map-route/50 px-3 pb-3 pt-2">
					<ul className="grid grid-cols-[auto_auto_auto] justify-between gap-y-1.5">
						<Legend mark={<span className="size-3 bg-map-must" />} label="Must" />
						<Legend mark={<span className="h-1 w-4 rounded bg-map-route" />} label="Walked" />
						<Legend mark={<span className={`size-3 rounded-full border-2 ${DOT.done}`} />} label="Done" />
						<Legend mark={<span className="size-3 bg-map-should" />} label="Should" />
						<Legend mark={<span className="w-4 border-t-2 border-dashed border-map-route" />} label="Ahead" />
						<Legend mark={<span className={`size-3 rounded-full border-2 ${DOT.current}`} />} label="Here" />
						<Legend mark={<span className="size-3 bg-map-could" />} label="Could" />
						<Legend mark={<span className="flex size-3.5 items-center justify-center rounded-full bg-map-ink text-[7px] font-bold text-map-paper">+1</span>} label="Shared" />
						<Legend mark={<span className={`size-3 rounded-full border-2 ${DOT.upcoming}`} />} label="Upcoming" />
					</ul>

					<p className="mt-3 border-t-2 border-dashed border-map-route/50 pt-2 font-bold uppercase tracking-wider text-map-route">{heading}</p>
					<ol className="mt-1 max-h-[26vh] overflow-y-auto pr-1">
						{rows.map((row) => (
							<li key={row.id}>
								<button
									type="button"
									onClick={row.go}
									className={`flex w-full cursor-pointer items-start gap-2 rounded px-1 py-1 text-left hover:bg-map-could/70 ${row.id === selectedId ? "bg-map-could" : ""}`}
								>
									<span className={`mt-px flex size-5 shrink-0 items-center justify-center rounded-full border-2 text-[9px] font-bold ${DOT[row.status]}`}>{row.number}</span>
									<span className="flex-1">{row.name}</span>
									{row.note && <span className="text-map-muted">{row.note}</span>}
								</button>
							</li>
						))}
					</ol>
				</div>
			)}
		</aside>
	);
}

function Legend({ mark, label }: { mark: React.ReactNode; label: string }) {
	return (
		<li className="flex items-center gap-1.5">
			<span className="flex w-4 shrink-0 items-center justify-center">{mark}</span>
			{label}
		</li>
	);
}
