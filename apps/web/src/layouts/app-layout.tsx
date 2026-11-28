import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { Dumbbell, FlaskConical, GraduationCap, House, LogOut, Map as MapIcon, Menu, MonitorSmartphone, PanelLeftClose, PanelLeftOpen, Route as RouteIcon, Target, Users, X, type LucideIcon } from "lucide-react";
import ChatDrawer from "@/components/chat-drawer";
import { Chip } from "@/components/ui";
import type { Role } from "@/lib/api";
import { iconButtonClass } from "@/lib/styles";
import { homeFor, useAuthStore } from "@/store/auth";

/** The pages each role can go to. `end`: only that exact path counts as being on the page. */
const NAV: Record<Role, { to: string; label: string; icon: LucideIcon; end?: boolean }[]> = {
	student: [
		{ to: "/", label: "Today", icon: House, end: true },
		{ to: "/roadmap", label: "Roadmap", icon: RouteIcon, end: true },
		{ to: "/roadmap/map", label: "Map", icon: MapIcon },
		{ to: "/mastery", label: "Mastery", icon: Target },
		{ to: "/practice", label: "Practice", icon: Dumbbell },
		{ to: "/playground", label: "Playground", icon: FlaskConical },
		{ to: "/profile", label: "Profile", icon: GraduationCap },
		{ to: "/sessions", label: "Sessions", icon: MonitorSmartphone },
	],
	admin: [
		{ to: "/admin", label: "Students", icon: Users },
		{ to: "/sessions", label: "Sessions", icon: MonitorSmartphone },
	],
};

// Remembered in this browser: "collapsed" when the sidebar is folded down to its icons
const STORAGE_KEY = "lb_sidebar";

function wasCollapsed(): boolean {
	try {
		return localStorage.getItem(STORAGE_KEY) === "collapsed";
	} catch {
		return false; // storage blocked: start unfolded
	}
}

const itemClass = "flex cursor-pointer items-center gap-2.5 border-2 px-3 py-2 text-xs font-bold uppercase tracking-wider outline-offset-2 outline-map-ink focus-visible:outline-2";
// The page you are on is filled in, like the current level on the map's stepper
const onPage = "border-map-ink bg-map-route text-map-paper shadow-[2px_2px_0_var(--color-map-ink)]";
const offPage = "border-transparent hover:border-map-ink/40 hover:bg-map-could";

/**
 * The logged-in pages: a paper sidebar down the left, and the page on the map's sea beside it.
 * On a wide screen the sidebar folds down to a strip of icons and back. On a phone it is out of
 * sight until the menu button slides it in over the page.
 */
