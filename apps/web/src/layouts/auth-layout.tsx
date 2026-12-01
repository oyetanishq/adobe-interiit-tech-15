import { Navigate, Outlet } from "react-router";
import { Mascot } from "@/components/calm";
import { CalmShell } from "@/layouts/onboarding-shell";
import { sceneSrc, situation } from "@/lib/calm";
import { homeFor, useAuthStore } from "@/store/auth";

/**
 * The logged-out pages as the template's "welcome" screen (docs/fork-redesign, Phase 1): the lakeshore scene
 * with rippling water and the buddy, and the page's form beside it. Same markup and styles as the template.
 */
export default function AuthLayout() {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);

	// Already logged in, or just logged in or registered: go to this role's home page
	if (user) return <Navigate to={homeFor(user.role)} replace />;
	const { pose } = situation("welcome");

	return (
		<CalmShell
			screen="welcome"
			phase={0}
			percent={8}
			illustration={
				<figure className="cw-scene cw-scene-shore" aria-label="A quiet morning at the lakeshore">
					<img className="cw-landscape" src={sceneSrc("shore")} alt="" decoding="async" fetchPriority="high" />
					<div className="cw-water" aria-hidden="true">
						<i />
						<i />
					</div>
					<div className="cw-character" aria-hidden="true">
						<Mascot pose={pose} animal="penguin" />
					</div>
					<figcaption>A place to begin.</figcaption>
				</figure>
			}
			footerNote="Kibo · Student guidance"
		>
			{status !== "loading" && <Outlet />}
		</CalmShell>
	);
}
