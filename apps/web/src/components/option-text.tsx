/**
 * An answer option's text, readable when it holds code. Two shapes come from the question bank:
 * - text with markdown (`inline code`, **bold**, maths as \(…\) or $…$): rendered inline, maths by KaTeX;
 * - a code fragment followed by its rationale with no backticks ("pipe = make_pipeline(...); s = f(pipe). This fits
 *   ..."): the code goes on its own lines, one statement per line, with the rationale under it.
 */
import { InlineMarkdown } from "@/components/markdown";

const CODE_THEN_WHY = /^(.*[)\]}])\.\s+([A-Z][^]*)$/;

// markdown worth rendering: code, bold or italics, maths
const MARKUP = /`|\*\*|(?<![\w*])\*\S|\\\(|\\\[|\$[^$\s][^$]*\$/;

export function OptionText({ text, className }: { text: string; className?: string }) {
	const m = !text.includes("`") && text.match(CODE_THEN_WHY);
	// code: a call like f(…) and an assignment or a statement separator, before the rationale
	if (m && /\w\(/.test(m[1]) && /[=;]/.test(m[1])) {
		return (
			<span className={`option-text has-code${className ? ` ${className}` : ""}`}>
				<code className="option-code">{m[1].split(/;\s+/).join("\n")}</code>
				<span className="option-why">{m[2]}</span>
			</span>
		);
	}
	return <span className={`option-text${className ? ` ${className}` : ""}`}>{MARKUP.test(text) ? <InlineMarkdown>{text}</InlineMarkdown> : text}</span>;
}
