import { lazy, Suspense } from "react";
import { Navigate, useParams, useSearchParams } from "react-router";

const Opportunities = lazy(() => import("./index"));

export default function OpportunitiesRoute() {
	return (
		<Suspense
			fallback={
				<p className="fork-container font-fork text-sm" role="status">
					Loading Opportunities…
				</p>
			}
		>
			<Opportunities />
		</Suspense>
	);
}

export function LegacyStudioRedirect() {
	const { id } = useParams();
	const [params] = useSearchParams();
	if (id) return <Navigate replace to={`/opportunities/${encodeURIComponent(id)}`} />;
	const collection = params.get("tab");
	const query = params.get("q");
	const next = new URLSearchParams({ tab: "projects" });
	if (collection && collection !== "for-you") next.set("collection", collection);
	if (query) next.set("q", query);
	return <Navigate replace to={`/opportunities?${next}`} />;
}
