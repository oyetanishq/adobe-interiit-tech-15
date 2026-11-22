// d3-voronoi-map ships no types. This covers the part layout.ts uses.
declare module "d3-voronoi-map" {
	type Point = [number, number];

	/** One cell: its corner points, plus the datum it was computed for. */
	export type VoronoiMapPolygon<T> = Point[] & {
		site: { x: number; y: number; originalObject: { data: { originalData: T } } };
	};

	export interface VoronoiMapSimulation<T> {
		weight(accessor: (d: T) => number): this;
		clip(polygon: Point[]): this;
		prng(random: () => number): this;
		initialPosition(accessor: (d: T, i: number, data: T[], simulation: VoronoiMapSimulation<T>) => Point): this;
		convergenceRatio(ratio: number): this;
		maxIterationCount(count: number): this;
		minWeightRatio(ratio: number): this;
		tick(): void;
		stop(): this;
		state(): { ended: boolean; iterationCount: number; convergenceRatio: number; polygons: VoronoiMapPolygon<T>[] };
	}

	export function voronoiMapSimulation<T>(data: T[]): VoronoiMapSimulation<T>;
}
