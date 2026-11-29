import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Markdown from the question bank or the buddy (styled by `.md` in global.css). */
export function Markdown({ children, className = "" }: { children: string; className?: string }) {
	return (
		<div className={`md text-[13px] leading-relaxed ${className}`}>
			<ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown>
		</div>
	);
}
