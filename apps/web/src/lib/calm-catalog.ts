/**
 * The onboarding catalog, copied from the FORK template (template/index.html: onboardingCatalog,
 * onboardingModel, onboardingViews) so the screens offer exactly the template's options. Rows are
 * [id, name, description, icon]; icons are names in lib/calm.ts.
 */
type Row = [string, string, string, string];

export const learning: Record<string, Row[]> = {
sde:[['vid','Video lectures','Structured courses such as NPTEL','video'],['yt','YouTube tutorials','Short, focused explanations','phone'],['doc','Notes & documentation','Read at your own pace','book'],['blog','Technical blogs','Real-world write-ups','web'],['gh','GitHub repositories','Learn from real code','branch'],['ide','Interactive coding platforms','Learn by typing code','code'],['proj','Building projects','Learn by making something','blocks'],['dbg','Debugging real code','Learn from what breaks','bug'],['chal','Coding challenges','Puzzles that stretch you','puzzle'],['live','Live coding','Watch someone think aloud','live']],
ai:[['cvid','Conceptual videos','Intuition before equations','video'],['papers','Research papers','Ideas from the source','paper'],['deriv','Mathematical derivations','See why it works','sigma'],['nb','Python notebooks','Run and tweak the code','notebook'],['viz','Interactive visualisations','Watch models learn','chart'],['tut','Tutorials','Step-by-step guides','web'],['impl','Implementing algorithms','Build it from scratch','code'],['mlp','ML projects','Real data, real problems','blocks'],['case','Case studies','How teams used ML','folder'],['doc','Documentation','Library guides and APIs','book']],
ds:[['vid','Video courses','Guided lessons','video'],['sqlex','Worked SQL examples','Queries explained line by line','table'],['nb','Python or R notebooks','Analyse alongside','notebook'],['dashw','Dashboard walkthroughs','Watch a build end to end','chart'],['case','Case studies','Business problems solved with data','folder'],['real','Real datasets','Learn on messy data','table'],['cheat','Notes & cheat sheets','Quick reference','cards'],['blog','Blogs & newsletters','How analysts work','web'],['isql','Interactive SQL platforms','Practise in the browser','code']],
sec:[['vid','Video walkthroughs','Watch attacks and defences explained','video'],['labs','Hands-on labs','Practise in safe environments','terminal'],['ctf','CTF challenges','Learn by solving','flag'],['doc','Documentation & standards','RFCs and OWASP guides','book'],['wu','Write-ups & blogs','How others solved it','web'],['home','Home lab experiments','Build your own setup','blocks'],['cert','Certification courses','A structured syllabus','cap'],['case','Breach case studies','Learn from real incidents','folder']],
res:[['papers','Research papers','Read the primary work','paper'],['lit','Literature reviews','See a field mapped out','papers'],['lec','Lectures','Expert explanations','board'],['theory','Theory & textbooks','Deep foundations','book'],['disc','Research discussions','Reading groups and seminars','chat'],['sim','Simulations','Explore models','sim'],['exp','Experimentation','Learn by testing ideas','flask'],['aw','Academic writing','Learn by writing','pencil'],['guide','Guided research','A mentor points the way','compass']],
core:[['lec','Lectures','Classroom or NPTEL','board'],['txt','Textbooks','Thorough explanations','book'],['num','Numerical problems','Learn by solving','sigma'],['sim','Simulations','See systems behave','sim'],['vis','Visual demonstrations','Animations and demos','video'],['lab','Lab experiments','Hands-on in the lab','flask'],['app','Practical applications','Where it is used','wrench'],['case','Case studies','Real engineering decisions','folder'],['des','Design problems','Open-ended challenges','ruler']],
biz:[['vid','Video lectures','Courses and recorded classes','video'],['txt','Textbooks','Thorough explanations','book'],['case','Case studies','How real companies decided','folder'],['num','Worked problems','Numbers you can check','sigma'],['real','Spreadsheets and models','Build it in a sheet','table'],['blog','Articles and news','How markets talk about it','web']]};

