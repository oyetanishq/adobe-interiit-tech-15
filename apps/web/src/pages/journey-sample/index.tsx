import { lazy, Suspense } from "react";

// The island map brings its drawing code and its picture data. It loads when this route is opened,
// so the rest of the app does not carry it.
const Page = lazy(() => import("./page"));

/** The public sample of the island roadmap, at /recommended-plan-2. */
export default function JourneySample() {
	return (
		<Suspense fallback={null}>
			<Page />
		</Suspense>
	);
}
