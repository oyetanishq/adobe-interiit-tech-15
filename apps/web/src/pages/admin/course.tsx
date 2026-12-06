import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ArrowLeft, X } from "lucide-react";
import { Button, Card, Chip, ErrorNote, Field, Input, Loading, PageHeader, Select, TextArea } from "@/components/fork/ui";
import { dataApi, reprocessedLine, type CourseDetail, type CourseFields, type CourseListRow, type CourseTopic, type ElectiveSlot, type Suggestions, type Taxonomy, type TopicLevel } from "@/lib/admin";
import { toast } from "@/lib/toast";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);
// up to which module level the course teaches a topic (the roadmap's levels)
const LEVELS = [
	{ value: 1, label: "1 · introduced" },
	{ value: 2, label: "2 · practised" },
	{ value: 3, label: "3 · applied" },
	{ value: 4, label: "4 · in depth" },
];

const back = (
	<Link to="/admin/courses" className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-fork-muted hover:text-fork-ink">
		<ArrowLeft size={14} />
		All courses
	</Link>
);

const blank: CourseFields = { name: "", programme_id: "", semester: 1, credits: 6, ltp: "", kind: "core", slots: [], streams: [], department: "", description: "", objectives: [], mode: "offline" };

/**
 * Admin: one course (docs/data-control/README.md). Its facts, the topics it teaches and its prerequisites, each saved
 * on its own and re-processed at once. `/admin/courses/new` adds a course: its topics are suggested from its text
 * (code first, the model only choosing among those and quoting the course), the admin confirms, and a course that
 * fits no topic is saved as unmapped.
 */
