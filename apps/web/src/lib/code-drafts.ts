/**
 * Code drafts shared by the practice page's editor and the interview room's: the starting templates, each language's
 * name and file, the language last chosen, and drafts kept in this browser (one per question and language, under
 * `lb_code:<question>:<language>`, so a problem met in an interview and on its practice page shares its draft).
 */
import type { Language } from "@/lib/learn";

export const TEMPLATES: Record<Language | "sql", string> = {
	cpp: `#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    // read the input, solve, print the answer

    return 0;
}
`,
	python: `import sys


def main() -> None:
    data = sys.stdin.buffer.read().split()
    # read the input, solve, print the answer


main()
`,
	sql: `-- One SELECT query. The tables are described in the task.
SELECT
`,
};

export const LANGUAGE_LABEL: Record<Language, { name: string; file: string; note: string }> = {
	cpp: { name: "C++", file: "solution.cpp", note: "C++20" },
	python: { name: "Python", file: "solution.py", note: "Python 3.12 · standard library" },
};

/** What the grader is doing with a submission, in words */
export const STAGE: Record<string, string> = { sending: "Sending", queued: "Queued", processing: "Running", evaluating: "Checking", feedback: "Writing feedback" };

/** localStorage that never throws: when it's full or blocked, work just isn't kept across visits. */
export const store = {
	get: (key: string) => {
		try {
			return localStorage.getItem(key);
		} catch {
			return null;
		}
	},
	set: (key: string, value: string) => {
		try {
			localStorage.setItem(key, value);
		} catch {
			// storage full or blocked
		}
	},
};

export const LANGUAGE_PREF = "lb_language";

/** The language to start in: the one last chosen, when the task takes it, else the task's first. */
export function startLanguage(languages: string[] | undefined | null): Language {
	const allowed = (languages ?? []) as Language[];
	const pref = store.get(LANGUAGE_PREF) as Language | null;
	return pref && allowed.includes(pref) ? pref : (allowed[0] ?? "cpp");
}

/** A question's saved draft in a language (or SQL), else the template. Drafts saved before Python existed used the bare key. */
export function loadDraft(questionId: string, slot: Language | "sql"): string {
	return store.get(draftKey(questionId, slot)) ?? (slot === "cpp" ? store.get(`lb_code:${questionId}`) : null) ?? TEMPLATES[slot];
}

export const draftKey = (questionId: string, slot: Language | "sql") => `lb_code:${questionId}:${slot}`;
