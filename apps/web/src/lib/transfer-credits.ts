export type TransferCredit = { id: string; provider: string; course: string; credits: number };

export const transferCreditsKey = (studentId: number) => `fork:transfer-credits:${studentId}`;

export function readTransferCredits(studentId: number): TransferCredit[] {
	return parseTransferCredits(localStorage.getItem(transferCreditsKey(studentId)) ?? "[]");
}

export function parseTransferCredits(raw: string): TransferCredit[] {
	const rows: unknown = JSON.parse(raw);
	if (!Array.isArray(rows)) throw new Error("Invalid records");
	return rows.filter((r) => r && typeof r.id === "string" && typeof r.provider === "string" && typeof r.course === "string" && Number.isFinite(r.credits));
}
