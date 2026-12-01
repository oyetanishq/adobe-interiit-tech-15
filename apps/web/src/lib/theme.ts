/**
 * Light, dark or system theme. The choice is remembered in this browser; "system" follows the computer's setting
 * and changes with it. The resolved theme is set as data-theme on <html>, which turns `color-scheme` to light or
 * dark, so every `light-dark(light, dark)` colour in the CSS picks its side. index.html applies the same choice
 * before the first paint, so a dark page never flashes white.
 */
import { useEffect, useSyncExternalStore } from "react";

export type ThemeChoice = "light" | "dark" | "system";
export const THEME_KEY = "lb_theme";
const ORDER: ThemeChoice[] = ["system", "light", "dark"];
const media = () => window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();

function stored(): ThemeChoice {
	try {
		const value = localStorage.getItem(THEME_KEY);
		return value === "light" || value === "dark" ? value : "system";
	} catch {
		return "system"; // storage blocked: follow the computer
	}
}

let choice: ThemeChoice = typeof window === "undefined" ? "system" : stored();

export const resolveTheme = (value: ThemeChoice): "light" | "dark" => (value === "system" ? (media().matches ? "dark" : "light") : value);

function apply() {
	document.documentElement.dataset.theme = resolveTheme(choice);
}

export function setTheme(next: ThemeChoice) {
	choice = next;
	try {
		if (next === "system") localStorage.removeItem(THEME_KEY);
		else localStorage.setItem(THEME_KEY, next);
	} catch {
		// storage blocked: the choice lasts until the page reloads
	}
	apply();
	for (const listener of listeners) listener();
}

/** System, then light, then dark, then back to system */
export const nextTheme = (value: ThemeChoice): ThemeChoice => ORDER[(ORDER.indexOf(value) + 1) % ORDER.length];

/** The current choice, kept in step with the computer's setting while on "system" */
export function useTheme(): ThemeChoice {
	const value = useSyncExternalStore(
		(listener) => {
			listeners.add(listener);
			return () => listeners.delete(listener);
		},
		() => choice,
	);
	useEffect(() => {
		if (value !== "system") return;
		const query = media();
		query.addEventListener("change", apply);
		return () => query.removeEventListener("change", apply);
	}, [value]);
	return value;
}
