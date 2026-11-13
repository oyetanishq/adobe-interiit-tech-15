import { useState } from "react";
import { Link, Navigate } from "react-router";
import { homeFor, useAuthStore } from "@/store/auth";

/** One login page for admins and students; the account's role decides where you land. */
export default function Login() {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);
	const login = useAuthStore((s) => s.login);

	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [pending, setPending] = useState(false);

	if (status === "loading") return null;
	// Already logged in, or just logged in: go to this role's home page
	if (user) return <Navigate to={homeFor(user.role)} replace />;

	const submit = async () => {
		setPending(true);
		setError(null);
		try {
			await login(email, password);
		} catch (err) {
			setError(err instanceof Error ? err.message : "Could not log in");
			setPending(false);
		}
	};

	return (
		<div className="min-h-screen flex items-center justify-center p-6">
			<form
				onSubmit={(e) => {
					e.preventDefault();
					void submit();
				}}
				className="w-full max-w-sm flex flex-col gap-4 rounded-lg border p-6"
			>
				<h1 className="text-xl font-bold">Log in to Learning Buddy</h1>

				<label className="flex flex-col gap-1 text-sm">
					Email
					<input type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded border px-3 py-2" />
				</label>

				<label className="flex flex-col gap-1 text-sm">
					Password
					<input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className="rounded border px-3 py-2" />
				</label>

				{error && <p className="text-sm text-red-600">{error}</p>}

				<button type="submit" disabled={pending} className="rounded bg-gray-900 px-3 py-2 text-white disabled:opacity-50 cursor-pointer">
					{pending ? "Logging in…" : "Log in"}
				</button>

				<p className="text-sm text-gray-600">
					Admin without an account?{" "}
					<Link to="/register" className="underline">
						Create an admin account
					</Link>
				</p>
			</form>
		</div>
	);
}
