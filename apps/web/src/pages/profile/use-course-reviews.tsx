/** The academic record's review buttons on the Transcript page (pages/transcript), and the review form they open (./reviews.tsx) */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import type { RecordReviews } from "@/components/academic-record";
import { reviewsApi, type MyReviews, type ReviewableCourse } from "@/lib/reviews";
import { toast } from "@/lib/toast";
import ReviewDialog from "./reviews";

export function useCourseReviews(): { reviews?: RecordReviews; dialog: ReactNode } {
	const [data, setData] = useState<MyReviews>();
	const [editing, setEditing] = useState<ReviewableCourse>();
	const load = useCallback(() => reviewsApi.mine().then(setData, () => undefined), []);
	useEffect(() => {
		void load();
	}, [load]);
	const reviews = useMemo<RecordReviews | undefined>(
		() =>
			data && {
				reviewable: new Map(data.courses.map((c) => [c.course_id, c.review !== null])),
				open: (id) => setEditing(data.courses.find((c) => c.course_id === id)),
			},
		[data],
	);
	const dialog = data && editing && (
		<ReviewDialog
			course={editing}
			options={data.options}
			onClose={() => setEditing(undefined)}
			onDone={(text) => {
				setEditing(undefined);
				toast(text);
				void load();
			}}
		/>
	);
	return { reviews, dialog };
}

