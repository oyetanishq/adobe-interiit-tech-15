import { Link, Outlet } from "react-router";

export default function AppLayout() {
	return (
		<div className="min-h-screen flex flex-col">
			<header className="flex items-center px-6 h-16 border-b">
				<Link to="/" className="font-bold text-xl">
					Learning Buddy
				</Link>
			</header>

			<main className="flex-1 flex flex-col max-w-7xl mx-auto w-full">
				<Outlet />
			</main>
		</div>
	);
}
