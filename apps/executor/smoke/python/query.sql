-- Build-time smoke test for the SQL runner.
SELECT name, qty * price AS total FROM items ORDER BY total DESC
