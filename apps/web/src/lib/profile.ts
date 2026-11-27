import type { Programme, ProfileFields } from "@/lib/api";

/** A blank academic profile for a form: the first programme, this year's batch, semester 1. */
export function emptyProfile(programmes: Programme[]): ProfileFields {
	return { roll_no: "", programme_id: programmes[0]?.id ?? "", admission_year: new Date().getFullYear(), current_semester: 1, honours: false };
}
