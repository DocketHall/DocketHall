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

"""An action that cannot be undone, or that reaches many people, asks first: docs/decisions/0004-one-owner-per-rule.md.

Each risky route calls `ask_first`, or stands in one of the two lists below. A new one fails until it does.
"""

import re

from tests.support.call_graph import reached_from, reaches, routes, takes
from tests.support.paths import REPO

# Nothing to ask: the same person can put it back. Name the control that does it, and mean both the record and its effects.
_UNDONE_BY = {
    "modules/agendas/live_meeting.py:cancel_signup": "Sign up to speak, on the page of the meeting",
    "modules/permits/link_routes.py:delete_permit_link": "Link Permit, on the same card",
    "modules/spots/routes.py:release_order": "Choose the spots again, on the same page",
    "pdf_accessibility/web_version_routes.py:unpublish_companion": "Publish, on the same screen",
    "registry_routes.py:apply_module_preset": "The switches of the modules, on the same screen; no record is deleted",
    "newsletter_digests.py:build_digest": "Creates an unsent draft that can be edited before sending",
    "newsletter_digests.py:update_digest": "Edits an unsent draft; sent digests are immutable",
    "newsletter_digests.py:test_digest": "Sends a test preview only to the signed-in admin",
    "modules/communications/newsletters/routes.py:build_digest": "Creates an unsent draft that can be edited before sending",
    "modules/communications/newsletters/routes.py:update_digest": "Edits an unsent draft; sent digests are immutable",
    "modules/communications/newsletters/routes.py:test_digest": "Sends a test preview only to the signed-in staff user",
    "mcp/routes.py:mcp_delete_not_allowed": "Always returns 405; stateless endpoint does not manage or delete sessions",
}

# A plain delete, for which the question needs nothing that only the server knows. The screen asks, with `confirmAction`.
_SCREEN_ASKS = {
    "branding.py:delete_branding_logo": "admin/preferences/useBrandingImages.ts",
    "branding.py:delete_branding_hero": "admin/preferences/useBrandingImages.ts",
    "docs.py:delete_doc": "core/HelpDocsPage.tsx",
    "modules/codification/routes.py:delete_chapter": "modules/codification/admin/ChapterActions.tsx",
    "modules/codification/routes.py:delete_section": "modules/codification/admin/SectionRows.tsx",
    "modules/gallery/routes.py:delete_album": "modules/gallery/useAlbumActions.ts",
    "modules/gallery/routes.py:delete_photo": "modules/gallery/usePhotoActions.ts",
    "my_account.py:delete_my_address": "core/myAccount/AddressesCard.tsx",
    "pdf_accessibility/review_routes.py:remove_human_review": "admin/pdfAccessibility/useAuditActions.ts",
    "residency_routes.py:withdraw_request": "core/myAccount/AddressesCard.tsx",
    "subscriptions.py:delete_subscriber": "admin/integrations/useSubscribers.ts",
    "users.py:delete_user": "admin/users/UserActions.tsx",
    "webhooks.py:delete_webhook": "admin/integrations/WebhooksTab.tsx",
}

# Asks in a function that another module offers, which reaches() cannot follow.
_ASKS_THROUGH_AN_OFFER = {
    "modules/agendas/item_filing.py:adopt_ordinance_to_code": "modules/codification/adoption.py:adopt_into_code",
    "modules/agendas/item_filing.py:archive_agenda_item_to_records": "modules/records/archive.py:archive_record",
}

# Shows something to the public without a question. One entry of a list, about which nobody is told, and the same box
# hides it again at once. Say what it is.
_SHOWN_WITHOUT_ASKING = {
    "docs.py:create_doc": "a help guide",
    "docs.py:update_doc": "a help guide",
    "modules/calendar/routes.py:create_calendar_event": "an event in the calendar",
    "modules/calendar/routes.py:update_calendar_event": "an event in the calendar",
    "modules/codification/routes.py:create_chapter": "a new chapter, which has no sections yet",
    "modules/communications/blog/routes.py:create_category": "a new category, which has no posts yet",
    "modules/communications/directory/routes.py:create_board_member": "a seat on a board",
    "modules/communications/directory/routes.py:create_contact": "an entry of the directory",
    "modules/communications/directory/routes.py:create_location": "a place on the map",
    "modules/communications/directory/routes.py:create_resource": "a community resource",
    "modules/communications/directory/routes.py:update_board_member": "a seat on a board",
    "modules/communications/directory/routes.py:update_contact": "an entry of the directory",
    "modules/communications/directory/routes.py:update_location": "a place on the map",
    "modules/communications/directory/routes.py:update_resource": "a community resource",
    "modules/communications/pages/routes.py:create_quick_link": "a quick link",
    "modules/communications/pages/routes.py:update_quick_link": "a quick link",
    "modules/gallery/routes.py:create_album": "a new album, which has no photos yet",
    "modules/gallery/routes.py:update_photo": "a photo in an album",
    "modules/gallery/routes.py:upload_photo": "a photo in an album",
    "modules/reservations/program_routes.py:create_program": "a program to register for",
    "modules/reservations/program_routes.py:update_program": "a program to register for",
}
_PUBLIC_FLAGS = {"is_public", "is_published", "is_confidential"}

