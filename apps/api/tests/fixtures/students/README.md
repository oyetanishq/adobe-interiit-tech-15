# Hand-written student records (test data)

Eleven academic records, S1001 to S1011, each written to cover a case a record has to handle: on track (S1001 is the
roadmap engine's sample student S001), honours, an active backlog, a backlog cleared later, a repeated year with
four backlogs, first year with nothing graded, retakes in the next semester of the other parity, and so on.
`tests/seeded.py` reads them for the record and engine tests (`test_record.py`, `test_roadmap_readme.py`,
`test_retakes.py`). They are not in the database seed (`data/seed`), whose students are generated: the database
tests use those (`tests/seeded.py` `plain_students`).
