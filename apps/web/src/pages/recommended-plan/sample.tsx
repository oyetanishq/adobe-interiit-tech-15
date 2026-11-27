import { Navigate } from "react-router";
import { useAuthStore } from "@/store/auth";
import RecommendedPlan from ".";

/** The public sample map. A logged-in student sees their own live roadmap instead. */
export default function SamplePlan() {
	const user = useAuthStore((s) => s.user);
	if (user?.role === "student" && user.onboarded) return <Navigate to="/roadmap/map" replace />;
	return <RecommendedPlan />;
}
