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
	resolve: {
		alias: {
			"@": resolve(__dirname, "src"),
		},
	},
});