export default function AppLayout() {
	const user = useAuthStore((s) => s.user);
	// The map fills everything beside the sidebar, with no page margins
	const fullBleed = useLocation().pathname === "/roadmap/map";
	const logout = useAuthStore((s) => s.logout);

	const [expanded, setExpanded] = useState(() => !wasCollapsed()); // wide screens: unfolded, with labels
	const [drawer, setDrawer] = useState(false); // phones: slid in over the page

	const toggleExpanded = () => {
		setExpanded(!expanded);
		try {
			localStorage.setItem(STORAGE_KEY, expanded ? "collapsed" : "expanded");
		} catch {
			// storage blocked: the choice just won't be remembered
		}
	};

	// Escape closes the phone drawer
	useEffect(() => {
		if (!drawer) return;
		const onKey = (e: KeyboardEvent) => {
			if (e.key === "Escape") setDrawer(false);
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [drawer]);

	// The drawer always shows its labels; only the folded sidebar on a wide screen hides them
	const label = expanded ? "" : "md:hidden";
	const centred = expanded ? "" : "md:items-center md:px-0";
	const iconOnly = expanded ? "" : "md:size-10 md:justify-center md:px-0";

	return (
		<div className="flex min-h-dvh bg-map-sea font-map-mono text-sm text-map-ink">
			<button
				type="button"
				aria-label="Open the menu"
				aria-expanded={drawer}
				aria-controls="sidebar"
				onClick={() => setDrawer(true)}
				className={`${iconButtonClass} fixed top-3 left-3 z-20 md:hidden`}
			>
				<Menu size={18} />
			</button>
			{drawer && <div aria-hidden onClick={() => setDrawer(false)} className="fixed inset-0 z-30 bg-map-ink/40 md:hidden" />}

			<aside
				id="sidebar"
				aria-label="Menu"
				className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r-[3px] border-map-ink bg-map-paper transition-[translate,visibility] duration-200 motion-reduce:transition-none md:visible md:sticky md:top-0 md:h-dvh md:shrink-0 md:translate-x-0 ${drawer ? "translate-x-0" : "invisible -translate-x-full"} ${expanded ? "md:w-60" : "md:w-[4.5rem]"}`}
			>
				<div className={`flex items-start justify-between gap-2 px-4 pt-4 pb-4 ${expanded ? "" : "md:flex-col md:items-center md:px-0"}`}>
					<Link
						to={user ? homeFor(user.role) : "/"}
						onClick={() => setDrawer(false)}
						aria-label="Learning Buddy, home"
						className="font-map-display text-3xl leading-[0.9] font-black tracking-wide text-map-route uppercase"
					>
						{/* Folded, the wordmark shrinks to the map icon */}
						<MapIcon size={26} aria-hidden className={expanded ? "hidden" : "max-md:hidden"} />
						<span className={label}>
							Learning
							<br />
							Buddy
						</span>
					</Link>
					<button
						type="button"
						aria-label={expanded ? "Fold the sidebar" : "Unfold the sidebar"}
						title={expanded ? "Fold the sidebar" : "Unfold the sidebar"}
						aria-expanded={expanded}
						aria-controls="sidebar"
						onClick={toggleExpanded}
						className={`${iconButtonClass} max-md:hidden`}
					>
						{expanded ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
					</button>
					<button type="button" aria-label="Close the menu" onClick={() => setDrawer(false)} className={`${iconButtonClass} md:hidden`}>
						<X size={16} />
					</button>
				</div>

				{user && (
					<>
						<nav aria-label="Pages" className={`flex flex-col gap-1.5 border-t-2 border-dashed border-map-ink/40 px-3 py-4 ${centred}`}>
							{NAV[user.role].map(({ to, label: name, icon: Icon, end }) => (
								// The title is the tooltip, and the link's name while its label is folded away
								<NavLink
									key={to}
									to={to}
									end={end}
									title={name}
									onClick={() => setDrawer(false)}
									className={({ isActive }) => `${itemClass} ${isActive ? onPage : offPage} ${iconOnly}`}
								>
									<Icon size={16} className="shrink-0" />
									<span className={label}>{name}</span>
								</NavLink>
							))}
						</nav>

						{/* Who is logged in. Logging out sends you to /login, because the route guard sees no user. */}
						<div className={`mt-auto flex flex-col gap-3 border-t-2 border-dashed border-map-ink/40 px-3 py-4 ${centred}`}>
							<div className="flex min-w-0 items-center gap-2.5 px-1">
								<span aria-hidden title={user.name} className="flex size-9 shrink-0 items-center justify-center rounded-full border-2 border-map-ink bg-map-could text-sm font-bold">
									{user.name.trim().charAt(0).toUpperCase()}
								</span>
								<div className={`min-w-0 ${label}`}>
									<p className="truncate text-xs font-bold">{user.name}</p>
									<p className="truncate text-[11px] text-map-muted">{user.email}</p>
								</div>
							</div>
							<div className={`px-1 ${label}`}>
								<Chip tone="plain">{user.role}</Chip>
							</div>
							<button
								type="button"
								title="Log out"
								onClick={() => void logout()}
								className={`${itemClass} border-map-ink bg-map-paper shadow-[2px_2px_0_var(--color-map-ink)] hover:bg-map-could active:translate-[2px] active:shadow-none ${iconOnly}`}
							>
								<LogOut size={16} className="shrink-0" />
								<span className={label}>Log out</span>
							</button>
						</div>
					</>
				)}
			</aside>

			{/* On a phone the page starts below the menu button */}
			<main
				className={
					fullBleed
						? "relative h-dvh min-w-0 flex-1 overflow-hidden"
						: "mx-auto flex w-full max-w-6xl min-w-0 flex-1 flex-col gap-7 px-4 pt-16 pb-10 sm:px-8 md:pt-10"
				}
			>
				<Outlet />
			</main>
			{user?.role === "student" && <ChatDrawer />}
		</div>
	);
}
