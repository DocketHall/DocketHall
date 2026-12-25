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


"""Proposing agenda items through the assistant, and changing the proposals."""

import pytest

from tests.support.assistant import ADMIN, done, refused, sql, staff

pytestmark = pytest.mark.usefixtures("admin_client")


@pytest.fixture()
def proposal():
    return done("propose_agenda_item", title="Dog park")["submission_id"]


def test_a_proposal_needs_a_title():
    assert refused("propose_agenda_item", title=" ") == "Proposal title is required"
    assert sql("SELECT count(*) FROM council_submissions") == [(0,)]


def test_a_proposal_that_does_not_exist_cannot_be_changed():
    assert refused("update_council_submission", submission_id=999999, title="x") == "Submission #999999 not found"


@pytest.mark.parametrize("who", [staff("agendas.submit"), {**ADMIN, "id": 999}], ids=["its owner", "another manager"])
def test_the_owner_and_agenda_managers_can_retitle_a_proposal(proposal, who):
    done("update_council_submission", who, submission_id=proposal, title="Cat park")
    assert sql("SELECT title FROM council_submissions WHERE id = %s", proposal) == [("Cat park",)]


def test_accepting_a_proposal_needs_an_agenda(proposal):
    assert refused("decide_council_submission", submission_id=proposal, decision="accept") == (
        "agenda_id is required to accept a submission"
    )
    assert sql("SELECT status FROM council_submissions WHERE id = %s", proposal) == [("pending",)]
