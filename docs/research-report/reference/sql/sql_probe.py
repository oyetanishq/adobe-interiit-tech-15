import sqlite3, sys, time, json
print("python", sys.version.split()[0], "sqlite", sqlite3.sqlite_version)

SCHEMA = """
CREATE TABLE emp(id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary REAL, mgr INTEGER);
INSERT INTO emp VALUES (1,'Asha','CH',90.0,NULL),(2,'Bala','CH',70.0,1),(3,'Chitra','CS',70.0,1),(4,'Dev','CS',NULL,3),(5,'Esha',NULL,50.0,3);
"""

ALLOWED_READ = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
DENY_FUNCS = {"load_extension", "random", "randomblob", "readfile", "writefile", "fts3_tokenizer", "zeroblob"}

def make_conn(step_budget=200_000):
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA)
    con.commit()
    # limits
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 20_000)
    con.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    con.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 50)
    con.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 10)
    try:
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DDL, False)
        con.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)
    except Exception as e:
        print("setconfig unavailable:", e)
    def auth(action, a1, a2, db, trig):
        if action not in ALLOWED_READ:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION and (a2 or "").lower() in DENY_FUNCS:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    con.set_authorizer(auth)
    state = {"steps": 0}
    N = 1000
    def progress():
        state["steps"] += N
        return 1 if state["steps"] > step_budget else 0
    con.set_progress_handler(progress, N)
    return con, state

def run(sql, max_rows=1000):
    con, state = make_conn()
    t = time.perf_counter()
    try:
        cur = con.execute(sql)
        rows = cur.fetchmany(max_rows + 1)
        cols = [d[0] for d in cur.description] if cur.description else []
        status = "OK" if len(rows) <= max_rows else "TOO_MANY_ROWS"
        out = (status, cols, rows[:5])
    except Exception as e:
        out = ("ERR", type(e).__name__, str(e)[:90])
    return out, state["steps"], round((time.perf_counter()-t)*1000, 1)

tests = {
 "plain select": "SELECT dept, COUNT(*) FROM emp GROUP BY dept ORDER BY dept",
 "two statements": "SELECT 1; SELECT 2",
 "insert denied": "INSERT INTO emp VALUES (9,'x','y',1,1)",
 "drop denied": "DROP TABLE emp",
 "attach denied": "ATTACH DATABASE '/etc/passwd' AS p",
 "pragma denied": "PRAGMA table_info(emp)",
 "load_extension denied": "SELECT load_extension('x')",
 "random denied": "SELECT random()",
 "infinite recursive CTE": "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c",
 "cross join blowup": "SELECT count(*) FROM emp a, emp b, emp c, emp d, emp e, emp f, emp g, emp h, emp i, emp j",
 "huge string": "SELECT length(printf('%2000000s','a'))",
 "double-quoted string literal": 'SELECT name FROM emp WHERE dept = "CH"',
 "int division quirk": "SELECT 5/2, 5/2.0, AVG(id) FROM emp",
 "bare column in aggregate (non-standard, accepted)": "SELECT name, MAX(salary) FROM emp",
 "LIKE case-insensitive ASCII": "SELECT count(*) FROM emp WHERE name LIKE 'a%'",
 "NULL = NULL filter": "SELECT count(*) FROM emp WHERE dept = NULL",
 "count(*) vs count(col)": "SELECT COUNT(*), COUNT(salary), COUNT(dept) FROM emp",
 "sqlite_master readable?": "SELECT name FROM sqlite_master",
}
for k, sql in tests.items():
    out, steps, ms = run(sql)
    print(f"- {k}: {out} | vm_steps~{steps} | {ms} ms")

# determinism of the VM step budget: same query, 5 runs
vals = [run("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c")[1] for _ in range(5)]
print("step counts at abort over 5 runs:", vals)
vals = [run("SELECT a.id,b.id FROM emp a JOIN emp b ON a.mgr=b.id ORDER BY 1")[1] for _ in range(5)]
print("step counts normal query over 5 runs:", vals)
