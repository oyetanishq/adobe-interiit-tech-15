<!-- Agent: Write AI-ML HR interview items (general-purpose). Writes out/hr-aiml.json -->

Read the brief at questions-generator/part-c/BRIEF.md and follow it exactly.

Your track: **aiml** (AI & machine learning: ML engineer, data scientist and research intern roles). Set `tracks: ["aiml"]` on every item.

Write 15 items to questions-generator/part-c/out/hr-aiml.json :
- 1 `pitch`: "Tell me about yourself" for an ML role (level 1). Checks on structure: present-past-future, one concrete project with their own part and a metric, a link to the role, staying focused.
- 2 `motivation`: why machine learning; why this kind of role (ML engineering vs research vs data science, the student's choice and reason).
- 10 `behavioural`, one for each competency: ownership, conflict, failure, teamwork, leadership, ambiguity, pressure, learning, ethics, customer. Set in ML life: a model that did worse in production than offline, data leakage found late, a disagreement over which metric to optimise, a problem with no labels, bias or privacy in a dataset, a Kaggle or hackathon deadline, learning a new library or paper fast, explaining a model to a non-technical user, etc.
- 2 `situational`: ML scenarios ("your model's accuracy dropped 8 points overnight in production...", "your manager wants to ship a model that you found performs much worse for one group of users..."). Checks on the order of actions and the reasoning.

Only write your own draft file. Validate with the dry run as the brief says.
