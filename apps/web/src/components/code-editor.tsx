import { useEffect, useRef } from "react";
import { cpp } from "@codemirror/lang-cpp";
import { python } from "@codemirror/lang-python";
import { sql } from "@codemirror/lang-sql";
import { indentWithTab } from "@codemirror/commands";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { basicSetup } from "codemirror";

/** The FORK look: white paper, the app's ink and greys, the system's monospace, and a quiet blue for focus. */
const theme = EditorView.theme({
	"&": { backgroundColor: "#ffffff", color: "#202123", fontSize: "13px", height: "100%" },
	".cm-scroller": { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace', lineHeight: "1.6" },
	".cm-content": { caretColor: "#333641", padding: "10px 0" },
	".cm-gutters": { backgroundColor: "#f7f7f8", color: "#9a9ca3", border: "none", borderRight: "1px solid #e3e3e6" },
	".cm-activeLine": { backgroundColor: "#f4f6fb" },
	".cm-activeLineGutter": { backgroundColor: "#e8ecf5", color: "#333641" },
	"&.cm-focused": { outline: "none" },
	"&.cm-focused .cm-cursor": { borderLeftColor: "#333641", borderLeftWidth: "2px" },
	".cm-selectionBackground, &.cm-focused .cm-selectionBackground, ::selection": { backgroundColor: "rgb(90 99 172 / 0.2)" },
	".cm-matchingBracket": { backgroundColor: "rgb(90 99 172 / 0.22)", outline: "none" },
});

const highlight = HighlightStyle.define([
	{ tag: [tags.keyword, tags.controlKeyword, tags.modifier], color: "#465d96", fontWeight: "650" },
	{ tag: [tags.typeName, tags.standard(tags.typeName)], color: "#2f6b4b", fontWeight: "650" },
	{ tag: [tags.string, tags.character], color: "#9a5b13" },
	{ tag: [tags.number, tags.bool], color: "#a4442f" },
	{ tag: [tags.comment, tags.lineComment, tags.blockComment], color: "#7d8088", fontStyle: "italic" },
	{ tag: [tags.processingInstruction, tags.meta], color: "#6d4fa1" },
	{ tag: [tags.function(tags.variableName)], color: "#202123", fontWeight: "650" },
]);

export type EditorLanguage = "cpp" | "python" | "sql";

const LANGUAGES = { cpp, python, sql };

/** A code editor (C++, Python or SQL). Uncontrolled: `value` seeds it once per `docKey`; edits come back
 * through `onChange`. `compact` grows with the code instead of filling its box (notebook cells). */
export default function CodeEditor({
	docKey,
	value,
	onChange,
	onRun,
	language = "cpp",
	compact = false,
}: {
	docKey: string;
	value: string;
	onChange(code: string): void;
	onRun?: () => void;
	language?: EditorLanguage;
	compact?: boolean;
}) {
	const host = useRef<HTMLDivElement>(null);
	const latest = useRef({ onChange, onRun });
	useEffect(() => {
		latest.current = { onChange, onRun };
	});

	useEffect(() => {
		if (!host.current) return;
		const view = new EditorView({
			parent: host.current,
			state: EditorState.create({
				doc: value,
				extensions: [
					basicSetup,
					LANGUAGES[language](),
					theme,
					syntaxHighlighting(highlight),
					EditorState.tabSize.of(4),
					keymap.of([
						indentWithTab,
						{
							key: "Mod-Enter",
							run: () => {
								latest.current.onRun?.();
								return true;
							},
						},
					]),
					EditorView.updateListener.of((u) => {
						if (u.docChanged) latest.current.onChange(u.state.doc.toString());
					}),
				],
			}),
		});
		return () => view.destroy();
		// eslint-disable-next-line react-hooks/exhaustive-deps -- seeded once per document
	}, [docKey, language]);

	return <div ref={host} className={compact ? "min-h-[4.5rem] overflow-hidden" : "h-full min-h-[16rem] overflow-hidden"} />;
}
