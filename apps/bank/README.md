# Question bank

The bank contains the existing CSES DSA collection and original practice for the software and chemical-engineering topics in recommendation model v1. The catalogue uses the model's skill and topic IDs and adds CAD and CFD topics. [Skills and topics](skills.yaml)

| Format | Coverage | Questions |
|---|---|---:|
| C++ | Six programming fundamentals topics | 120 |
| Multiple choice | 125 topics, including SQL, web backend, discrete mathematics, reactor engineering, PDC, heat transfer and ERU | 2,500 |
| DWSIM | Material balances, heating duty and vapour–liquid equilibrium | 60 |
| FreeCAD | Stepped shafts, mounting brackets and circular flanges | 60 |
| OpenFOAM | Laminar channel flow and lid-driven cavity flow | 40 |
| Written response | Three interview communication topics with reviewer rubrics | 60 |

Each topic has 20 questions in its assigned format. The six programming fundamentals topics have 20 C++ exercises and 20 MCQs each. C++ exercises use five reporting tasks across four input profiles, with one public test and six hidden tests per question. MCQs combine authored conceptual questions with applied scenarios. DWSIM, FreeCAD and OpenFOAM exercises are parameter variations of eight reference models with input specifications and deterministic grading.

The authored topic packs are under [practice](practice). The exporter uses fixed scenarios and deterministic fixtures and runs offline. [Web references](practice/references.yaml)

## Export

From the repository root, use the PRAXIS Python environment with PyYAML installed.

```bash
apps/parxis/.venv/bin/python apps/bank/practice/export.py apps/bank/generated
```

The output is a new directory containing `index.json`, a flat set of PRAXIS challenge folders, and `mcq/` and `manual/` directories. Every entry has bank metadata in `question.yaml` and a statement. Each MCQ includes four option IDs and texts in `question.yaml`. The correct option ID and explanation are in the private `answer.yaml` for future grading integration.

Practical challenges include `challenge.yaml`. C++ folders also have paired sample and hidden fixtures under `cases/`, a reference solution, and an editorial. DWSIM and FreeCAD folders include builders for the pinned executor images. Each OpenFOAM folder includes a reference case ZIP.

For a smaller export, repeat `--engine` or `--topic` to select formats or exact topic IDs.

```bash
apps/parxis/.venv/bin/python apps/bank/practice/export.py /tmp/praxis-heat-transfer \
  --topic heat_transfer.rating --topic process_balances.energy
```

```bash
apps/parxis/.venv/bin/python apps/bank/practice/export.py /tmp/bank-sql-mcq \
  --engine mcq --topic databases_sql.sql_queries
```

Point both the PRAXIS API and coordinator at the same exported directory with `CHALLENGES_DIR`. With Docker, mount that directory read-only in both containers and set the variable to the container path. Serve challenge statements and starter files through PRAXIS so hidden tests and reference solutions stay private.
