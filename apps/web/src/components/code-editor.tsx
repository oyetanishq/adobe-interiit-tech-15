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

/** Ink on paper, in the map's colours. */
const theme = EditorView.theme({
	"&": { backgroundColor: "var(--color-map-paper)", color: "var(--color-map-ink)", fontSize: "13px", height: "100%" },
	".cm-scroller": { fontFamily: "var(--font-map-mono)", lineHeight: "1.55" },
	".cm-content": { caretColor: "var(--color-map-route)", padding: "8px 0" },
	".cm-gutters": { backgroundColor: "rgb(38 51 47 / 0.05)", color: "var(--color-map-muted)", border: "none", borderRight: "2px dashed rgb(38 51 47 / 0.25)" },
	".cm-activeLine": { backgroundColor: "rgb(197 65 47 / 0.06)" },
	".cm-activeLineGutter": { backgroundColor: "rgb(197 65 47 / 0.12)", color: "var(--color-map-route)" },
	"&.cm-focused": { outline: "none" },
	"&.cm-focused .cm-cursor": { borderLeftColor: "var(--color-map-route)", borderLeftWidth: "2px" },
	".cm-selectionBackground, &.cm-focused .cm-selectionBackground, ::selection": { backgroundColor: "rgb(111 168 160 / 0.35)" },
	".cm-matchingBracket": { backgroundColor: "rgb(232 112 63 / 0.25)", outline: "none" },
});

const highlight = HighlightStyle.define([
	{ tag: [tags.keyword, tags.controlKeyword, tags.modifier], color: "#c5412f", fontWeight: "700" },
	{ tag: [tags.typeName, tags.standard(tags.typeName)], color: "#2c7a70", fontWeight: "700" },
	{ tag: [tags.string, tags.character], color: "#8a5a17" },
	{ tag: [tags.number, tags.bool], color: "#b4531f" },
	{ tag: [tags.comment, tags.lineComment, tags.blockComment], color: "#5d6b65", fontStyle: "italic" },
	{ tag: [tags.processingInstruction, tags.meta], color: "#6d4fa1" },
	{ tag: [tags.function(tags.variableName)], color: "#26332f", fontWeight: "700" },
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
