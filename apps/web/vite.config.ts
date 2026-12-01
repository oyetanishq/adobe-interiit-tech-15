import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "path";

// https://vite.dev/config/
export default defineConfig({
	plugins: [react(), tailwindcss()],
	// The repo-root .env is the only env file; Vite exposes only its VITE_* variables to the browser
	envDir: resolve(__dirname, "../.."),
	// Fail if :5173 is taken instead of moving to another port, which the API's CORS allowlist would reject
	server: { strictPort: true },
	// The dark theme writes colours as light-dark(light, dark), resolved by the browser where each colour is used.
	// Older targets make the CSS minifier rewrite them into variables that resolve once at :root, which would
	// darken the areas that stay light (the journey map, onboarding). These browsers (2024 on) support it natively.
	build: { cssTarget: ["chrome123", "edge123", "firefox120", "safari17.5"] },
	resolve: {
		alias: {
			"@": resolve(__dirname, "src"),
		},
	},
});
