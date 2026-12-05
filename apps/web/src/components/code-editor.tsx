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
	"&": { backgroundColor: "light-dark(#ffffff, #161616)", color: "light-dark(#202123, #d7d8db)", fontSize: "13px", height: "100%" },
	".cm-scroller": { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace', lineHeight: "1.6" },
	".cm-content": { caretColor: "light-dark(#333641, #bfc3d1)", padding: "10px 0" },
	".cm-gutters": { backgroundColor: "light-dark(#f7f7f8, #1b1b1c)", color: "light-dark(#9a9ca3, #63656b)", border: "none", borderRight: "1px solid light-dark(#e3e3e6, #29292b)" },
	".cm-activeLine": { backgroundColor: "light-dark(#f4f6fb, #1b1c1f)" },
	".cm-activeLineGutter": { backgroundColor: "light-dark(#e8ecf5, #212329)", color: "light-dark(#333641, #bfc3d1)" },
	"&.cm-focused": { outline: "none" },
	"&.cm-focused .cm-cursor": { borderLeftColor: "light-dark(#333641, #bfc3d1)", borderLeftWidth: "2px" },
	".cm-selectionBackground, &.cm-focused .cm-selectionBackground, ::selection": { backgroundColor: "light-dark(rgb(90 99 172 / 0.2), #848fdc33)" },
	".cm-matchingBracket": { backgroundColor: "light-dark(rgb(90 99 172 / 0.22), #848fdc38)", outline: "none" },
});

const highlight = HighlightStyle.define([
	{ tag: [tags.keyword, tags.controlKeyword, tags.modifier], color: "light-dark(#465d96, #85a0de)", fontWeight: "650" },
	{ tag: [tags.typeName, tags.standard(tags.typeName)], color: "light-dark(#2f6b4b, #76b390)", fontWeight: "650" },
	{ tag: [tags.string, tags.character], color: "light-dark(#9a5b13, #c68444)" },
	{ tag: [tags.number, tags.bool], color: "light-dark(#a4442f, #e07a63)" },
	{ tag: [tags.comment, tags.lineComment, tags.blockComment], color: "light-dark(#7d8088, #7d8088)", fontStyle: "italic" },
	{ tag: [tags.processingInstruction, tags.meta], color: "light-dark(#6d4fa1, #aa8ce4)" },
	{ tag: [tags.function(tags.variableName)], color: "light-dark(#202123, #d7d8db)", fontWeight: "650" },
]);

/** The SQL case room's look (pages/case-room): lamp-lit ink on charcoal, the template's mono and colours. */
const caseTheme = EditorView.theme(
	{
		"&": { backgroundColor: "#0f0e0d", color: "#e9e1d2", fontSize: "15px", height: "100%" },
		".cm-scroller": { fontFamily: '"IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace', lineHeight: "1.6" },
		".cm-content": { caretColor: "#f0c27b", padding: "12px 0" },
		".cm-gutters": { backgroundColor: "#12100e", color: "#5f574c", border: "none", borderRight: "1px solid #2a241d" },
		".cm-activeLine": { backgroundColor: "#171411" },
		".cm-activeLineGutter": { backgroundColor: "#1d1915", color: "#ab9f8c" },
		"&.cm-focused": { outline: "none", boxShadow: "inset 0 0 0 1px #d9a25a" },
		"&.cm-focused .cm-cursor": { borderLeftColor: "#f0c27b", borderLeftWidth: "2px" },
		".cm-selectionBackground, &.cm-focused .cm-selectionBackground, ::selection": { backgroundColor: "rgba(217, 162, 90, 0.3)" },
		".cm-matchingBracket": { backgroundColor: "rgba(217, 162, 90, 0.25)", outline: "none" },
		".cm-placeholder": { color: "#6d6356" },
		".cm-tooltip": { backgroundColor: "#1c1915", border: "1px solid #3a3128", color: "#efe7d7" },
		".cm-tooltip-autocomplete ul li[aria-selected]": { backgroundColor: "#3b2a1d", color: "#f0c27b" },
	},
	{ dark: true },
);

const caseHighlight = HighlightStyle.define([
	{ tag: [tags.keyword, tags.controlKeyword, tags.modifier, tags.operatorKeyword], color: "#f0c27b", fontWeight: "500" },
	{ tag: [tags.typeName, tags.standard(tags.typeName)], color: "#c9b6f0" },
	{ tag: [tags.string, tags.character], color: "#9ed1c8" },
	{ tag: [tags.number, tags.bool, tags.null], color: "#e7a08f" },
	{ tag: [tags.comment, tags.lineComment, tags.blockComment], color: "#7d7262", fontStyle: "italic" },
	{ tag: [tags.function(tags.variableName), tags.standard(tags.name)], color: "#c9b6f0" },
]);

export type EditorLanguage = "cpp" | "python" | "sql";

const LANGUAGES = { cpp, python, sql };

/** A code editor (C++, Python or SQL). Uncontrolled: `value` seeds it once per `docKey`; edits come back
 * through `onChange`. `compact` grows with the code instead of filling its box (notebook cells). `readOnly` shows
 * the code without letting it change (a timed problem whose time is up). `look="case"` is the SQL case room's. */
export default function CodeEditor({
	docKey,
	value,
	onChange,
	onRun,
	language = "cpp",
	compact = false,
	readOnly = false,
	look = "fork",
}: {
	docKey: string;
	value: string;
	onChange(code: string): void;
	onRun?: () => void;
	language?: EditorLanguage;
	compact?: boolean;
	readOnly?: boolean;
	look?: "fork" | "case";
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
					look === "case" ? caseTheme : theme,
					syntaxHighlighting(look === "case" ? caseHighlight : highlight),
					EditorState.tabSize.of(4),
					EditorState.readOnly.of(readOnly),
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
	}, [docKey, language, readOnly, look]);

	return <div ref={host} className={compact ? "min-h-[4.5rem] overflow-hidden" : "h-full min-h-[16rem] overflow-hidden"} />;
}
