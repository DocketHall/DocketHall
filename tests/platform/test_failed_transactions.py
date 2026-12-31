"""Work that caught a database error cannot be saved, and must not end as if it had been."""

from contextlib import suppress
from datetime import date

import psycopg
import pytest

from tests.support.payments import sql

SAVE = "UPDATE site_settings SET footer_text = 'saved' WHERE id = 1"


def saved() -> bool:
    return sql("SELECT footer_text FROM site_settings WHERE id = 1")[0] == "saved"


def fail(conn) -> None:
    with suppress(psycopg.Error):
        conn.execute("SELECT 1 / 0")


def test_a_connection_whose_work_cannot_be_saved_raises(api_client):
    from app.db import FailedTransactionError, pool

    with pytest.raises(FailedTransactionError), pool.connection() as conn:
        conn.execute(SAVE)
        fail(conn)
    assert not saved()


def test_a_transaction_block_that_cannot_be_saved_raises(api_client):
    from app.db import FailedTransactionError, pool

    with pytest.raises(FailedTransactionError), pool.connection() as conn, conn.transaction():
        conn.execute(SAVE)
        fail(conn)
    assert not saved()


def test_work_that_failed_raises_its_own_error(api_client):
    from app.db import pool

    with pytest.raises(KeyError), pool.connection() as conn, conn.transaction():
        fail(conn)
        raise KeyError("its own")


def test_an_error_inside_a_savepoint_leaves_the_rest_to_be_saved(api_client):
    from app.db import pool

    with pool.connection() as conn, conn.transaction():
        conn.execute(SAVE)
        with suppress(psycopg.Error), conn.transaction():
            conn.execute("SELECT 1 / 0")
    assert saved()


def test_a_report_still_opens_when_the_cases_cannot_be_counted(api_client, monkeypatch):
    from app.db import pool
    from app.modules.permits.reports import operational as operational_report

    def broken(conn, *_):
        conn.execute("SELECT 1 / 0")

    monkeypatch.setattr(operational_report, "find_offer", lambda _: type("Cases", (), {"totals": staticmethod(broken)})())
    with pool.connection() as conn:
        assert operational_report._code_enforcement_totals(conn, date(2030, 1, 1), True)["total"] is None
