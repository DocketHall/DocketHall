import pytest

from tests.support.rows import row


def test_a_row_reads_by_name_and_by_position():
    found = row(id=7, title="Deck")
    assert (found["id"], found["title"], found[1]) == (7, "Deck", "Deck")
    assert found == (7, "Deck")
    with pytest.raises(KeyError):
        found["missing"]
