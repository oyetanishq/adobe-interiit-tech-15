import { lazy, Suspense } from "react";

const SkillMastery = lazy(() => import("./index"));

export default function SkillMasteryRoute() {
	return (
		<Suspense fallback={<p className="fork-container font-fork" role="status">Loading Mastery…</p>}>
			<SkillMastery />
		</Suspense>
	);
}
