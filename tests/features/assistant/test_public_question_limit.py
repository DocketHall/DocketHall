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

"""The assistant on the public front page answers each visitor only so often."""

import pytest

from tests.support.platform import browser
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401


@pytest.fixture()
def public_assistant(api_client, monkeypatch):
    from app.ai_assistant import routes
    from app.rate_limit import rate_limiter

    monkeypatch.setattr(routes, "is_module_enabled", lambda _module: True)
    monkeypatch.setattr(routes, "is_feature_enabled", lambda *_: True)
    monkeypatch.setattr(routes, "_run_ai_command", lambda *_, **__: {"reply": "Hello"})
    monkeypatch.setattr(routes, "_sse_ai_stream", lambda *_, **__: {"reply": "Hello"})
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.mark.parametrize("path", ["command", "command/stream"])
def test_a_visitor_is_asked_to_wait_after_twenty_questions(public_assistant, path):
    visitor = browser()
    answers = [visitor.post(f"/api/ai/public/{path}", json={"prompt": "Hello"}) for _ in range(21)]
    assert [a.status_code for a in answers] == [200] * 20 + [429]
    assert int(answers[-1].headers["retry-after"]) > 0
