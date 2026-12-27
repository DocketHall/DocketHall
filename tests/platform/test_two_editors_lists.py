"""Two people change one list, such as the checklist of an inspection: each line is compared on its own."""

import pytest
from tests.support.payments import make_permit, ok
from tests.support.permits import sign_up
from tests.support.questions import agree, question
from tests.support.two_editors import opened

TITLE = "This was changed after you opened it. Replace the other text with yours?"


def line(item, status="pending", note=""):
    return {"item": item, "status": status, "note": note}


A, B, C, D = map(line, ("Anchors", "Bolts", "Clips", "Drains"))
PASSED_A, FAILED_A = line("Anchors", "pass"), line("Anchors", "fail", "Two missing")


@pytest.fixture
def visit(admin_client, applicant_client, api_app):
    lee = sign_up(api_app, "admin")
    permit = make_permit(admin_client, applicant_client, status="issued")
    added = admin_client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Framing", "scheduled_date": "", "checklist": [A]}).json()
    url = f"/api/permits/{permit['id']}/inspections/{added['inspections'][0]['id']}"

    class Visit:
        def store(self, lines):
            ok(lee.patch(url, json={"checklist": lines}))

        def two_changes(self, first, theirs, mine, save=None):
            """Both open `first`; the other person has saved `theirs` when this one saves `mine`."""
            self.store(first)
            self.store(theirs)
            return (save or admin_client.patch)(url, json={"checklist": mine}, headers=opened({"checklist": first}))

        def agree(self, first, theirs, mine):
            return self.two_changes(first, theirs, mine, lambda url, **sent: agree(admin_client, "PATCH", url, **sent))

        def lines(self):
            return ok(admin_client.get(f"/api/permits/{permit['id']}"))["inspections"][0]["checklist"]

    return Visit()


@pytest.mark.parametrize(("first", "theirs", "mine", "saved"), [
    ([A, B], [PASSED_A, B], [A, line("Bolts", "pass")], [PASSED_A, line("Bolts", "pass")]),
    ([A, B], [PASSED_A, B], [PASSED_A, B], [PASSED_A, B]),  # the same answer
    ([A, B], [B], [A, line("Bolts", "pass")], [line("Bolts", "pass")]),  # what they took out stays out
    ([A, B], [PASSED_A, B], [A], [PASSED_A]),
    ([A, B], [A, C, B], [A, B, D], [A, C, B, D]),  # both added a line
    ([A, B], [A, B, C], [D, A, B], [D, A, B, C]),
    ([], [A], [B], [B, A]),
    ([A, B, C], [C, A, B], [PASSED_A, B, C], [C, PASSED_A, B]),  # they moved a line
    ([A, B, C], [PASSED_A, B, C, D], [C, B, A], [C, D, B, PASSED_A]),  # I did
])
def test_different_lines_are_put_together(visit, first, theirs, mine, saved):
    ok(visit.two_changes(first, theirs, mine))
    assert visit.lines() == saved


def test_a_line_that_both_changed_is_named_and_only_that_one_is_replaced(visit):
    change = [A, B], [FAILED_A, line("Bolts", "pass")], [PASSED_A, B]
    asked = question(visit.two_changes(*change))
    assert asked["title"] == TITLE and asked["because"][0] == "Anchors now says: “Two missing, fail”" and len(asked["because"]) == 2
    ok(visit.agree(*change))
    assert visit.lines() == [PASSED_A, line("Bolts", "pass")]


def test_a_line_that_the_other_person_took_out_is_not_put_back_without_a_yes(visit):
    asked = question(visit.two_changes([A, B], [B], [PASSED_A, B]))
    assert asked["because"][0] == "Anchors was removed."
    asked = question(visit.two_changes([A, B], [PASSED_A, B], [B]))
    assert asked["because"][0] == "Anchors now says: “pass”"


def test_a_list_with_one_name_twice_is_compared_as_one(visit):
    asked = question(visit.two_changes([A, A], [PASSED_A, A], [A, FAILED_A]))
    assert asked["because"][0] == "Checklist was changed."
    # Where theirs has names, the question says which line they changed.
    asked = question(visit.two_changes([A, B], [PASSED_A, B], [B, B]))
    assert asked["because"][0] == "Anchors now says: “pass”"


def test_a_line_that_a_colleague_answered_counts_as_the_reason(visit, admin_client):
    def fail(url, json, headers):
        return agree(admin_client, "PATCH", url, json={**json, "result": "failed"}, headers=headers)

    # Without that line, nothing would say what must be corrected.
    ok(visit.two_changes([A, B], [FAILED_A, B], [A, line("Bolts", "pass")], fail))
    assert visit.lines() == [FAILED_A, line("Bolts", "pass")]
