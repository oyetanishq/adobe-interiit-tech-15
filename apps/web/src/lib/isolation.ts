/**
 * In-browser speech (captions, the interviewer's voice) runs on several CPU threads only in a cross-origin isolated
 * page, which the server makes the pages that need it (vite.config.ts, the nginx configs). Arriving there by an
 * in-app link keeps the document of the page before, which isn't, so load the page fresh, once. If it still isn't (a
 * server without the headers), carry on with one thread.
 */
import { useEffect } from "react";

const KEY = "kibo.isolation";
let reloading = false;

export function useIsolatedDocument() {
	useEffect(() => {
		if (self.crossOriginIsolated) return void sessionStorage.removeItem(KEY);
		if (reloading) return;
		if (sessionStorage.getItem(KEY) === location.pathname) return void sessionStorage.removeItem(KEY);
		sessionStorage.setItem(KEY, location.pathname);
		reloading = true;
		location.reload();
	}, []);
}
