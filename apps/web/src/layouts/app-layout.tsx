import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { Dumbbell, FlaskConical, Gem, House, ListChecks, LogOut, Menu, MonitorSmartphone, PanelLeftClose, PanelLeftOpen, Users, Waypoints, X, type LucideIcon } from "lucide-react";
import ChatDrawer from "@/components/chat-drawer";
import { Buddy, NotificationBell, Toaster } from "@/components/fork/buddy";
import type { Role } from "@/lib/api";
import { iconButtonClass } from "@/lib/fork-styles";
import { homeFor, useAuthStore } from "@/store/auth";

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean };
type NavSection = { title: string; items: NavItem[] };

/**
 * The pages each role can go to, in the template's sections. Roadmap and Practice stay until Journey and
 * Learn replace them (docs/fork-redesign, Phase 3); Academics and Beyond classes appear with their pages.
 */
const NAV: Record<Role, NavSection[]> = {
	student: [
		{
			title: "Your space",
			items: [
				{ to: "/", label: "Dashboard", icon: House, end: true },
				{ to: "/roadmap/map", label: "My Journey", icon: Waypoints },
				{ to: "/roadmap", label: "Roadmap", icon: ListChecks, end: true },
				{ to: "/mastery", label: "My Growth", icon: Gem },
				{ to: "/practice", label: "Practice", icon: Dumbbell },
				{ to: "/playground", label: "Playground", icon: FlaskConical },
			],
		},
	],
	admin: [{ title: "Admin", items: [{ to: "/admin", label: "Students", icon: Users }] }],
};

// The template's "A note for today": one a day, the same all day
const NOTES: [string, string][] = [
	["You don't have to do it all.", "The best plan is one you can return to."],
	["Small steps count.", "Twenty focused minutes beat a perfect plan you never start."],
	["Rest is part of the plan.", "A tired evening is a good evening to stop early."],
	["Curiosity first.", "Ask one good question today; the answers can wait."],
	["Progress, not perfection.", "Unfinished is fine. Coming back is what matters."],
	["One thing at a time.", "Pick the next small step and let the rest sit."],
	["Be kind to future you.", "Leave a note on where you stopped."],
];

// Remembered in this browser: "collapsed" when the sidebar is folded down to its icons
const STORAGE_KEY = "lb_sidebar";

function wasCollapsed(): boolean {
	try {
		return localStorage.getItem(STORAGE_KEY) === "collapsed";
	} catch {
		return false; // storage blocked: start unfolded
	}
}

