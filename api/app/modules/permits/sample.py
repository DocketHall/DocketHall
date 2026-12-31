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

"""Example permit types, contractors and compliance programs for a demo site."""

from datetime import timedelta

from ...values.civic_time import city_today
from ...db.rows import Conn, returned_row


_SEED_CATALOG: list[tuple[str, str, list[tuple[str, bool, bool, bool]]]] = [
    ("Conditional Use Permit", "Conditional use review applications.", [
        ("Home Occupation", False, False, False),
        ("Land Disturbance (greater than 400 sq ft or more than 50 cubic yds)", True, True, True),
        ("Land Disturbance (slopes toward a lake, pond, wetland, watercourse)", True, True, True),
        ("Solar Energy System", True, True, True),
        ("Swimming Pool", True, True, True),
        ("Tennis / Pickleball / Sports Courts", True, True, True),
    ]),
    ("Plumbing Permit", "Plumbing installations and alterations.", [
        ("Tub, Dishwasher, Garbage Disposal, Shower, Roof Drain, etc", False, True, False),
    ]),
    ("Sewer and Water Permit", "Municipal sewer and water connections.", [
        ("Sewer and Water Permit", True, True, True),
    ]),
    ("Variance Application", "Zoning variance requests.", [
        ("Variance Application", True, False, True),
    ]),
    ("Zoning and Conditional Use Permit", "General zoning and CUP applications.", [
        ("General", True, False, True),
    ]),
    ("Animal", "Animal keeping licenses.", [
        ("Chicken License", False, False, True),
        ("Dog License", False, False, False),
        ("Pig License", False, False, True),
    ]),
    ("Building Permit", "Residential and commercial building projects.", [
        ("Fence (over 7 feet)", True, True, True),
        ("General", True, True, True),
        ("Home Demolition", True, True, True),
        ("Interior Remodel", True, True, False),
        ("New Home", True, True, True),
        ("Reroof", False, True, False),
        ("Residential Addition", True, True, True),
        ("Residential Deck", True, True, True),
        ("Residential Garage", True, True, True),
        ("Residential Porch", True, True, True),
        ("Residential Shed", True, True, True),
        ("Window Replacement", False, True, False),
    ]),
    ("Zoning Permit", "Zoning compliance permits.", [
        ("Beach Sand Replacement", False, True, True),
        ("Decks / Platforms (less than 30 inches above grade or attached to structure with frost ftg)", True, True, True),
        ("Driveway / Sidewalk / Patio (area greater than 100 sq ft)", True, True, True),
        ("Fence (over 7 feet)", True, True, True),
        ("Fence (under 7 feet)", False, False, True),
        ("Land Disturbance (greater than 110 sq ft / 50 cubic yds)", True, True, True),
        ("Retaining Walls", True, True, True),
        ("Sheds (144 sq feet)", False, False, True),
        ("Stairs / Lifts to Lake or Body of Water", True, True, True),
    ]),
    ("Right of Way Permit", "Right-of-way and excavation work.", [
        ("Excavation Permit", True, True, True),
    ]),
    ("Recreational", "Public property limited access licenses.", [
        ("Public Property Access Limited License - Construction (including demolition)", True, True, True),
        ("Public Property Access Limited License - Landscaping (including excavating, filling, grading, tree work)", True, True, True),
    ]),
    ("Mechanical Permit", "HVAC, boilers, fireplaces, and mechanical equipment.", [
        ("A/C, Boilers, Fireplace, Hot Water Heater, Furnace, etc", False, True, False),
    ]),
]


# An example, not advice: a city says itself which of its types have a deadline.
_DAYS_TO_DECIDE = {"Variance Application": (60, 120), "Conditional Use Permit": (60, 120)}


