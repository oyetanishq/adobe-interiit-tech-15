import { useState } from "react";
import { Link, Navigate } from "react-router";
import { homeFor, useAuthStore } from "@/store/auth";

/** Admin sign-up. Students can't register; an admin creates their accounts. */
export default function Register() {
	const status = useAuthStore((s) => s.status);
	const user = useAuthStore((s) => s.user);
	const register = useAuthStore((s) => s.register);

	const [name, setName] = useState("");
	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");
	const [error, setError] = useState<string | null>(null);
	const [pending, setPending] = useState(false);

	if (status === "loading") return null;
	// Already logged in, or just registered (which logs you in): go to this role's home page
	if (user) return <Navigate to={homeFor(user.role)} replace />;

	const submit = async () => {
		setPending(true);
		setError(null);
		try {
			await register({ name, email, password });
		} catch (err) {
			setError(err instanceof Error ? err.message : "Could not create the account");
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
				<h1 className="text-xl font-bold">Create an admin account</h1>

				<label className="flex flex-col gap-1 text-sm">
					Name
					<input required autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} className="rounded border px-3 py-2" />
				</label>

				<label className="flex flex-col gap-1 text-sm">
					Email
					<input type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="rounded border px-3 py-2" />
				</label>

				<label className="flex flex-col gap-1 text-sm">
					Password (at least 8 characters)
					<input
						type="password"
						required
						minLength={8}
						autoComplete="new-password"
						value={password}
						onChange={(e) => setPassword(e.target.value)}
						className="rounded border px-3 py-2"
					/>
				</label>

				{error && <p className="text-sm text-red-600">{error}</p>}

				<button type="submit" disabled={pending} className="rounded bg-gray-900 px-3 py-2 text-white disabled:opacity-50 cursor-pointer">
					{pending ? "Creating…" : "Create account"}
				</button>

				<p className="text-sm text-gray-600">
					Already have an account?{" "}
					<Link to="/login" className="underline">
						Log in
					</Link>
				</p>
			</form>
		</div>
	);
}
