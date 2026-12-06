import { StrictMode, Suspense, lazy } from "react";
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
import "./styles/calendar.css";
import "./styles/studio.css";
import "./styles/opportunities.css";
import "./styles/soon.css";
import "./styles/interview.css";
// The poster lettering, used by the login pages and the pages not yet in the FORK look
import "@fontsource/londrina-solid/latin-400.css";
import "@fontsource/londrina-solid/latin-900.css";
import "@fontsource/space-mono/latin-400.css";
import "@fontsource/space-mono/latin-700.css";

import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import RequireAuth from "@/components/require-auth";
import AppLayout from "@/layouts/app-layout";
import AuthLayout from "@/layouts/auth-layout";
import SemesterPlanning from "@/pages/semester";
import CalendarPage from "@/pages/calendar";
import TranscriptPage from "@/pages/transcript";
import InterviewStudio from "@/pages/interview-studio";
import InterviewSession from "@/pages/interview-studio/session";
import StudyCircles from "@/pages/circles";
import CircleRoom from "@/pages/circles/room";
import Opportunities, { LegacyStudioRedirect } from "@/pages/opportunities";
import StudioItemPage from "@/pages/studio/item";
import AdminStudents from "@/pages/admin";
import AdminStudent from "@/pages/admin/student";
import AdminCourses from "@/pages/admin/courses";
import AdminCourse from "@/pages/admin/course";
import AdminChanges from "@/pages/admin/changes";
import DesignPage from "@/pages/design";
import Home from "@/pages/home";
import Journey from "@/pages/journey";
import Login from "@/pages/login";
import Mastery from "@/pages/mastery";
import GoalPage from "@/pages/goal";
import Onboarding from "@/pages/onboarding";
import QuestionPage from "@/pages/practice/question";
import CheckPage from "@/pages/check/page";
import TopicQuiz from "@/pages/practice/topic-quiz";
import PlaygroundPage from "@/pages/playground";
import MyBuddy from "@/pages/buddy";
import NotFound from "@/pages/not-found";
import Profile from "@/pages/profile";
import WhatKiboKnows from "@/pages/profile/knows";
import Register from "@/pages/register";
import Sessions from "@/pages/sessions";
import SetPage from "@/pages/practice/set";
import CasesPage from "@/pages/practice/cases";
import PracticeLibrary from "@/pages/practice";
import TopicTasks from "@/pages/practice/tasks";
import SkillCheck from "@/pages/skill-check";
import { useAuthStore } from "@/store/auth";

