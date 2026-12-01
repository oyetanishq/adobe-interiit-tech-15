import { Monitor, Moon, Sun } from "lucide-react";
import { nextTheme, setTheme, useTheme, type ThemeChoice } from "@/lib/theme";

const LABEL: Record<ThemeChoice, string> = { system: "System theme", light: "Light theme", dark: "Dark theme" };
const ICON = { system: Monitor, light: Sun, dark: Moon };

/** One button that steps through system, light and dark (lib/theme.ts); its icon shows the current choice */
export default function ThemeButton({ className = "" }: { className?: string }) {
	const theme = useTheme();
	const next = nextTheme(theme);
	const Icon = ICON[theme];
	return (
		<button
			type="button"
			className={`theme-button ${className}`}
			onClick={() => setTheme(next)}
			aria-label={`${LABEL[theme]}. Switch to ${LABEL[next].toLowerCase()}`}
			title={`${LABEL[theme]} · click for ${LABEL[next].toLowerCase()}`}
		>
			<Icon size={16} aria-hidden />
		</button>
	);
}
