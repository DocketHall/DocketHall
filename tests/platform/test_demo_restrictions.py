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

"""What visitors of a public demo site may change. Everything else is refused."""

import pytest

from tests.support.platform import operations
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401

# Practising with sample data. A new route is refused in a demo or added here on purpose.
ALLOWED = """
    POST /api/agendas
    POST /api/agendas/backlog
    PATCH /api/agendas/backlog/{item_id}
    POST /api/agendas/backlog/{item_id}/assign
    POST /api/agendas/council/submissions
    PATCH /api/agendas/council/submissions/{sub_id}
    POST /api/agendas/council/submissions/{sub_id}/accept
    POST /api/agendas/council/submissions/{sub_id}/decline
    POST /api/agendas/council/submissions/{sub_id}/documents/{doc_id}/approve
    POST /api/agendas/council/submissions/{sub_id}/documents/{doc_id}/decline
    POST /api/agendas/doc-templates
    PATCH /api/agendas/doc-templates/{tpl_id}
    POST /api/agendas/next-meeting
    POST /api/agendas/ordinances
    PATCH /api/agendas/ordinances/{ordinance_id}
    POST /api/agendas/past-meetings/read-names
    POST /api/agendas/public/{agenda_id}/comments
    POST /api/agendas/public/{agenda_id}/speakers
    PATCH /api/agendas/{agenda_id}
    POST /api/agendas/{agenda_id}/cancel
    POST /api/agendas/{agenda_id}/clone
    PATCH /api/agendas/{agenda_id}/comments/{comment_id}
    POST /api/agendas/{agenda_id}/generate-minutes-draft
    POST /api/agendas/{agenda_id}/items
    POST /api/agendas/{agenda_id}/items/reorder
    PATCH /api/agendas/{agenda_id}/items/{item_id}
    POST /api/agendas/{agenda_id}/items/{item_id}/motions
    POST /api/agendas/{agenda_id}/shared-vote
    PATCH /api/agendas/{agenda_id}/items/{item_id}/motions/{motion_id}
    POST /api/agendas/{agenda_id}/items/{item_id}/move
    POST /api/agendas/{agenda_id}/items/{item_id}/move-to-backlog
    POST /api/agendas/{agenda_id}/late-items
    PATCH /api/agendas/{agenda_id}/live-board
    POST /api/agendas/{agenda_id}/save-template
    POST /api/agendas/{agenda_id}/sections/move
    POST /api/agendas/{agenda_id}/speakers
    PATCH /api/agendas/{agenda_id}/speakers/{speaker_id}
    POST /api/agendas/{agenda_id}/uncancel
    POST /api/ai/command/stream
    POST /api/ai/confirm
    POST /api/ai/permits/{permit_id}/evaluate
    POST /api/ai/public/command/stream
    POST /api/blog/public/posts/{post_id}/comments
    POST /api/calendar/programs/{program_id}/register
    POST /api/calendar/reservations/public
    POST /api/calendar/reservations/public/confirm
    PATCH /api/calendar/spots/bookings/{booking_id}
    PATCH /api/calendar/spots/groups/{group_id}
    POST /api/calendar/spots/maps
    PATCH /api/calendar/spots/maps/{map_id}
    POST /api/calendar/spots/maps/{map_id}/groups
    POST /api/calendar/spots/maps/{map_id}/waitlist
    POST /api/calendar/spots/orders
    POST /api/calendar/spots/orders/{order_id}/payment
    POST /api/calendar/spots/periods
    PUT /api/calendar/spots/periods/{period_id}
    POST /api/calendar/spots/periods/{period_id}/copy
    PATCH /api/calendar/spots/spots/{spot_id}
    PATCH /api/calendar/spots/waitlist/{entry_id}
    POST /api/codification/sections/bulk-action
    POST /api/complaints
    POST /api/complaints/assets
    POST /api/complaints/assets/generate-pm-orders
    PATCH /api/complaints/assets/{asset_id}
    POST /api/complaints/public
    PUT /api/complaints/settings
    POST /api/complaints/work-orders
    POST /api/complaints/work-orders/public
    PATCH /api/complaints/work-orders/{wo_id}
    PATCH /api/complaints/{complaint_id}
    POST /api/complaints/{complaint_id}/messages
    POST /api/complaints/{complaint_id}/nov
    POST /api/complaints/{complaint_id}/reinspections
    POST /api/demo-login
    POST /api/forms/public/{form_id}/submit
    POST /api/gallery/public/photos/{photo_id}/like
    POST /api/login
    POST /api/logout
    DELETE /api/mcp
    POST /api/notices/public/{notice_id}/respond
    POST /api/notifications/resolve
    POST /api/notifications/resolve-all
    POST /api/payments/bills
    POST /api/payments/bills/apply-late-fees
    PATCH /api/payments/bills/{bill_id}
    POST /api/payments/bills/{bill_id}/record-payment
    POST /api/payments/bills/{bill_id}/refund
    POST /api/payments/bills/{bill_id}/reopen
    POST /api/payments/public/bills/contest
    POST /api/payments/reversals/{reversal_id}/resolve
    POST /api/payments/unapplied/{payment_id}/resolve
    POST /api/payments/webhook
    POST /api/pdf/check
    POST /api/pdf/verapdf
    POST /api/permits
    POST /api/permits/admin/types
    PATCH /api/permits/admin/types/{type_id}
    POST /api/permits/admin/uses
    PATCH /api/permits/admin/uses/{use_id}
    POST /api/permits/compliance-programs
    PATCH /api/permits/compliance-programs/{prog_id}
    POST /api/permits/compliance-programs/{prog_id}/certificate
    POST /api/permits/compliance-programs/{prog_id}/record-inspection
    POST /api/permits/contractors
    PATCH /api/permits/contractors/{contractor_id}
    PATCH /api/permits/contractors/{contractor_id}/documents/{doc_id}/supersede
    POST /api/permits/parcels
    PATCH /api/permits/parcels/{parcel_pk}
    PUT /api/permits/reports/doli/config
    PATCH /api/permits/{permit_id}
    POST /api/permits/{permit_id}/agency-approvals
    PATCH /api/permits/{permit_id}/agency-approvals/{approval_id}
    PUT /api/permits/{permit_id}/as-built/criteria
    POST /api/permits/{permit_id}/as-built/review
    POST /api/permits/{permit_id}/certificate-of-occupancy
    POST /api/permits/{permit_id}/conditions
    PATCH /api/permits/{permit_id}/conditions/{condition_id}
    PATCH /api/permits/{permit_id}/draft
    POST /api/permits/{permit_id}/fees
    POST /api/permits/{permit_id}/fees/calculate
    PATCH /api/permits/{permit_id}/fees/{entry_id}
    POST /api/permits/{permit_id}/inspections
    PATCH /api/permits/{permit_id}/inspections/{insp_id}
    POST /api/permits/{permit_id}/inspections/{insp_id}/cancel
    POST /api/permits/{permit_id}/links
    POST /api/permits/{permit_id}/messages
    POST /api/permits/{permit_id}/push-to-agenda
    POST /api/permits/{permit_id}/reinstate
    POST /api/permits/{permit_id}/renew
    POST /api/permits/{permit_id}/resubmit
    POST /api/permits/{permit_id}/revoke
    POST /api/permits/{permit_id}/register-contractor
    POST /api/permits/{permit_id}/send-for-review
    POST /api/permits/{permit_id}/submit
    PUT /api/permits/{permit_id}/watchers
    POST /api/permits/{permit_id}/withdraw
    POST /api/permits/{permit_id}/workflow
    PATCH /api/permits/{permit_id}/workflow/{step_id}
    POST /api/platform/tenants
    PATCH /api/platform/tenants/{slug}
    POST /api/docs/feedback
    POST /api/reauth
    POST /api/records/requests/public
    POST /api/session/extend
    POST /api/subscriptions/confirm
    POST /api/subscriptions/subscribe
    POST /api/subscriptions/unsubscribe
    POST /api/utilities/accounts
    PATCH /api/utilities/accounts/{account_id}
    POST /api/utilities/accounts/{account_id}/approve
    POST /api/utilities/accounts/{account_id}/transfer
    POST /api/utilities/calculate
    POST /api/utilities/generate-bill
    POST /api/utilities/mail-webhook
    PUT /api/utilities/settings
"""


