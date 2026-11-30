import { Link } from "react-router";
import { ArrowRight, Bookmark, Check, Search } from "lucide-react";
import { CATEGORIES, chanceOf, courseFit, creditsOf, filterCourses, firstChoices, ranked, validate, type Category, type Course, type Draft, type Filters, type Term } from "@/lib/semester/model";

export default function ElectiveExplorer({ term, draft, name, goal, editable, category, changeCategory, shortlist, courseHref, preferencesHref, filters, setFilters }: {
	term: Term; draft: Draft; name: string; goal?: string; editable: boolean; category: Category;
	changeCategory: (category: Category) => void; shortlist: (code: string) => void; courseHref: (code: string) => string; preferencesHref: string;
	filters: Omit<Filters, "category">; setFilters: (filters: Omit<Filters, "category">) => void;
}) {
	const departments = [...new Set(term.courses.map((course) => course.department))].filter(Boolean).sort();
	const creditOptions = [...new Set(term.courses.map((course) => course.credits))].sort((a, b) => a - b);
	const ranks = new Map(ranked(term).map((course, index) => [course.code, index + 1]));
	const results = filterCourses(term, draft, { ...filters, category });
	const chosen = firstChoices(term, draft);
	const credits = draft.locked?.credits ?? creditsOf([...term.pinned, ...chosen]);
	const issues = validate(term, draft);
	const ranking = draft.locked ? "View locked preferences" : "Ready to choose?";
	const filtersActive = filters.query || filters.department || filters.credits || filters.eligible || filters.fit;

	return (
		<>
			<header className="sp-explorer-header">
				<small>Semester Planning / {term.label}</small>
				<h1>{name ? `Hey, ${name}.` : "Plan your semester."}</h1>
				<p>Explore courses that fit your goals, CPI and timetable.</p>
				<div className="sp-row"><div className="sp-tags">{goal && <span>{goal}</span>}{term.cpi !== undefined && <span>{term.cpi.toFixed(2)} CPI</span>}
					{term.semester && <span>Semester {term.semester}</span>}</div>
					{(draft.locked || term.groups.length > 0) && <Link to={preferencesHref} className="sp-button sp-primary">{ranking} <ArrowRight size={14} aria-hidden /></Link>}
				</div>
			</header>
			<section aria-labelledby="sp-explore-title" className="sp-explore">
				<h2 id="sp-explore-title">Elective explorer</h2>
				<div className="sp-filters">
					<label className="sp-search"><Search size={17} aria-hidden /><input type="search" aria-label="Search courses" placeholder="Search by course name or code"
						value={filters.query} onChange={(event) => setFilters({ ...filters, query: event.target.value })} /></label>
					<select aria-label="Department" value={filters.department} onChange={(event) => setFilters({ ...filters, department: event.target.value })}>
						<option value="">All departments</option>{departments.map((item) => <option key={item}>{item}</option>)}
					</select>
					<select aria-label="Credits" value={filters.credits} onChange={(event) => setFilters({ ...filters, credits: event.target.value })}>
						<option value="">Any credits</option>{creditOptions.map((item) => <option key={item} value={item}>{item} credits</option>)}
					</select>
					<label><input type="checkbox" checked={filters.eligible} onChange={(event) => setFilters({ ...filters, eligible: event.target.checked })} /> {term.example ? "Eligible only" : "Offered this term"}</label>
					<label><input type="checkbox" checked={filters.fit} onChange={(event) => setFilters({ ...filters, fit: event.target.checked })} /> Fits timetable</label>
				</div>
				<div className="sp-tabs" role="group" aria-label="Elective categories">
					{CATEGORIES.map(([id, label]) => <button key={id} type="button" aria-pressed={id === category} onClick={() => changeCategory(id)}>{label}{id === "shortlisted" && draft.shortlist.length > 0 && ` (${draft.shortlist.length})`}</button>)}
				</div>
				{category === "overloads" && <p className="sp-note">Explore additional electives you could request with institute approval.</p>}
				<div className="sp-results">
					<p className="sr-only" role="status">{results.length} courses</p>
					{results.map((course) => <CourseCard key={course.code} course={course} term={term} order={ranks.get(course.code)!}
						saved={draft.shortlist.includes(course.code)} editable={editable} href={courseHref(course.code)} onShortlist={() => shortlist(course.code)} />)}
					{!results.length && <div className="sp-empty">
						<p>{category === "shortlisted" && !draft.shortlist.length ? "Your saved electives will appear here." : "No courses match these filters."}</p>
						{filtersActive && <button type="button" onClick={() => setFilters({ query: "", department: "", credits: "", eligible: false, fit: false })}>Clear filters</button>}
						{!filtersActive && category !== "all" && <button type="button" onClick={() => changeCategory("all")}>Browse all courses</button>}
					</div>}
				</div>
			</section>
			<section className="sp-summary" aria-labelledby="sp-summary-title">
				<small>Your proposed semester</small>
				<h2 id="sp-summary-title">{credits} credits {draft.locked ? "in your locked plan" : "in your first-choice plan"}</h2>
				<p>{chosen.length ? chosen.map((course) => course.skills[0] ? `${course.name} adds practice in ${course.skills[0].toLowerCase()}` : course.name).join(". ") + "." : "Add preferences to build your plan."}</p>
				{term.limits && <p>{credits > term.limits.normal ? "This load requires overload approval." : "Your first choices fit the example’s normal credit load."}</p>}
				{(draft.locked || term.groups.length > 0) && <><p className="sp-note">{draft.locked ? "Your preference order is ready to review." : issues[0] ?? "Lower-ranked alternatives apply if a first choice is unavailable."}</p>
					<Link to={preferencesHref} className="sp-button sp-primary">{ranking} <ArrowRight size={14} aria-hidden /></Link></>}
			</section>
		</>
	);
}

