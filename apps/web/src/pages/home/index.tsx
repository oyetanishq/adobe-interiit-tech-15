import { useAuthStore } from "@/store/auth";

/** Student home. */
export default function Home() {
	const user = useAuthStore((s) => s.user);

	return (
		<section className="p-6">
			<h1 className="text-2xl font-bold">Welcome, {user?.name}</h1>
		</section>
	);
}
