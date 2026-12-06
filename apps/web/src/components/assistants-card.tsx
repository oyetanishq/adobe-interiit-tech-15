/**
 * "Connected assistants" on the Profile (docs/mcp/README.md): the AI assistants the student connected to Kibo's MCP
 * server, each with its own token (api/routes/mcp_tokens.py). Connect one (a name, and whether it may suggest
 * changes), see the client config with the token once, and revoke (which deletes the token). Uses the FORK page classes like the Account and
 * "Where you're logged in" cards beside it; its own rules are in styles/profile.css.
 */
import { useCallback, useEffect, useState } from "react";
import { CalmButton, CalmDialog } from "@/components/calm";
import { MCP_IS_LOCAL, MCP_URL, mcpApi, type McpToken } from "@/lib/knows";
import { fmtDate } from "@/lib/learn";

const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);
const MAX_LIVE = 10; // api/routes/mcp_tokens.py

/** The config an MCP client takes, with the student's token in it */
const clientConfig = (token: string) => JSON.stringify({ mcpServers: { kibo: { url: MCP_URL, headers: { Authorization: `Bearer ${token}` } } } }, null, 2);

export default function AssistantsCard() {
	const [items, setItems] = useState<McpToken[] | null>(null);
	const [error, setError] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [adding, setAdding] = useState(false);
	const load = useCallback(() => {
		mcpApi.list().then(setItems, (err: unknown) => setError(message(err, "Couldn’t load your connected assistants")));
	}, []);
	useEffect(load, [load]);

	const revoke = (t: McpToken) => {
		if (!window.confirm(`Revoke “${t.name}”? Its token is deleted and stops working at once.`)) return;
		setBusy(true);
		setError(null);
		mcpApi.revoke(t.id).then(
			() => {
				setBusy(false);
				load();
			},
			(err: unknown) => {
				setBusy(false);
				setError(message(err, "Couldn’t revoke it"));
			},
		);
	};
	const live = items?.length ?? 0;

	return (
		<div className="card assistants-card" id="assistants">
			<h3>Connected assistants</h3>
			<p className="sub">Let an AI assistant{MCP_IS_LOCAL ? " on this computer" : ""} (any MCP client) read your roadmap, mastery and courses. One that may suggest changes makes preview cards in the bell; nothing changes until you accept one.</p>
			{items && items.length > 0 && (
				<ul className="assistant-list">
					{items.map((t) => (
						<li key={t.id} className="listline">
							<div>
								<strong>{t.name}</strong>
								<small>{[t.scopes.includes("propose") ? "Reads and suggests changes" : "Reads only", t.last_used_at ? `last used ${fmtDate(t.last_used_at)}` : "not used yet"].join(" · ")}</small>
							</div>
							<button type="button" className="link" disabled={busy} onClick={() => revoke(t)}>
								Revoke
							</button>
						</li>
					))}
				</ul>
			)}
			<div className="row" style={{ marginTop: 8 }}>
				<button type="button" className="btn secondary sm" disabled={live >= MAX_LIVE} onClick={() => setAdding(true)}>
					Connect an assistant
				</button>
			</div>
			{error && (
				<p className="assistants-error" role="alert">
					{error}
				</p>
			)}
			{adding && (
				<ConnectDialog
					onClose={() => {
						setAdding(false);
						load();
					}}
				/>
			)}
		</div>
	);
}

function ConnectDialog({ onClose }: { onClose: () => void }) {
	const [name, setName] = useState("");
	const [propose, setPropose] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [token, setToken] = useState<string | null>(null);
	const [copied, setCopied] = useState(false);
	const copy = () => {
		if (token) void navigator.clipboard.writeText(clientConfig(token)).then(() => setCopied(true));
	};
	if (token)
		return (
			<CalmDialog open onClose={onClose} title="Your assistant’s token">
				<p className="cw-muted">Paste this into your assistant’s MCP settings. Kibo shows the token only now: if you lose it, revoke it and make another.</p>
				<pre className="assistant-config">{clientConfig(token)}</pre>
				<p className="cw-muted">
					An assistant that only runs local commands can reach it through the mcp-remote bridge.
					{MCP_IS_LOCAL ? " Kibo answers only on this computer." : " Anyone with this token can read your Kibo data, so keep it to yourself."}
				</p>
				<div className="assistant-config-actions">
					<CalmButton type="button" onClick={copy}>
						{copied ? "Copied" : "Copy"}
					</CalmButton>
					<button type="button" className="link" onClick={onClose}>
						Done
					</button>
				</div>
			</CalmDialog>
		);
	return (
		<CalmDialog open onClose={onClose} title="Connect an assistant">
			<form
				className="cw-form"
				onSubmit={(e) => {
					e.preventDefault();
					setBusy(true);
					setError(null);
					mcpApi.make(name.trim(), propose).then(
						(made) => setToken(made.token),
						(err: unknown) => {
							setBusy(false);
							setError(message(err, "Couldn’t make the token"));
						},
					);
				}}
			>
				<label htmlFor="assistant-name">Name it, so you know which one to revoke</label>
				<input id="assistant-name" maxLength={60} placeholder="Claude Desktop on my laptop" value={name} onChange={(e) => setName(e.target.value)} />
				<label className="cw-check-label assistant-check">
					<input type="checkbox" checked={propose} onChange={(e) => setPropose(e.target.checked)} />
					It may suggest changes (each one waits in the bell for you to accept)
				</label>
				{error && <p role="alert">{error}</p>}
				<CalmButton type="submit" disabled={busy || !name.trim()}>
					Make a token
				</CalmButton>
			</form>
		</CalmDialog>
	);
}
