import { Navigate, Outlet } from "react-router";
import type { Role } from "@/lib/api";
import { homeFor, useAuthStore } from "@/store/auth";

/**
 * Layout route that renders its child routes only for a logged-in user, and only for `role` when given.
 * This is for navigation; the API checks the session and role on every request.
 */
export default function RequireAuth({ role }: { role?: Role }) {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);

	if (status === "loading") {
		// No layout is on screen yet, so this fills the window with the sea the pages sit on
		return <p className="min-h-dvh bg-map-sea p-8 font-map-mono text-xs text-map-muted">Loading…</p>;
	}
	if (!user) {
		return <Navigate to="/login" replace />;
	}
	if (role && user.role !== role) {
		return <Navigate to={homeFor(user.role)} replace />;
	}
	return <Outlet />;
}
