"""Roll call lists the people who sit on the meeting's body."""
from tests.support.payments import ok, sql


def test_the_roster_is_the_seats_of_the_body(admin_client):
    for name, vacant, order in (("Ann Lee", False, 1), ("Bo Ruiz", False, 2), ("", True, 3)):
        sql("INSERT INTO city_board_members (board_name, member_name, is_vacant, sort_order) VALUES ('City Council', %s, %s, %s)",
            name, vacant, order)
    found = ok(admin_client.get("/api/agendas/council-members", params={"body": "city council"}))
    assert found == {"members": ["Ann Lee", "Bo Ruiz"], "seated": True}
