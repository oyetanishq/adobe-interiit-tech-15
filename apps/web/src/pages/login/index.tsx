import { useState } from "react";
import { Link } from "react-router";
import { AuthForm, Field, linkClass } from "@/components/auth-form";
import { useAuthStore } from "@/store/auth";

/** One login page for admins and students; the account's role decides where you land. */
export default function Login() {
	const login = useAuthStore((s) => s.login);

	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");

	return (
		<AuthForm
			title="Log in"
			intro="One login for students and admins."
			submitLabel="Log in"
			pendingLabel="Logging in…"
			fallbackError="Could not log in"
			onSubmit={() => login(email, password)}
			footer={
				<>
					Admin without an account?{" "}
					<Link to="/register" className={linkClass}>
						Create an admin account
					</Link>
				</>
			}
		>
			<Field label="Email" type="email" autoComplete="username" value={email} onChange={setEmail} />
			<Field label="Password" type="password" autoComplete="current-password" value={password} onChange={setPassword} />
		</AuthForm>
	);
}
