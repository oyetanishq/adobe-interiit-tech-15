/** A modal dialog in Semester Planning's look, ported from the template (pages/semester/dialog.tsx) */
import { useEffect, useId, useRef, type ReactNode } from "react";
import { CalendarRange } from "lucide-react";
import "@/styles/semester.css";

export default function SemesterDialog({
	term,
	title,
	art,
	wide,
	onClose,
	children,
}: {
	term: string;
	title: string;
	art?: boolean;
	/** A wider dialog for longer content, such as the elective ranking */
	wide?: boolean;
	onClose: () => void;
	children: ReactNode;
}) {
	const ref = useRef<HTMLDialogElement>(null);
	const id = useId();
	useEffect(() => {
		const dialog = ref.current;
		if (dialog && !dialog.open) dialog.showModal();
	}, []);
	return (
		<dialog
			ref={ref}
			className={`sp-dialog${wide ? " sp-dialog-wide" : ""}`}
			aria-labelledby={id}
			onCancel={(event) => {
				event.preventDefault();
				onClose();
			}}
		>
			{art && (
				<div className="sp-art">
					<span>
						<CalendarRange size={29} aria-hidden />
					</span>
				</div>
			)}
			<div className="sp-dialog-body">
				<small>{term}</small>
				<h2 id={id}>{title}</h2>
				{children}
			</div>
		</dialog>
	);
}
