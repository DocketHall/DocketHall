"""Which process does the server's own work: the web server, or a worker while one is running."""

import asyncio
import threading

import pytest

from app import background, worker
from app.messages import outbox
from app.monitoring import job_runs
from tests.support.payments import sql


def test_work_is_off_under_test_unless_asked_for(monkeypatch):
    monkeypatch.setenv("DOCKETHALL_TEST_PG", "1")
    monkeypatch.delenv("DAILY_DIGEST_ENABLED", raising=False)
    monkeypatch.delenv("OUTBOX_DISPATCH_ENABLED", raising=False)
    assert background.configured() == (False, False)
    monkeypatch.setenv("DAILY_DIGEST_ENABLED", "true")
    assert background.configured() == (True, False)


def test_work_is_on_by_default_and_can_be_switched_off(monkeypatch):
    monkeypatch.delenv("DOCKETHALL_TEST_PG", raising=False)
    monkeypatch.delenv("DAILY_DIGEST_ENABLED", raising=False)
    monkeypatch.setenv("OUTBOX_DISPATCH_ENABLED", "false")
    assert background.configured() == (True, False)


@pytest.fixture()
def ran(monkeypatch):
    """Which of the scheduled runs were started."""
    calls: list[str] = []
    monkeypatch.setattr(background, "run_daily_jobs_for_all_tenants", lambda *_: calls.append("daily"))
    monkeypatch.setattr(background, "run_minute_jobs_for_all_tenants", lambda *_: calls.append("minute"))
    return calls


def web() -> background.BackgroundWork:
    return background.BackgroundWork(jobs=True, send_messages=True)


def a_worker(**kinds) -> background.BackgroundWork:
    return background.BackgroundWork(**{"jobs": True, "send_messages": True, **kinds}, is_worker=True)


def test_the_web_server_does_the_work_when_there_is_no_worker(api_client, ran):
    web().daily()
    web().every_minute()
    assert ran == ["daily", "minute"]
    assert web().may_send()


def test_the_web_server_leaves_the_work_to_a_running_worker(api_client, ran):
    a_worker().beat()
    web().daily()
    web().every_minute()
    assert ran == [] and not web().may_send()
    a_worker().daily()
    a_worker().every_minute()
    assert ran == ["daily", "minute"] and a_worker().may_send()


def test_the_web_server_takes_the_work_back_from_a_worker_that_stopped(api_client, ran):
    a_worker().beat()
    sql("UPDATE core_job_runs SET last_run_at = now() - interval '5 minutes' WHERE job_key LIKE 'worker_heartbeat:%%'")
    web().daily()
    assert ran == ["daily"] and web().may_send()


def test_the_web_server_keeps_the_work_a_worker_has_switched_off(api_client, ran):
    a_worker(jobs=False).beat()
    web().daily()
    assert ran == ["daily"] and not web().may_send()


def test_no_daily_run_is_claimed_once_the_process_is_stopping(api_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "")
    sql("DELETE FROM core_job_runs")
    background.run_daily_jobs_for_all_tenants(lambda: True)
    assert sql("SELECT count(*) FROM core_job_runs")[0] == 0


def test_stopping_waits_for_the_job_in_progress(monkeypatch):
    started, release, done = threading.Event(), threading.Event(), []

    def slow(_self):
        started.set()
        release.wait(10)
        done.append(True)

    monkeypatch.setattr(background, "DAILY_JOB_CHECK_SECONDS", 0.01)
    monkeypatch.setattr(background.BackgroundWork, "daily", slow)

    async def scenario():
        work = background.BackgroundWork(jobs=True, send_messages=False, log_metrics=False)
        work.start()
        assert await asyncio.to_thread(started.wait, 10)
        stopping = asyncio.create_task(work.stop())
        await asyncio.sleep(0.05)
        assert not stopping.done()
        release.set()
        await stopping

    asyncio.run(scenario())
    assert done == [True]


def test_the_dispatcher_sends_nothing_while_it_may_not(monkeypatch):
    asked, sent = threading.Event(), []

    def may_send() -> bool:
        asked.set()
        return False

    monkeypatch.setattr(outbox, "_POLL_SECONDS", 0.01)
    monkeypatch.setattr(outbox, "_dispatch_all_tenants", lambda _workers: sent.append(True) or 0)
    outbox.start_dispatcher(may_send)
    try:
        assert asked.wait(10)
    finally:
        outbox.stop_dispatcher()
    assert sent == []


def test_the_worker_reports_that_it_is_alive_and_stops_when_told(monkeypatch, tmp_path):
    beats = []
    monkeypatch.setattr(worker.startup, "prepare", lambda: None)
    monkeypatch.setattr(worker.pool, "close", lambda: None)
    monkeypatch.setattr(worker.background, "configured", lambda: (False, False))
    monkeypatch.setattr(worker.background.BackgroundWork, "beat", lambda _self: beats.append(True))
    monkeypatch.setattr(worker, "alive_file", lambda: tmp_path / "alive")
    monkeypatch.setattr(background, "metrics", type("Quiet", (), {"LOG_SECONDS": 3600}))

    async def scenario():
        stop = asyncio.Event()
        running = asyncio.create_task(worker.run(stop))
        while not beats:
            await asyncio.sleep(0.01)
        stop.set()
        await asyncio.wait_for(running, 10)

    asyncio.run(scenario())
    assert (tmp_path / "alive").exists()


def test_a_heartbeat_is_not_a_daily_run(api_client):
    job_runs.record_heartbeat(background.JOBS_HEARTBEAT)
    assert job_runs.seen_within(background.JOBS_HEARTBEAT, 90)
    assert not job_runs.seen_within(background.OUTBOX_HEARTBEAT, 90)
