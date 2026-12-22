# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Mail and webhooks are sent in the background, a few at a time, from a waiting line of limited length."""

import threading
import time

import pytest

from tests.support.payments import sql

LONGEST_LINE = 64
AT_ONCE = 4


class Mail:
    @staticmethod
    def parts():
        from app import integrations

        return integrations._EMAIL_EXECUTOR, integrations._EMAIL_QUEUE_SEM

    @staticmethod
    def add(monkeypatch, work):
        from app import integrations

        return lambda: integrations._submit_background_email(work, "test")


class Webhooks:
    @staticmethod
    def parts():
        from app import webhooks

        return webhooks._WEBHOOK_EXECUTOR, webhooks._WEBHOOK_QUEUE_SEM

    @staticmethod
    def add(monkeypatch, work):
        from app import webhooks

        sql("INSERT INTO outbound_webhooks (name, target_url, events) VALUES ('Hook', 'https://hooks.example.com', '[\"*\"]')")
        monkeypatch.setattr(webhooks, "_send_single_delivery", lambda *_: work())
        return lambda: webhooks.dispatch_webhook_event("permit.created", {"id": 1})


@pytest.fixture(params=[Mail, Webhooks])
def queue(request, api_client):
    return request.param


@pytest.fixture()
def waiting(queue, monkeypatch):
    """The jobs handed to the background, which do not run until the test runs them."""
    jobs = []
    monkeypatch.setattr(queue.parts()[0], "submit", lambda job, *args: jobs.append(lambda: job(*args)))
    yield jobs
    for job in jobs:
        try:
            job()
        except OSError:
            pass


def test_the_line_is_limited_and_a_finished_job_makes_room(queue, waiting, monkeypatch):
    add = queue.add(monkeypatch, lambda: None)
    for _ in range(LONGEST_LINE + 3):
        add()
    assert len(waiting) == LONGEST_LINE
    waiting.pop(0)()
    for _ in range(2):
        add()
    assert len(waiting) == LONGEST_LINE


def test_a_job_that_fails_makes_room_too(queue, waiting, monkeypatch):
    def fail():
        raise OSError("connection lost")

    add = queue.add(monkeypatch, fail)
    for _ in range(LONGEST_LINE):
        add()
    try:
        waiting.pop(0)()
    except OSError:
        pass
    add()
    assert len(waiting) == LONGEST_LINE


def test_a_job_that_cannot_be_started_makes_room(queue, monkeypatch):
    executor, _ = queue.parts()
    add = queue.add(monkeypatch, lambda: None)

    def closed(*_):
        raise RuntimeError("cannot schedule new futures after shutdown")

    with monkeypatch.context() as broken:
        broken.setattr(executor, "submit", closed)
        for _ in range(LONGEST_LINE + 1):
            with pytest.raises(RuntimeError, match="after shutdown"):
                add()


def test_only_a_few_run_at_once(queue, monkeypatch):
    lock, finish = threading.Lock(), threading.Event()
    started, ended = [], []

    def work():
        with lock:
            started.append(1)
        finish.wait(20)
        with lock:
            ended.append(1)

    add = queue.add(monkeypatch, work)
    try:
        for _ in range(AT_ONCE + 3):
            add()
        _until(lambda: len(started) == AT_ONCE)
        time.sleep(0.3)
        assert len(started) == AT_ONCE
    finally:
        finish.set()
    _until(lambda: len(ended) == AT_ONCE + 3)


def _until(reached):
    deadline = time.monotonic() + 15
    while not reached():
        assert time.monotonic() < deadline
        time.sleep(0.02)
