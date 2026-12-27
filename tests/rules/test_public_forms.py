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

"""Every public form ends in the same way, with the number that the person needs later."""

import os
import re
from pathlib import Path

from tests.support.paths import REPO


# What anybody may send that is not a form a person fills in and then waits for an answer to.
_NOT_A_FORM = {
    "one press, with its result beside it": {
        "/api/docs/feedback", "/api/gallery/public/photos/{photo_id}/like", "/api/agendas/public/speaker-signups/cancel",
        "/api/ai/public/command/stream",
    },
    "a step of signing in": {
        "/api/demo-login", "/api/login", "/api/register", "/api/password-reset/check", "/api/password-reset/confirm",
        "/api/password-reset/request",
    },
    "a link in an email": {
        "/api/calendar/reservations/public/confirm", "/api/calendar/spots/public/confirm", "/api/subscriptions/confirm",
        "/api/subscriptions/unsubscribe",
    },
    "leads to a page of its own, which shows the order": {
        "/api/calendar/spots/public/orders", "/api/calendar/spots/public/orders/{order_number}/details",
        "/api/calendar/spots/public/orders/{order_number}/extend", "/api/calendar/spots/public/orders/{order_number}/pay-later",
        "/api/payments/checkout", "/api/payments/verify-session",
    },
    "a file that goes with a form just sent": {"/api/complaints/work-orders/public/photo", "/api/complaints/{complaint_id}/documents"},
    "sent by another computer": {"/api/payments/webhook", "/api/utilities/mail-webhook", "/api/platform/tenants"},
}


def _screens_without_confirmation(routes, sources):
    """The routes whose sender does not lead to SentConfirmation, in its own file, one that it uses, or one that uses it within two steps."""
    imports = {
        name: {str((Path(name).parent / found).with_suffix("")) for found in re.findall(r"from '(\.[^']+)'", text)}
        for name, text in sources.items()
    }
    imports = {name: {os.path.normpath(target) for target in targets} for name, targets in imports.items()}
    missing = []
    for route in routes:
        url = re.compile(re.sub(r"\\\{\w+\\\}", r"\\$\\{[^}]+\\}", re.escape(route)) + r"['`]")
        near = {name for name, text in sources.items() if url.search(text)}
        assert near, f"No screen sends to {route}"
        shown = {name for name in sources if any(str(Path(name).with_suffix("")) in imports[n] for n in near)}
        for _ in range(2):
            near |= {name for name, targets in imports.items() if targets & {str(Path(n).with_suffix("")) for n in near}}
        if not any("<SentConfirmation" in sources[name] for name in near | shown):
            missing.append(route)
    return missing


def test_every_public_form_ends_in_the_same_confirmation():
    listed = (REPO / "tests/platform/route_access.txt").read_text(encoding="utf-8").split("[everyone]")[1].split("\n[")[0]
    open_to_all = set(re.findall(r"^POST (\S+)", listed, re.M))
    not_forms = set().union(*_NOT_A_FORM.values())
    assert not_forms <= open_to_all, "These routes are gone"
    web = REPO / "web" / "src"
    sources = {
        str(p.relative_to(web)): p.read_text(encoding="utf-8") for p in web.rglob("*.ts*") if "__tests__" not in p.parts
    }
    forms = sorted(open_to_all - not_forms) + ["/api/agendas/public/{agenda_id}/comments"]  # for people with an account
    assert _screens_without_confirmation(forms, sources) == [], "Show core/SentConfirmation once the form was sent"
    plain = {name: text.replace("<SentConfirmation", "<div") for name, text in sources.items()}
    assert _screens_without_confirmation(forms, plain) == forms, "The check no longer finds a form without it"
