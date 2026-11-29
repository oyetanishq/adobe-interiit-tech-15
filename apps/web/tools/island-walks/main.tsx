import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { IslandWalks } from "./page";

createRoot(document.getElementById("root")!).render(
	<StrictMode>
		<IslandWalks />
	</StrictMode>,
);
