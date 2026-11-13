import { Link, Outlet } from "react-router";
import { LogOut, MonitorSmartphone } from "lucide-react";
import { homeFor, useAuthStore } from "@/store/auth";

export default function AppLayout() {
	const user = useAuthStore((s) => s.user);
	const logout = useAuthStore((s) => s.logout);

	return (
		<div className="min-h-screen flex flex-col">
			<header className="flex items-center justify-between gap-4 px-6 h-16 border-b">
				<Link to={user ? homeFor(user.role) : "/"} className="font-bold text-xl">
					Learning Buddy
				</Link>

				{/* Who is logged in. Logging out sends you to /login, because the route guard sees no user. */}
				{user && (
					<div className="flex items-center gap-3 text-sm">
						<span className="font-medium">{user.name}</span>
						<span className="hidden sm:inline text-gray-500">{user.email}</span>
						<span className="rounded bg-gray-100 px-2 py-0.5 text-xs uppercase text-gray-700">{user.role}</span>
						<Link to="/sessions" className="flex items-center gap-1.5 rounded border px-3 py-1.5 hover:bg-gray-50">
							<MonitorSmartphone size={16} />
							Sessions
						</Link>
						<button type="button" onClick={() => void logout()} className="flex items-center gap-1.5 rounded border px-3 py-1.5 hover:bg-gray-50 cursor-pointer">
							<LogOut size={16} />
							Log out
						</button>
					</div>
				)}
			</header>

			<main className="flex-1 flex flex-col max-w-7xl mx-auto w-full">
				<Outlet />
			</main>
		</div>
	);
}
