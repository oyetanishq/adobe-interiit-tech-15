/**
 * My Buddy: the template's `my-buddy` screen (template/fork-react/my-buddy.js, react/feature-views.jsx
 * BuddyView) on our live chat. The buddy on its stage with a speech line and the conversation; past
 * conversations sit under the buddy, and opening one continues it. Styled by styles/buddy.css.
 */
import { HistoryList, Mascot, Room } from "@/components/buddy/chat";
import { useBuddyMood } from "@/components/buddy/mood";
import { pageFor, useBuddyChat } from "@/components/buddy/use-chat";
import type { Pose } from "@/lib/buddy";
import { useAuthStore } from "@/store/auth";

export default function MyBuddy() {
	const user = useAuthStore((s) => s.user);
	const chat = useBuddyChat();
	const { prompts } = pageFor("");
	const name = user?.name.split(" ")[0] ?? "";
	// At rest the stage follows the conversation, as the template's poses do; ./mood adds listening, thinking, explaining and reactions
	const [base, rest]: [Pose, string] = chat.items.some((i) => i.proposals.length) ? ["planning", "Let’s make room for what matters."] : ["welcoming", "Ready when you are."];
	const { pose, line, poke } = useBuddyMood(chat, base, rest);

	return (
		<section className="buddy-page" id="buddy-page" aria-labelledby="buddy-heading">
			<header className="buddy-heading">
				<div>
					<h1 id="buddy-heading" tabIndex={-1}>
						My Buddy
					</h1>
				</div>
			</header>
			<div className="buddy-layout">
				<aside className="buddy-side">
					<figure className="buddy-stage">
						<figcaption className="buddy-speech" key={line} aria-live="polite">
							{line}
						</figcaption>
						<Mascot pose={pose} live onPoke={poke} className="buddy-character" dressed />
						<span className="buddy-ground" aria-hidden />
					</figure>
					<section aria-labelledby="buddy-history-title">
						<h2 id="buddy-history-title" className="buddy-history-title">
							Conversations
						</h2>
						<HistoryList chat={chat} onDone={() => undefined} />
					</section>
				</aside>
				<Room chat={chat} prompts={prompts} pose={pose} name={name} />
			</div>
		</section>
	);
}
