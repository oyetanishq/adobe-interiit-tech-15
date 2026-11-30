import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./global.css";
// The onboarding look, copied from the FORK template (docs/fork-redesign)
import "./styles/calm-waters.css";
import "./styles/fork-shell.css";
import "./styles/dashboard.css";
import "./styles/buddy.css";
import "./styles/fork-page.css";
import "./styles/profile.css";
import "./styles/practice.css";
import "./styles/acads.css";
import "./styles/calendar.css";
import "./styles/studio.css";
import "./styles/opportunities.css";
import "./styles/soon.css";
import "./styles/motion.css";
// The poster lettering, used by the login pages and the pages not yet in the FORK look
import "@fontsource/londrina-solid/latin-400.css";
import "@fontsource/londrina-solid/latin-900.css";
import "@fontsource/space-mono/latin-400.css";
import "@fontsource/space-mono/latin-700.css";

import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import RequireAuth from "@/components/require-auth";
import AppLayout from "@/layouts/app-layout";
import AuthLayout from "@/layouts/auth-layout";
import CalendarPage from "@/pages/calendar";
import SemesterRoute, { LegacyCourseRoute } from "@/pages/semester/route";
import OpportunitiesRoute, { LegacyStudioRedirect } from "@/pages/opportunities/route";
import { InterviewStudio, StudyCircles } from "@/pages/soon";
import AdminStudents from "@/pages/admin";
import AdminStudent from "@/pages/admin/student";
import DesignPage from "@/pages/design";
import Home from "@/pages/home";
import Journey from "@/pages/journey";
import JourneySample from "@/pages/journey-sample";
import Login from "@/pages/login";
import Mastery from "@/pages/mastery";
import SkillMasteryRoute from "@/pages/skill-mastery/route";
import Onboarding from "@/pages/onboarding";
import QuestionPage from "@/pages/practice/question";
import QuizPage from "@/pages/practice/quiz";
import TopicQuiz from "@/pages/practice/topic-quiz";
import PlaygroundPage from "@/pages/playground";
import MyBuddy from "@/pages/buddy";
import NotFound from "@/pages/not-found";
import Profile from "@/pages/profile";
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

				{/* Open to everyone, outside AppLayout: the sample roadmap as origami islands (docs/fork-redesign/journey-islands.md) */}
				<Route path="/recommended-plan-2" element={<JourneySample />} />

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
							{/* My Journey: the roadmap as islands, filling the page beside the sidebar. The old Roadmap and map pages lead here. */}
							<Route path="/journey" element={<Journey />} />
							<Route path="/roadmap" element={<Navigate to="/journey" replace />} />
							<Route path="/roadmap/map" element={<Navigate to="/journey" replace />} />
							<Route path="/mastery" element={<Mastery />} />
							<Route path="/skill-mastery" element={<SkillMasteryRoute />} />
							<Route path="/buddy" element={<MyBuddy />} />
							{/* Practice runs from the dashboard, My Journey and My Growth: a topic's quiz and a hands-on task */}
							<Route path="/practice/quiz/:topicId" element={<QuizPage />} />
							<Route path="/practice/q/:questionId" element={<QuestionPage />} />
							<Route path="/practice" element={<Navigate to="/journey" replace />} />
							<Route path="/practice/:topicId" element={<TopicQuiz />} />
							<Route path="/playground" element={<PlaygroundPage />} />
							{/* Academics (docs/fork-redesign, Phase 5) */}
							<Route path="/acads" element={<Navigate to="/profile" replace />} />
							<Route path="/calendar" element={<CalendarPage />} />
							<Route path="/semester/*" element={<SemesterRoute />} />
							<Route path="/electives" element={<Navigate to="/semester/electives" replace />} />
							<Route path="/course/:code?" element={<LegacyCourseRoute />} />
							<Route path="/interview-studio" element={<InterviewStudio />} />
							<Route path="/opportunities/:id?" element={<OpportunitiesRoute />} />
							<Route path="/project-studio/:id?" element={<LegacyStudioRedirect />} />
							<Route path="/study-circles" element={<StudyCircles />} />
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
