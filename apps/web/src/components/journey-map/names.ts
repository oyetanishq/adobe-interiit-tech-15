/**
 * Which stops of an open island can show their names at once. A name is a small card beside its pin;
 * it shows only if it covers no other pin and no name already showing, which is the FORK template's
 * rule (its journey-map.js). The stops named first get first pick. The rest show on hover.
 *
 * Sizes are screen pixels. Only the zoom matters, not where the view is, because pins and cards keep
 * their size while the distances between stops grow.
 */
import type { Stop } from "./world.ts";

type Rect = { left: number; top: number; right: number; bottom: number };
const crosses = (a: Rect, b: Rect) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

// Measured from the point a pin stands on: the card to its right, and the pin's own outline
const card = (x: number, y: number): Rect => ({ left: x + 29, top: y - 25, right: x + 29 + 162, bottom: y - 25 + 56 });
const pin = (x: number, y: number): Rect => ({ left: x - 23, top: y - 32, right: x + 23, bottom: y + 14 });

/** `first` are ids that choose before the others: the open topic, then the one being studied. */
export function namesThatFit(stops: Stop[], zoom: number, first: string[] = []): Set<string> {
	const rank = (stop: Stop) => {
		const named = first.indexOf(stop.id);
		if (named !== -1) return named - first.length;
		// then the topics still ahead, soonest first, then the finished ones, latest first
		return stop.status === "done" ? 1e6 - stop.number : stop.number;
	};
	const pins = stops.map((stop) => ({ stop, x: stop.x * zoom, y: stop.y * zoom }));
	const shown: Rect[] = [];
	const names = new Set<string>();
	for (const { stop, x, y } of [...pins].sort((a, b) => rank(a.stop) - rank(b.stop))) {
		const box = card(x, y);
		const crowded = shown.some((other) => crosses(box, other)) || pins.some((other) => other.stop !== stop && crosses(box, pin(other.x, other.y)));
		if (crowded && !first.includes(stop.id)) continue;
		shown.push(box);
		names.add(stop.id);
	}
	return names;
}
