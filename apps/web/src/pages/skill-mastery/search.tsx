import { useState, type KeyboardEvent } from "react";
import { ArrowUpRight, Search, X } from "lucide-react";
import { type Skill } from "@/lib/skill-mastery/catalogue";

const clean = (text: string) => text.toLowerCase().replaceAll("_", " ").trim();

export default function SkillSearch({ skills, onSelect }: { skills: Skill[]; onSelect: (skill: Skill) => void }) {
	const [query, setQuery] = useState("");
	const [open, setOpen] = useState(false);
	const [index, setIndex] = useState(0);
	const q = clean(query);
	const hits = q
		? skills.filter((skill) => q.split(/\s+/).every((word) => clean(`${skill.label} ${skill.id} ${skill.domain}`).includes(word)))
			.sort((a, b) => Number(clean(b.label).startsWith(q)) - Number(clean(a.label).startsWith(q)) || a.label.localeCompare(b.label))
		: [];
	const shown = hits.slice(0, 8);
	const expanded = open && q.length > 0;
	const active = Math.min(index, Math.max(0, shown.length - 1));

	const choose = (skill: Skill) => {
		setQuery("");
		setOpen(false);
		setIndex(0);
		onSelect(skill);
	};

	function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
		if (event.key === "Escape" && expanded) { setOpen(false); event.preventDefault(); }
		if (!q || !shown.length) return;
		if (event.key === "ArrowDown" || event.key === "ArrowUp") {
			event.preventDefault();
			setOpen(true);
			const next = event.key === "ArrowDown" ? active + 1 : active + shown.length - 1;
			setIndex(expanded ? next % shown.length : 0);
		}
		if (event.key === "Enter" && expanded) {
			event.preventDefault();
			choose(shown[active]);
		}
	}

	return (
		<div className="ms-search" onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
			<Search size={17} aria-hidden />
			<input
				type="text"
				role="combobox"
				autoComplete="off"
				aria-label="Find a skill in this track"
				aria-autocomplete="list"
				aria-expanded={expanded}
				aria-controls={expanded ? "ms-search-results" : undefined}
				aria-activedescendant={expanded && shown.length ? `ms-result-${active}` : undefined}
				placeholder="Find a skill"
				value={query}
				onChange={(event) => { setQuery(event.target.value); setOpen(true); setIndex(0); }}
				onFocus={() => setOpen(true)}
				onKeyDown={onKeyDown}
			/>
			{query && (
				<button type="button" aria-label="Clear skill search" onClick={() => { setQuery(""); setIndex(0); }}>
					<X size={15} aria-hidden />
				</button>
			)}
			{expanded && (
				<div className="ms-search-popover">
					<ul id="ms-search-results" role="listbox" aria-label="Matching skills">
						{shown.map((skill, i) => (
							<li id={`ms-result-${i}`} key={skill.id} role="option" aria-selected={i === active}
								onMouseDown={(event) => event.preventDefault()} onClick={() => choose(skill)} onMouseEnter={() => setIndex(i)}>
								<div><strong>{skill.label}</strong><span>{skill.domain}</span></div><ArrowUpRight size={14} aria-hidden />
							</li>
						))}
					</ul>
					{shown.length === 0 && <p role="status">No skills match “{query.trim()}”.</p>}
					{hits.length > shown.length && <p role="status">{hits.length - shown.length} more matches. Refine your search.</p>}
				</div>
			)}
		</div>
	);
}
