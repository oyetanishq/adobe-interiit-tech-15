import { lazy, Suspense } from "react";
import { Navigate, useParams } from "react-router";

const SemesterPlanning = lazy(() => import("./index"));

export default function SemesterRoute() {
	return <Suspense fallback={<p className="sp-loading" role="status">Loading Semester Planning…</p>}><SemesterPlanning /></Suspense>;
}

export function LegacyCourseRoute() {
	const { code } = useParams();
	return <Navigate to={code ? `/semester/course/${encodeURIComponent(code)}` : "/semester/electives"} replace />;
}