export default function AdminCourse() {
	const id = useParams().id ?? "new";
	const creating = id === "new";
	const navigate = useNavigate();

	const [course, setCourse] = useState<CourseDetail | null>(null);
	const [catalogue, setCatalogue] = useState<CourseListRow[]>([]);
	const [slots, setSlots] = useState<ElectiveSlot[]>([]);
	const [taxonomy, setTaxonomy] = useState<Taxonomy | null>(null);
	const [loadError, setLoadError] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);

	const [code, setCode] = useState("");
	const [fields, setFields] = useState<CourseFields>(blank);
	const [topics, setTopics] = useState<CourseTopic[]>([]);
	const [needs, setNeeds] = useState<string[]>([]);
	const [reason, setReason] = useState("");

	const show = (c: CourseDetail) => {
		setCourse(c);
		setFields({ name: c.name, programme_id: c.programme_id, semester: c.semester, credits: c.credits, ltp: c.ltp, kind: c.kind, slots: c.slots, streams: c.streams, department: c.department, description: c.description, objectives: c.objectives, mode: c.mode });
		setTopics(c.topics);
		setNeeds(c.prerequisites.map((p) => p.id));
	};

	useEffect(() => {
		const loads: Promise<unknown>[] = [
			dataApi.courses().then((d) => {
				setCatalogue(d.courses);
				setSlots(d.slots);
				// a new course starts in the first programme
				if (creating) setFields((f) => (f.programme_id ? f : { ...f, programme_id: d.courses[0]?.programme_id ?? "" }));
			}),
			dataApi.taxonomy().then(setTaxonomy),
		];
		if (!creating) loads.push(dataApi.course(id).then(show));
		Promise.all(loads).catch((e: unknown) => setLoadError(message(e, "Could not load the course")));
	}, [id, creating]);

	const save = async (action: () => Promise<CourseDetail>, fallback: string) => {
		setBusy(true);
		setError(null);
		try {
			const out = await action();
			show(out);
			toast(reprocessedLine(out.reprocessed));
			setReason("");
			return out;
		} catch (e) {
			setError(message(e, fallback));
			return null;
		} finally {
			setBusy(false);
		}
	};

	const levels = (): TopicLevel[] => topics.map((t) => ({ topic_id: t.topic_id, level: t.level }));
	const programmes = useMemo(() => [...new Set(catalogue.map((c) => c.programme_id))].sort(), [catalogue]);

	if (loadError)
		return (
			<div className="flex flex-col gap-5 font-fork text-fork-ink">
				<p>{back}</p>
				<ErrorNote>{loadError}</ErrorNote>
			</div>
		);
	if ((!creating && !course) || !taxonomy)
		return (
			<div className="font-fork">
				<Loading />
			</div>
		);

	return (
		<div className="flex flex-col gap-7 font-fork text-fork-ink">
			<div className="flex flex-col gap-4">
				<p>{back}</p>
				<PageHeader
					eyebrow={creating ? "New course" : `Course · ${course!.id}`}
					title={creating ? "Add a course" : course!.name}
					sub={
						creating
							? "Only this course is processed: it is tagged against the skill taxonomy, joins the catalogue, and the students it touches are re-checked."
							: `${course!.type} · ${course!.programme_id} · semester ${course!.semester} · ${course!.students} student${course!.students === 1 ? "" : "s"} took it`
					}
				/>
				{!creating && course!.mapping_status === "unmapped" && <ErrorNote>{course!.mapping_note ?? "This course fits no topic of the skill taxonomy yet."}</ErrorNote>}
			</div>

			<Card>
				<h2 className="text-[17px] font-semibold tracking-[-0.02em]">Facts</h2>
				<form
					className="mt-4 grid gap-x-4 gap-y-4 sm:grid-cols-2 lg:grid-cols-4"
					onSubmit={(e) => {
						e.preventDefault();
						if (!creating) void save(() => dataApi.updateCourse(course!.id, fields, reason), "Could not save the course");
					}}
				>
					{creating && (
						<Field label="Code" hint="Letters, digits, - . _">
							<Input required value={code} pattern="[A-Za-z0-9][A-Za-z0-9_.\-]*" onChange={(e) => setCode(e.target.value)} />
						</Field>
					)}
					<Field label="Title">
						<Input required maxLength={200} value={fields.name} onChange={(e) => setFields({ ...fields, name: e.target.value })} />
					</Field>
					<Field label="Programme">
						<Select value={fields.programme_id} onChange={(e) => setFields(inProgramme(fields, e.target.value, slots))}>
							{programmes.map((p) => (
								<option key={p} value={p}>
									{p}
								</option>
							))}
						</Select>
					</Field>
					<Field label="Department">
						<Input maxLength={120} value={fields.department} onChange={(e) => setFields({ ...fields, department: e.target.value })} />
					</Field>
					<KindPicker fields={fields} setFields={setFields} slots={slots} />
					{fields.kind !== "option" && (
						<Field label="Semester offered">
							<Input type="number" min={1} max={12} required value={fields.semester} onChange={(e) => setFields({ ...fields, semester: Number(e.target.value) })} />
						</Field>
					)}
					<Field label="Credits">
						<Input type="number" min={0} max={40} required value={fields.credits} onChange={(e) => setFields({ ...fields, credits: Number(e.target.value) })} />
					</Field>
					<Field label="L-T-P">
						<Input maxLength={20} placeholder="3-1-0" value={fields.ltp} onChange={(e) => setFields({ ...fields, ltp: e.target.value })} />
					</Field>
					<Field label="Mode">
						<Select value={fields.mode} onChange={(e) => setFields({ ...fields, mode: e.target.value as CourseFields["mode"] })}>
							<option value="offline">offline</option>
							<option value="online">online (e.g. NPTEL / SWAYAM)</option>
						</Select>
					</Field>
					<div className="sm:col-span-2 lg:col-span-4">
						<Field label="Syllabus / description">
							<TextArea rows={4} maxLength={8000} value={fields.description} onChange={(e) => setFields({ ...fields, description: e.target.value })} />
						</Field>
					</div>
					<div className="sm:col-span-2 lg:col-span-4">
						<Field label="Learning objectives" hint="One per line">
							<TextArea rows={3} value={fields.objectives.join("\n")} onChange={(e) => setFields({ ...fields, objectives: e.target.value.split("\n") })} />
						</Field>
					</div>
					{!creating && (
						<>
							<Field label="Why (kept with the change)">
								<Input maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
							</Field>
							<Button type="submit" disabled={busy} className="self-end lg:col-start-4">
								Save facts
							</Button>
						</>
					)}
				</form>
			</Card>

			<TopicsCard
				taxonomy={taxonomy}
				topics={topics}
				setTopics={setTopics}
				suggestFrom={creating ? { name: fields.name, description: fields.description, objectives: fields.objectives } : null}
				busy={busy}
				onSave={creating ? null : () => void save(() => dataApi.setTopics(course!.id, levels(), reason), "Could not save the topics")}
			/>

			<PrerequisitesCard
				catalogue={catalogue.filter((c) => c.id !== (course?.id ?? code))}
				needs={needs}
				setNeeds={setNeeds}
				unlocks={course?.unlocks ?? []}
				busy={busy}
				onSave={creating ? null : () => void save(() => dataApi.setPrerequisites(course!.id, needs, reason), "Could not save the prerequisites")}
			/>

			{creating && (
				<Card>
					<div className="flex flex-wrap items-end gap-4">
						<Field label="Why (kept with the change)">
							<Input maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
						</Field>
						<p className="flex-1 text-[12px] text-fork-muted">
							{topics.length
								? `Saved as mapped, teaching ${topics.length} topic${topics.length === 1 ? "" : "s"}.`
								: "No topic chosen: the course will be saved as unmapped (it counts for credits and adds no roadmap work until it is mapped)."}
						</p>
						<Button
							disabled={busy || !code || !fields.name || !fields.programme_id || (fields.kind === "option" && !fields.slots.length)}
							onClick={async () => {
								const out = await save(() => dataApi.createCourse({ ...fields, id: code, topics: levels(), prerequisites: needs }, reason), "Could not add the course");
								if (out) navigate(`/admin/courses/${encodeURIComponent(out.id)}`, { replace: true });
							}}
						>
							Add course
						</Button>
					</div>
				</Card>
			)}

			{error && (
				<div
					role="alert"
					className="fixed right-4 bottom-4 left-4 z-30 flex items-start gap-3 rounded-[14px] border border-[color:light-dark(#f0d3cc,#3e2b27)] bg-[color:light-dark(#fbeee9,#251e1b)] p-4 text-[13px] font-medium text-[color:light-dark(#a4442f,#e07a63)] shadow-[0_12px_35px_light-dark(#191d292b,#00000069)] sm:left-auto sm:max-w-md"
				>
					<p className="flex-1">{error}</p>
					<button type="button" aria-label="Dismiss" onClick={() => setError(null)} className="-m-1 cursor-pointer rounded-full p-1">
						<X size={16} />
					</button>
				</div>
			)}
		</div>
	);
}

