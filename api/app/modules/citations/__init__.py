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

"""Municipal Citations module definition."""
from ...registry.payable import BillKind
from ...registry.module_parts import Alerts, BellItems, Billing, PublicCard, PublicSite
from ...registry import CivicModule
from . import bills, notifications, papers, routes, tools

MODULE = CivicModule(
    id="citations",
    name="Municipal Citations",
    description="Parking and municipal code citations, online payment, PDF notices, and hearing/contest requests.",
    position=110,
    presets={
        "standard": {"online_contest": True},
    },
    routers=[routes.router],
    permissions=[
        {"key": "citations.manage", "label": "Issue & Manage Municipal Citations"},
    ],
    features=[
        {"key": "online_contest", "label": "Online Citation Contest / Hearing Request", "description": "Let recipients contest unpaid citations and request a hearing online.", "default": True, "routes": [r"^/api/payments/public/bills/contest$"]},
    ],
    nav_groups=[
        {
            "id": "citations-staff",
            "label": "Municipal Citations",
            "section_title": "Staff",
            "permission": "citations.manage",
            "items": [
                {"section": "citations-manage", "label": "Citations Ledger", "permission": "citations.manage"},
                {"section": "citations-manage/create", "label": "Issue Citation", "permission": "citations.manage"},
                {"section": "citations-manage/contests", "label": "Contested & Hearings", "permission": "citations.manage"},
                {"section": "citations-manage/tools", "label": "CSV Import & Late Fees", "permission": "citations.manage"},
                {"section": "citations-manage/reconciliation", "label": "GL Reconciliation", "permission": "citations.manage"},
            ],
        },
        {
            "id": "citations-resident",
            "label": "Citations",
            "section_title": "Member",
            "items": [
                {"section": "citations-pay", "label": "Pay / Contest Citation", "icon": "citations", "href": "/citations"},
            ],
        },
    ],
    rate_limits=[("POST", "/api/payments/public/bills/contest", 20, 60)],
    public=PublicSite(cards=(PublicCard("citations"),)),
    alerts=Alerts(
        groups=("citations",),
        everyone_unless_chosen={"citations_contested": "citations.manage"},
        bell=BellItems(notifications.action_items),
    ),
    billing=Billing(
        bill_kinds=(
            BillKind(
                "citation",
                module="citations",
                label="Citation",
                number_prefix="CIT",
                permission="citations.manage",
                ledger_route="citations-manage",
                public_card="citations",
                account_in_reference=True,
                noun="citation",
                payer_label="Issued To",
                about_label="Violation",
                check_new=papers.check_new,
                check_amount=papers.check_amount,
                how_to_contest=papers.how_to_contest,
                paper_instructions=papers.paper_instructions,
            ),
        ),
    ),
    assistant_tools=tools.TOOLS,
    offers=(bills.FINE_BILLING,),
)
