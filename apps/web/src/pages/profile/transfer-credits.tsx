import { useState, type FormEvent } from "react";
import { CalmDialog } from "@/components/calm";
import { readTransferCredits, transferCreditsKey, type TransferCredit } from "@/lib/transfer-credits";

export default function TransferCredits({ studentId }: { studentId: number }) {
	const key = transferCreditsKey(studentId);
	const [rows, setRows] = useState(() => {
		try { return readTransferCredits(studentId); } catch { return []; }
	});
	const [open, setOpen] = useState(false);
	const [error, setError] = useState("");
	function update(change: (current: TransferCredit[]) => TransferCredit[]) {
		try {
			const next = change(readTransferCredits(studentId));
			localStorage.setItem(key, JSON.stringify(next));
			setRows(next);
			setError("");
			setOpen(false);
		} catch { setError("Could not save the change on this device."); }
	}
	function add(event: FormEvent<HTMLFormElement>) {
		event.preventDefault();
		const data = new FormData(event.currentTarget);
		const course = String(data.get("course")).trim();
		const provider = String(data.get("provider")).trim();
		if (!course || !provider) { setError("Enter a course and provider."); return; }
		const entry = { id: crypto.randomUUID(), provider, course, credits: Number(data.get("credits")) };
		update((current) => [...current, entry]);
	}
	return (
		<section className="card transfer-credits">
			<h2>Transfer credits</h2>
			<p>Keep a personal record of NPTEL and other external course credits on this device.</p>
			<ul>{rows.map((r) => <li key={r.id}>
				<span><strong>{r.course}</strong><br />{r.provider} · {r.credits} {r.credits === 1 ? "credit" : "credits"}</span>
				<button className="btn ghost sm" aria-label={'Remove ' + r.course} onClick={() => update((all) => all.filter((item) => item.id !== r.id))}>Remove</button>
			</li>)}</ul>
			<button className="btn sm" onClick={() => { setError(""); setOpen(true); }}>Add transfer credit</button>
			{!open && error && <p role="alert">{error}</p>}
			{open && <CalmDialog open title="Add transfer credit" onClose={() => setOpen(false)}>
				<form className="transfer-form" onSubmit={add}>
					<label>Course name<input name="course" required maxLength={160} /></label>
					<label>Provider<input name="provider" required defaultValue="NPTEL" maxLength={120} /></label>
					<label>Credits<input type="number" name="credits" min="0.01" step="0.01" required /></label>
					{error && <p role="alert">{error}</p>}
					<button className="btn" type="submit">Save credit</button>
				</form>
			</CalmDialog>}
		</section>
	);
}
