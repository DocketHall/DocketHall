# One web process does everything

**Status:** in use. Recorded 2026-12-22 from the code; the original discussion was not written down.

**Choice:** one API process answers requests and also publishes scheduled content, runs daily jobs and sends messages. There is no separate worker or message queue. `docker-stack.yml` runs one replica while records live on a local volume.

**What it gives:** a small city runs DocketHall on one small server with few moving parts.

**What it costs:** slow work competes with page requests, and the API cannot simply be scaled out.

**So:** anything that must survive a restart is saved in the database first (`outbox.py`, `job_runs.py`). Scheduled jobs take a database lock. Moving work to a worker is in Phase 4 of the [engineering checklist](../ENGINEERING_CHECKLIST.md); measure the load first.
