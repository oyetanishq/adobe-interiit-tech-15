import { Navigate, Outlet } from "react-router";
import { IslandTour } from "@/components/island-tour";
import { homeFor, useAuthStore } from "@/store/auth";

/**
 * The logged-out pages, as a split screen: a tour of goal islands fills the left half of the window
 * and the page's form sits in the right half. On a phone the map is a strip across the top. The
 * map stays mounted between /login and /register, so the tour keeps sailing when you switch.
 */
export default function AuthLayout() {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);

	// Already logged in, or just logged in or registered: go to this role's home page
	if (user) return <Navigate to={homeFor(user.role)} replace />;

	return (
		<main className="grid min-h-dvh grid-rows-[auto_1fr] bg-map-paper font-map-mono text-map-ink md:grid-cols-2 md:grid-rows-1">
			{/* Beside a form taller than the window, the map stays put while the form scrolls */}
			<div className="h-56 border-b-[3px] border-map-ink md:sticky md:top-0 md:h-dvh md:self-start md:border-b-0 md:border-r-[3px]">
				<IslandTour />
			</div>

			<div className="flex flex-col px-6 pb-6 pt-11 sm:px-10 md:p-12">
				{/* While the API is still being asked who this is, the form waits: it may not be needed */}
				<div className="mx-auto flex w-full max-w-sm flex-1 flex-col">{status !== "loading" && <Outlet />}</div>
			</div>
		</main>
	);
}
