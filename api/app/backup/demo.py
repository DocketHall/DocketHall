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

"""Sample data for a demo city."""
import logging
from fastapi import APIRouter, Depends

from ..civic_time import CITY_TODAY_SQL
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..db import pool
from ..rows import returned_row

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/seed-demo")
def seed_demo_city_data(user: dict = Depends(require_permission("settings.manage"))):
    """Idempotently populate realistic sample city data for evaluation and onboarding."""
    require_not_demo_mode("Seeding demo city data")
    created = {"agendas": 0, "code_chapters": 0, "blog_posts": 0, "bills": 0}
    with pool.connection() as conn:
        try:
            with conn.transaction():
                ag_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM agendas"))[0]
                if ag_cnt == 0:
                    ag = returned_row(conn.execute(
                        "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, finalized_at, created_by) "
                        "VALUES (%s, %s, " + CITY_TODAY_SQL + " + 7, '18:30', 'Finalized Agendas', now(), %s) RETURNING id",
                        ("Regular City Council Meeting (Sample)", "City Council", user["username"]),
                    ))
                    for pos, sec, ttl, pres, mot, fisc in [
                        (1, "Call to Order", "Call to Order & Roll Call", "Mayor", "", ""),
                        (2, "New Business", "Ordinance 2026-01: Water & Sewer Utility Rate Schedule", "Public Works Director", "Move to adopt Ordinance 2026-01.", "$18,500 projected annual utility fund revenue"),
                        (3, "New Business", "Approve 2026 Street Sealcoat Contract", "City Engineer", "Move to award contract to low bidder.", "$42,000 Street Improvement Fund"),
                    ]:
                        conn.execute(
                            "INSERT INTO agenda_items (agenda_id, position, section, title, presenter, recommended_motion, fiscal_impact) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                            (ag[0], pos, sec, ttl, pres, mot, fisc),
                        )
                    created["agendas"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                ch_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM code_chapters"))[0]
                if ch_cnt == 0:
                    ch = returned_row(conn.execute(
                        "INSERT INTO code_chapters (code_prefix, title, description, sort_order, is_published) "
                        "VALUES ('100', 'General Provisions', 'Definitions, rules of construction, and general penalties.', 1, TRUE) RETURNING id"
                    ))
                    conn.execute(
                        "INSERT INTO code_sections (chapter_id, section_number, title, body, sort_order, is_published) "
                        "VALUES (%s, '100.010', 'Definitions and Rules of Construction', %s, 1, TRUE)",
                        (ch[0], "Unless the context otherwise requires, 'City' means the Municipality and 'Code' means this Municipal Code of Ordinances."),
                    )
                    created["code_chapters"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                post_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM blog_posts"))[0]
                if post_cnt == 0:
                    cat = returned_row(conn.execute(
                        "INSERT INTO blog_categories (slug, name, description, is_public) "
                        "VALUES ('city-updates', 'City Updates', 'Official news and community announcements.', TRUE) "
                        "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id"
                    ))
                    conn.execute(
                        "INSERT INTO blog_posts (category_id, slug, title, lead_in, body, author_name, is_featured, is_published, created_by) "
                        "VALUES (%s, 'welcome-to-our-city-portal', 'Welcome to Our Online City Portal', "
                        "'Browse meeting agendas, apply for permits, pay utility bills, and submit 311 requests online.', "
                        "'Residents and businesses can now access city agendas, municipal code, public records, and permit applications 24/7.', "
                        "%s, TRUE, TRUE, %s) ON CONFLICT (slug) DO NOTHING",
                        (cat[0], user["username"], user["username"]),
                    )
                    created["blog_posts"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                bill_cnt = returned_row(conn.execute("SELECT COUNT(*) FROM municipal_bills"))[0]
                if bill_cnt == 0:
                    conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, service_address, description, amount_due_cents, due_date, gl_account_code, created_by) "
                        "VALUES ('UTIL-DEMO-01', 'utility', 'ACCT-DEMO-100', 'Sample Resident', '100 Main St', "
                        "'Quarterly Water & Sewer Statement (Sample)', 6850, to_char(" + CITY_TODAY_SQL + " + 15, 'YYYY-MM-DD'), '601-43200', %s) "
                        "ON CONFLICT (reference_number) DO NOTHING",
                        (user["username"],),
                    )
                    created["bills"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

    record_audit(user["username"], "backup.seed_demo", "system", "", f"Seeded demo data: {created}")
    return {"seeded": created}
