/**
 * Sessions: where the admin is logged in, reached from the sidebar's "Sessions →" (docs/fork-redesign, Phase 7).
 * The same card as the student's Profile. Students have it on Profile, so /sessions takes them there.
 */
import { Navigate } from "react-router";
import SessionsCard from "@/components/sessions-card";
import { PageHeader } from "@/components/fork/ui";
import { useAuthStore } from "@/store/auth";

export default function Sessions() {
	const role = useAuthStore((s) => s.user?.role);
	if (role === "student") return <Navigate to="/profile#sessions" replace />;
	return (
		<div className="fork-page sessions-page flex flex-col gap-7 font-fork text-fork-ink">
			<PageHeader eyebrow="Your account" title="Sessions" sub="Every browser where you’re logged in. Log out any you don’t recognise." />
			<SessionsCard />
		</div>
	);
}
