# Plain SQL, no ORM

**Status:** in use. Recorded 2026-12-22 from the code; the original discussion was not written down.

**Choice:** the API writes SQL and runs it with `psycopg`.

**What it gives:** the query that runs is the query in the code, PostgreSQL features are available directly, and there is one less large dependency.

**What it costs:** nothing checks column names before a query runs.

**So:** pass values as parameters and build names with `psycopg.sql`. Read rows by name; the backend tests fail if a row of several columns is read by position. Change the schema through `migrations.py`.
