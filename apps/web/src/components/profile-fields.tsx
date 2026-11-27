import type { Programme, ProfileFields } from "@/lib/api";
import { inputClass, labelClass } from "@/lib/styles";

/** The academic-profile inputs, shared by the add-student form and the student page. Rendered inside a form's grid. */
export default function ProfileFieldInputs({ value, programmes, onChange }: { value: ProfileFields; programmes: Programme[]; onChange: (value: ProfileFields) => void }) {
	const programme = programmes.find((p) => p.id === value.programme_id);

	return (
		<>
			<label className={labelClass}>
				Roll number
				<input
					required
					autoComplete="off"
					maxLength={20}
					pattern="[A-Za-z0-9][A-Za-z0-9\/_\-]*"
					title="Letters, digits, / _ and - only"
					value={value.roll_no}
					onChange={(e) => onChange({ ...value, roll_no: e.target.value })}
					className={`${inputClass} uppercase`}
				/>
			</label>
			<label className={`${labelClass} sm:col-span-2`}>
				Programme
				<select required value={value.programme_id} onChange={(e) => onChange({ ...value, programme_id: e.target.value })} className={inputClass}>
					{programmes.map((p) => (
						<option key={p.id} value={p.id}>
							{p.name}
						</option>
					))}
				</select>
			</label>
			<label className={labelClass}>
				<span className="flex items-baseline justify-between gap-3">
					Admission year
					<span className="font-normal normal-case tracking-normal text-map-muted">the batch</span>
				</span>
				<input
					type="number"
					required
					min={2000}
					max={2100}
					value={value.admission_year}
					onChange={(e) => onChange({ ...value, admission_year: e.target.valueAsNumber })}
					className={inputClass}
				/>
			</label>
			<label className={labelClass}>
				<span className="flex items-baseline justify-between gap-3">
					Current semester
					{programme && <span className="font-normal normal-case tracking-normal text-map-muted">1 to {programme.semesters}</span>}
				</span>
				<input
					type="number"
					required
					min={1}
					max={programme?.semesters}
					value={value.current_semester}
					onChange={(e) => onChange({ ...value, current_semester: e.target.valueAsNumber })}
					className={inputClass}
				/>
			</label>
			<label className="flex cursor-pointer items-center gap-2 self-end py-2.5 text-[11px] font-bold uppercase tracking-wider">
				<input type="checkbox" checked={value.honours} onChange={(e) => onChange({ ...value, honours: e.target.checked })} className="size-4 accent-map-route" />
				Honours
			</label>
		</>
	);
}
