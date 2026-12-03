import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "path";

// The call page is cross-origin isolated, so in-browser speech to text can use several CPU threads (shared memory).
// Only that page's document gets the headers (the rest of the app may load other sites' images); everything it
// loads (scripts, the worker, the model files) gets them too, which changes nothing for other pages. The nginx
// configs do the same in the built image.
const CALL_PAGE = /^\/study-circles\/\d+\/call\/\d+/;
function crossOriginIsolation(): Plugin {
	return {
		name: "call-page-isolation",
		configureServer(server) {
			server.middlewares.use((req, res, next) => {
				if (req.headers["sec-fetch-dest"] !== "document" || CALL_PAGE.test(req.url ?? "")) {
					res.setHeader("Cross-Origin-Opener-Policy", "same-origin");
					res.setHeader("Cross-Origin-Embedder-Policy", "credentialless");
				}
				next();
			});
		},
	};
}

// https://vite.dev/config/
export default defineConfig({
	plugins: [react(), tailwindcss(), crossOriginIsolation()],
	// The repo-root .env is the only env file; Vite exposes only its VITE_* variables to the browser
	envDir: resolve(__dirname, "../.."),
	// Fail if :5173 is taken instead of moving to another port, which the API's CORS allowlist would reject
	server: { strictPort: true },
	// The dark theme writes colours as light-dark(light, dark), resolved by the browser where each colour is used.
	// Older targets make the CSS minifier rewrite them into variables that resolve once at :root, which would
	// darken the areas that stay light (the journey map, onboarding). These browsers (2024 on) support it natively.
	build: { cssTarget: ["chrome123", "edge123", "firefox120", "safari17.5"] },
	// The speech worker (pages/call/speech.worker.ts) imports transformers.js as a module
	worker: { format: "es" },
	// Pre-bundled when the dev server starts: found later (when a call opens), Vite would reload the page mid-call
	optimizeDeps: { include: ["@huggingface/transformers", "livekit-client", "@livekit/components-react"] },
	resolve: {
		alias: {
			"@": resolve(__dirname, "src"),
		},
	},
});
