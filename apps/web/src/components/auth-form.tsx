import { useId, useState, type InputHTMLAttributes, type ReactNode } from "react";

type Props = {
	/** The headline; the second part is set in the template's lighter emphasis */
	title: [string, string];
	intro: ReactNode;
	submitLabel: string;
	pendingLabel: string;
	/** Shown when the request fails without a message of its own */
	fallbackError: string;
	/** Throws to show an error. On success the auth layout redirects, so the form just goes away. */
	onSubmit(): Promise<void>;
	/** Shown under the form: the way to the other page */
	footer?: ReactNode;
	/** The fields */
	children: ReactNode;
};

/** The welcome screen's content (template `welcome`): headline, the sign-in form, a privacy line. */
export function AuthForm({ title, intro, submitLabel, pendingLabel, fallbackError, onSubmit, footer, children }: Props) {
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
			<div className="cw-heading">
				<h1 id="cw-title" tabIndex={-1}>
					{title[0]}
					<br />
					<em>{title[1]}</em>
				</h1>
				<p className="cw-intro">{intro}</p>
			</div>
			<div className="cw-signin">
				<form
					className="cw-form"
					onSubmit={(e) => {
						e.preventDefault();
						void submit();
					}}
				>
					{children}
					{error && (
						<p className="cw-inline-error" role="alert">
							{error}
						</p>
					)}
					<button className="cw-button cw-primary" type="submit" disabled={pending}>
						{pending ? pendingLabel : submitLabel} <span aria-hidden="true">→</span>
					</button>
				</form>
			</div>
			{footer && <p className="cw-privacy">{footer}</p>}
		</>
	);
}

type FieldProps = {
	label: string;
	/** A short note under the field, such as a length rule */
	hint?: string;
	value: string;
	onChange(value: string): void;
} & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "className" | "id">;

/** A labelled, required input, as the template's sign-in form lays it out. */
export function Field({ label, hint, value, onChange, ...input }: FieldProps) {
	const id = useId();
	return (
		<>
			<label htmlFor={id}>{label}</label>
			<input id={id} required {...input} value={value} onChange={(e) => onChange(e.target.value)} />
			{hint && <p className="cw-muted">{hint}</p>}
		</>
	);
}

/** A text link in the welcome screen's style. */
export const linkClass = "cw-link";
