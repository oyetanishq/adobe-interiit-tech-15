# Interview Studio question generator

Writes Interview Studio's own items: HR, pitch, motivation, situational and format questions, and resume, JD and
explain templates with slots (docs/ai-interviewer.md, sections 2 and 7). Each item is a question plus its marking
guide: 2 to 4 criteria with 2 checks each, three example answers (strong, middle, weak) with the checks each one
earns, and at most 2 follow-ups.

The generator is a set of prompts for Claude Code agents, not a script. The items are written once, offline, and
checked by code. At interview time a model only ticks the checks, quoting the answer as proof, and code counts the
points, so the checks written here are the rubric.

## Inputs and outputs

```
part-c/
├── BRIEF.md                 input, in git: the rules every batch follows (item format, rules for checks, how to validate)
├── example-item.json        input, in git: one complete, valid item (chemical, ownership)
├── prompts/<batch>.md       input, in git: one prompt per batch, saying what to write and where
└── out/                     output, gitignored
    ├── <batch>.json         what each agent writes: one JSON list of items, appended to the seed
    └── eval/replies.json    eval_interview_marker.py --record: the marker's replies, for --replay (kept out of out/*.json)
```

The agents also read `docs/ai-interviewer.md` (sections 2, 3 and 7) and the item rules in
`apps/api/src/api/interview/items.py`. The batches end up in the seed, `data/kb/questions/interview/` (`hr.jsonl`,
`templates.jsonl`, `formats.jsonl`), which is stored outside git with the rest of `/data`.

## How the seed was built

The current seed (`data/kb/questions/interview/`, 101 items) came from the seven prompts in `prompts/`, run as
seven parallel general-purpose agents:

| Prompt | Items | Goes to |
| --- | ---: | --- |
| `hr-sde`, `hr-aiml`, `hr-chemical`, `hr-finance`, `hr-business` | 15 each: 1 pitch, 2 motivation, 10 behavioural (one per competency), 2 situational | `hr.jsonl` |
| `templates` | 13: 10 resume, 2 JD, 1 explain | `templates.jsonl` |
| `formats` | 13 selection-format items (proposal, idea, case, research, design review, stock pitch) | `formats.jsonl` |

Each agent wrote `out/<batch>.json` and ran the dry run until it passed. All seven were then appended in one
call, and the marker was measured on the examples:

```sh
cd apps/api
uv run python scripts/append_interview.py ../../questions-generator/part-c/out/*.json
mkdir -p ../../questions-generator/part-c/out/eval
QUESTIONS_SOURCE=seed uv run python scripts/eval_interview_marker.py --live \
    --record ../../questions-generator/part-c/out/eval/replies.json --worst 80
```

`out/` holds those seven batches as they went in. The 88 non-template items now fail the dry run with
"title already used", because their titles are in the seed. The 13 templates set their own `tpl-` ids, so
appending one again replaces it in place, and an unchanged one is skipped.

## Adding a batch

1. Write `prompts/<batch>.md` in the shape of the others: the track or round, how many items, which rounds and
   competencies, and the setting for the examples. It starts with "Read the brief at
   questions-generator/part-c/BRIEF.md and follow it exactly" and names `questions-generator/part-c/out/<batch>.json`
   as the only file to write. Titles must be new.
2. Give the prompt to an agent run from the repo root. It writes the draft and dry-runs it:
   `cd apps/api && uv run python scripts/append_interview.py --dry-run ../../questions-generator/part-c/out/<batch>.json`
3. Append for real (the same command without `--dry-run`). The script sets ids and content hashes, and it writes
   nothing if any item fails. Don't edit the seed's `.jsonl` files by hand.
4. Measure the marker: `eval_interview_marker.py --live --worst N` lists the items it disagreed with most.
   Reword those checks, then `--remove` the items and append them again (a template is simply appended again:
   its id replaces the old one). The target is 90% of checks agreed and a mean score error of 0.10 or less.

The tools stay in `apps/api` because the API's tests use them: `scripts/append_interview.py` (checks and
appends), `scripts/eval_interview_marker.py` (the blind marking test), and `src/api/interview/items.py` (`check`,
the item rules).