const OTHER_KINDS: { kind: CourseFields["kind"]; label: string }[] = [
	{ kind: "honours", label: "Honours" },
	{ kind: "conditional", label: "Conditional" },
	{ kind: "activity", label: "Activity" },
	{ kind: "summer", label: "Summer" },
	{ kind: "slot", label: "An elective slot itself" },
];

/** The elective types a programme has, in the order its slots first come: "Humanities elective", "Flexi core" ... */
const electiveTypes = (slots: ElectiveSlot[], programme: string) => [...new Set(slots.filter((s) => s.programme_id === programme).map((s) => s.type))];

/** The course made an elective of this type: it fills every slot of that type in its programme, from the first. */
function asElective(fields: CourseFields, type: string, slots: ElectiveSlot[]): CourseFields {
	const mine = slots.filter((s) => s.programme_id === fields.programme_id && s.type === type);
	return { ...fields, kind: "option", slots: mine.map((s) => s.id), semester: mine.length ? Math.min(...mine.map((s) => s.semester)) : fields.semester };
}

/** Moving to another programme: an elective keeps its type, in that programme's slots. */
function inProgramme(fields: CourseFields, programme: string, slots: ElectiveSlot[]): CourseFields {
	const moved = { ...fields, programme_id: programme };
	if (fields.kind !== "option") return moved;
	const type = slots.find((s) => s.id === fields.slots[0])?.type;
	return type && electiveTypes(slots, programme).includes(type) ? asElective(moved, type, slots) : { ...moved, kind: "core", slots: [] };
}

