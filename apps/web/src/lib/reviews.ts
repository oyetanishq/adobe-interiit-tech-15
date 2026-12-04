/** Course reviews (routes/reviews.py): a student reviews a course they passed; it counts at once in the course's
 * details on Semester Planning. */
import { request } from "@/lib/api";

export type Attendance = "none" | "relaxed" | "strict";
export type Quizzes = "none" | "announced" | "surprise";
export type Reason = "interest" | "career" | "requirement" | "grading" | "schedule";

export interface Review {
	rating: number;
	hours: number;
	reasons: Reason[];
	attendance: Attendance;
	quizzes: Quizzes;
	comment: string;
	updated_at?: string;
}

export interface ReviewableCourse {
	course_id: string;
	name: string;
	semester: number;
	grade: string;
	review: Review | null;
}

export interface MyReviews {
	courses: ReviewableCourse[];
	options: { reasons: Record<Reason, string>; attendance: Record<Attendance, string>; quizzes: Record<Quizzes, string> };
}

export const reviewsApi = {
	mine: () => request<MyReviews>("/api/me/reviews"),
	save: (courseId: string, review: Review) => request<{ course_id: string; review: Review }>(`/api/me/reviews/${encodeURIComponent(courseId)}`, { method: "PUT", body: review }),
	remove: (courseId: string) => request<void>(`/api/me/reviews/${encodeURIComponent(courseId)}`, { method: "DELETE" }),
};
