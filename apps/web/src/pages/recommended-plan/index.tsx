import { lazy, Suspense } from "react";

// The map brings its own drawing code. It loads when this route is opened, so the rest of the
// app does not carry it.
const Page = lazy(() => import("./page"));

/** `load` gives the plan (the static sample file when omitted); `back` is where the home links go. */
export default function RecommendedPlan(props: { load?: () => Promise<unknown>; back?: string; live?: boolean }) {
	return (
		<Suspense fallback={null}>
			<Page {...props} />
		</Suspense>
	);
}