function CourseCard({ course, term, order, saved, editable, href, onShortlist }: {
	course: Course; term: Term; order: number; saved: boolean; editable: boolean; href: string; onShortlist: () => void;
}) {
	const fit = courseFit(course, term);
	const offered = term.groups.some((group) => !group.optional && group.options.has(course.code));
	return (
		<article className="sp-card">
			<div className="sp-rank" aria-label={`Rank ${order}`}>{String(order).padStart(2, "0")}</div>
			<div className="sp-card-main">
				<small><b>{course.code}</b> · {course.credits} credits · {course.kind}</small>
				<h3><Link to={href}>{course.name}</Link></h3>
				<div className="sp-tags">
					{course.goalFit > 0 ? <span>Relevant to your goal</span> : course.skills[0] && <span>{course.skills[0]}</span>}
					{course.taken ? <span>Previously taken</span>
						: course.prerequisite ? <span>Requires {course.prerequisite}</span>
							: term.example ? <span>Prerequisites met</span> : <span>{offered ? "Offered this term" : "Catalogue listing"}</span>}
					<span className={fit.clash ? "sp-clash" : undefined}>{fit.text}</span>
				</div>
				<details><summary>Course overview</summary><p>{course.description || "A course description is not available yet."}</p></details>
			</div>
			<div className="sp-card-tools">
				{term.example && <b className="sp-chance" title="Illustrative allocation estimate based on historical demand and seats">{chanceOf(course)}</b>}
				<Link to={href} className="sp-button" aria-label={`View ${course.name}`}>View <ArrowRight size={13} aria-hidden /></Link>
				<button type="button" aria-pressed={saved} aria-label={`${saved ? "Remove from shortlist" : "Shortlist"} ${course.name}`} disabled={!editable} onClick={onShortlist}>
					{saved ? <Check size={13} aria-hidden /> : <Bookmark size={13} aria-hidden />} {saved ? "Saved" : "Shortlist"}
				</button>
			</div>
		</article>
	);
}
