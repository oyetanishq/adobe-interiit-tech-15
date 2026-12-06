import { lazy, Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Avatar from "@/components/avatar";
import { KiboSymbol, KiboWordmark } from "@/components/brand";
import BuddyDrawer from "@/components/buddy/drawer";
import { Toaster } from "@/components/fork/buddy";
import { NotificationBell } from "@/components/fork/notification-bell";
import ThemeButton from "@/components/fork/theme-button";
import type { Role } from "@/lib/api";
import { REFRESHABLE, useDataVersion } from "@/lib/data-version";
import { useRewardsStore } from "@/lib/rewards";
import { homeFor, useAuthStore } from "@/store/auth";

const SemesterNotice = lazy(() => import("@/pages/semester/notice"));

/** A page in the sidebar: where it goes, its name, and the template's glyph for it */
/** `also`: other paths that are this item's pages (a check, at /check/<id>, is a practice page) */
type NavItem = { to: string; label: string; icon: string; end?: boolean; soon?: boolean; also?: string[] };
type NavSection = { title: string; items: NavItem[] };

/**
 * The pages each role can go to, in the template's sections and with its glyphs. Interview Studio is a "coming
 * soon" page for now (docs/fork-redesign, Phase 6), marked Soon.
 */
const NAV: Record<Role, NavSection[]> = {
	student: [
		{
			title: "Your space",
			items: [
				{ to: "/", label: "Dashboard", icon: "⌂", end: true },
				{ to: "/journey", label: "My Journey", icon: "⌁" },
				{ to: "/buddy", label: "My Buddy", icon: "✳" },
				{ to: "/mastery", label: "Mastery", icon: "◈" },
				{ to: "/practice", label: "Practice", icon: "✎", also: ["/check/"] },
				{ to: "/playground", label: "Playground", icon: "▱" },
			],
		},
		{
			title: "Academics",
			items: [
				{ to: "/calendar", label: "Calendar", icon: "▣" },
				{ to: "/transcript", label: "Transcript", icon: "▤" },
				{ to: "/semester", label: "Semester Planning", icon: "◷" },
			],
		},
		{
			title: "Beyond classes",
			items: [
				{ to: "/interview-studio", label: "Interview Studio", icon: "◳" },
				{ to: "/opportunities", label: "Opportunities", icon: "◫" },
				{ to: "/study-circles", label: "Study Circles", icon: "◎" },
			],
		},
	],
	admin: [
		{
			title: "Admin",
			items: [
				{ to: "/admin", label: "Students", icon: "◎", end: true, also: ["/admin/students"] },
				{ to: "/admin/courses", label: "Courses", icon: "▤" },
				{ to: "/admin/changes", label: "Changes", icon: "◷" },
			],
		},
	],
};

// Remembered in this browser: "collapsed" when the sidebar is folded to its icon rail
const STORAGE_KEY = "lb_sidebar";

function wasCollapsed(): boolean {
	try {
		return localStorage.getItem(STORAGE_KEY) === "collapsed";
	} catch {
		return false; // storage blocked: start unfolded
	}
}

/**
 * The logged-in pages in the template's app shell (template/fork-react/react/app-shell.jsx): the sidebar
 * (sections, a note for today, who is logged in), the bell, the page, and the buddy launcher. The sidebar is
 * the same on every page; the fold button turns it into the template's icon rail (always so below 1050px); on a phone it gives way to a strip of pages along the top. Styled by
 * styles/fork-shell.css.
 *
 * Semester Planning (/semester) keeps the sidebar and adds its own planner panel beside it. While a planning window is
 * open, the "next semester" pop-up shows on the other student pages.
 */
export default function AppLayout() {
	const user = useAuthStore((s) => s.user);
	const path = useLocation().pathname;
	const planning = path === "/semester" || path.startsWith("/semester/");
	// The map fills everything beside the sidebar, with no page margins (and runs under the folded, floating rail)
	const fullBleed = path === "/journey";
	// The dashboard is a FORK page with the template's own page width and padding (styles/dashboard.css)
	const dashboard = user?.role === "student" && path === "/";
	// a page that only shows data loads again when an admin's edit to this student was re-processed (lib/data-version.ts)
	const bumps = useDataVersion((s) => s.bumps);
	const pageKey = REFRESHABLE.includes(path) ? `data:${bumps}` : "page";
	// what the buddy and the profile photo wear (lib/rewards.ts): one wallet for every page, again after an admin's edit
	const student = user?.role === "student" && user.onboarded ? user.id : null;
	useEffect(() => {
		if (student === null) useRewardsStore.getState().clear();
		else void useRewardsStore.getState().load();
	}, [student, bumps]);
	const [folded, setFolded] = useState(wasCollapsed);
	const toggleFolded = () => {
		setFolded(!folded);
		try {
			localStorage.setItem(STORAGE_KEY, folded ? "expanded" : "collapsed");
		} catch {
			// storage blocked: the choice just won't be remembered
		}
	};

	const sections = user ? NAV[user.role] : [];
	const profileTo = user?.role === "student" ? "/profile" : "/sessions";
	const mobileItems = [...sections.flatMap((section) => section.items), ...(user?.role === "student" ? [{ to: "/profile", label: "Profile & settings", icon: "⚙", end: true }] : [])];

	return (
		<div className={`fork-app bg-fork-bg text-fork-ink${folded ? " rail" : ""}${fullBleed ? " full-bleed" : ""}`}>
			<div className="sidebar-space" aria-hidden />
			<aside className="sidebar">
				<div className="mark-row">
					<Link to={user ? homeFor(user.role) : "/"} className="mark" aria-label="Kibo, home">
						<KiboSymbol className="mark-star" />
						<KiboWordmark className="logo" />
					</Link>
					<button
						type="button"
						className="sidebar-fold"
						onClick={toggleFolded}
						aria-expanded={!folded}
						aria-label={folded ? "Unfold the sidebar" : "Fold the sidebar"}
						title={folded ? "Unfold the sidebar" : "Fold the sidebar"}
					>
						{folded ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
					</button>
				</div>
				<nav aria-label="Main navigation">
					{sections.map((section) => (
						<div key={section.title}>
							<div className="aside-label">{section.title}</div>
							{section.items.map((item) => (
								<NavLink key={item.to} to={item.to} end={item.end} title={item.label} aria-label={item.label} className={({ isActive }) => `nav-item${isActive || item.also?.some((p) => path.startsWith(p)) ? " active" : ""}`}>
									<span className="navico" aria-hidden>
										{item.icon}
									</span>
									<span className="fork-nav-label">{item.label}</span>
									{item.soon && <span className="nav-soon">Soon</span>}
								</NavLink>
							))}
						</div>
					))}
				</nav>
				<div className="sidebar-foot">
					{user && (
						<Link to={profileTo} className="user-row cw-sidebar-profile">
							<Avatar user={user} />
							<span>
								<b>{user.name}</b>
								<small>{user.role === "student" ? "View profile →" : "Sessions →"}</small>
							</span>
						</Link>
					)}
					<ThemeButton />
				</div>
			</aside>

			<div className="workspace flex min-w-0 flex-1 flex-col">
				<div className="notification-corner">
					<ThemeButton className="theme-phone" />
					<NotificationBell />
				</div>
				<nav className="mobile-primary" aria-label="Primary navigation">
					{mobileItems.map((item) => (
						<NavLink key={item.to} to={item.to} end={item.end}>
							{item.label}
						</NavLink>
					))}
				</nav>
				{/* Pages not yet moved to FORK keep the map-poster font from here; FORK pages set `font-fork` on their own root */}
				<main
					className={
						fullBleed
							? "relative h-dvh min-w-0 flex-1 overflow-hidden"
							: planning
								? "fork-main min-w-0 flex-1"
								: dashboard
									? "dash-layout min-w-0 flex-1"
									: path === "/buddy"
										? "buddy-main min-w-0 flex-1"
										: user?.role === "student" &&
											  (path === "/profile" ||
													path === "/playground" ||
													path === "/mastery" ||
													path === "/calendar" ||
													path === "/transcript" ||
													path.startsWith("/interview-studio") ||
													path === "/study-circles" ||
													path === "/opportunities" ||
													path.startsWith("/opportunities/") ||
													path.startsWith("/project-studio") ||
													// every practice page, and a check (a topic's check moves to /check/<id> once it starts)
													path === "/practice" ||
													path.startsWith("/practice/") ||
													path.startsWith("/check/"))
											? "fork-main flex-1"
											: "mx-auto flex w-full max-w-[1170px] min-w-0 flex-1 flex-col gap-7 px-4 pt-3 pb-20 font-map-mono text-sm sm:px-8 md:px-[51px] md:pt-[45px]"
					}
				>
					<Outlet key={pageKey} />
				</main>
			</div>
			{user?.role === "student" && <BuddyDrawer />}
			{user?.role === "student" && !planning && (
				<Suspense fallback={null}>
					<SemesterNotice key={user.id} userId={user.id} />
				</Suspense>
			)}
			<Toaster />
		</div>
	);
}
