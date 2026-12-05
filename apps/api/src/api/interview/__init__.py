"""Interview Studio, the AI interviewer (docs/assessment/ai-interviewer.md, docs/assessment/ai-interviewer-explained.md).

The model reads and writes; code chooses and counts:

- items.py   the interview seed (HR, pitch, motivation, situational and format questions, and templates with slots),
             its rules, and the `interview_items` table it is synced into
- parse.py   a resume or a job description read into a fixed shape; every value is checked against the text
- plan.py    the interview's questions, chosen by code with a seed, for each mode
- run.py     sessions and turns: ask, mark (the bank's guided marker), one follow-up chosen by code, finish
- report.py  scores, bands, claim verdicts and delivery notes, all counted in code
"""
