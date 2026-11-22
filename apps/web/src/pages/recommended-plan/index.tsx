import { lazy, Suspense } from "react";

// The map brings its own drawing code. It loads when this route is opened, so the rest of the
// app does not carry it.
const Page = lazy(() => import("./page"));

export default function RecommendedPlan() {
	return (
		<Suspense fallback={null}>
			<Page />
		</Suspense>
	);
}
