import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./global.css";
// The onboarding look, copied from the FORK template (docs/fork-redesign)
import "./styles/calm-waters.css";
import "./styles/fork-shell.css";
import "./styles/dashboard.css";
import "./styles/buddy.css";
import "./styles/profile.css";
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
import DesignPage from "@/pages/design";
import Home from "@/pages/home";
import Login from "@/pages/login";
import Mastery from "@/pages/mastery";
import Onboarding from "@/pages/onboarding";
import Practice from "@/pages/practice";
import QuestionPage from "@/pages/practice/question";
import QuizPage from "@/pages/practice/quiz";
import PracticeTopicPage from "@/pages/practice/topic";
import PlaygroundPage from "@/pages/playground";
import MyBuddy from "@/pages/buddy";
import Roadmap from "@/pages/roadmap";
import NotFound from "@/pages/not-found";
import Profile from "@/pages/profile";
import RecommendedPlan from "@/pages/recommended-plan";
import { learnApi } from "@/lib/learn";
import SamplePlan from "@/pages/recommended-plan/sample";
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
				<Route path="/recommended-plan" element={<SamplePlan />} />

				{/* Logged-in pages share the sidebar with the page links, the user's name and Log out */}
				<Route element={<RequireAuth />}>
					{/* Full-window student page: first-login onboarding */}
					<Route element={<RequireAuth role="student" />}>
						<Route path="/onboarding" element={<Onboarding />} />
					</Route>
										<Route element={<AppLayout />}>
						<Route element={<RequireAuth role="student" />}>
							<Route path="/" element={<Home />} />
							<Route path="/profile" element={<Profile />} />
							<Route path="/roadmap" element={<Roadmap />} />
							{/* The roadmap as a map, filling the page beside the sidebar */}
							<Route path="/roadmap/map" element={<RecommendedPlan load={learnApi.planMap} back="/roadmap" live />} />
							<Route path="/mastery" element={<Mastery />} />
							<Route path="/buddy" element={<MyBuddy />} />
							<Route path="/practice" element={<Practice />} />
							<Route path="/practice/quiz/:topicId" element={<QuizPage />} />
							<Route path="/practice/q/:questionId" element={<QuestionPage />} />
							<Route path="/practice/:topicId" element={<PracticeTopicPage />} />
							<Route path="/playground" element={<PlaygroundPage />} />
						</Route>
						<Route element={<RequireAuth role="admin" />}>
							<Route path="/admin" element={<AdminStudents />} />
							<Route path="/admin/students/:id" element={<AdminStudent />} />
						</Route>
						<Route path="/sessions" element={<Sessions />} />
						<Route path="/design" element={<DesignPage />} />

					</Route>
				</Route>

				{/* 404 */}
				<Route path="*" element={<NotFound />} />
			</Routes>
		</BrowserRouter>
	</StrictMode>,
);
