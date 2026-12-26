"""Roll call lists the people who sit on the meeting's body."""
from tests.support.payments import ok, sql


def test_the_roster_is_the_seats_of_the_body(admin_client):
    for name, vacant, order in (("Ann Lee", False, 1), ("Bo Ruiz", False, 2), ("", True, 3)):
        sql("INSERT INTO city_board_members (board_name, member_name, is_vacant, sort_order) VALUES ('City Council', %s, %s, %s)",
            name, vacant, order)
    found = ok(admin_client.get("/api/agendas/council-members", params={"body": "city council"}))
    assert found == {"members": ["Ann Lee", "Bo Ruiz"], "seated": True}


def seat(board, name, vacant=False):
    sql("INSERT INTO city_board_members (board_name, member_name, is_vacant) VALUES (%s, %s, %s)", board, name, vacant)


def listed(name, department, elected=True):
    sql("INSERT INTO city_directory_entries (name, department, is_elected) VALUES (%s, %s, %s)", name, department, elected)


def test_only_the_filled_seats_of_that_board_are_listed(admin_client):
    for board, name, vacant in (("Parks", "Ann Lee", False), ("Parks", "Old Member", True), ("Library", "Cy Fox", False)):
        seat(board, name, vacant)
    found = ok(admin_client.get("/api/agendas/council-members", params={"body": "Parks"}))
    assert found == {"members": ["Ann Lee"], "seated": True}


def test_a_board_with_only_blank_seats_lists_its_elected_officials(admin_client):
    seat("Parks", "")
    listed("Dee Park", "parks")
    listed("Staff Person", "Parks", elected=False)
    listed("Mayor Ray", "City Council")
    found = ok(admin_client.get("/api/agendas/council-members", params={"body": "Parks"}))
    assert found == {"members": ["Dee Park"], "seated": True}


def test_no_body_has_no_seats(admin_client):
    from app.modules.agendas.listings import body_seats

    listed("Loose Entry", "")  # an elected person with no department is on no body
    assert body_seats("  ") == []
