"""Amounts of money that were once kept as text: what an upgrade makes of them, and what a restore does with older ones."""
from dataclasses import replace

import pytest

from app.db import pool
from app.schema_changes.text_to_cents import OldAmount, TextToCents, one_amount
from tests.support.payments import sql


def _with_deposit(text):
    from app.values.money import read_cents

    fee, _, deposit = text.partition(" + ")
    return {"fee_cents": read_cents(fee), "deposit_cents": read_cents(deposit.removesuffix(" deposit")) or 0}


CHANGE = TextToCents(version="0001", name="rents", amounts=(
    OldAmount("rents", "fee", (("fee_cents", "BIGINT CHECK (fee_cents >= 0)"), ("deposit_cents", "BIGINT NOT NULL DEFAULT 0")), _with_deposit),
    OldAmount("rents", "bond", (("bond_cents", "BIGINT"),), one_amount("bond_cents")),
))


@pytest.fixture()
def conn(api_client):
    with pool.connection() as conn:
        conn.execute("CREATE TABLE rents (id BIGSERIAL PRIMARY KEY, fee TEXT NOT NULL DEFAULT '', bond TEXT NOT NULL DEFAULT '')")
        yield conn
        conn.rollback()


def _add(conn, *rents):
    for fee, bond in rents:
        conn.execute("INSERT INTO rents (fee, bond) VALUES (%s, %s)", (fee, bond))


def _found(conn):
    return [tuple(row) for row in conn.execute("SELECT fee_cents, deposit_cents, bond_cents FROM rents ORDER BY id").fetchall()]


def test_texts_become_cents_and_an_empty_one_no_amount(conn):
    _add(conn, ("$1,234.50", ""), (" 50 + $100.00 deposit ", "$5"), ("", "$0.00"))
    assert CHANGE.check(conn) == []
    CHANGE.apply(conn)
    CHANGE.apply(conn)  # once more changes nothing
    assert _found(conn) == [(123450, 0, None), (5000, 10000, 500), (None, 0, 0)]
    assert not CHANGE.amounts[0].is_there(conn) and not CHANGE.amounts[1].is_there(conn)
    assert CHANGE.check(conn) == []


def test_what_cannot_be_read_is_named_before_and_logged_after(conn):
    _add(conn, ("ask the clerk", "$5"))
    assert CHANGE.check(conn) == ["rents 1: fee is 'ask the clerk', which is not an amount"]
    CHANGE.apply(conn)
    assert _found(conn) == [(None, 0, 500)]
    assert [tuple(row) for row in conn.execute(
        "SELECT target_type, target_id, summary FROM core_audit_log WHERE action = 'system.removed_unreadable_amount'"
    ).fetchall()] == [("rents", "1", "Removed 'ask the clerk' from fee: it is not an amount")]


def test_words_can_go_to_a_note_and_a_text_that_nobody_is_asked_about(conn):
    conn.execute("ALTER TABLE rents ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    _add(conn, ("by size", "none"), ("$5", "$5"))
    conn.execute("UPDATE rents SET note = 'Ask' WHERE id = 1")
    fee, bond = CHANGE.amounts
    change = TextToCents(version="9002", name="rents_with_notes", amounts=(replace(fee, words_to="note"), replace(bond, ask=False)))
    assert change.check(conn) == []
    change.apply(conn)
    assert _found(conn) == [(None, 0, None), (500, 0, 500)]
    assert [row[0] for row in conn.execute("SELECT note FROM rents ORDER BY id").fetchall()] == ["by size · Ask", ""]
    assert [row[0] for row in conn.execute(
        "SELECT summary FROM core_audit_log WHERE action = 'system.removed_unreadable_amount'"
    ).fetchall()] == ["Removed 'none' from bond: it is not an amount"]


def test_a_restore_brings_the_old_columns_back(conn):
    CHANGE.apply(conn)
    CHANGE.make_way(conn)
    assert (CHANGE.older_columns("rents"), CHANGE.older_columns("permits")) == (["fee", "bond"], [])
    _add(conn, ("$20.00 + $5.00 deposit", ""))
    CHANGE.apply(conn)
    assert _found(conn) == [(2000, 500, None)]
    assert sql("SELECT 1") == (1,)