// A Study Together call: loaded only when opened, so LiveKit and speech to text stay out of the main bundle
const CallPage = lazy(() => import("@/pages/call"));
// The interview room: the same, for the interviewer's voice and speech to text
const InterviewRoom = lazy(() => import("@/pages/interview-studio/room"));
// The SQL case room: its fonts, art and styles load only when a case is opened
const CaseRoom = lazy(() => import("@/pages/case-room"));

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

				{/* Logged-in pages share the sidebar with the page links, the user's name and Log out */}
				<Route element={<RequireAuth />}>
					{/* Full-window student page: first-login onboarding */}
					<Route element={<RequireAuth role="student" />}>
						<Route path="/onboarding" element={<Onboarding />} />
						{/* The skill check after onboarding (skipped then, or another round): the same calm frame */}
						<Route path="/skill-check" element={<SkillCheck />} />
						{/* A circle's video call, full window (docs/community/circle-video-calls.md) */}
						<Route
							path="/study-circles/:id/call/:sid"
							element={
								<Suspense fallback={<div className="call-root" style={{ position: "fixed", inset: 0, background: "#0e0f11" }} />}>
									<CallPage />
								</Suspense>
							}
						/>
						{/* An interview in progress: a call with the interviewer, full window (docs/assessment/ai-interviewer.md) */}
						<Route
							path="/interview-studio/:sessionId/room"
							element={
								<Suspense fallback={<div style={{ position: "fixed", inset: 0, background: "#0e0f11" }} />}>
									<InterviewRoom />
								</Suspense>
							}
						/>
						{/* A SQL case, played in the case room, full window (docs/assessment/sql-game/sql-case-room.md) */}
						{["/practice/cases/:caseId", "/practice/cases/:caseId/:view"].map((path) => (
							<Route
								key={path}
								path={path}
								element={
									<Suspense fallback={<div style={{ position: "fixed", inset: 0, background: "#0f0e0c" }} />}>
										<CaseRoom />
									</Suspense>
								}
							/>
						))}
					</Route>
					<Route element={<AppLayout />}>
						<Route element={<RequireAuth role="student" />}>
							<Route path="/" element={<Home />} />
							<Route path="/profile" element={<Profile />} />
							<Route path="/profile/knows" element={<WhatKiboKnows />} />
							{/* My Journey: the roadmap as islands, filling the page beside the sidebar. The old Roadmap and map pages lead here. */}
							<Route path="/journey" element={<Journey />} />
							<Route path="/roadmap" element={<Navigate to="/journey" replace />} />
							<Route path="/roadmap/map" element={<Navigate to="/journey" replace />} />
							<Route path="/mastery" element={<Mastery />} />
							<Route path="/goal" element={<GoalPage />} />
							<Route path="/buddy" element={<MyBuddy />} />
							{/* Practice runs from the Practice page, the dashboard, My Journey and Mastery: a topic’s check and a hands-on task */}
							<Route path="/practice/quiz/:topicId" element={<CheckPage />} />
							<Route path="/check/:checkId" element={<CheckPage />} />
							<Route path="/check/module/:moduleId" element={<CheckPage />} />
							<Route path="/practice/q/:questionId" element={<QuestionPage />} />
							{/* A timed set: a coding mock, a mock-interview set or a timed quiz (the goal's own evidence) */}
							<Route path="/practice/set/:setId" element={<SetPage />} />
							{/* A topic's hands-on and written tasks, as a list */}
							<Route path="/practice/tasks/:topicId" element={<TopicTasks />} />
							{/* SQL story cases: the list; each case opens in the case room above (docs/assessment/sql-game/sql-story-questions.md) */}
							<Route path="/practice/cases" element={<CasesPage />} />
							{/* Practice: every question in the bank, with search and filters (docs/assessment/practice-library.md) */}
							<Route path="/practice" element={<PracticeLibrary />} />
							<Route path="/practice/:topicId" element={<TopicQuiz />} />
							<Route path="/playground" element={<PlaygroundPage />} />
							{/* Academics (docs/fork-redesign, Phase 5) */}
							<Route path="/semester" element={<SemesterPlanning />} />
							<Route path="/acads" element={<Navigate to="/semester" replace />} />
							<Route path="/calendar" element={<CalendarPage />} />
							<Route path="/transcript" element={<TranscriptPage />} />
							<Route path="/interview-studio" element={<InterviewStudio />} />
							<Route path="/interview-studio/:sessionId" element={<InterviewSession />} />
							<Route path="/opportunities" element={<Opportunities />} />
							<Route path="/opportunities/:id" element={<StudioItemPage />} />
							{/* Project Studio's old address */}
							<Route path="/project-studio" element={<LegacyStudioRedirect />} />
							<Route path="/project-studio/:id" element={<LegacyStudioRedirect />} />
							<Route path="/study-circles" element={<StudyCircles />} />
							<Route path="/study-circles/:id" element={<CircleRoom />} />
						</Route>
						<Route element={<RequireAuth role="admin" />}>
							<Route path="/admin" element={<AdminStudents />} />
							<Route path="/admin/students/:id" element={<AdminStudent />} />
							<Route path="/admin/courses" element={<AdminCourses />} />
							<Route path="/admin/courses/:id" element={<AdminCourse />} />
							<Route path="/admin/changes" element={<AdminChanges />} />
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
