import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import SemesterDialog from "./dialog";
import { acadsApi } from "@/lib/acads";
import { draftId, useSemesterStore } from "@/lib/semester/storage";

const DAY = 86_400_000;

export default function SemesterNotice({ userId, requested, auto, onClose }: { userId: number; requested: boolean; auto: boolean; onClose: () => void }) {
	const [available, setAvailable] = useState<{ id: string; title: string; upcoming: boolean }>();
	const [now] = useState(Date.now);
	const [dismissed, setDismissed] = useState(false);
	const { stored, snooze } = useSemesterStore(userId);
	const location = useLocation();
	const navigate = useNavigate();

	useEffect(() => {
		let active = true;
		acadsApi.view().then((view) => {
			if (!active || document.querySelector("dialog[open]") || !view.electives.this_term.some((slot) => slot.source !== "registered" && slot.options.length > 0)) return;
			setAvailable({ id: view.term.term_id, title: view.semester == null ? view.term.term_id : `Semester ${view.semester}`, upcoming: !view.term.current });
		}, () => undefined);
		return () => { active = false; };
	}, []);

	const locked = available && stored.drafts[draftId(false, available.id)]?.locked;
	const automaticallyShown = auto && available?.upcoming && !locked && !dismissed && stored.remindAfter <= now;
	if (!requested && !automaticallyShown) return null;

	function dismiss() {
		const time = Date.now();
		snooze(time + DAY);
		setDismissed(true);
		onClose();
	}
	function start() {
		dismiss();
		void navigate("/semester", { state: { semesterFrom: location.pathname + location.search } });
	}
	return (
		<SemesterDialog art term={available?.title ?? "Academic planning"} title="Your next semester is ahead." onClose={dismiss}>
			<p>Explore electives and overloads that fit your goals, academic requirements and schedule.</p>
			<div className="sp-actions"><button type="button" className="sp-primary" onClick={start}>Plan now</button>
				<button type="button" onClick={dismiss}>Remind me later</button></div>
		</SemesterDialog>
	);
}
