// Illustrative presentation data for the two example learners. Account evidence never uses these values.
export type ExampleScore = {
	value: number;
	band: "learning" | "proficient" | "mastered";
	history?: { label: string; value: number }[];
	dimensions?: { label: string; value: number }[];
	evidence?: { kind: "assessment" | "practice" | "project"; title: string; detail: string }[];
	focus?: string;
};

type DomainAxis = { domain: string; label: string; color: string };
type ExampleStage = {
	semester: number;
	title: string;
	tags: string[];
	coverage: number[];
} & ({ demonstrated: string[]; target?: never; skills?: never } | { target: number; skills: string[]; demonstrated?: never });

type ExampleTrack = {
	goal: string;
	current: number;
	domains: DomainAxis[];
	stages: ExampleStage[];
	scores: Partial<Record<string, ExampleScore>>;
	pastScores: Partial<Record<number, Partial<Record<string, ExampleScore>>>>;
	changes: { skill: string; title: string; detail: string }[];
};

const EXAMPLES: Record<string, ExampleTrack> = {
	sde: {
		goal: "Software engineering internship",
		current: 4,
		domains: [
			{ domain: "Programming", label: "Programming", color: "#4f76b4" },
			{ domain: "Data structures and algorithms", label: "Algorithms", color: "#7b65af" },
			{ domain: "Software engineering", label: "Engineering", color: "#a46e36" },
			{ domain: "Operating systems", label: "Systems", color: "#3e827e" },
			{ domain: "Computer networks", label: "Networks", color: "#a66079" },
			{ domain: "Systems and databases", label: "Databases", color: "#6677af" },
		],
		stages: [
			{ semester: 1, title: "Programming foundations", tags: ["Python", "Data types", "Git"], coverage: [18, 5, 12, 0, 0, 0], demonstrated: ["python_core_programming", "python_builtin_data_types", "version_control"] },
			{ semester: 2, title: "Solving problems", tags: ["Sorting", "Debugging basics"], coverage: [41, 28, 24, 0, 0, 0], demonstrated: ["exceptions_and_files", "algorithm_efficiency", "sorting_and_searching", "shell_and_dev_tooling"] },
			{ semester: 3, title: "Working with structures", tags: ["Recursion", "Stacks", "Networks"], coverage: [65, 56, 41, 18, 12, 0], demonstrated: ["recursion_and_functional_style", "hashing_dictionaries", "stacks_queues_lists", "html_css_javascript", "computer_systems_intro", "networking_fundamentals"] },
			{ semester: 4, title: "Strengthening core skills", tags: ["Algorithms", "Databases", "Testing"], coverage: [85, 72, 58, 35, 24, 30], demonstrated: ["specifications_and_static_checking", "abstract_data_types_invariants", "heaps_priority_queues", "cpp_programming", "processes_threads_ipc", "javascript_programming", "databases_and_sql", "sockets_and_network_io"] },
			{ semester: 5, title: "Internship preparation", tags: ["Dynamic programming", "Operating systems", "Networking"], coverage: [88, 83, 66, 55, 43, 46], target: 29,
				skills: ["trees_and_traversals", "graph_traversal", "backtracking_recursion", "dynamic_programming", "cpu_scheduling", "virtual_memory_and_paging", "routing_protocols", "python_classes_oop"] },
			{ semester: 6, title: "Engineering depth", tags: ["System design", "Backend development", "Testing"], coverage: [92, 89, 81, 67, 54, 65], target: 35,
				skills: ["system_design_fundamentals", "backend_apis_nodejs", "design_patterns_and_practices", "debugging_and_testing", "full_stack_web_development", "virtualization_and_containers"] },
		],
		pastScores: {
			1: { python_core_programming: { value: 43, band: "learning" }, python_builtin_data_types: { value: 36, band: "learning" } },
			2: { python_core_programming: { value: 65, band: "proficient" }, python_builtin_data_types: { value: 54, band: "learning" }, sorting_and_searching: { value: 43, band: "learning" } },
			3: { python_core_programming: { value: 83, band: "proficient" }, python_builtin_data_types: { value: 69, band: "proficient" }, recursion_and_functional_style: { value: 48, band: "learning" }, stacks_queues_lists: { value: 58, band: "learning" } },
		},
		changes: [
			{ skill: "python_core_programming", title: "From Python basics to building a tool", detail: "Started with functions and collections, then used them in a working command-line project." },
			{ skill: "stacks_queues_lists", title: "Choosing the right data structure", detail: "Used a queue to order work in a project and gained 18 mastery points on this skill this semester." },
		],
		scores: {
			python_core_programming: {
				value: 96, band: "mastered",
				history: [{ label: "Start", value: 83 }, { label: "Week 4", value: 88 }, { label: "Week 8", value: 92 }, { label: "Now", value: 96 }],
				dimensions: [{ label: "Concepts", value: 98 }, { label: "Problem solving", value: 96 }, { label: "Application", value: 94 }],
				evidence: [{ kind: "assessment", title: "Python foundations check", detail: "24 of 25 questions correct" }, { kind: "project", title: "Practical application", detail: "Built a small command line tool with reusable functions" }],
				focus: "Apply these foundations to a project that handles unfamiliar input and edge cases.",
			},
			python_builtin_data_types: {
				value: 85, band: "proficient",
				history: [{ label: "Start", value: 69 }, { label: "Week 4", value: 74 }, { label: "Week 8", value: 79 }, { label: "Now", value: 85 }],
				dimensions: [{ label: "Concepts", value: 94 }, { label: "Problem solving", value: 88 }, { label: "Application", value: 74 }],
				evidence: [{ kind: "assessment", title: "Collections check", detail: "17 of 20 questions correct" }, { kind: "practice", title: "Coding practice", detail: "Used dictionaries and sets to solve 8 exercises" }],
				focus: "Practise choosing between lists, sets, and dictionaries for a new problem.",
			},
			recursion_and_functional_style: { value: 64, band: "proficient", focus: "Trace recursive calls on paper before trying a new base case." },
			python_classes_oop: { value: 38, band: "learning", focus: "Build a small class that keeps state and exposes two methods." },
			stacks_queues_lists: {
				value: 76, band: "proficient",
				history: [{ label: "Start", value: 58 }, { label: "Week 4", value: 64 }, { label: "Week 8", value: 70 }, { label: "Now", value: 76 }],
				dimensions: [{ label: "Concepts", value: 90 }, { label: "Independent problem solving", value: 78 }, { label: "Practical application", value: 65 }],
				evidence: [
					{ kind: "assessment", title: "Concept assessment", detail: "18 of 20 questions correct" },
					{ kind: "practice", title: "Coding practice", detail: "14 problems solved independently" },
					{ kind: "project", title: "Project application", detail: "Used a queue to order tasks in a small project" },
				],
				focus: "Try an unfamiliar problem where you have to choose between a stack, a queue, and a linked list.",
			},
			trees_and_traversals: { value: 42, band: "learning", focus: "Implement and trace each traversal on the same small tree." },
			backtracking_recursion: { value: 35, band: "learning", focus: "Trace how an invalid choice is undone in a small search problem." },
			sorting_and_searching: { value: 81, band: "proficient" },
			algorithm_efficiency: { value: 78, band: "proficient" },
			hashing_dictionaries: { value: 88, band: "proficient" },
			heaps_priority_queues: { value: 68, band: "proficient" },
			debugging_and_testing: { value: 52, band: "learning" },
			databases_and_sql: { value: 67, band: "proficient" },
			version_control: { value: 94, band: "mastered" },
		},
	},
	aiml: {
		goal: "Applied machine learning internship",
		current: 4,
		domains: [
			{ domain: "Math & statistics", label: "Maths", color: "#4f76b4" },
			{ domain: "Python & data", label: "Python & data", color: "#7b65af" },
			{ domain: "Classical ML", label: "Classical ML", color: "#a46e36" },
			{ domain: "Deep learning", label: "Deep learning", color: "#3e827e" },
			{ domain: "NLP & LLMs", label: "NLP & LLMs", color: "#a66079" },
			{ domain: "MLOps & ML systems", label: "MLOps", color: "#6677af" },
		],
		stages: [
			{ semester: 1, title: "Maths and Python foundations", tags: ["Linear algebra", "Python", "Probability"], coverage: [27, 16, 0, 0, 0, 0], demonstrated: ["linear_algebra_core", "probability_basics", "python_programming"] },
			{ semester: 2, title: "Working with data", tags: ["Calculus", "NumPy", "Pandas"], coverage: [48, 49, 8, 0, 0, 0], demonstrated: ["calculus_single", "numpy_scientific_python", "pandas_data_wrangling"] },
			{ semester: 3, title: "Building baseline models", tags: ["Regression", "Visualisation", "ML fundamentals"], coverage: [61, 64, 38, 9, 0, 0], demonstrated: ["ml_fundamentals", "linear_regression", "data_visualization", "orthogonality_projections"] },
			{ semester: 4, title: "Evaluating models", tags: ["Evaluation", "Feature engineering", "Clustering"], coverage: [77, 83, 67, 30, 12, 18], demonstrated: ["model_evaluation_selection", "feature_engineering", "gradient_descent", "unsupervised_clustering", "sql_databases", "statistics_inference"] },
			{ semester: 5, title: "Applying deep learning", tags: ["Neural networks", "PyTorch", "Experiment tracking"], coverage: [81, 87, 75, 57, 26, 36], target: 24,
				skills: ["neural_network_basics", "backpropagation_autodiff", "training_deep_networks", "pytorch_framework", "mlops_experiment_pipelines", "logistic_regression", "regularization", "decision_trees_ensembles"] },
			{ semester: 6, title: "Taking models to production", tags: ["Deployment", "Monitoring", "Responsible AI"], coverage: [86, 89, 81, 71, 47, 62], target: 31,
				skills: ["model_deployment_monitoring", "responsible_ai_fairness", "ml_system_design", "ml_engineering_practices", "attention_transformers", "classical_nlp", "model_interpretability"] },
		],
		pastScores: {
			1: { linear_algebra_core: { value: 42, band: "learning" }, probability_basics: { value: 33, band: "learning" } },
			2: { linear_algebra_core: { value: 63, band: "proficient" }, python_programming: { value: 61, band: "proficient" }, pandas_data_wrangling: { value: 47, band: "learning" } },
			3: { linear_algebra_core: { value: 74, band: "proficient" }, python_programming: { value: 83, band: "proficient" }, linear_regression: { value: 61, band: "proficient" } },
		},
		changes: [
			{ skill: "linear_algebra_core", title: "Putting maths to work", detail: "Moved from vectors and matrices to explaining linear systems and matrix transformations." },
			{ skill: "model_evaluation_selection", title: "Testing models with better judgement", detail: "Compared two classifiers and started spotting data leakage in validation." },
		],
		scores: {
			linear_algebra_core: {
				value: 93, band: "mastered",
				history: [{ label: "Start", value: 74 }, { label: "Week 4", value: 80 }, { label: "Week 8", value: 87 }, { label: "Now", value: 93 }],
				dimensions: [{ label: "Concepts", value: 96 }, { label: "Problem solving", value: 92 }, { label: "Application", value: 91 }],
				evidence: [{ kind: "assessment", title: "Vectors and matrices check", detail: "14 of 15 questions correct" }, { kind: "practice", title: "Applied exercises", detail: "Solved linear systems and explained matrix transformations" }],
				focus: "Use the same ideas to explain a projection or dimensionality reduction example.",
			},
			orthogonality_projections: { value: 75, band: "proficient" },
			calculus_single: { value: 82, band: "proficient" },
			probability_basics: { value: 78, band: "proficient" },
			statistics_inference: { value: 73, band: "proficient" },
			python_programming: { value: 94, band: "mastered" },
			pandas_data_wrangling: { value: 84, band: "proficient" },
			linear_regression: { value: 84, band: "proficient" },
			gradient_descent: { value: 72, band: "proficient" },
			model_evaluation_selection: {
				value: 79, band: "proficient",
				history: [{ label: "Start", value: 51 }, { label: "Week 4", value: 61 }, { label: "Week 8", value: 72 }, { label: "Now", value: 79 }],
				dimensions: [{ label: "Concepts", value: 88 }, { label: "Problem solving", value: 78 }, { label: "Application", value: 71 }],
				evidence: [{ kind: "assessment", title: "Validation check", detail: "Identified data leakage in 7 of 8 examples" }, { kind: "project", title: "Model comparison", detail: "Compared two classifiers with a held out dataset" }],
				focus: "Try a time-based split and explain why it fits the dataset.",
			},
			logistic_regression: { value: 46, band: "learning" },
			neural_network_basics: { value: 35, band: "learning" },
			mlops_experiment_pipelines: { value: 31, band: "learning" },
		},
	},
};

export function exampleFor(track: string) {
	return EXAMPLES[track];
}

export function exampleTimeline(example: ExampleTrack) {
	let demonstrated = 0;
	return example.stages.map((stage) => {
		const planned = stage.target !== undefined;
		demonstrated += stage.demonstrated?.length ?? 0;
		return { ...stage, planned, count: stage.target ?? demonstrated };
	});
}

export type ExampleTimeline = ReturnType<typeof exampleTimeline>;
