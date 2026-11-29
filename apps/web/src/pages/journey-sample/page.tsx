import { useEffect, useState } from "react";
import "@/styles/journey.css";

import JourneyMap from "@/components/journey-map";
import { parsePlan, type Plan } from "@/components/journey-map/plan";

/** The sample roadmap this page shows. The page itself is not dynamic: it always draws this one file. */
const PLAN_URL = "/recommended-plan-2.json";

/**
 * The public sample of the island roadmap (docs/fork-redesign/journey-islands.md). All it does is fetch
 * one static roadmap and hand it to <JourneyMap>, which is the part that can draw any roadmap.
 */
export default function JourneySample() {
	const [plan, setPlan] = useState<Plan | null>(null);
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		let active = true;
		fetch(PLAN_URL)
			.then((response) => {
				if (!response.ok) throw new Error(`Could not load the plan (${response.status})`);
				return response.json();
			})
			.then((raw: unknown) => active && setPlan(parsePlan(raw)))
			.catch((err: unknown) => active && setError(err instanceof Error ? err.message : "Could not load the plan"));
		return () => {
			active = false;
		};
	}, []);

	if (!plan) {
		return <div className="fork-map journey-wait flex h-dvh items-center justify-center p-6 font-fork">{error ? <p role="alert">{error}</p> : <p>Drawing your map…</p>}</div>;
	}
	return (
		<div className="h-dvh">
			<JourneyMap plan={plan} title="Recommended plan" back="/" backLabel="FORK" />
		</div>
	);
}
