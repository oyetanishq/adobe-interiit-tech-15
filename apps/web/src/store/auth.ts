import { create } from "zustand";
import { authApi, profileApi, setUnauthorizedHandler, type NewAccount, type Role, type User } from "@/lib/api";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthState {
	status: AuthStatus;
	user: User | null;
	fetchUser: () => Promise<void>;
	login: (email: string, password: string) => Promise<void>;
	register: (account: NewAccount) => Promise<void>;
	logout: () => Promise<void>;
	markOnboarded: () => void;
	/** Save the companion character, then show it everywhere at once. */
	setBuddy: (buddy: string) => Promise<void>;
	/** A new profile photo version (or null once removed), so every avatar shows it at once. */
	setAvatar: (avatar: number | null) => void;
}

/**
 * Who is logged in. The session itself is an HttpOnly cookie the browser sends on every request;
 * nothing about it is stored here or in localStorage.
 */
export const useAuthStore = create<AuthState>((set) => ({
	status: "loading",
	user: null,

	// Runs once per page load: is the session cookie still valid?
	fetchUser: async () => {
		try {
			const user = await authApi.me();
			set({ status: "authenticated", user });
		} catch {
			// 401, or the API is unreachable: either way, show the login page
			set({ status: "unauthenticated", user: null });
		}
	},

	// Errors (wrong password, email taken, ...) are thrown to the form that called these
	login: async (email, password) => {
		const user = await authApi.login(email, password);
		set({ status: "authenticated", user });
	},

	register: async (account) => {
		const user = await authApi.register(account);
		set({ status: "authenticated", user });
	},

	markOnboarded: () => set((s) => ({ user: s.user ? { ...s.user, onboarded: true } : null })),

	setBuddy: async (buddy) => {
		await profileApi.setBuddy(buddy);
		set((s) => ({ user: s.user ? { ...s.user, buddy } : null }));
	},

	setAvatar: (avatar) => set((s) => ({ user: s.user ? { ...s.user, avatar } : null })),

	logout: async () => {
		await authApi.logout().catch(() => {}); // log out locally even if the server can't be reached
		set({ status: "unauthenticated", user: null });
	},
}));

// Any 401 means the server dropped our session (logged out elsewhere, student deleted, Redis restarted)
setUnauthorizedHandler(() => useAuthStore.setState({ status: "unauthenticated", user: null }));

/** The page each role lands on. */
export function homeFor(role: Role): string {
	return role === "admin" ? "/admin" : "/";
}
