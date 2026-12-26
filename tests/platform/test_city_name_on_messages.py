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

"""Emails and texts carry the city's name, not the software's."""

import json

import pytest

from tests.support.payments import sql


@pytest.fixture()
def queued(api_client):
    """Save one message as a feature does, and read back what will be sent."""
    from app import outbox
    from app.crypto import decrypt_secret
    from app.db import pool

    def save(kind, payload, subject):
        with pool.connection() as conn:
            outbox.enqueue(conn, kind, payload, label="test", recipient="pat@example.com", subject=subject)
        row = sql("SELECT subject, payload FROM core_outbox ORDER BY id DESC LIMIT 1")
        return row[0], json.loads(decrypt_secret(row[1]))

    return save


def name_city(title, name=""):
    sql("INSERT INTO site_settings (id, city_title, city_name) VALUES (1, %s, %s) "
        "ON CONFLICT (id) DO UPDATE SET city_title = EXCLUDED.city_title, city_name = EXCLUDED.city_name", title, name)


def test_the_city_is_named_on_the_subject_and_at_the_end(queued):
    name_city(" Oakridge \n City ")
    subject, sent = queued("email", {"subject": "[DocketHall] Permit 7", "body": "Hello"}, "[DocketHall] Permit 7")
    assert subject == sent["subject"] == "[Oakridge City] Permit 7"
    assert sent["body"] == "Hello\n\nOakridge City"


def test_the_printed_city_name_is_used_without_a_title(queued):
    name_city("", "City of Oakridge")
    subject, sent = queued("email", {"subject": "[DocketHall SLA Escalation] Late", "body": "Hi"}, "[DocketHall SLA Escalation] Late")
    assert subject == sent["subject"] == "[City of Oakridge SLA Escalation] Late"


def test_a_text_message_names_the_city(queued):
    name_city("Oakridge")
    subject, sent = queued("sms", {"subject": "[DocketHall] News", "message": "x"}, "[DocketHall] News")
    assert (subject, sent) == ("[Oakridge] News", {"subject": "[Oakridge] News", "message": "x"})


def test_other_subjects_are_left_alone(queued):
    name_city("Oakridge")
    subject, _ = queued("email", {"subject": "About DocketHall", "body": "x"}, "About DocketHall")
    assert subject == "About DocketHall"


def test_nothing_changes_without_a_city_name_or_for_webhooks(queued):
    name_city("")
    message = {"subject": "[DocketHall] News", "body": "x"}
    assert queued("email", message, "[DocketHall] News") == ("[DocketHall] News", message)
    name_city("Oakridge")
    hook = {"url": "https://hook.example", "body": "{}"}
    assert queued("webhook", hook, "[DocketHall] event") == ("[DocketHall] event", hook)
