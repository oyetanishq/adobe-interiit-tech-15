import { Link, useNavigate } from "react-router";
import { useAuthStore } from "@/store/auth";
import { KiboSymbol, KiboWordmark } from "@/components/brand";
import "@/styles/not-found.css";

/**
 * The 404 page: the app's FORK look at full window, with an island that has drifted away from the rest of the
 * map. It sits outside every layout (main.tsx's `*` route), so it draws its own mark and footer, and sends a
 * logged-out visitor to the welcome screen instead of the dashboard.
 */
export default function NotFound() {
	const user = useAuthStore((s) => s.user);
	const navigate = useNavigate();
	const home = user ? "/" : "/login";

	return (
		<div className="fork-app nf">
			<header className="nf-bar">
				<Link to={home} className="mark" aria-label="Kibo, home">
					<KiboSymbol className="mark-star" />
					<KiboWordmark className="logo" />
				</Link>
				<Link to={home} className="nf-home">
					{user ? "Back to Kibo" : "Sign in"} <span aria-hidden>→</span>
				</Link>
			</header>

			<main className="nf-main">
				<figure className="nf-art" aria-hidden>
					<img src="/fork/journey/software-systems.webp" alt="" decoding="async" fetchPriority="high" />
					<svg className="nf-route" viewBox="0 0 400 300" preserveAspectRatio="none">
						<path d="M12 252 C 78 242, 96 176, 156 178 S 238 238, 290 166 S 344 82, 392 70" vectorEffect="non-scaling-stroke" />
					</svg>
					<span className="nf-flag">
						<b>404</b>
						<small>off the map</small>
					</span>
					<figcaption>A quiet island with no way back.</figcaption>
				</figure>

				<section className="nf-copy">
					<p className="nf-eyebrow">
						<span className="dot" aria-hidden />
						Error 404 · Page not found
					</p>
					<h1>
						This page drifted
						<br />
						off the map.
					</h1>
					<p className="nf-lede">
						The link may be old, or the page has moved somewhere new. Nothing is lost — head back to solid ground and
						pick up where you left off.
					</p>
					<div className="nf-actions">
						<Link to={home} className="nf-btn">
							{user ? "Back to dashboard" : "Sign in"} <span className="arrow" aria-hidden>→</span>
						</Link>
						<button type="button" className="nf-btn secondary" onClick={() => navigate(-1)}>
							Go back
						</button>
					</div>
					{user?.role === "student" && (
						<p className="nf-hint">
							Looking for your plan? It lives in{" "}
							<Link to="/journey" className="nf-link">
								My Journey
							</Link>
							.
						</p>
					)}
				</section>
			</main>

			<footer className="nf-foot">
				<span>Kibo · Student guidance</span>
				<KiboSymbol className="nf-foot-mark" />
			</footer>
		</div>
	);
}
