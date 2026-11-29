import { Field, Input, Select } from "@/components/fork/ui";
import type { Programme, ProfileFields } from "@/lib/api";

/**
 * The academic-profile inputs, shared by the admin's add-student form and student page, in the FORK
 * look (docs/fork-redesign, Phase 7). Rendered inside a form's grid.
 */
export default function ProfileFieldInputs({ value, programmes, onChange }: { value: ProfileFields; programmes: Programme[]; onChange: (value: ProfileFields) => void }) {
	const programme = programmes.find((p) => p.id === value.programme_id);

	return (
		<>
			<Field label="Roll number">
				<Input
					required
					autoComplete="off"
					maxLength={20}
					pattern="[A-Za-z0-9][A-Za-z0-9\/_\-]*"
					title="Letters, digits, / _ and - only"
					value={value.roll_no}
					onChange={(e) => onChange({ ...value, roll_no: e.target.value })}
					className="uppercase"
				/>
			</Field>
			<div className="sm:col-span-2">
				<Field label="Programme">
					<Select required value={value.programme_id} onChange={(e) => onChange({ ...value, programme_id: e.target.value })}>
						{programmes.map((p) => (
							<option key={p.id} value={p.id}>
								{p.name}
							</option>
						))}
					</Select>
				</Field>
			</div>
			<Field label="Admission year" hint="The batch">
				<Input type="number" required min={2000} max={2100} value={value.admission_year} onChange={(e) => onChange({ ...value, admission_year: e.target.valueAsNumber })} />
			</Field>
			<Field label="Current semester" hint={programme ? `1 to ${programme.semesters}` : undefined}>
				<Input
					type="number"
					required
					min={1}
					max={programme?.semesters}
					value={value.current_semester}
					onChange={(e) => onChange({ ...value, current_semester: e.target.valueAsNumber })}
				/>
			</Field>
			<label className="flex cursor-pointer items-center gap-2 self-center pt-5 text-[12px] font-semibold text-fork-ink">
				<input type="checkbox" checked={value.honours} onChange={(e) => onChange({ ...value, honours: e.target.checked })} className="size-4 accent-fork-ink" />
				Honours
			</label>
		</>
	);
}