@pytest.fixture()
def answers(api_app, admin_client, monkeypatch):
    """Each operation that could change something, and what a demo site answers its administrator."""
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr("app.registry.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: True)
    changes = operations(api_app, "POST", "PUT", "PATCH", "DELETE")
    changes.sort(key=lambda op: op.path == "/api/logout")  # last, because it ends the session
    return [(op, op.send(admin_client)) for op in changes]


def _refused(res):
    return res.status_code == 403 and "demo" in res.json()["detail"].lower()


def test_a_demo_site_refuses_every_change_that_is_not_listed(answers):
    allowed = {f"{method} {line.split()[-1]}" for line in ALLOWED.strip().splitlines() for method in line.split()[:-1]}
    changed = {op.name for op, res in answers if not _refused(res)}
    assert changed - allowed == set(), "not refused in a demo"
    assert allowed - changed == set(), "listed, but refused in a demo or gone"


def test_a_demo_site_deletes_nothing_and_stores_no_files(answers):
    checked_only = {
        "POST /api/pdf/check", "POST /api/pdf/verapdf",  # the file is read and thrown away
        "DELETE /api/mcp",  # always returns 405; stateless endpoint
    }
    kept_from = [(op, res) for op, res in answers if op.method == "DELETE" or op.file_fields]
    assert len(kept_from) > 100
    assert {op.name for op, res in kept_from if not _refused(res)} == checked_only
