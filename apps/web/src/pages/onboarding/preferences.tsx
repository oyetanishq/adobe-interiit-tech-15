import { useState } from "react";
import { Actions, CalmButton, CalmDialog, Choice, DialogueLine, Heading, Mascot, Why } from "@/components/calm";
import { domainFor, practiceOptions, preferenceOptions } from "@/lib/calm-catalog";
import type { PreferenceNotes } from "@/lib/learn";
import { Frame } from "./parts";
import type { ScreenProps } from "./types";

const AVOID = ["Long videos", "Dense textbooks", "Too much theory", "Repetitive exercises", "No examples", "Unstructured explanations", "Too many resources"];
const SUGGESTIONS = {
	learning: ["Examples before theory", "One resource at a time", "Short, focused sessions"],
	practice: ["Give me a hint first", "Let me try on my own", "Explain where I went wrong"],
};
const QUESTION = {
	learning: "What makes a new topic easier for you to get into?",
	practice: "When you get stuck on an exercise, what kind of help is useful?",
};

/** "Tell your buddy": a free-text note on how they like to learn or practise (template `preferenceNote`). */
function NoteDialog({ kind, open, notes, onClose, onSave }: { kind: "learning" | "practice"; open: boolean; notes: PreferenceNotes; onClose: () => void; onSave: (n: PreferenceNotes) => void }) {
	const [text, setText] = useState(notes[kind] ?? "");
	const [avoid, setAvoid] = useState<string[]>(notes.avoid ?? []);
	return (
		<CalmDialog open={open} onClose={onClose} title="Tell your buddy">
			<div className="cw-buddy-line">
				<Mascot pose="calm-attentive" />
				<p>
					<DialogueLine id={`onboarding:preference-note:${kind}`} text={QUESTION[kind]} />
				</p>
			</div>
			<form
				className="cw-form"
				onSubmit={(e) => {
					e.preventDefault();
					onSave({ ...notes, [kind]: text.trim(), ...(kind === "learning" ? { avoid } : {}) });
				}}
			>
				<label htmlFor="cw-note-text">Anything you prefer or want to avoid</label>
				<textarea id="cw-note-text" maxLength={320} rows={3} value={text} onChange={(e) => setText(e.target.value)} />
				<div className="cw-suggestion-row" data-onboarding-options="across">
					{SUGGESTIONS[kind].map((s) => (
						<CalmButton key={s} kind="secondary" arrow={false} onClick={() => setText(text ? `${text}${/[.!?]$/.test(text) ? "" : "."} ${s}.` : `${s}.`)}>
							{s}
						</CalmButton>
					))}
				</div>
				{kind === "learning" && (
					<details className="cw-why">
						<summary>Formats or habits to avoid</summary>
						<div className="cw-suggestion-row" data-onboarding-options="across">
							{AVOID.map((a) => (
								<label key={a} className="cw-check-label">
									<input type="checkbox" checked={avoid.includes(a)} onChange={() => setAvoid(avoid.includes(a) ? avoid.filter((x) => x !== a) : [...avoid, a])} />
									{a}
								</label>
							))}
						</div>
					</details>
				)}
				<CalmButton type="submit">Save my preference</CalmButton>
			</form>
		</CalmDialog>
	);
}

/** Learning formats or practice activities (template `preferences(data, ui, kind)`). */
function PreferenceScreen({ kind, state, go, back, patch }: ScreenProps & { kind: "learning" | "practice" }) {
	const learn = kind === "learning";
	const screen = learn ? "preferences" : "practice-setup";
	const next = learn ? "practice-setup" : "week-setup";
	const domain = domainFor(state.settings.goal_variant_id);
	const [picked, setPicked] = useState<string[]>(learn ? state.settings.learning_formats : state.settings.practice_types);
	const [all, setAll] = useState(false);
	const [noting, setNoting] = useState(false);
	const style = state.settings.practice_style;
	const notes = state.settings.preference_notes ?? {};
	const options = preferenceOptions(kind, domain);
	const limit = learn ? 6 : 9;
	const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
	const renderOption = (option: (typeof options)[number]) => (
		<Choice
			key={option.id}
			compact
			icon={option.icon}
			label={option.name}
			description={option.description}
			pressed={picked.includes(option.id)}
			onClick={() => toggle(option.id)}
		/>
	);
	const note = notes[kind];

	return (
		<Frame
			screen={screen}
			back={back}
			actions={
				<Actions>
					<CalmButton onClick={() => void go(next, learn ? { learning_formats: picked } : { practice_types: picked })}>Next</CalmButton>
					<CalmButton kind="text" onClick={() => void go(next)}>
						Do this later
					</CalmButton>
				</Actions>
			}
		>
			<ScreenHeading kind={kind} />
			<div className="cw-preference-bar">
				<span aria-live="polite" id="cw-choice-count">
					{picked.length} selected
				</span>
			</div>
			<div className="cw-toolkit" role="group" aria-label={learn ? "Learning formats" : "Practice activities"}>
				<div data-onboarding-options="across">{options.slice(0, limit).map(renderOption)}</div>
				{all && <div data-onboarding-options="across">{options.slice(limit).map(renderOption)}</div>}
			</div>
			<div className="cw-quick-links">
				{options.length > limit && (
					<CalmButton kind="text" onClick={() => setAll(!all)}>
						{all ? "Show fewer" : "More options"}
					</CalmButton>
				)}
				{!learn && (
					<CalmButton kind="text" onClick={() => setNoting(true)}>
						Tell your buddy
					</CalmButton>
				)}
			</div>
			{!learn && (
				<Why title="Hints, difficulty and session length">
					<div className="cw-settings-grid" data-onboarding-options="across">
						{practiceOptions.map(([id, label, values]) => (
							<label key={id}>
								{label}
								<select value={style[id] ?? ""} onChange={(e) => patch({ practice_style: { ...style, [id]: e.target.value } })}>
									<option value="">No preference</option>
									{values.map((v) => (
										<option key={v}>{v}</option>
									))}
								</select>
							</label>
						))}
					</div>
				</Why>
			)}
			{!learn && note && <p className="cw-muted">Your note: {note}</p>}
			<NoteDialog
				key={String(noting)}
				kind={kind}
				open={noting}
				notes={notes}
				onClose={() => setNoting(false)}
				onSave={(n) => {
					patch({ preference_notes: n });
					setNoting(false);
				}}
			/>
		</Frame>
	);
}

function ScreenHeading({ kind }: { kind: "learning" | "practice" }) {
	return kind === "learning" ? (
		<Heading id="preferences" title="What do you like learning with?" intro="Pick a few formats you’d like to try. We’ll use them when choosing your first resources." />
	) : (
		<Heading id="practice-setup" title="How do you like to practise?" intro="Build a small practice toolkit for your direction. You can change it as you go." />
	);
}


export function Preferences(props: ScreenProps) {
	return <PreferenceScreen {...props} kind="learning" />;
}

export function PracticeSetup(props: ScreenProps) {
	return <PreferenceScreen {...props} kind="practice" />;
}