/**
 * What the course is: core, one of the programme's elective types (open, department, humanities, flexi core), or
 * something else. An elective fills slots: that is what lists it on the student's Acads page under those semesters and
 * lets the buddy weigh it when advising an elective (scored on the topics below).
 */
function KindPicker({ fields, setFields, slots }: { fields: CourseFields; setFields: (f: CourseFields) => void; slots: ElectiveSlot[] }) {
	const types = electiveTypes(slots, fields.programme_id);
	const mine = slots.filter((s) => s.programme_id === fields.programme_id);
	const current = fields.kind === "core" ? "core" : fields.kind === "option" ? (mine.find((s) => s.id === fields.slots[0])?.type ?? "") : "other";
	const choices = [{ key: "core", label: "Core course" }, ...types.map((t) => ({ key: t, label: t })), { key: "other", label: "Something else" }];
	const pick = (key: string) => {
		if (key === "core") setFields({ ...fields, kind: "core", slots: [] });
		else if (key === "other") setFields({ ...fields, kind: OTHER_KINDS[0].kind, slots: [] });
		else setFields(asElective(fields, key, slots));
	};
	const toggle = (id: string) => {
		const next = fields.slots.includes(id) ? fields.slots.filter((x) => x !== id) : [...fields.slots, id];
		const chosen = mine.filter((s) => next.includes(s.id));
		setFields({ ...fields, slots: next, semester: chosen.length ? Math.min(...chosen.map((s) => s.semester)) : fields.semester });
	};

	return (
		<div className="flex flex-col gap-3 sm:col-span-2 lg:col-span-4">
			<div>
				<p className="text-[12px] font-semibold">What it is</p>
				<div role="radiogroup" aria-label="What it is" className="mt-2 flex flex-wrap gap-2">
					{choices.map((c) => (
						<button
							key={c.key}
							type="button"
							role="radio"
							aria-checked={current === c.key}
							onClick={() => pick(c.key)}
							className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-[12.5px] font-semibold transition-colors ${current === c.key ? "border-fork-ink bg-fork-ink text-white" : "border-fork-line bg-white hover:bg-fork-soft"}`}
						>
							{c.label}
						</button>
					))}
				</div>
			</div>
			{fields.kind === "option" && (
				<div className="rounded-[14px] bg-fork-soft p-4">
					<p className="text-[12px] text-fork-muted">
						The semesters it can be taken in. Students see it on their Acads page as a choice for these slots, and the buddy weighs it when advising an elective,
						scored on the topics it teaches (below).
					</p>
					<ul className="mt-3 flex flex-wrap gap-2">
						{mine
							.filter((s) => s.type === current)
							.map((s) => (
								<li key={s.id}>
									<label className="flex cursor-pointer items-center gap-2 rounded-full border border-fork-line bg-white px-3 py-1.5 text-[12.5px]">
										<input type="checkbox" checked={fields.slots.includes(s.id)} onChange={() => toggle(s.id)} className="accent-fork-ink" />
										<span>
											<span className="font-semibold">Semester {s.semester}</span> · {s.name} <span className="text-fork-muted">({s.options} course{s.options === 1 ? "" : "s"} now)</span>
										</span>
									</label>
								</li>
							))}
					</ul>
					{fields.slots.length === 0 && <p className="mt-2 text-[12px] font-medium text-[color:light-dark(#a4442f,#e07a63)]">Choose at least one semester.</p>}
				</div>
			)}
			{current === "other" && (
				<Field label="Kind">
					<Select value={fields.kind} onChange={(e) => setFields({ ...fields, kind: e.target.value as CourseFields["kind"] })} className="max-w-xs">
						{OTHER_KINDS.map((k) => (
							<option key={k.kind} value={k.kind}>
								{k.label}
							</option>
						))}
					</Select>
				</Field>
			)}
		</div>
	);
}

function TopicsCard({
	taxonomy,
	topics,
	setTopics,
	suggestFrom,
	busy,
	onSave,
}: {
	taxonomy: Taxonomy;
	topics: CourseTopic[];
	setTopics: (t: CourseTopic[]) => void;
	suggestFrom: { name: string; description: string; objectives: string[] } | null;
	busy: boolean;
	onSave: (() => void) | null;
}) {
	const [q, setQ] = useState("");
	const [hints, setHints] = useState<Suggestions | null>(null);
	const [hinting, setHinting] = useState(false);
	const have = new Set(topics.map((t) => t.topic_id));
	const all = useMemo(() => taxonomy.skills.flatMap((s) => s.topics.map((t) => ({ ...t, skill: s.name, skill_id: s.skill_id }))), [taxonomy]);
	const found = q.trim().length < 2 ? [] : all.filter((t) => !have.has(t.topic_id) && `${t.name} ${t.skill} ${t.topic_id}`.toLowerCase().includes(q.toLowerCase())).slice(0, 12);
	const add = (t: { topic_id: string; name: string; skill: string; skill_id: string | null }, level = 1) =>
		setTopics([...topics, { topic_id: t.topic_id, name: t.name, skill: t.skill, skill_id: t.skill_id, level, status: "admin", note: "", known: true }]);

	const suggest = async () => {
		if (!suggestFrom) return;
		setHinting(true);
		try {
			setHints(await dataApi.suggestTopics({ ...suggestFrom, objectives: suggestFrom.objectives.filter(Boolean), use_model: true }));
		} catch (e) {
			toast(message(e, "Could not suggest topics"));
		} finally {
			setHinting(false);
		}
	};

	return (
		<Card>
			<div className="flex flex-wrap items-baseline justify-between gap-3">
				<div>
					<h2 className="text-[17px] font-semibold tracking-[-0.02em]">Topics it teaches</h2>
					<p className="mt-1 text-[12px] text-fork-muted">What the course covers in the skill taxonomy. The roadmap counts it as studied in class, so a student doesn't learn it twice.</p>
				</div>
				{suggestFrom && (
					<Button size="sm" variant="secondary" disabled={hinting || !suggestFrom.name.trim()} onClick={() => void suggest()}>
						{hinting ? "Reading the course…" : "Suggest topics"}
					</Button>
				)}
			</div>

			{hints && (
				<div className="mt-4 rounded-[14px] bg-fork-soft p-4">
					{hints.fits ? (
						<>
							<p className="text-[12px] text-fork-muted">
								{hints.by === "model" ? "Picked by the model from the word matches, each with a quote from the course:" : "Matched on the course's words:"}
								{hints.model_error && " (the model failed; these are the word matches)"}
							</p>
							<ul className="mt-2 flex flex-col gap-1.5 text-[13px]">
								{hints.suggestions.map((s) => (
									<li key={s.topic_id} className="flex flex-wrap items-baseline gap-2">
										<Button size="sm" variant="ghost" disabled={have.has(s.topic_id)} onClick={() => add({ ...s, skill_id: s.skill_id }, s.level)}>
											{have.has(s.topic_id) ? "Added" : "Add"}
										</Button>
										<span className="font-semibold">{s.name}</span>
										<span className="text-fork-muted">{s.skill}</span>
										{s.quote ? <span className="text-[11px] italic text-fork-muted">“{s.quote}”</span> : s.matched && <span className="text-[11px] text-fork-muted">matched: {s.matched.join(", ")}</span>}
									</li>
								))}
							</ul>
						</>
					) : (
						<p className="text-[13px] font-medium text-[color:light-dark(#a4442f,#e07a63)]">{hints.note}</p>
					)}
				</div>
			)}

			{topics.length === 0 ? (
				<p className="mt-4 text-[13px] text-fork-muted">No topics: the course is unmapped.</p>
			) : (
				<ul className="mt-4 flex flex-col divide-y divide-fork-line text-[13px]">
					{topics.map((t, i) => (
						<li key={t.topic_id} className="flex flex-wrap items-center gap-3 py-2">
							<span className="min-w-0 flex-1">
								<span className="font-semibold">{t.name}</span> <span className="text-fork-muted">· {t.skill}</span>
								{!t.known && <Chip tone="alert">unknown topic</Chip>}
							</span>
							<Select aria-label="Level" value={t.level} onChange={(e) => setTopics(topics.map((x, j) => (j === i ? { ...x, level: Number(e.target.value) } : x)))} className="!w-auto">
								{LEVELS.map((l) => (
									<option key={l.value} value={l.value}>
										{l.label}
									</option>
								))}
							</Select>
							<Button size="sm" variant="ghost" onClick={() => setTopics(topics.filter((_, j) => j !== i))}>
								Remove
							</Button>
						</li>
					))}
				</ul>
			)}

			<div className="mt-4 flex flex-col gap-2">
				<Input placeholder="Add a topic: search by name or skill" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-md" />
				{found.length > 0 && (
					<ul className="flex flex-col gap-1 text-[13px]">
						{found.map((t) => (
							<li key={t.topic_id}>
								<button type="button" className="cursor-pointer rounded-[8px] px-2 py-1 text-left hover:bg-fork-soft" onClick={() => (add(t), setQ(""))}>
									<span className="font-semibold">{t.name}</span> <span className="text-fork-muted">· {t.skill}</span>
								</button>
							</li>
						))}
					</ul>
				)}
			</div>
			{onSave && (
				<div className="mt-4 flex justify-end">
					<Button disabled={busy} onClick={onSave}>
						Save topics
					</Button>
				</div>
			)}
		</Card>
	);
}

function PrerequisitesCard({
	catalogue,
	needs,
	setNeeds,
	unlocks,
	busy,
	onSave,
}: {
	catalogue: CourseListRow[];
	needs: string[];
	setNeeds: (n: string[]) => void;
	unlocks: { id: string; name: string }[];
	busy: boolean;
	onSave: (() => void) | null;
}) {
	const [pick, setPick] = useState("");
	const names = new Map(catalogue.map((c) => [c.id, c.name]));
	return (
		<Card>
			<h2 className="text-[17px] font-semibold tracking-[-0.02em]">Prerequisites</h2>
			<p className="mt-1 text-[12px] text-fork-muted">Courses to pass before this one. A loop (A needs B, B needs A) is refused.</p>
			<ul className="mt-3 flex flex-wrap gap-2">
				{needs.length === 0 && <li className="text-[13px] text-fork-muted">None.</li>}
				{needs.map((n) => (
					<li key={n}>
						<Chip>
							{n} {names.get(n) ? `· ${names.get(n)}` : ""}
							<button type="button" aria-label={`Remove ${n}`} className="cursor-pointer" onClick={() => setNeeds(needs.filter((x) => x !== n))}>
								<X size={11} />
							</button>
						</Chip>
					</li>
				))}
			</ul>
			<div className="mt-3 flex flex-wrap items-end gap-3">
				<Select value={pick} onChange={(e) => setPick(e.target.value)} className="max-w-md">
					<option value="">Add a prerequisite…</option>
					{catalogue
						.filter((c) => !needs.includes(c.id) && c.kind !== "slot")
						.map((c) => (
							<option key={c.id} value={c.id}>
								{c.id} · {c.name}
							</option>
						))}
				</Select>
				<Button size="sm" variant="secondary" disabled={!pick} onClick={() => (setNeeds([...needs, pick]), setPick(""))}>
					Add
				</Button>
				{onSave && (
					<Button disabled={busy} onClick={onSave} className="ml-auto">
						Save prerequisites
					</Button>
				)}
			</div>
			{unlocks.length > 0 && <p className="mt-3 text-[12px] text-fork-muted">It unlocks: {unlocks.map((u) => u.id).join(", ")}</p>}
		</Card>
	);
}