def add_demo_data(conn: Conn) -> None:
    for t_idx, (t_name, t_desc, uses) in enumerate(_SEED_CATALOG):
        conn.execute(
            "INSERT INTO permit_types (name, description, sort_order, decision_days, decision_days_extended) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (t_name, t_desc, t_idx + 1, *_DAYS_TO_DECIDE.get(t_name, (None, None))),
        )
        t_id = returned_row(conn.execute(
            "SELECT id FROM permit_types WHERE name = %s", (t_name,)
        ))["id"]
        for u_idx, (u_name, req_plans, _req_coi, req_survey) in enumerate(uses):
            conn.execute(
                "INSERT INTO permit_uses "
                "(permit_type_id, name, requires_plans, requires_coi, requires_survey, sort_order) "
                "VALUES (%s, %s, %s, FALSE, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (t_id, u_name, req_plans, req_survey, u_idx + 1),
            )

    # Seed an example annual non-zoning permit type if not already present
    conn.execute(
        "INSERT INTO permit_types (name, description, sort_order, kind, expiration_rule, required_fields) "
        "VALUES ('Small Craft Permits', 'Annual boat rack and small craft permits.', %s, 'annual_license', 'calendar_year', '[\"applicant_email\", \"applicant_phone\"]'::jsonb) "
        "ON CONFLICT DO NOTHING",
        (len(_SEED_CATALOG) + 1,),
    )
    sc_id = returned_row(conn.execute(
        "SELECT id FROM permit_types WHERE name = 'Small Craft Permits'"
    ))["id"]
    conn.execute(
        "INSERT INTO permit_uses "
        "(permit_type_id, name, fee_amount_cents, requires_plans, requires_coi, requires_survey, sort_order) "
        "VALUES (%s, 'Beach Rack (Annual)', 5000, FALSE, FALSE, FALSE, 1) "
        "ON CONFLICT DO NOTHING",
        (sc_id,),
    )
    if returned_row(conn.execute("SELECT COUNT(*) FROM contractor_licenses"))[0] == 0:
        today = city_today(conn)
        next_year = (today + timedelta(days=365)).isoformat()
        six_mos = (today + timedelta(days=180)).isoformat()
        past_exp = (today - timedelta(days=30)).isoformat()
        for row in (
            (
                "MN-GC-40821", "Northshore Builders LLC", "General Contractor",
                "Alex Jensen", "permits@northshorebuilders.example", "(555) 234-5501",
                "1200 County Road 12", next_year,
                "Northland Mutual", "GL-884920", next_year, 5_000_000, next_year, "active",
                "Preferred residential & shoreline general contractor.",
            ),
            (
                "MN-EL-21904", "Oakridge Electric Co.", "Electrical",
                "Samira Patel", "dispatch@oakridgeelectric.example", "(555) 234-5502",
                "445 Commerce Blvd", six_mos,
                "Civic Shield Insurance", "EL-441022", six_mos, 2_500_000, six_mos, "active",
                "Master electrical license on file.",
            ),
            (
                "MN-PL-10482", "Lakeside Plumbing & Heating", "Plumbing",
                "Greg Miller", "office@lakesideplumbing.example", "(555) 234-5503",
                "78 Riverview Dr", past_exp,
                "Harbor Casualty", "PL-100931", past_exp, 2_500_000, next_year, "expired",
                "License & liability COI expired — requires renewal before permit issuance.",
            ),
        ):
            conn.execute(
                "INSERT INTO contractor_licenses "
                "(license_number, business_name, license_type, contact_name, email, phone, address, "
                " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                " bond_amount_cents, bond_expires_at, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (license_number) DO NOTHING",
                row,
            )

    if returned_row(conn.execute("SELECT COUNT(*) FROM recurring_compliance_programs"))[0] == 0:
        today = city_today(conn)
        due_soon = (today + timedelta(days=20)).isoformat()
        past_ok = (today - timedelta(days=120)).isoformat()
        future_ok = (today + timedelta(days=245)).isoformat()
        overdue_d = (today - timedelta(days=15)).isoformat()
        past_yr = (today - timedelta(days=380)).isoformat()
        for program in (
            (
                "Rental Housing", "312 Cedar Lane (4-Plex)", "12-030-21-01", 4,
                "Cedar Properties LLC", "Morgan Lee", "(555) 234-6610", "morgan@cedarprops.example",
                12, past_yr, due_soon, "passed", "Building Official", "RNT-2025-0014", "active",
                "Annual 4-unit rental housing safety & egress inspection.",
            ),
            (
                "Short-Term Rental (STR)", "108 Lakeshore Drive", "12-030-14-08", 1,
                "Jordan Taylor", "Jordan Taylor", "(555) 234-6622", "jordan@lakeshorestr.example",
                12, past_ok, future_ok, "passed", "Fire Marshal", "STR-2026-0007", "active",
                "Verified smoke/CO alarms, posted parking rules, and emergency contact.",
            ),
            (
                "Commercial Fire Safety", "500 Main Street", "12-030-05-02", 2,
                "Main Street Mercantile", "Pat Alvarez", "(555) 234-6699", "pat@mainstreet.example",
                12, past_yr, overdue_d, "conditional", "Fire Marshal", "", "active",
                "Annual sprinkler, extinguisher, and exit signage inspection overdue.",
            ),
        ):
            conn.execute(
                "INSERT INTO recurring_compliance_programs "
                "(program_type, property_address, parcel_id, unit_count, owner_name, "
                " local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
                " last_inspected_date, next_inspection_date, last_result, inspector, "
                " certificate_number, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                program,
            )
