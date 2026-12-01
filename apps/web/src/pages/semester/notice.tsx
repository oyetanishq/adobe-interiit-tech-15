/**
 * "Your next semester is ahead": the template's pop-up (pages/semester/notice.tsx), shown on app pages while a
 * Semester Planning window is open. "Remind me later" hides it for a day; it stops once the window closes.
 */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { acadsApi } from "@/lib/acads";
import { dateLabel } from "@/lib/opportunity-view";
import { useSemesterStore } from "@/lib/semester/storage";
import SemesterDialog from "./dialog";

const DAY = 86_400_000;

export default function SemesterNotice({ userId }: { userId: number }) {
	const [open, setOpen] = useState<{ title: string; closes: string }>();
	const [now] = useState(Date.now);
	const [dismissed, setDismissed] = useState(false);
	const { stored, snooze } = useSemesterStore(userId);
	const navigate = useNavigate();

	useEffect(() => {
		let active = true;
		acadsApi.planning().then(
			({ window: win, view }) => {
				if (!active || !win.open || !win.closes || document.querySelector("dialog[open]")) return;
				setOpen({ title: view.semester == null ? view.term.term_id : `Semester ${view.semester}`, closes: win.closes });
			},
			() => undefined,
		);
		return () => {
			active = false;
		};
	}, []);

	if (!open || dismissed || stored.remindAfter > now) return null;

	function dismiss() {
		snooze(Date.now() + DAY);
		setDismissed(true);
	}
	function start() {
		dismiss();
		void navigate("/semester");
	}
	return (
		<SemesterDialog art term={open.title} title="Your next semester is ahead." onClose={dismiss}>
			<p>Choose electives and overloads that fit your goal, your record and your timetable. Planning closes on {dateLabel(open.closes)}.</p>
			<div className="sp-actions">
				<button type="button" className="sp-primary" onClick={start}>
					Plan now
				</button>
				<button type="button" onClick={dismiss}>
					Remind me later
				</button>
			</div>
		</SemesterDialog>
	);
}
