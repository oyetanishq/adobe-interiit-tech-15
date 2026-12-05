<!-- Agent: Write opportunity format items (general-purpose). Writes out/formats.json -->

Read the brief at questions-generator/part-c/BRIEF.md and follow it exactly. Read docs/assessment/ai-interviewer.md section 3.4 (in the repo): you are writing the selection-format items used by the "opportunity interview" (programmes like Google Summer of Code, hackathons, case competitions, fellowships, plant-design contests, investment challenges).

Write 13 items with `round: "format"` and `tracks: ["any"]` to questions-generator/part-c/out/formats.json , each with `formats: [one format]`:
- proposal_pitch (2): pitch the project you'd propose to an open-source organisation (problem, plan with milestones, why you can do it); how you'd handle a mentor rejecting your design.
- idea_pitch (2): pitch your hackathon/business-plan idea in 2 minutes (problem, user, solution, why now, what you'd demo); "you have 24 hours left and half the features: what do you cut and why?"
- case_interview (3, time_s 300-600): a market-sizing question with numbers (e.g. "estimate the yearly market for two-wheeler helmets in India" — checks reward a structure, stated assumptions, arithmetic shown, a sanity check; NOT a specific final number); a profitability case ("a canteen chain's profits fell 20% though sales are flat"); structuring a recommendation ("should a D2C snack brand enter quick-commerce?").
- research_interview (2): "tell me about a result that surprised you in a project or paper" ; "why research, and what question would you want to work on".
- design_review (2): defend a design choice in a process/plant design (e.g. why a shell-and-tube exchanger and how you sized it, or reactor choice); "what is the biggest safety hazard in your design and how did you reduce it" (checks name a specific hazard, a layer of protection, and how it was assessed).
- stock_pitch (2): pitch one stock (thesis, catalysts, valuation approach, key risk and what would make you wrong); "how would you value a company that has no profits yet".

Only write your own draft file. Validate with the dry run as the brief says.
