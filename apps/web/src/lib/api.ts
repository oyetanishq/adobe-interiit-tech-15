const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8080";

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

interface RequestOptions {
	method?: HttpMethod;
	body?: unknown;
}

export class ApiError extends Error {
	public status: number;

	constructor(status: number, message: string) {
		super(message);
		this.status = status;
		this.name = "ApiError";
	}
}

// Called on every 401, so the auth store can drop a session the server no longer accepts
let onUnauthorized = () => {};
export function setUnauthorizedHandler(handler: () => void) {
	onUnauthorized = handler;
}

// FastAPI errors are {"detail": "..."}, or {"detail": [{"loc": [...], "msg": "..."}]} for invalid input
function errorMessage(body: unknown, fallback: string): string {
	const detail = (body as { detail?: unknown } | null)?.detail;
	if (typeof detail === "string") return detail;
	if (Array.isArray(detail) && detail.length > 0) {
		const { loc, msg } = detail[0] as { loc?: unknown[]; msg?: string };
		const field = loc?.at(-1);
		if (msg) return typeof field === "string" ? `${field}: ${msg}` : msg;
	}
	return fallback;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
	const { method = "GET", body } = options;

	let res: Response;
	try {
		res = await fetch(`${BASE_URL}${path}`, {
			method,
			credentials: "include", // send the HttpOnly session cookie
			...(body !== undefined ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
		});
	} catch {
		throw new ApiError(0, "Can't reach the server. Is the API running?");
	}

	if (!res.ok) {
		if (res.status === 401) onUnauthorized();
		const data: unknown = await res.json().catch(() => null);
		throw new ApiError(res.status, errorMessage(data, `Request failed (${res.status})`));
	}

	if (res.status === 204) return undefined as T;
	return res.json() as Promise<T>;
}

// ── Types ────────────────────────────────────────────────────────────────────

export type Role = "admin" | "student";

export interface User {
	id: number;
	email: string;
	name: string;
	role: Role;
}

export interface Student {
	id: number;
	name: string;
	email: string;
}

/** One place the user is logged in. */
export interface Session {
	id: string;
	created_at: string; // ISO date
	user_agent: string;
	ip: string;
	current: boolean; // the session making the request (this browser)
}

/** Admin registration, and an admin creating a student. */
export interface NewAccount {
	name: string;
	email: string;
	password: string;
}

// ── Auth ─────────────────────────────────────────────────────────────────────

export const authApi = {
	me: () => request<User>("/api/auth/me"),

	login: (email: string, password: string) => request<User>("/api/auth/login", { method: "POST", body: { email, password } }),

	/** Creates an admin account and logs it in. */
	register: (account: NewAccount) => request<User>("/api/auth/register", { method: "POST", body: account }),

	logout: () => request<void>("/api/auth/logout", { method: "POST" }),
};

// ── Sessions (your own) ──────────────────────────────────────────────────────

export const sessionsApi = {
	list: () => request<Session[]>("/api/auth/sessions"),

	logOut: (id: string) => request<void>(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),

	/** Logs out every session except this one. */
	logOutOthers: () => request<void>("/api/auth/sessions", { method: "DELETE" }),
};

// ── Admin ────────────────────────────────────────────────────────────────────

export const adminApi = {
	listStudents: () => request<Student[]>("/api/admin/students"),

	createStudent: (account: NewAccount) => request<Student>("/api/admin/students", { method: "POST", body: account }),

	deleteStudent: (id: number) => request<void>(`/api/admin/students/${id}`, { method: "DELETE" }),
};
