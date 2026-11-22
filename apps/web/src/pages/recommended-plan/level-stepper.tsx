import { LEVEL_LABEL, LEVELS, type Level } from "./types";

/** Shows which of the five zoom levels the map is at, and jumps to one when clicked. */
export function LevelStepper({ level, onPick }: { level: Level; onPick(level: Level): void }) {
	return (
		<nav aria-label="Zoom level" className="flex rounded-full border-2 border-map-ink bg-map-paper p-0.5 font-map-mono text-xs shadow-[3px_3px_0_var(--color-map-ink)]">
			{LEVELS.map((item, i) => {
				const active = item === level;
				return (
					<button
						key={item}
						type="button"
						aria-current={active ? "step" : undefined}
						aria-label={`${LEVEL_LABEL[item]} level`}
						onClick={() => onPick(item)}
						className={`cursor-pointer rounded-full px-2.5 py-1.5 sm:px-3 ${active ? "bg-map-route font-bold text-map-paper" : "text-map-ink hover:bg-map-could"}`}
					>
						{/* On a narrow screen only the current level is spelled out */}
						<span className={active ? "" : "sm:hidden"}>{active ? LEVEL_LABEL[item] : i + 1}</span>
						{!active && <span className="hidden sm:inline">{LEVEL_LABEL[item]}</span>}
					</button>
				);
			})}
		</nav>
	);
}
