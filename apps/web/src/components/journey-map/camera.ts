/**
 * Moves the island map: drag, wheel and pinch through d3-zoom (as on the old plan map), flights to an
 * island or a stop, and the decision of which islands are open. It writes the view straight to the
 * DOM, so nothing in React renders while the map moves; React hears only when an island opens or
 * closes, or when the island in the middle of the view changes.
 */
import { select } from "d3-selection";
import "d3-transition";
import { zoom, zoomIdentity, zoomTransform, type D3ZoomEvent, type ZoomTransform } from "d3-zoom";
import { STOP_GAP, WIDEST_ISLAND } from "./walks.ts";
import { detailOf, ISLAND_WIDTH, type Island, type Stop, type World } from "./world.ts";

/** Width of the details panel, which flights leave room for. */
export const PANEL_WIDTH = 340;
/** However few stops it has, an island stays closed while it is narrower than this on screen. */
const OPEN_WIDTH = 300;
/** Narrower than this, an island's label is only its mark. */
const FAR_WIDTH = 170;
/** How many islands, from the start of the route, the map shows when it first opens. */
const START_ISLANDS = 3;

export type Camera = {
	fit(): void;
	/** Fly to an island so it fills the view, open */
	toIsland(island: Island, panel?: boolean): void;
	/** Centre a stop, zooming in if its island is still closed */
	toStop(stop: Stop, panel?: boolean): void;
	zoomBy(factor: number): void;
	panBy(dx: number, dy: number): void;
	/** Where the view is, to hand to the next camera when the map is rebuilt */
	view(): ZoomTransform;
	destroy(): void;
};

export type CameraEvents = {
	/** The set of open islands changed: those in view and zoomed in far enough for their stops */
	onOpen(ids: string[]): void;
	/** The open island under the middle of the view, or null */
	onFocus(id: string | null): void;
	/** The view moved. `zoom` is screen pixels per map unit; `percent` is the zoom against the whole map fitting */
	onMove(zoom: number, percent: number): void;
};

