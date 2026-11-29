import { useEffect, useRef } from "react";
import type { PlanModule } from "./plan";
import { Icon } from "./icons";
import { ModuleRows } from "./panel";
import type { Island, Topic, World } from "./world";

type Props = {
	world: World;
	onClose(): void;
	onIsland(island: Island): void;
	onTopic(topic: Topic): void;
	onModule(module: PlanModule): void;
};

/** The whole roadmap as a list: islands in order, each with its topics and their modules. Every entry flies the map there. */
export function Outline({ world, onClose, onIsland, onTopic, onModule }: Props) {
	const dialog = useRef<HTMLDialogElement>(null);
	useEffect(() => {
		const node = dialog.current;
		if (node && !node.open) node.showModal();
	}, []);

	return (
		// A click on the backdrop lands on the dialog itself; Esc closes it through the dialog's own close event
		<dialog ref={dialog} className="journey-dialog journey-outline" aria-labelledby="journey-outline-title" onClose={onClose} onClick={(event) => event.target === dialog.current && onClose()}>
			<header>
				<div>
					<span className="journey-overline">
						{world.totals.done} of {world.totals.modules} modules done
					</span>
					<h2 id="journey-outline-title">The whole roadmap</h2>
				</div>
				<button type="button" className="journey-dialog-close" onClick={onClose} aria-label="Close">
					<Icon name="close" />
				</button>
			</header>
			<div className="journey-dialog-body">
				{world.islands.map((island) => (
					<section key={island.id}>
						<button type="button" className="journey-outline-skill" onClick={() => onIsland(island)}>
							<span>{island.name}</span>
							<small>
								{island.done} of {island.total} done
							</small>
						</button>
						{island.topics.map((topic) => (
							<div key={topic.id}>
								<button type="button" className="journey-topic-name" onClick={() => onTopic(topic)}>
									{topic.topic.name}
								</button>
								<ModuleRows modules={topic.modules} selected={world.current?.module.module_id} onModule={onModule} />
							</div>
						))}
					</section>
				))}
			</div>
		</dialog>
	);
}
