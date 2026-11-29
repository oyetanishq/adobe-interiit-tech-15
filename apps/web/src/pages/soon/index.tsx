/**
 * Interview Studio and Study Circles, "coming soon" for now (docs/fork-redesign, Phase 6): a hero like the
 * template's studio header with a "Coming soon" chip, and what each will have, in the template's room cards
 * (interview-studio.js rooms, study-circles.js meeting room), shown but not clickable. Styled by styles/soon.css.
 */
import { CalmObject } from "@/components/calm";

type Card = [icon: string, title: string, text: string, note?: string];

function Soon({ kicker, title, lede, heading, cards }: { kicker: string; title: string; lede: string; heading: string; cards: Card[] }) {
	return (
		<div className="fork-container">
			<div className="fork-page soon">
				<header className="soon-hero">
					<p className="soon-kicker">{kicker}</p>
					<h1 className="h1">{title}</h1>
					<p className="soon-lede">{lede}</p>
					<span className="soon-chip">Coming soon</span>
				</header>
				<section className="soon-section" aria-labelledby="soon-what">
					<h2 id="soon-what">{heading}</h2>
					<div className="room-card-grid">
						{cards.map(([icon, name, text, note]) => (
							<article key={name} className="room-card is-soon">
								<span className="room-card-art">
									<CalmObject name={icon} />
								</span>
								<strong>{name}</strong>
								<span>{text}</span>
								{note && <small>{note}</small>}
								<span className="soon-card-chip">Soon</span>
							</article>
						))}
					</div>
				</section>
			</div>
		</div>
	);
}

export function InterviewStudio() {
	return (
		<Soon
			kicker="Interview practice"
			title="Interview Studio"
			lede="Practise for interviews on the skills in your roadmap, then answer on your own and see where to improve."
			heading="Three rooms"
			cards={[
				["notebook", "Practice Room", "Try a few questions with hints and explanations.", "5–10 min · Guided"],
				["chat", "Interview Room", "Answer independently and review your feedback.", "10–20 min · Independent"],
				["hourglass", "Simulation Room", "Practise under a placement-style time limit.", "20 min · Timed"],
			]}
		/>
	);
}

export function StudyCircles() {
	return (
		<Soon
			kicker="People make progress easier"
			title="A small circle makes a big difference."
			lede="Study with a few students working through similar questions, not an endless social feed."
			heading="What a circle will have"
			cards={[
				["puzzle", "Skill Exchange", "Find someone who can help, or share what you know."],
				["calendar", "Study Together", "Plan a study session and see what’s coming up."],
				["book", "Circle Library", "Share notes, practice sheets and useful links."],
				["clipboard", "Shared Commitments", "Choose one goal and offer each other help."],
				["chat", "Doubt Board", "Ask a question and work through it together."],
				["lantern", "Weekly Reflection", "Review what worked and what you’ll try next."],
			]}
		/>
	);
}
