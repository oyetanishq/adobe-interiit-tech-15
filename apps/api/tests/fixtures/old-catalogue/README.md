# Test catalogue: the old goals, beside the four domains

The engine tests (evidence, compress, several goals, replan, mastery) were written against the old goal catalogue
(sde_entry_level, sde_backend, chemical_core_graduate_trainee). The app no longer ships it (docs/roadmap/domain-roadmaps.md),
but it is still a good fixture for the engine's rules, which do not depend on the domain: its topics have modules
at several levels, which the generated domains do not.

`domains` links to the real data/knowledge_base/domains, so the same KB also holds the four domains (their ids
carry a domain prefix, so nothing clashes). conftest.py points the app at this folder for the whole test run.
Questions for those old topics are in ../old-questions (a trimmed copy of the old bank, as question seed JSON).
