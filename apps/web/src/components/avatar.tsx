/**
 * A user's round avatar (the template's `.avatar`): their profile photo, or their initials without one or if
 * the photo can't load. Used by the sidebar's user row and Profile.
 */
import { useState } from "react";
import { avatarUrl, type User } from "@/lib/api";

function initials(name: string): string {
	const parts = name.trim().split(/\s+/);
	return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export default function Avatar({ user, className = "avatar" }: { user: Pick<User, "id" | "name" | "avatar">; className?: string }) {
	const src = avatarUrl(user);
	// keyed by the photo, so a failed photo doesn't hide the next one
	return <span className={className}>{src ? <Photo key={src} src={src} name={user.name} /> : initials(user.name)}</span>;
}

function Photo({ src, name }: { src: string; name: string }) {
	const [failed, setFailed] = useState(false);
	return failed ? <>{initials(name)}</> : <img src={src} alt="" decoding="async" onError={() => setFailed(true)} />;
}