export function mountCamera(viewport: HTMLElement, worldEl: HTMLElement, world: World, events: () => CameraEvents, start?: ZoomTransform | null): Camera {
	const selection = select<HTMLElement, unknown>(viewport);
	const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
	const width = () => viewport.clientWidth;
	const height = () => viewport.clientHeight;

	// Islands are drawn at different sizes: the smallest decides how far in the view may go, the largest when any can open
	const smallest = Math.min(...world.islands.map((island) => island.width));
	const largest = Math.max(...world.islands.map((island) => island.width));

	const fitScale = () => Math.min((width() - 32) / world.width, (height() - 32) / world.height);
	const minScale = () => fitScale() * 0.8;
	// Far enough in for the fullest island's stops to show their names
	const maxScale = () => Math.max(fitScale() * 2, Math.max(WIDEST_ISLAND, width() * 1.5) / smallest);

	/** The zoom at which an island opens: its two closest stops are STOP_GAP apart, and never while the whole map is in view. */
	const opening = new Map<Island, number>();
	const openScale = (island: Island) => {
		let scale = opening.get(island);
		if (scale === undefined) {
			const { gap } = detailOf(island);
			scale = Math.max(Number.isFinite(gap) ? STOP_GAP / gap : 0, OPEN_WIDTH / island.width, fitScale() * 1.3);
			opening.set(island, scale);
		}
		return scale;
	};

	let open = "";
	let focus: string | null = null;
	const behaviour = zoom<HTMLElement, unknown>()
		.clickDistance(5)
		.on("zoom", (event: D3ZoomEvent<HTMLElement, unknown>) => {
			const { x, y, k } = event.transform;
			worldEl.style.transform = `translate(${x}px, ${y}px) scale(${k})`;
			worldEl.style.setProperty("--inv", String(1 / k));
			viewport.classList.toggle("is-far", k * ISLAND_WIDTH < FAR_WIDTH);

			// Open islands: in or near the view, and zoomed in far enough. Nothing is worked out for the others.
			const w = width();
			const h = height();
			const left = (-x - w * 0.15) / k;
			const top = (-y - h * 0.15) / k;
			const right = (w * 1.15 - x) / k;
			const bottom = (h * 1.15 - y) / k;
			const centreX = (w / 2 - x) / k;
			const centreY = (h / 2 - y) / k;
			const ids: string[] = [];
			let under: string | null = null;
			if (k * largest >= OPEN_WIDTH) {
				for (const island of world.islands) {
					const { box } = island;
					if (box.x1 < left || box.x0 > right || box.y1 < top || box.y0 > bottom || k < openScale(island)) continue;
					ids.push(island.id);
					if (centreX >= box.x0 && centreX <= box.x1 && centreY >= box.y0 && centreY <= box.y1) under = island.id;
				}
			}
			const key = ids.join("|");
			if (key !== open) {
				open = key;
				events().onOpen(ids);
			}
			if (under !== focus) {
				focus = under;
				events().onFocus(under);
			}
			events().onMove(k, Math.round((k / fitScale()) * 100));
		});

	const applyLimits = () => {
		// Room around the map, so an island at its edge can still be centred beside the details panel
		const margin = Math.max(world.width, world.height) * 0.5;
		behaviour.scaleExtent([minScale(), maxScale()]).translateExtent([
			[-margin, -margin],
			[world.width + margin, world.height + margin],
		]);
	};

	/** The part of the view not covered by the header, or by the details panel when it is open. */
	const frame = (panel: boolean) => {
		const wide = width() >= 768;
		// Past the folded sidebar's rail, when it floats over the map (--map-left in styles/journey.css)
		const left = 16 + (parseFloat(getComputedStyle(viewport).getPropertyValue("--map-left")) || 0);
		const top = 72;
		const right = panel && wide ? PANEL_WIDTH + 32 : 16;
		const bottom = panel && !wide ? height() * 0.5 : 16;
		return { x: left + (width() - left - right) / 2, y: top + (height() - top - bottom) / 2, width: width() - left - right, height: height() - top - bottom };
	};
	const centreOn = (px: number, py: number, k: number, panel = false) => {
		const { x, y } = frame(panel);
		return zoomIdentity.translate(x - k * px, y - k * py).scale(k);
	};
	const whole = () => {
		const k = fitScale();
		// A little above the middle, so the bottom row's labels clear the next-stop card
		return zoomIdentity.translate((width() - k * world.width) / 2, Math.max(8, (height() - k * world.height) / 2 - 20)).scale(k);
	};
	/** Where a freshly opened map starts: the first few islands on the left, filling the view, so the start of the route is readable. */
	const firstView = () => {
		const first = world.islands.slice(0, START_ISLANDS);
		if (world.islands.length <= START_ISLANDS) return whole();
		const x0 = Math.min(...first.map((island) => island.box.x0));
		const x1 = Math.max(...first.map((island) => island.box.x1));
		const y0 = Math.min(...first.map((island) => island.box.y0));
		const y1 = Math.max(...first.map((island) => island.box.y1));
		const { width: w, height: h } = frame(false);
		const k = Math.max(fitScale(), Math.min(w / (x1 - x0), h / (y1 - y0)) * 0.92);
		return centreOn((x0 + x1) / 2, (y0 + y1) / 2, k);
	};
	const clamp = (k: number) => Math.min(maxScale(), Math.max(minScale(), k));
	const fly = (target: ZoomTransform, duration = 750) => {
		// Keep flights inside the same limits as dragging, or the first drag afterwards would jump
		const allowed = behaviour.constrain()(
			target,
			[
				[0, 0],
				[width(), height()],
			],
			behaviour.translateExtent(),
		);
		if (still) selection.call(behaviour.transform, allowed);
		else selection.transition().duration(duration).call(behaviour.transform, allowed);
	};

	applyLimits();
	selection.call(behaviour).on("dblclick.zoom", null);
	selection.call(behaviour.transform, start ?? firstView());

	// A new window size moves every threshold: work them out again and re-apply the view. Only on a real
	// change: the observer also reports the size it starts with, and re-applying the view stops a flight
	// already under way (a module opened from a link flies as soon as the map is drawn).
	let size = `${width()}x${height()}`;
	const observer = new ResizeObserver(() => {
		const now = `${width()}x${height()}`;
		if (now === size) return;
		size = now;
		opening.clear();
		applyLimits();
		selection.call(behaviour.scaleBy, 1);
	});
	observer.observe(viewport);

	return {
		fit: () => fly(whole()),
		toIsland(island, panel = false) {
			const { width: w, height: h } = frame(panel);
			// Wide enough to show a fifth of the island before and after it, so the student sees where the route goes
			const index = world.islands.indexOf(island);
			const before = world.islands[index - 1];
			const after = world.islands[index + 1];
			const reachLeft = before ? island.x - (before.box.x1 - before.width / 5) : 0;
			const reachRight = after ? after.box.x0 + after.width / 5 - island.x : 0;
			const reach = Math.max(reachLeft, reachRight, island.width / 2);
			const fill = Math.min(w / (2 * reach), (h / island.height) * 0.86);
			// Never so far out that the island stays closed
			fly(centreOn(island.x, island.y, clamp(Math.max(fill, openScale(island))), panel));
		},
		toStop(stop, panel = false) {
			const k = zoomTransform(viewport).k;
			fly(centreOn(stop.x, stop.y, clamp(Math.max(k, openScale(stop.island) * 1.3)), panel));
		},
		zoomBy(factor) {
			if (still) selection.call(behaviour.scaleBy, factor);
			else selection.transition().duration(220).call(behaviour.scaleBy, factor);
		},
		panBy(dx, dy) {
			const k = zoomTransform(viewport).k;
			if (still) selection.call(behaviour.translateBy, dx / k, dy / k);
			else selection.transition().duration(160).call(behaviour.translateBy, dx / k, dy / k);
		},
		view: () => zoomTransform(viewport),
		destroy() {
			observer.disconnect();
			selection.interrupt().on(".zoom", null);
		},
	};
}
