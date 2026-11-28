/** A notebook in the .ipynb shape, so it opens in Jupyter or Colab and uploads the same way. */
export function toIpynb(cells: string[]): string {
	return JSON.stringify({
		nbformat: 4,
		nbformat_minor: 5,
		metadata: { kernelspec: { name: "python3", display_name: "Python 3" }, language_info: { name: "python" } },
		cells: cells.map((source) => ({ cell_type: "code", metadata: {}, execution_count: null, outputs: [], source })),
	});
}

export function fromIpynb(text: string): string[] {
	const nb = JSON.parse(text) as { cells?: { cell_type?: string; source?: string | string[] }[] };
	const cells = (nb.cells ?? []).filter((c) => c.cell_type === "code").map((c) => (Array.isArray(c.source) ? c.source.join("") : (c.source ?? "")));
	if (cells.length === 0) throw new Error("The notebook has no code cells");
	return cells;
}
