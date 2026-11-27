import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./global.css";
// The map's lettering, used by the plan map and the login pages
import "@fontsource/londrina-solid/latin-400.css";
import "@fontsource/londrina-solid/latin-900.css";
import "@fontsource/space-mono/latin-400.css";
import "@fontsource/space-mono/latin-700.css";

import { BrowserRouter, Route, Routes } from "react-router";

import RequireAuth from "@/components/require-auth";
import AppLayout from "@/layouts/app-layout";
import AuthLayout from "@/layouts/auth-layout";
import AdminStudents from "@/pages/admin";
import AdminStudent from "@/pages/admin/student";
import Home from "@/pages/home";
import Login from "@/pages/login";
import NotFound from "@/pages/not-found";
import Profile from "@/pages/profile";
import RecommendedPlan from "@/pages/recommended-plan";
import Register from "@/pages/register";
import Sessions from "@/pages/sessions";
import { useAuthStore } from "@/store/auth";

// Check the session cookie once per page load (outside React, so StrictMode can't run it twice)
void useAuthStore.getState().fetchUser();

createRoot(document.getElementById("root")!).render(
	<StrictMode>
		<BrowserRouter>
			<Routes>
				{/* Logged-out pages share one card, so its map keeps sailing when you move between them */}
				<Route element={<AuthLayout />}>
					<Route path="/login" element={<Login />} />
					<Route path="/register" element={<Register />} />
				</Route>

				{/* Open to everyone for now, and outside AppLayout: the map fills the window */}
				<Route path="/recommended-plan" element={<RecommendedPlan />} />

				{/* Logged-in pages share the sidebar with the page links, the user's name and Log out */}
				<Route element={<RequireAuth />}>
					<Route element={<AppLayout />}>
						<Route element={<RequireAuth role="student" />}>
							<Route path="/" element={<Home />} />
							<Route path="/profile" element={<Profile />} />
						</Route>
						<Route element={<RequireAuth role="admin" />}>
							<Route path="/admin" element={<AdminStudents />} />
							<Route path="/admin/students/:id" element={<AdminStudent />} />
						</Route>
						<Route path="/sessions" element={<Sessions />} />

					</Route>
				</Route>

				{/* 404 */}
				<Route path="*" element={<NotFound />} />
			</Routes>
		</BrowserRouter>
	</StrictMode>,
);
