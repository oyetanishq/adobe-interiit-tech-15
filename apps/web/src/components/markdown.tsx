import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import "katex/dist/katex.min.css";

/**
 * Markdown from the question bank or the buddy (styled by `.md` in global.css), with maths: `$…$` inline and
 * `$$…$$` on its own line, rendered by KaTeX. Models often write `\(…\)` and `\[…\]` instead, so those are
 * turned into dollars first (never inside code).
 */
export function Markdown({ children, className = "" }: { children: string; className?: string }) {
	return (
		<div className={`md text-[13px] leading-relaxed ${className}`}>
			<ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}>
				{withDollarMath(children)}
			</ReactMarkdown>
		</div>
	);
}

/** One line of markdown inside other text (an answer option): code, bold, italics and maths, no paragraph or block. */
export function InlineMarkdown({ children }: { children: string }) {
	return (
		<span className="md-inline">
			<ReactMarkdown
				remarkPlugins={[remarkGfm, remarkMath]}
				rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}
				disallowedElements={["h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "hr", "table"]}
				unwrapDisallowed
				components={{ p: ({ children: c }) => <>{c}</> }}
			>
				{withDollarMath(children)}
			</ReactMarkdown>
		</span>
	);
}

/** `\[…\]` → `$$…$$` and `\(…\)` → `$…$`, outside fenced and inline code. */
function withDollarMath(text: string): string {
	// split keeps the code parts (odd indexes) untouched
	return text
		.split(/(```[\s\S]*?```|`[^`\n]*`)/g)
		.map((part, i) =>
			i % 2
				? part
				: part
						.replace(/\\\[([\s\S]+?)\\\]/g, (_, m: string) => `\n$$\n${m.trim()}\n$$\n`)
						.replace(/\\\(([\s\S]+?)\\\)/g, (_, m: string) => `$${m.trim()}$`),
		)
		.join("");
}
