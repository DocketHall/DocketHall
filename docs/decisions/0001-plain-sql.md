# Plain SQL, no ORM

**Status:** in use. Recorded 2026-12-22 from the code; the original discussion was not written down.

**Choice:** the API writes SQL and runs it with `psycopg`.

**What it gives:** the query that runs is the query in the code, PostgreSQL features are available directly, and there is one less large dependency.

**What it costs:** Python cannot check a query. A test does it instead: `tests/platform/test_queries_fit_the_tables.py` works out the text of every query in the app and has PostgreSQL read it against the real tables, without running it. A wrong table, column or function fails the build, also in code that no other test runs. It does not know the Python type of a value, so a number given where text belongs still shows only when the query runs.

**So:** pass values as parameters and build names with `psycopg.sql`. Read rows by name; the backend tests fail if a row of several columns is read by position. Change the schema through a migration. When the test cannot work out the text of a query, give it an example of what the query is made from.
