# A PostgreSQL schema for each city

**Status:** in use. Recorded 2026-12-22 from the code; the original discussion was not written down.

**Choice:** one database, with a schema for each city, instead of a `city_id` column on every table or a database for each city.

**What it gives:** queries do not filter by city, so a forgotten filter cannot show another city's rows. A single-city install is simply the `public` schema.

**What it costs:** table setup and migrations run once for every city, so startup grows with the number of cities. The separation depends on the `search_path`, and all cities share one database login.

**So:** get connections from `db.pool`, set the tenant context in background work, and use `get_storage_client()` for files.