# Forgives or moves money by a change of status, which neither its name nor its address says.
_MONEY = {
    "modules/permits/fee_routes.py:add_fee_entry",
    "modules/permits/fee_routes.py:update_fee_entry",
    "modules/reservations/program_routes.py:update_program_registration",
    "modules/reservations/routes.py:update_reservation",
    "payments/bills.py:record_partial_or_full_payment",
    "payments/bills.py:update_bill",
    "payments/late_fees.py:update_billing_automation_settings",
}
_RISKY_WORDS = re.compile(
    r"merge|split|certif|purge|retention|refund|reopen|release|transfer|adopt|bulletin|reminders|digest|late.fees"
    r"|import|bulk|batch|preset|resolve.all|publish|revoke|cancel"
)


def _is_risky(function: str, route: str) -> bool:
    name = function.split(":")[1]
    if route.startswith("GET") or name.startswith("preview"):
        return False
    return (
        route.startswith("DELETE") or function in _MONEY or bool(_RISKY_WORDS.search(f"{route} {name}"))
        or reaches(function, "subscriptions.py:notify_topic_subscribers")
    )


def test_a_risky_route_asks_first_or_says_why_not():
    risky = {function for function, route in routes().items() if _is_risky(function, route)}
    asks = {function for function in risky if reaches(_ASKS_THROUGH_AN_OFFER.get(function, function), "ask_first.py:ask_first")}
    listed = [*_UNDONE_BY, *_SCREEN_ASKS]
    assert len(listed) == len(set(listed)), "One route stands in two lists"
    missing = sorted(risky - asks - set(listed))
    assert not missing, f"Call ask_first(), or name the control that undoes it in _UNDONE_BY: {missing}"
    assert not (gone := sorted(set(listed) - risky)), f"Not a risky route any more, take it off its list: {gone}"
    assert not (now := sorted(asks & set(_SCREEN_ASKS))), f"The server asks now, take it off its list: {now}"


def _asks_to_show(function: str) -> bool:
    """Not just ask_first(), which every save can reach: it asks before somebody else's text is replaced."""
    if function in _ASKS_THROUGH_AN_OFFER:
        return reaches(_ASKS_THROUGH_AN_OFFER[function], "ask_first.py:ask_first")
    return any(re.match(r"_?ask_to_(make_public|publish|show)", name.split(":")[1]) for name in reached_from(function))


def test_what_becomes_public_asks_first_or_is_named():
    can_show = {name for name, route in routes().items() if not route.startswith("GET") and takes(name) & _PUBLIC_FLAGS}
    silent = {name for name in can_show if not _asks_to_show(name)}
    assert not (missing := sorted(silent - set(_SHOWN_WITHOUT_ASKING))), f"Call ask_to_make_public(), or name what it shows: {missing}"
    assert not (gone := sorted(set(_SHOWN_WITHOUT_ASKING) - silent)), f"It asks now, or shows nothing. Take it off the list: {gone}"
    # The check sees a flag in the body, in a class the body builds on, and in an upload's form.
    assert {"modules/communications/forms/routes.py:update_form", "modules/records/document_routes.py:create_record",
            "modules/complaints/enforcement.py:upload_complaint_document"} <= can_show - silent


def test_the_screen_does_ask_before_a_plain_delete():
    web, all_routes = REPO / "web" / "src", routes()
    for function, screen in _SCREEN_ASKS.items():
        assert all_routes[function].startswith("DELETE"), f"The server has to ask: {function}"
        assert "confirmAction(" in (web / screen).read_text(encoding="utf-8"), f"{screen} does not ask before {function}"


def test_a_risky_route_is_found_by_its_method_its_name_or_what_it_calls():
    assert _is_risky("x.py:remove", "DELETE /x")
    assert _is_risky("x.py:join", "POST /x/merge")
    assert _is_risky("modules/records/document_routes.py:update_record", "PATCH /x")
    assert not _is_risky("x.py:preview_import", "POST /x/import/preview")
    assert not _is_risky("x.py:list_imports", "GET /x/import")
    assert not _is_risky("modules/gallery/public_routes.py:like_public_photo", "POST /x")
