# One web process, and an optional worker

**Status:** in use. Recorded 2026-12-22; the worker was added the same day.

**Choice:** one API process answers requests and, by default, also publishes scheduled content, runs daily jobs and sends messages. A city that wants that work off the web server runs a worker (`WORKER_REPLICAS=1`): the same image running `python -m app.worker`. There is no message queue; the database holds what is waiting. `docker-stack.yml` runs one API replica while records live on a local volume.

**How the two agree:** the worker records a heartbeat for the work it does, and the API skips that work while the heartbeat is fresh. No setting tells the API to stand down, so it cannot be left switched off with nothing to replace it. Running both at once is safe: database locks, a claim for each daily run (`monitoring/job_runs.py`), for each message (`messages/outbox.py`) and for each published packet (`agendas/packet_queue.py`).

**What it gives:** a small city still runs DocketHall on one small server with few moving parts, and a busy one can separate the slow work.

**What it costs:** the worker needs its own memory and database connections, and the API still cannot simply be scaled out.

**Left in the API:** PDF work that a request starts (accessibility checks and fixes, rendering on demand) and AI requests, because the person is waiting for the answer. The PDFs of a published agenda wait in a database queue and are made by the worker, if there is one. Long PDFs are typeset in a process of their own, so running out of memory ends that process and not the site. Error alerts stay with the process that had the error.

**Measured later:** one process carried 26 busy visitors while six 200-page packets were made, and 1,500 people reserving spots at once ([load test](../LOAD_TEST.md)). The worker therefore stays off unless a city turns it on. The tests did not run a worker.
