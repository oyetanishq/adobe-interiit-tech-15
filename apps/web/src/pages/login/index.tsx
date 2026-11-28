import { useState } from "react";
import { Link } from "react-router";
import { AuthForm, Field, linkClass } from "@/components/auth-form";
import { useAuthStore } from "@/store/auth";

/** One login page for students and admins (FORK's welcome screen); the account's role decides where you land. */
export default function Login() {
	const login = useAuthStore((s) => s.login);

	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");

	return (
		<AuthForm
			title={["Find your way,", "at your own pace."]}
			intro="Personalised guidance for college life and everything that comes after it."
			submitLabel="Continue with college email"
			pendingLabel="Signing in…"
			fallbackError="Could not log in"
			onSubmit={() => login(email, password)}
			footer={
				<>
					Your college profile helps us plan around your classes. Admin without an account?{" "}
					<Link to="/register" className={linkClass}>
						Create one
					</Link>
					.
				</>
			}
		>
			<Field label="College email" type="email" autoComplete="username" placeholder="you@college.edu" value={email} onChange={setEmail} />
			<Field label="Password" type="password" autoComplete="current-password" value={password} onChange={setPassword} />
		</AuthForm>
	);
}
