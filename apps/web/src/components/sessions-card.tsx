/**
 * "Where you're logged in": every browser with a session, each with Log out, and "Log out everywhere else".
 * One card for the student's Profile and the admin's Sessions page (docs/fork-redesign, Phase 7). It uses
 * the FORK page classes, so it sits inside a `.fork-page`; its own rules are in styles/profile.css.
 * A link to `#sessions` scrolls to it once the list has loaded.
 */
import { useEffect, useRef, useState } from "react";
import { sessionsApi, type Session } from "@/lib/api";
import { describeDevice } from "@/lib/device";
import { useAuthStore } from "@/store/auth";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

export default function SessionsCard() {
	const logout = useAuthStore((s) => s.logout);
	const [sessions, setSessions] = useState<Session[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const ref = useRef<HTMLDivElement>(null);

	useEffect(() => {
		sessionsApi.list().then(setSessions, (err: unknown) => setError(message(err, "Could not load where you’re logged in")));
	}, []);
	useEffect(() => {
		if (sessions && window.location.hash === "#sessions") ref.current?.scrollIntoView({ block: "start", behavior: "smooth" });
	}, [sessions]);

	const logOut = async (s: Session) => {
		if (s.current) return logout(); // this browser: a normal logout
		setError(null);
		try {
			await sessionsApi.logOut(s.id);
			setSessions((list) => (list ?? []).filter((x) => x.id !== s.id));
		} catch (err) {
			setError(message(err, "Could not log out that session"));
		}
	};
	const others = sessions?.filter((s) => !s.current).length ?? 0;

	return (
		<div className="card sessions-card" id="sessions" ref={ref}>
			<h3>Where you’re logged in</h3>
			{sessions && (
				<ul className="session-list">
					{sessions.map((s) => (
						<li key={s.id} className="listline">
							<div>
								<strong title={s.user_agent}>{describeDevice(s.user_agent)}</strong>
								{s.current && <span className="pill" style={{ marginLeft: 8 }}>This device</span>}
								<small>{`Since ${new Date(s.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}${s.ip ? ` · ${s.ip}` : ""}`}</small>
							</div>
							<button type="button" className="link" onClick={() => void logOut(s)}>
								Log out
							</button>
						</li>
					))}
				</ul>
			)}
			<div className="row" style={{ marginTop: 8 }}>
				<button
					type="button"
					className="btn secondary sm"
					disabled={others === 0}
					onClick={() => {
						if (!window.confirm("Log out everywhere else? You’ll stay logged in here.")) return;
						setError(null);
						sessionsApi.logOutOthers().then(
							() => sessionsApi.list().then(setSessions),
							(err: unknown) => setError(message(err, "Could not log out the other sessions")),
						);
					}}
				>
					Log out everywhere else
				</button>
			</div>
			{error && (
				<p className="sessions-error" role="alert">
					{error}
				</p>
			)}
		</div>
	);
}
