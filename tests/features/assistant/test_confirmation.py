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

"""Confirmation."""

from __future__ import annotations

import asyncio
import unittest
from unittest import mock
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from tests.support.assistant import ADMIN, sql
from tests.support.payments import uid
from tests.support.questions import agree


class ConfirmationTests(unittest.TestCase):
    def test_ai_confirm_token_rejects_tampering_and_cross_user_replay(self) -> None:
        from app.ai_assistant.confirmations import run_confirmed_actions, sign_action, verify_action
        from app.ai_assistant.models import AiPendingActionIn

        alice = {"id": 10, "username": "alice", "role": "admin"}
        bob = {"id": 11, "username": "bob", "role": "admin"}
        args = {"title": "Approve agenda"}
        tok = sign_action("create_todo", args, alice)

        self.assertIsNotNone(verify_action("create_todo", args, tok, alice))
        self.assertIsNone(verify_action("create_todo", {"title": "Tampered"}, tok, alice))
        self.assertIsNone(verify_action("delete_todo", args, tok, alice))
        self.assertIsNone(verify_action("create_todo", args, tok, bob))
        self.assertIsNone(verify_action("create_todo", args, "0.deadbeef", alice))

        with self.assertRaises(HTTPException) as ctx:
            run_confirmed_actions(
                [AiPendingActionIn(tool="create_todo", args={"title": "Tampered"}, confirm_token=tok)],
                alice,
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_ai_confirm_token_jti_format_and_replay_rejection(self) -> None:
        from app.ai_assistant.confirmations import run_confirmed_actions, sign_action, verify_action
        from app.ai_assistant.models import AiPendingActionIn
        from app.ai_assistant.queries import use_confirmations

        user = {"username": "clerk", "role": "staff"}
        args = {"title": "Post minutes"}
        tok1 = sign_action("create_todo", args, user)
        tok2 = sign_action("create_todo", args, user)

        parts1 = tok1.split(".")
        parts2 = tok2.split(".")
        self.assertEqual(len(parts1), 3)
        self.assertEqual(len(parts2), 3)
        self.assertNotEqual(parts1[1], parts2[1], "Each token must have a unique jti")

        parsed = verify_action("create_todo", args, tok1, user)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed[1], parts1[1])

        # Legacy 2-part token must be rejected
        self.assertIsNone(verify_action("create_todo", args, "9999999999.deadbeef", user))

        # Duplicate token inside a single request must be rejected with 409 before executing
        dup_actions = [
            AiPendingActionIn(tool="create_todo", args=args, confirm_token=tok1),
            AiPendingActionIn(tool="create_todo", args=args, confirm_token=tok1),
        ]
        with self.assertRaises(HTTPException) as ctx:
            run_confirmed_actions(dup_actions, user)
        self.assertEqual(ctx.exception.status_code, 409)

        # Replay detected by DB ON CONFLICT DO NOTHING returning no row raises 409
        fake_conn = mock.MagicMock()
        fake_conn.execute.return_value.fetchone.return_value = None
        fake_conn.transaction.return_value.__enter__.return_value = None
        fake_pool = mock.MagicMock()
        fake_pool.connection.return_value.__enter__.return_value = fake_conn

        with mock.patch("app.ai_assistant.queries.pool", fake_pool):
            with self.assertRaises(HTTPException) as ctx2:
                use_confirmations([parsed])
            self.assertEqual(ctx2.exception.status_code, 409)

    def test_confirm_ai_actions_enforces_reauth_on_pydantic_models(self):
        from app.ai_assistant.models import AiConfirmIn, AiPendingActionIn
        from app.ai_assistant.routes import confirm_ai_actions

        body = AiConfirmIn(pending_actions=[AiPendingActionIn(tool="update_user_role", args={}, confirm_token="token-1234567890")])
        with (
            patch("app.ai_assistant.routes.require_ai_module_enabled"),
            patch("app.ai_assistant.routes.require_recent_reauth", side_effect=HTTPException(status_code=403, detail="reauth")) as mock_reauth,
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(confirm_ai_actions(body, MagicMock(), {"username": "admin", "role": "admin"}))
            self.assertEqual(ctx.exception.status_code, 403)
            mock_reauth.assert_called_once()


def test_a_confirmation_lasts_fifteen_minutes(monkeypatch):
    from app.ai_assistant import confirmations

    args, now = {"title": "Post minutes"}, 1_800_000_000
    monkeypatch.setattr(confirmations.time, "time", lambda: now)
    token = confirmations.sign_action("create_todo", args, ADMIN)
    monkeypatch.setattr(confirmations.time, "time", lambda: now + 899)
    assert confirmations.verify_action("create_todo", args, token, ADMIN)
    monkeypatch.setattr(confirmations.time, "time", lambda: now + 901)
    assert not confirmations.verify_action("create_todo", args, token, ADMIN)


@pytest.mark.parametrize("tool,args", [
    ("toggle_module", {"module_id": "gallery", "enabled": False}),
    ("update_user_role", {"username": "admin", "is_active": True}),
])
def test_modules_and_accounts_need_a_recent_password_check(admin_client, tool, args):
    from app.ai_assistant.confirmations import sign_action

    me = admin_client.get("/api/me").json()

    def confirm(name, values):
        action = {"tool": name, "args": values, "confirm_token": sign_action(name, values, me)}
        return admin_client.post("/api/ai/confirm", json={"pending_actions": [action]})

    sql("UPDATE sessions SET reauthenticated_at = now() - interval '2 days'")
    assert confirm(tool, args).status_code == 403
    assert confirm("create_todo", {"title": "Order salt"}).json()["actions"]
    sql("UPDATE sessions SET reauthenticated_at = now()")
    assert confirm(tool, args).json()["actions"]


@pytest.fixture()
def asking_tool(monkeypatch):
    """A tool that asks one question, and the times it went on."""
    from app.ai_assistant import confirmations
    from app.saving.ask_first import ask_first

    went_on = []

    def execute(tool, args, user):
        ask_first("publish", "Publish the notice?", because="This emails 3 people.", button="Publish")
        went_on.append(tool)
        return {"ok": True}, {"summary": "Published"}

    monkeypatch.setattr(confirmations, "execute_tool", execute)
    return went_on


def _proposed(title, admin_client):
    from app.ai_assistant.confirmations import sign_action

    me = admin_client.get("/api/me").json()
    return {"tool": "create_todo", "args": {"title": title}, "confirm_token": sign_action("create_todo", {"title": title}, me)}


def test_a_question_reaches_the_person_who_confirms_and_the_same_confirmation_answers_it(admin_client, asking_tool):
    sent = {"pending_actions": [_proposed("a", admin_client)]}
    asked = admin_client.post("/api/ai/confirm", json=sent)
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Publish the notice?"
    assert asking_tool == []
    assert agree(admin_client, "POST", "/api/ai/confirm", json=sent).json()["reply"] == "Done: Published"
    assert asking_tool == ["create_todo"]
    assert "already been used" in admin_client.post("/api/ai/confirm", json=sent).json()["detail"]


def test_a_question_gives_back_only_the_action_it_is_about(admin_client, asking_tool):
    from app.ai_assistant.queries import release_confirmation, use_confirmations

    used, asked = ((9999999999, uid()) for _ in range(2))
    use_confirmations([used, asked])
    release_confirmation(asked[1])
    use_confirmations([asked])
    with pytest.raises(HTTPException, match="already been used"):
        use_confirmations([used])


def test_a_question_about_one_of_several_actions_is_reported_and_does_nothing(admin_client, asking_tool):
    sent = {"pending_actions": [_proposed("a", admin_client), _proposed("b", admin_client)]}
    res = admin_client.post("/api/ai/confirm", json=sent)
    assert res.json()["reply"] == "Errors: " + "; ".join(["Publish the notice? This emails 3 people."] * 2)
    assert asking_tool == []
    assert "already been used" in admin_client.post("/api/ai/confirm", json=sent).json()["detail"]
