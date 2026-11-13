import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./global.css";

import { BrowserRouter, Route, Routes } from "react-router";

import RequireAuth from "@/components/require-auth";
import AppLayout from "@/layouts/app-layout";
import AdminStudents from "@/pages/admin";
import Home from "@/pages/home";
import Login from "@/pages/login";
import NotFound from "@/pages/not-found";
import Register from "@/pages/register";
import Sessions from "@/pages/sessions";
import { useAuthStore } from "@/store/auth";

// Check the session cookie once per page load (outside React, so StrictMode can't run it twice)
void useAuthStore.getState().fetchUser();

createRoot(document.getElementById("root")!).render(
	<StrictMode>
		<BrowserRouter>
			<Routes>
				<Route path="/login" element={<Login />} />
				<Route path="/register" element={<Register />} />

				{/* Logged-in pages share the header with the user's name and Log out */}
				<Route element={<RequireAuth />}>
					<Route element={<AppLayout />}>
						<Route element={<RequireAuth role="student" />}>
							<Route path="/" element={<Home />} />
						</Route>
						<Route element={<RequireAuth role="admin" />}>
							<Route path="/admin" element={<AdminStudents />} />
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
