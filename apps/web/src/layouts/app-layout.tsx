import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Avatar from "@/components/avatar";
import BuddyDrawer from "@/components/buddy/drawer";
import { NotificationBell, Toaster } from "@/components/fork/buddy";
import type { Role } from "@/lib/api";
import { buddySrc } from "@/lib/buddy";
import { useMyBuddy } from "@/lib/use-my-buddy";
import { homeFor, useAuthStore } from "@/store/auth";

/** A page in the sidebar: where it goes, its name, and the template's glyph for it */
type NavItem = { to: string; label: string; icon: string; end?: boolean };
type NavSection = { title: string; items: NavItem[] };

/**
 * The pages each role can go to, in the template's sections and with its glyphs. Roadmap and Practice
 * stay until Journey and Learn replace them (docs/fork-redesign, Phase 3); Academics and Beyond classes
 * appear with their pages.
 */
const NAV: Record<Role, NavSection[]> = {
	student: [
		{
			title: "Your space",
			items: [
				{ to: "/", label: "Dashboard", icon: "⌂", end: true },
				{ to: "/journey", label: "My Journey", icon: "⌁" },
				{ to: "/buddy", label: "My Buddy", icon: "✳" },
				{ to: "/mastery", label: "My Growth", icon: "◈" },
				{ to: "/playground", label: "Playground", icon: "▱" },
			],
		},
		{
			title: "Academics",
			items: [
				{ to: "/acads", label: "Acads", icon: "▤" },
				{ to: "/calendar", label: "Calendar", icon: "▣" },
			],
		},
	],
	admin: [{ title: "Admin", items: [{ to: "/admin", label: "Students", icon: "◎" }] }],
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
 */
export default function AppLayout() {
	const user = useAuthStore((s) => s.user);
	const animal = useMyBuddy();
	const path = useLocation().pathname;
	// The map fills everything beside the sidebar, with no page margins (and runs under the folded, floating rail)
	const fullBleed = path === "/journey";
	// The dashboard is a FORK page with the template's own page width and padding (styles/dashboard.css)
	const dashboard = user?.role === "student" && path === "/";
	const [folded, setFolded] = useState(wasCollapsed);
	const toggleFolded = () => {
		setFolded(!folded);
		try {
			localStorage.setItem(STORAGE_KEY, folded ? "expanded" : "collapsed");
		} catch {
			// storage blocked: the choice just won't be remembered
		}
	};
	const [[noteTitle, noteText]] = useState(() => NOTES[Math.floor(Date.now() / 86_400_000) % NOTES.length]); // picked once per visit

	const sections = user ? NAV[user.role] : [];
	const profileTo = user?.role === "student" ? "/profile" : "/sessions";
	const mobileItems = [...sections.flatMap((section) => section.items), ...(user?.role === "student" ? [{ to: "/profile", label: "Profile & settings", icon: "⚙", end: true }] : [])];

	return (
		<div className={`fork-app bg-fork-bg text-fork-ink${folded ? " rail" : ""}${fullBleed ? " full-bleed" : ""}`}>
			<div className="sidebar-space" aria-hidden />
			<aside className="sidebar">
				<div className="mark-row">
					<Link to={user ? homeFor(user.role) : "/"} className="mark" aria-label="FORK, home">
						<div className="mark-star" aria-hidden>
							✳
						</div>
						<div className="logo" aria-hidden>
							fork<i>.</i>
						</div>
					</Link>
					<button type="button" className="sidebar-fold" onClick={toggleFolded} aria-expanded={!folded} aria-label={folded ? "Unfold the sidebar" : "Fold the sidebar"} title={folded ? "Unfold the sidebar" : "Fold the sidebar"}>
						{folded ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
					</button>
				</div>
				<nav aria-label="Main navigation">
					{sections.map((section) => (
						<div key={section.title}>
							<div className="aside-label">{section.title}</div>
							{section.items.map((item) => (
								<NavLink key={item.to} to={item.to} end={item.end} title={item.label} aria-label={item.label} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
									<span className="navico" aria-hidden>
										{item.icon}
									</span>
									<span>{item.label}</span>
								</NavLink>
							))}
						</div>
					))}
				</nav>
				{user?.role === "student" && (
					<div className="aside-bottom">
						<div className="caption">A NOTE FOR TODAY</div>
						<b>{noteTitle}</b>
						<p>{noteText}</p>
						<div className="row">
							<img src={buddySrc("idle", animal)} className="fork-mascot mori small" alt="" width={144} height={144} decoding="async" />
							<span style={{ fontSize: 10, color: "#6f727c" }}>— FORK</span>
						</div>
					</div>
				)}
				{user && (
					<Link to={profileTo} className="user-row cw-sidebar-profile" style={user.role === "admin" ? { marginTop: "auto" } : undefined}>
						<Avatar user={user} />
						<span>
							<b>{user.name}</b>
							<small>{user.role === "student" ? "View profile →" : "Sessions →"}</small>
						</span>
					</Link>
				)}
			</aside>

			<div className="workspace flex min-w-0 flex-1 flex-col">
				<div className="notification-corner">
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
							: dashboard
								? "dash-layout min-w-0 flex-1"
								: path === "/buddy"
									? "buddy-main min-w-0 flex-1"
									: user?.role === "student" && (path === "/profile" || path === "/playground" || path === "/acads" || path === "/calendar" || path.startsWith("/practice/"))
										? "fork-main flex-1"
								: "mx-auto flex w-full max-w-[1170px] min-w-0 flex-1 flex-col gap-7 px-4 pt-3 pb-20 font-map-mono text-sm sm:px-8 md:px-[51px] md:pt-[45px]"
					}
				>
					<Outlet />
				</main>
			</div>
			{user?.role === "student" && <BuddyDrawer />}
			<Toaster />
		</div>
	);
}