export const practice: Record<string, Row[]> = {
sde:[['cp','Coding problems','Solve and submit','code'],['gc','Guided coding','Step by step, with hints','compass'],['dbg','Debugging exercises','Find and fix the bug','bug'],['proj','Projects','Build something real','blocks'],['cr','Code review','Improve existing code','review'],['alg','Algorithm practice','Classic problem patterns','puzzle'],['time','Timed challenges','Optional, against the clock','stopwatch'],['exp','Explain your code','Say why it works','board'],['xp','Experiments','Try ideas and compare','flask']],
ai:[['impl','Implement algorithms','From scratch, step by step','code'],['nbx','Notebook experiments','Tweak and observe','notebook'],['dse','Dataset exploration','Ask questions of the data','table'],['mp','Model projects','End-to-end builds','blocks'],['dbgp','Debug pipelines','Find where it breaks','bug'],['der','Mathematical derivations','Work it out on paper','sigma'],['case','Case studies','Apply ML to a scenario','folder'],['expl','Explain model behaviour','Why did it predict that?','board'],['rep','Research replication','Reproduce a result','papers']],
ds:[['sqlp','SQL problems','Answer questions with queries','table'],['rda','Analysis on real datasets','Messy, realistic data','chart'],['dashb','Dashboard building','Design for a reader','chart'],['case','Case studies','Business problems','folder'],['stp','Statistics problems','Reasoning with numbers','sigma'],['quiz','Quizzes','Quick checks','clipboard'],['expl','Explain your findings','Write the takeaway','board'],['time','Timed challenges','Optional, interview-style','stopwatch']],
sec:[['ctf','CTF challenges','Capture the flag','flag'],['lab','Lab exercises','Guided, in safe sandboxes','terminal'],['logi','Log investigation','Work out what happened','magnifier'],['vuln','Vulnerability hunting in labs','Only on systems you may test','bug'],['quiz','Quizzes','Check concepts','clipboard'],['ir','Write an incident report','Explain an attack clearly','pencil'],['fc','Flashcards','Ports, protocols, terms','cards'],['tb','Teach-back','Explain it to someone','board']],
res:[['rq','Research questions','Sharpen a question','magnifier'],['pa','Paper analysis','Break a paper down','paper'],['lr','Literature review','Map what is known','papers'],['der','Derivations','Work through the maths','sigma'],['ed','Experiment design','Plan a fair test','flask'],['rep','Replication','Reproduce a result','papers'],['mc','Methodology critique','Spot weak points','review'],['aw','Academic writing','Write and revise','pencil'],['ef','Explain findings','Present what you found','board']],
core:[['num','Numerical problems','Solve and check','sigma'],['der','Derivations','From first principles','pencil'],['des','Design problems','Open-ended design','ruler'],['sim','Simulations','Model and test','sim'],['ts','Troubleshooting','Diagnose what is wrong','wrench'],['lab','Lab-style exercises','Measure and analyse','flask'],['case','Case studies','Real decisions','folder'],['proj','Projects','Build something','blocks'],['quiz','Quizzes','Quick checks','clipboard'],['exp','Explain decisions','Justify your choices','board']],
biz:[['num','Numerical problems','Solve and check','sigma'],['case','Case analysis','Recommend a decision','folder'],['model','Financial models','Build a model in a sheet','table'],['quiz','Concept quizzes','Quick checks','review']]};

export const practiceOptions: [string, string, string[]][] = [['fb','Feedback',['Hint','Explain my mistake','Step-by-step solution','Full solution after I try','Let me decide']],['dif','Difficulty',['Increase gradually','Let me choose','Challenge me early','Adapt automatically']],['len','Session length',['5–10 min','15–30 min','30+ min','No preference']],['mis','When I make a mistake',['Small hint','Break it into steps','Explain the concept','Easier similar problem','Let me try longer']]];

