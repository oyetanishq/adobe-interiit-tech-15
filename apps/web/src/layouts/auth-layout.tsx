import { Navigate, Outlet } from "react-router";
import { IslandTour, OpenSea } from "@/components/island-tour";
import { homeFor, useAuthStore } from "@/store/auth";

/**
 * The logged-out pages: one card on the open sea, with a tour of goal islands on its left and the
 * page's form on its right. The card stays mounted between /login and /register, so the tour
 * keeps sailing when you switch.
 */
export default function AuthLayout() {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);

	// Still asking the API who this is: show the sea, not a form that may be about to go away
	if (status === "loading") return <div className="min-h-dvh bg-map-sea" />;
	// Already logged in, or just logged in or registered: go to this role's home page
	if (user) return <Navigate to={homeFor(user.role)} replace />;

	return (
		<main className="relative flex min-h-dvh items-center justify-center bg-map-sea p-4 font-map-mono text-map-ink sm:p-8">
			<OpenSea />

			<div className="relative grid w-full max-w-md border-[3px] border-map-ink bg-map-paper shadow-[6px_6px_0_var(--color-map-ink)] md:max-w-4xl md:grid-cols-2">
				{/* The map, framed like a print on the card */}
				<div className="p-3 pb-0 md:p-4 md:pr-0">
					<div className="h-44 border-2 border-map-ink md:h-full md:min-h-[28rem]">
						<IslandTour />
					</div>
				</div>

				<div className="flex flex-col p-6 pt-9 sm:p-8 sm:pt-10 md:p-10">
					<Outlet />
				</div>
			</div>
		</main>
	);
}
