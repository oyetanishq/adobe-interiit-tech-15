import { Fragment } from "react";
import { Link } from "react-router";

import type { Crumb } from "@/lib/crumbs";

/**
 * The trail at the top of a practice page: skill / topic / activity, so a student knows what they are being
 * tested on. It sits where the page's small overline was (the template's `.eyebrow`), with a slash between parts.
 */
export function Breadcrumb({ items }: { items: Crumb[] }) {
	const shown = items.filter((c) => c.label);
	return (
		<nav className="eyebrow practice-crumbs" aria-label="Breadcrumb">
			<span className="dot" />
			{shown.map((c, i) => (
				<Fragment key={`${i}-${c.label}`}>
					{i > 0 && <span aria-hidden="true">/</span>}
					{c.to && i < shown.length - 1 ? <Link to={c.to}>{c.label}</Link> : <span aria-current={i === shown.length - 1 ? "page" : undefined}>{c.label}</span>}
				</Fragment>
			))}
		</nav>
	);
}
