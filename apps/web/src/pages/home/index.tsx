import { PageHeader } from "@/components/ui";
import { useAuthStore } from "@/store/auth";

/** Student home. */
export default function Home() {
	const user = useAuthStore((s) => s.user);

	return <PageHeader eyebrow="Learning Buddy" title={<>Welcome, {user?.name}</>} />;
}
