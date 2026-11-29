import { Navigate, useParams } from "react-router";

/** /practice/<topic>: the old practice page of a topic, removed in Phase 3 (docs/fork-redesign). Links to it open the topic's quiz. */
export default function TopicQuiz() {
	return <Navigate to={`/practice/quiz/${encodeURIComponent(useParams().topicId ?? "")}?count=5`} replace />;
}
