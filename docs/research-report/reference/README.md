# Reference prototypes

Small prototypes written while researching the report. They show that the recommended designs work; they are
starting points, not production code. None of them calls an LLM or the network.

| Folder | What it is | How to run |
|---|---|---|
| `mastery/` | Evidence-ledger mastery model (`mastery.py`, 266 lines, standard library only), 13 unit tests, and the simulations quoted in section 5 of the report (`sim*.py`, with their outputs). | `python3 test_mastery.py` |
| `diagnostic/` | Adaptive diagnostic over the prerequisite graph (needs `numpy`), with the 2,000-student simulation outputs quoted in section 6. | `python3 diag_sim.py 2000` |
| `runner/` | Core of the code-runner supervisor: run one command under resource limits and return a structured result. Verdicts are computed outside it. | `python3 test_proto.py` (Linux gives the full limits) |
| `personas/` | Covering-design script: completes the 45-cell programme x goal x tier grid to all-pairs coverage over nine factors. | `python3 covering_design.py` |
| `sql/` | Probes for the hardened SQLite settings and for result-set comparison. | `python3 sql_probe.py` |
