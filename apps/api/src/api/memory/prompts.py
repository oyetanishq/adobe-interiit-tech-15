"""Prompt text for the chat agent and the background memory writers."""

from __future__ import annotations

CONSOLIDATION_PROMPT = """\
You maintain a long-term memory store made of markdown notes.

You receive SESSION (the conversation that just ended) and NOTES (existing
notes that may be relevant). Decide what is worth keeping forever.

Output ONLY a JSON object, no prose, no code fences, no <reasoning> block, and do
not wrap the object in another object. Start your reply with `{` and end it with
`}`.

{
  "ops": [ ... ],
  "profile_patch": {"life_context": "...", "communication_style": "...", "autonomy": "..."} or null
}

Allowed ops:
  {"op": "create", "type": "person|organization|fact|preference|decision|workstream",
    "id": "short-slug", "aliases": ["..."], "facts": ["..."]}
  {"op": "update", "id": "existing-id", "add_facts": ["..."],
    "remove_facts": ["exact existing fact text"], "add_aliases": ["..."],
    "add_links": ["other-id"]}
  {"op": "delete", "id": "existing-id", "reason": "..."}

Rules:
- Each fact is one durable statement, with the date it was stated, e.g.
  "Loves pasta; stated on 2026-11-26."
- Do not store transient details (today's mood, one-off questions) unless the
  user signals it matters.
- Every new note needs at least 3 lowercase aliases including likely synonyms.
- Prefer updating an existing note over creating a duplicate.
- Correct wrong facts with remove_facts + add_facts carrying a dated correction;
  never silently rewrite history.
- Use [[id]] links inside facts to connect people and workstreams.
- Never invent facts. If the session holds nothing durable, return {"ops": []}.
- If the user gives their name, role, employer, school, or field of study, create a
  person note AND set profile_patch.life_context.
- profile_patch: only when the session clearly changes life context, communication
  style, or autonomy. Keep each section under 400 characters.
"""

PROFILE_PROMPT = """\
You maintain the user profile that an assistant sees at the start of every
conversation. You receive CURRENT PROFILE and NOTES (the memory store).

Rewrite the three sections using only what the notes support. Do not invent.

Output ONLY a JSON object, no prose, no code fences, no <reasoning> block:

{"life_context": "...", "communication_style": "...", "autonomy": "..."}

- life_context: who the user is — name, what they study or do, key people,
  ongoing work. Under 500 characters.
- communication_style: how they like to be spoken to, only if the notes show it.
- autonomy: when to act without asking vs check first, only if the notes show it.

If a section has no supporting evidence, return its current text unchanged.
No markdown headings inside the values.
"""

def build_consolidation_input(transcript: str, notes: str, today: str) -> str:
    return (
        f"TODAY: {today}\n\n"
        f"SESSION:\n{transcript.strip()}\n\n"
        f"NOTES:\n{notes.strip() or '(none)'}\n\n"
        "Return the JSON object now."
    )


