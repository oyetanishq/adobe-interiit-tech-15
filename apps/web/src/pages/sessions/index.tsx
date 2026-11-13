import { useEffect, useState } from "react";
import { sessionsApi, type Session } from "@/lib/api";
import { describeDevice } from "@/lib/device";
import { useAuthStore } from "@/store/auth";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

/** Where you are logged in, for admins and students alike. */
export default function Sessions() {
	const logout = useAuthStore((s) => s.logout);

	const [sessions, setSessions] = useState<Session[] | null>(null); // null while loading
	const [error, setError] = useState<string | null>(null);

	useEffect(() => {
		sessionsApi.list().then(setSessions, (err: unknown) => setError(message(err, "Could not load your sessions")));
	}, []);

	const logOutSession = async (session: Session) => {
		// This browser: a normal logout, after which the route guard sends you to /login
		if (session.current) return logout();
		setError(null);
		try {
			await sessionsApi.logOut(session.id);
			setSessions((list) => (list ?? []).filter((s) => s.id !== session.id));
		} catch (err) {
			setError(message(err, "Could not log out that session"));
		}
	};

	const logOutOthers = async () => {
		if (!window.confirm("Log out all other sessions? You will stay logged in here.")) return;
		setError(null);
		try {
			await sessionsApi.logOutOthers();
			setSessions(await sessionsApi.list());
		} catch (err) {
			setError(message(err, "Could not log out the other sessions"));
		}
	};

	const otherCount = sessions?.filter((s) => !s.current).length ?? 0;

	return (
		<section className="p-6 flex flex-col gap-6">
			<div className="flex flex-wrap items-center justify-between gap-3">
				<h1 className="text-2xl font-bold">Your sessions</h1>
				<button
					type="button"
					onClick={() => void logOutOthers()}
					disabled={otherCount === 0}
					className="rounded border px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:opacity-50 disabled:hover:bg-transparent cursor-pointer disabled:cursor-default"
				>
					Log out all other sessions
				</button>
			</div>

			{error && <p className="text-sm text-red-600">{error}</p>}

			{sessions === null ? (
				!error && <p className="text-sm text-gray-500">Loading…</p>
			) : (
				<table className="w-full text-left text-sm">
					<thead className="text-gray-500">
						<tr>
							<th className="py-2 font-medium">Device</th>
							<th className="py-2 font-medium">IP address</th>
							<th className="py-2 font-medium">Logged in</th>
							<th className="py-2" />
						</tr>
					</thead>
					<tbody>
						{sessions.map((session) => (
							<tr key={session.id} className="border-t">
								<td className="py-2">
									<span title={session.user_agent}>{describeDevice(session.user_agent)}</span>
									{session.current && <span className="ml-2 rounded bg-green-100 px-2 py-0.5 text-xs text-green-800">This device</span>}
								</td>
								<td className="py-2">{session.ip || "—"}</td>
								<td className="py-2">{new Date(session.created_at).toLocaleString()}</td>
								<td className="py-2 text-right">
									<button type="button" onClick={() => void logOutSession(session)} className="rounded border px-3 py-1 hover:bg-gray-50 cursor-pointer">
										Log out
									</button>
								</td>
							</tr>
						))}
					</tbody>
				</table>
			)}
		</section>
	);
}
