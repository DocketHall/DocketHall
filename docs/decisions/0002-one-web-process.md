# One web process, and an optional worker

**Status:** in use. Recorded 2026-12-22; the worker was added the same day.

**Choice:** one API process answers requests and, by default, also publishes scheduled content, runs daily jobs and sends messages. A city that wants that work off the web server runs a worker (`WORKER_REPLICAS=1`): the same image running `python -m app.worker`. There is no message queue; the database holds what is waiting. `docker-stack.yml` runs one API replica while records live on a local volume.

**How the two agree:** the worker records a heartbeat for the work it does, and the API skips that work while the heartbeat is fresh. No setting tells the API to stand down, so it cannot be left switched off with nothing to replace it. Running both at once is safe: database locks, a claim for each daily run (`job_runs.py`) and a claim for each message (`outbox.py`).

**What it gives:** a small city still runs DocketHall on one small server with few moving parts, and a busy one can separate the slow work.

**What it costs:** the worker needs its own memory and database connections, and the API still cannot simply be scaled out.

**Left in the API:** PDF work that a request starts (accessibility checks and fixes, rendering on demand, warming an agenda's PDFs after staff finalize it) and AI requests. The person is waiting for the answer, or it would need a queue and screens that poll; neither exists. Error alerts stay with the process that had the error.

**Not measured:** the load was not measured first, so the worker is off unless a city turns it on.