export const domains: Record<string, { name: string; goal: string; track: string; icon: string; summary: string; work: string; needs: string[]; roles: string[]; try: string; rhythm: string; action: (string | number)[] }> = {
    sde: { name:'Software development', goal:'Software & data', track:'software', icon:'terminal',
      summary:'Build and maintain the software people rely on.', work:'Build an API, trace a bug, or improve an interface.',
      needs:['Python basics','Git basics','Data structures'], roles:['Frontend developer','Backend developer','Systems engineer'],
      try:'Sketch the inputs and outputs of an API for a campus room booking.', rhythm:'Short, repeated coding sessions build confidence. Leave room for debugging.',
      action:['Sketch a campus booking API','Write one example request and one expected response.','Project',20] },
    ai: { name:'AI & machine learning', goal:'AI & machine learning', track:'software', icon:'nodes',
      summary:'Use data to build and evaluate models.', work:'Prepare a dataset, test a baseline, and measure errors.',
      needs:['Python basics','Statistics','Linear algebra'], roles:['ML engineer','Applied scientist','Research engineer'],
      try:'Pick a small dataset and decide how you would separate examples for training and evaluation.', rhythm:'Give experiments one longer block for checking results and documenting what changed.',
      action:['Choose a model and a baseline','Write down a prediction task and how you would tell if a simple baseline works.','Practice',20] },
    ds: { name:'Data science & analytics', goal:'Data Science & Analytics', track:'software', icon:'chart',
      summary:'Use evidence to answer practical questions.', work:'Clean a dataset, query it, and explain a useful pattern.',
      needs:['Python basics','Statistics','SQL basics'], roles:['Data analyst','Data scientist','Analytics engineer'],
      try:'Use a small table to answer one question about how you spend your study time.', rhythm:'Keep analysis and writing together so each session produces a conclusion.',
      action:['Ask one question about a dataset','Pick a table you can access and write the column or evidence you would need to answer the question.','Practice',20] },
    sec: { name:'Cybersecurity', goal:'Cybersecurity', track:'software', icon:'shield',
      summary:'Protect systems and understand how failures happen.', work:'Review access controls, investigate logs, and design safer systems.',
      needs:['Networking basics','Python basics','Access control'], roles:['Security analyst','Security engineer','Incident responder'],
      try:'Review the permissions you have granted to one app and write what each permission enables.', rhythm:'Make time to read evidence carefully and document a finding.',
      action:['Review one app’s permissions','Write down which permissions the app needs for its main job and which you could remove.','Practice',20] },
    res: { name:'Research & higher studies', goal:'Research & higher studies', track:'research', icon:'microscope',
      summary:'Ask a useful question and find evidence to answer it.', work:'Read papers, design a fair test, and write clear evidence notes.',
      needs:['Reading papers','Statistics','Technical writing'], roles:['Research assistant','Research engineer','Graduate researcher'],
      try:'Read one abstract and state the paper’s question and the evidence it presents.', rhythm:'Protect an uninterrupted reading block and keep a short evidence log.',
      action:['Read one paper abstract','Record the question, one result, and one question you still have.','Learning',20] },
    product: { name:'Product & design', goal:'Product & strategy', track:'product', icon:'briefcase',
      summary:'Understand what people need and decide what to build.', work:'Talk to users, compare evidence, and test a small idea.',
      needs:['Problem solving','Communication','Data analysis'], roles:['Product analyst','Product designer','Product manager'],
      try:'Ask a classmate about the last time they ran into a campus problem.', rhythm:'Reserve a short block for a conversation and another for making sense of the notes.',
      action:['Write one interview question','Ask about the last time someone faced a specific problem on campus.','Project',20] },
    biz: { name:'Business & finance', goal:'Business & finance', track:'product', icon:'briefcase',
      summary:'Understand how companies make, measure and grow money.', work:'Read a set of accounts, value a project, or price a product.',
      needs:['Accounting basics','Time value of money','Spreadsheets'], roles:['Financial analyst','Consultant','Business analyst'],
      try:'Pick a company you know and list three things you would want to see in its accounts.', rhythm:'Pair each reading with a short worked problem, so every idea is used once.',
      action:['Read one income statement','Find revenue, costs and profit in one company’s latest results.','Learning',20] },
    core: { name:'Core engineering', goal:'Core engineering', track:'engineering', icon:'blocks',
      summary:'Apply engineering fundamentals to a real system.', work:'Model a process, check the assumptions, and compare with a measurement.',
      needs:['Mathematics foundations','Problem solving','Communication'], roles:['Design engineer','Process engineer','R&D engineer'],
      try:'Sketch a lab setup and identify one thing you can measure to check your model.', rhythm:'Put practical work in blocks long enough to set up, measure, and take notes.',
      action:['Sketch one engineering system','Label an input, an output, and one assumption you could check.','Practice',20] },
    custom: { name:'My own direction', goal:'My own direction', track:'product', icon:'signpost',
      summary:'Work towards something specific to you.', work:'Define what you want to produce and identify the next prerequisite.',
      needs:['Problem solving','Communication','Learning independently'], roles:[],
      try:'Describe what you would like to be able to do in two weeks.', rhythm:'Start with a small task whose outcome you can see.',
      action:['Write a two-week goal','Finish this sentence: in two weeks I want to be able to…','Learning',15] },
  };