function initials(name: string): string {
	const parts = name.trim().split(/\s+/);
	return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

/** The FORK mark: a dark rounded square with a spark, then "fork." */
function Logo({ withWord }: { withWord: boolean }) {
	return (
		<span className="flex items-center gap-3">
			<span aria-hidden className="grid size-[27px] shrink-0 place-items-center rounded-[8px] bg-fork-ink text-[15px] leading-none text-white">
				✳
			</span>
			{withWord && <span className="fork-display text-[27px] leading-none font-bold tracking-[-0.07em] text-fork-ink">fork.</span>}
		</span>
	);
}

/**
 * The logged-in pages: the FORK sidebar (sections, a note for today, who is logged in), a bell, the page,
 * and the buddy launcher. Wide screens can fold the sidebar to a rail of icons; on a phone it slides in
 * over the page.
 */
export default function AppLayout() {
	const user = useAuthStore((s) => s.user);
	const logout = useAuthStore((s) => s.logout);
	// The map fills everything beside the sidebar, with no page margins
	const fullBleed = useLocation().pathname === "/roadmap/map";

	const [expanded, setExpanded] = useState(() => !wasCollapsed());
	const [drawer, setDrawer] = useState(false);

	const toggleExpanded = () => {
		setExpanded(!expanded);
		try {
			localStorage.setItem(STORAGE_KEY, expanded ? "collapsed" : "expanded");
		} catch {
			// storage blocked: the choice just won't be remembered
		}
	};

	useEffect(() => {
		if (!drawer) return;
		const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [drawer]);

	// The phone drawer always shows labels; only the folded sidebar on a wide screen hides them
	const label = expanded ? "" : "md:hidden";
	const [[noteTitle, noteText]] = useState(() => NOTES[Math.floor(Date.now() / 86_400_000) % NOTES.length]); // picked once per visit

	return (
		<div className="flex min-h-dvh bg-fork-bg font-fork text-fork-ink antialiased">
			<button type="button" aria-label="Open the menu" aria-expanded={drawer} aria-controls="sidebar" onClick={() => setDrawer(true)} className={`${iconButtonClass} fixed top-4 left-4 z-20 md:hidden`}>
				<Menu size={18} />
			</button>
			{drawer && <div aria-hidden onClick={() => setDrawer(false)} className="fixed inset-0 z-30 bg-[#191d29]/30 md:hidden" />}

			<aside
				id="sidebar"
				aria-label="Menu"
				className={`fixed inset-y-0 left-0 z-40 flex w-[240px] flex-col overflow-y-auto border-r border-fork-line bg-fork-rail px-4 pt-7 pb-4 transition-[translate,visibility] duration-200 motion-reduce:transition-none md:visible md:sticky md:top-0 md:h-dvh md:shrink-0 md:translate-x-0 ${drawer ? "translate-x-0" : "invisible -translate-x-full"} ${expanded ? "md:w-[226px]" : "md:w-[72px] md:px-3"}`}
			>
				<div className={`flex items-center justify-between gap-2 px-3 pb-7 ${expanded ? "" : "md:flex-col md:gap-4 md:px-0"}`}>
					<Link to={user ? homeFor(user.role) : "/"} onClick={() => setDrawer(false)} aria-label="FORK, home" className="rounded-md focus-visible:outline-2 focus-visible:outline-fork-deep">
						<span className="md:hidden">
							<Logo withWord />
						</span>
						<span className="max-md:hidden">
							<Logo withWord={expanded} />
						</span>
					</Link>
					<button
						type="button"
						aria-label={expanded ? "Fold the sidebar" : "Unfold the sidebar"}
						title={expanded ? "Fold the sidebar" : "Unfold the sidebar"}
						aria-expanded={expanded}
						aria-controls="sidebar"
						onClick={toggleExpanded}
						className="cursor-pointer rounded-lg p-1.5 text-fork-muted hover:bg-fork-hover hover:text-fork-ink max-md:hidden"
					>
						{expanded ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
					</button>
					<button type="button" aria-label="Close the menu" onClick={() => setDrawer(false)} className="cursor-pointer rounded-lg p-1.5 hover:bg-fork-hover md:hidden">
						<X size={16} />
					</button>
				</div>

				{user && (
					<>
						<nav aria-label="Pages" className="flex flex-col gap-5">
							{NAV[user.role].map((section) => (
								<div key={section.title} className="flex flex-col">
									<p className={`px-3.5 pb-2 text-[10px] font-bold tracking-[0.09em] text-fork-muted uppercase ${label}`}>{section.title}</p>
									{section.items.map(({ to, label: name, icon: Icon, end }) => (
										<NavLink
											key={to}
											to={to}
											end={end}
											title={name}
											onClick={() => setDrawer(false)}
											className={({ isActive }) =>
												`my-0.5 flex items-center gap-3 rounded-[12px] px-3.5 py-[10px] text-[13px] whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-fork-deep ${isActive ? "bg-fork-hover font-semibold text-fork-ink" : "text-fork-deep hover:bg-fork-hover/60"} ${expanded ? "" : "md:justify-center md:px-0"}`
											}
										>
											<Icon size={16} strokeWidth={1.8} className="shrink-0" />
											<span className={label}>{name}</span>
										</NavLink>
									))}
								</div>
							))}
						</nav>

						<div className="mt-auto flex flex-col gap-3 pt-6">
							{user.role === "student" && (
								<div className={`rounded-[14px] bg-[#eef0f6] p-3.5 ${label}`}>
									<p className="text-[10px] font-bold tracking-[0.09em] text-fork-muted uppercase">A note for today</p>
									<p className="mt-1.5 text-[12.5px] font-semibold">{noteTitle}</p>
									<p className="mt-1 text-[11.5px] leading-snug text-fork-muted">{noteText}</p>
									<div className="mt-2 flex items-center gap-2 text-[10px] text-fork-muted">
										<Buddy pose="welcoming" size={40} />— FORK
									</div>
								</div>
							)}
							<div className={`flex items-center gap-2.5 px-1 ${expanded ? "" : "md:flex-col"}`}>
								<Link to={user.role === "student" ? "/profile" : "/sessions"} onClick={() => setDrawer(false)} title={user.name} className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg focus-visible:outline-2 focus-visible:outline-fork-deep">
									<span aria-hidden className="grid size-[34px] shrink-0 place-items-center rounded-full bg-fork-sand text-[11px] font-bold text-fork-clay">
										{initials(user.name)}
									</span>
									<span className={`min-w-0 ${label}`}>
										<span className="block truncate text-[12px] font-semibold">{user.name}</span>
										<span className="block text-[10.5px] whitespace-nowrap text-fork-muted">{user.role === "student" ? "View profile →" : "Admin"}</span>
									</span>
								</Link>
								<NavLink to="/sessions" title="Sessions" aria-label="Sessions" onClick={() => setDrawer(false)} className="rounded-lg p-1 text-fork-muted hover:bg-fork-hover hover:text-fork-ink">
									<MonitorSmartphone size={15} />
								</NavLink>
								<button type="button" title="Log out" aria-label="Log out" onClick={() => void logout()} className="cursor-pointer rounded-lg p-1 text-fork-muted hover:bg-fork-hover hover:text-fork-ink">
									<LogOut size={15} />
								</button>
							</div>
						</div>
					</>
				)}
			</aside>

			<div className="fixed top-4 right-4 z-20 sm:top-5 sm:right-5">
				<NotificationBell />
			</div>

			{/* Pages not yet moved to FORK keep the map-poster font from here; FORK pages set `font-fork` on their own root */}
			<main
				className={
					fullBleed
						? "relative h-dvh min-w-0 flex-1 overflow-hidden"
						: `mx-auto flex w-full max-w-[1170px] min-w-0 flex-1 flex-col gap-7 px-4 pt-20 pb-20 sm:px-8 md:px-[51px] md:pt-[45px] font-map-mono text-sm`
				}
			>
				<Outlet />
			</main>
			{user?.role === "student" && <ChatDrawer />}
			<Toaster />
		</div>
	);
}
