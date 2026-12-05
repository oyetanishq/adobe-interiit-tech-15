<!-- Agent: Write SDE HR interview items (general-purpose). Writes out/hr-sde.json -->

Read the brief at questions-generator/part-c/BRIEF.md and follow it exactly.

Your track: **sde** (software engineering: placements at product companies and startups, SDE internships). Set `tracks: ["sde"]` on every item.

Write 15 items to questions-generator/part-c/out/hr-sde.json :
- 1 `pitch`: "Tell me about yourself" for an SDE role (level 1). Checks on structure: present-past-future, one concrete project with their own part, a link to the role, staying focused.
- 2 `motivation`: why software engineering; why this kind of role/company (no company name; generic "why do you want to join a product team like ours").
- 10 `behavioural`, one for each competency: ownership, conflict, failure, teamwork, leadership, ambiguity, pressure, learning, ethics, customer. Set in SDE life: a bug you shipped, a code review disagreement, a vague feature request, a hackathon deadline, cutting a corner on tests or security, learning a new framework fast, a user who reported a confusing flow, etc.
- 2 `situational`: SDE scenarios ("production is down at 2 a.m. and you are on call...", "your teammate's PR has a security hole and the demo is in an hour..."). Checks on the order of actions and the reasoning.

Only write your own draft file. Validate with the dry run as the brief says.
