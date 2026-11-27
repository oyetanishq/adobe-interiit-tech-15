import { useEffect, useState } from "react";
import { Chip, ErrorNote, Loading, PageHeader, Panel } from "@/components/ui";
import { sessionsApi, type Session } from "@/lib/api";
import { describeDevice } from "@/lib/device";
import { buttonClass, dangerButtonClass, thClass } from "@/lib/styles";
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
		<>
			<PageHeader
				eyebrow="Your account"
				title="Sessions"
				intro="Every browser where you are logged in."
				actions={
					<button type="button" onClick={() => void logOutOthers()} disabled={otherCount === 0} className={`${dangerButtonClass} bg-map-paper`}>
						Log out all other sessions
					</button>
				}
			/>

			{error && <ErrorNote>{error}</ErrorNote>}

			{sessions === null ? (
				!error && <Loading />
			) : (
				<Panel flush title="Logged in on" aside={<span className="text-xs text-map-muted">{sessions.length}</span>}>
					<div className="overflow-x-auto">
						<table className="w-full text-left text-xs">
							<thead>
								<tr className="border-b-2 border-map-ink/15">
									<th className={thClass}>Device</th>
									<th className={`${thClass} max-sm:hidden`}>IP address</th>
									<th className={thClass}>Logged in</th>
									<th className={thClass} />
								</tr>
							</thead>
							<tbody>
								{sessions.map((session) => (
									<tr key={session.id} className="border-t-2 border-dashed border-map-ink/15 first:border-t-0 hover:bg-map-could/30">
										<td className="px-4 py-2.5">
											<span title={session.user_agent} className="font-bold">
												{describeDevice(session.user_agent)}
											</span>
											{session.current && (
												<Chip tone="here" className="ml-2">
													This device
												</Chip>
											)}
										</td>
										<td className="px-4 py-2.5 max-sm:hidden">{session.ip || "—"}</td>
										<td className="px-4 py-2.5">{new Date(session.created_at).toLocaleString()}</td>
										<td className="px-4 py-2.5">
											<button type="button" onClick={() => void logOutSession(session)} className={`${buttonClass} ml-auto bg-map-paper text-map-ink hover:bg-map-could`}>
												Log out
											</button>
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				</Panel>
			)}
		</>
	);
}
