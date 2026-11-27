import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Map as MapIcon } from "lucide-react";

type Props = {
	title: string;
	/** A line under the title saying who the form is for */
	intro: ReactNode;
	submitLabel: string;
	pendingLabel: string;
	/** Shown when the request fails without a message of its own */
	fallbackError: string;
	/** Throws to show an error. On success the auth layout redirects, so the form just goes away. */
	onSubmit(): Promise<void>;
	/** Shown above the title: the way back, on pages that have one */
	back?: ReactNode;
	/** Shown under the button: the way to the other form */
	footer?: ReactNode;
	/** The fields */
	children: ReactNode;
};

/**
 * The form half of a logged-out page: a title, the fields, one button, and the request's error if
 * it fails. It sits in the middle of the room it is given, with the tagline at the foot.
 */
export function AuthForm({ title, intro, submitLabel, pendingLabel, fallbackError, onSubmit, back, footer, children }: Props) {
	const [error, setError] = useState<string | null>(null);
	const [pending, setPending] = useState(false);

	const submit = async () => {
		setPending(true);
		setError(null);
		try {
			await onSubmit();
		} catch (err) {
			setError(err instanceof Error ? err.message : fallbackError);
			setPending(false);
		}
	};

	return (
		<>
			<div className="my-auto">
				{back && <p className="mb-6 text-xs">{back}</p>}

				<p className="text-[11px] uppercase tracking-[0.18em] text-map-muted">Learning Buddy</p>
				<h1 className="mt-1 font-map-display text-5xl font-black uppercase leading-[0.9] text-map-route sm:text-6xl md:text-7xl">{title}</h1>
				<p className="mt-3 text-xs leading-relaxed text-map-muted">{intro}</p>

				<form
					onSubmit={(e) => {
						e.preventDefault();
						void submit();
					}}
					className="mt-7 flex flex-col gap-4"
				>
					{children}

					{error && (
						<p role="alert" className="border-2 border-map-route bg-map-route/10 px-3 py-2 text-xs font-bold text-map-route">
							{error}
						</p>
					)}

					<button
						type="submit"
						disabled={pending}
						className="mt-1 cursor-pointer border-2 border-map-ink bg-map-route px-4 py-2.5 text-sm font-bold uppercase tracking-wider text-map-paper shadow-[3px_3px_0_var(--color-map-ink)] outline-offset-2 outline-map-ink transition-[translate,box-shadow] duration-75 hover:-translate-0.5 hover:shadow-[5px_5px_0_var(--color-map-ink)] focus-visible:outline-2 active:translate-[3px] active:shadow-none disabled:pointer-events-none disabled:opacity-60"
					>
						{pending ? pendingLabel : submitLabel}
					</button>
				</form>

				{footer && <p className="mt-5 text-xs leading-relaxed text-map-muted">{footer}</p>}
			</div>

			<p className="mt-10 flex items-center gap-2 border-t-2 border-dashed border-map-ink/40 pt-4 text-[11px] text-map-muted">
				<MapIcon size={15} className="shrink-0 text-map-route" />
				Your study plan, drawn as a map.
			</p>
		</>
	);
}

type FieldProps = {
	label: string;
	/** A short note beside the label, such as a length rule */
	hint?: string;
	value: string;
	onChange(value: string): void;
} & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "className">;

/** A labelled, required input. */
export function Field({ label, hint, value, onChange, ...input }: FieldProps) {
	return (
		<label className="flex flex-col gap-1.5 text-[11px] font-bold uppercase tracking-wider">
			<span className="flex items-baseline justify-between gap-3">
				{label}
				{hint && <span className="font-normal normal-case tracking-normal text-map-muted">{hint}</span>}
			</span>
			<input
				required
				{...input}
				value={value}
				onChange={(e) => onChange(e.target.value)}
				className="border-2 border-map-ink bg-white/60 px-3 py-2 text-sm font-normal normal-case tracking-normal outline-none focus:border-map-route focus:shadow-[3px_3px_0_var(--color-map-route)] autofill:inset-shadow-[0_0_0_100px_var(--color-map-paper)]"
			/>
		</label>
	);
}

/** A text link in the form's style. */
export const linkClass = "font-bold text-map-ink underline decoration-2 underline-offset-2 hover:text-map-route";
