/** The rail's icons, drawn as the template draws them: 24px line art in the text colour. */
import type { ReactNode } from "react";

const svg = (body: ReactNode, w = 1.6) => (
	<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={w} aria-hidden="true">
		{body}
	</svg>
);

export const Icon = {
	file: svg(<path d="M3 6h7l2 2h9v11H3z" />),
	board: svg(
		<>
			<rect x="3" y="4" width="18" height="15" />
			<path d="M7 9l5 4 5-5" />
			<circle cx="7" cy="9" r="1.2" fill="currentColor" />
			<circle cx="12" cy="13" r="1.2" fill="currentColor" />
			<circle cx="17" cy="8" r="1.2" fill="currentColor" />
		</>,
	),
	people: svg(
		<>
			<circle cx="9" cy="8" r="3.2" />
			<path d="M3 20c.5-4 3-6 6-6s5.5 2 6 6" />
			<path d="M16 5.5a3 3 0 010 5.5M18 14c2 .7 3 2.6 3.3 6" />
		</>,
	),
	db: svg(
		<>
			<ellipse cx="12" cy="5.5" rx="7.5" ry="2.8" />
			<path d="M4.5 5.5v13c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8v-13M4.5 12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8" />
		</>,
	),
	gavel: svg(<path d="M13 4l7 7M10 7l7 7M11.5 5.5l-4 4 7 7 4-4M9 12l-6 6 2 2 6-6M4 21h9" />),
	report: svg(<path d="M6 3h9l4 4v14H6zM9 11h7M9 15h7M9 7h3" />),
	lock: svg(
		<>
			<rect x="5" y="11" width="14" height="10" />
			<path d="M8 11V8a4 4 0 018 0v3" />
		</>,
	),
	pen: svg(<path d="M4 20l4-1 11-11-3-3L5 16zM14 6l3 3" />),
};
