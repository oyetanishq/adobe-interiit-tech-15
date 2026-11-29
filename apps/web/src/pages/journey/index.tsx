import { lazy, Suspense } from "react";

// The island map brings its drawing code and its picture data. It loads when My Journey is opened,
// so the rest of the app does not carry it.
const Page = lazy(() => import("./page"));

/** My Journey, at /journey (./page). */
export default function Journey() {
	return (
		<Suspense fallback={null}>
			<Page />
		</Suspense>
	);
}
