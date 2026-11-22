import { useState } from "react";
import { Link } from "react-router";
import { ArrowLeft } from "lucide-react";
import { AuthForm, Field, linkClass } from "@/components/auth-form";
import { useAuthStore } from "@/store/auth";

/** Admin sign-up. Students can't register; an admin creates their accounts. */
export default function Register() {
	const register = useAuthStore((s) => s.register);

	const [name, setName] = useState("");
	const [email, setEmail] = useState("");
	const [password, setPassword] = useState("");

	return (
		<AuthForm
			title="New admin"
			intro="Admins only. Students don't sign up: an admin creates their account."
			submitLabel="Create account"
			pendingLabel="Creating…"
			fallbackError="Could not create the account"
			onSubmit={() => register({ name, email, password })}
			back={
				<Link to="/login" className={`inline-flex items-center gap-1.5 ${linkClass}`}>
					<ArrowLeft size={14} /> Back to log in
				</Link>
			}
		>
			<Field label="Name" autoComplete="name" value={name} onChange={setName} />
			<Field label="Email" type="email" autoComplete="username" value={email} onChange={setEmail} />
			<Field label="Password" hint="at least 8 characters" type="password" minLength={8} autoComplete="new-password" value={password} onChange={setPassword} />
		</AuthForm>
	);
}
