# Plain SQL, no ORM

**Status:** in use. Recorded 2026-12-22 from the code; the original discussion was not written down.

**Choice:** the API writes SQL and runs it with `psycopg`.

**What it gives:** the query that runs is the query in the code, PostgreSQL features are available directly, and there is one less large dependency.

**What it costs:** many rows are read by position (`r[17]`), so adding a column can silently shift values. Nothing checks column names before a query runs.

**So:** pass values as parameters and build names with `psycopg.sql`. Read rows by name in new code. Change the schema through `migrations.py`.