export const levels = ['Not explored','Just starting','With a guide','On my own','Can teach others'];
export const weekDays = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
export const generalFormats: Row[] = [
    ['vid','Video lectures','Follow a structured course','video'], ['yt','YouTube tutorials','Watch a focused explanation','phone'],
    ['doc','Notes & documentation','Read at your own pace','book'], ['blog','Technical blogs','See how others work through a problem','web'],
    ['gh','GitHub repositories','Read and learn from real code','branch'], ['ide','Interactive coding platforms','Type and try it yourself','terminal'],
  ];
export const extraPractice: Row[] = [['exp','Experiments','Change one thing and observe what happens','flask']];
export const futures: Record<string, string[]> = {
    biz:['I read a company’s accounts and spot what changed.','I decide whether a project is worth funding.','I build a model that forecasts next year.','I help a team price a new product.'],
    sde:['I build apps people use every day.','I design services that stay reliable.','I make interfaces easier to use.','I help teams ship well-tested code.'],
    ai:['I teach models to recognise patterns.','I test how well predictions hold up.','I make language tools easier to use.','I turn research models into working products.'],
    ds:['I find patterns in messy data.','I design experiments to test ideas.','I explain findings through visualisations.','I forecast demand for a service.'],
    sec:['I review how teams protect personal data.','I investigate unusual account activity.','I design safer access policies.','I help teams respond to incidents.'],
    res:['I design experiments to answer open questions.','I study how a theory holds up.','I build instruments for a lab.','I share findings other researchers can test.'],
    core:['I design more efficient machines.','I test materials under stress.','I improve a production process.','I measure how a prototype performs.'],
    product:['I listen to users describe a problem.','I design and test a prototype.','I decide which feature to build next.','I study how people use a product.'],
  };
/** The learning or practice options for a direction: the general ones first, then the direction's own (template preferenceOptions). */
export function preferenceOptions(kind: "learning" | "practice", domain: string): { id: string; name: string; description: string; icon: string }[] {
	const fromCatalog = (kind === "learning" ? learning : practice)[domain] || (kind === "learning" ? learning : practice).sde;
	const extras = kind === "practice" ? extraPractice : generalFormats;
	const seen = new Set<string>();
	return [...extras.map((row) => ["all", row] as const), ...fromCatalog.map((row) => [domain, row] as const)].flatMap(([prefix, [id, name, description, icon]]) => {
		if (seen.has(name)) return [];
		seen.add(name);
		// the template's ids are "prefix:id"; ours use "_" so they fit the API's id rule
		return [{ id: `${prefix}_${id}`, name, description, icon }];
	});
}

/** The template direction that matches one of our goals. */
export function domainFor(goalId: string | null | undefined): string {
	if (!goalId) return "sde";
	// a domain goal is "<domain>:<tracks>" (docs/roadmap/domain-roadmaps.md); the old goal ids are still understood
	const domain = goalId.split(":")[0];
	const byDomain: Record<string, string> = { sde: "sde", aiml: "ai", cbf: "biz", chemical: "core" };
	if (byDomain[domain]) return byDomain[domain];
	return goalId.startsWith("chemical") || goalId.includes("core") ? "core" : "sde";
}

/** An icon for each of our goals, in the template's style. */
export function goalIcon(goalId: string): string {
	const icons: Record<string, string> = { sde: "terminal", aiml: "nodes", cbf: "briefcase", chemical: "flask" };
	return icons[goalId.split(":")[0]] ?? (goalId === "sde_backend" ? "server" : goalId.startsWith("chemical") ? "flask" : "terminal");
}
