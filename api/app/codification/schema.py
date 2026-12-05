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

"""Municipal Codification module: recursive City Code tree, revisions, OCR/PDF/URL/ZIP bulk import, & reader."""
"""Codification database schema, constants, and seed bootstrap."""
import os
import re

from ..db import pool

MAX_CODE_PDF_BYTES = int(os.environ.get("MAX_CODE_PDF_BYTES", str(50 * 1024 * 1024)))
MAX_ZIP_FILES = int(os.environ.get("MAX_CODIFICATION_ZIP_FILES", "250"))
MAX_ZIP_UNCOMPRESSED_BYTES = int(os.environ.get("MAX_CODIFICATION_ZIP_BYTES", str(250 * 1024 * 1024)))
MAX_HTML_BYTES = 5 * 1024 * 1024
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_NODE_TYPES = {"article", "division", "series", "section"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS code_chapters (
    id           BIGSERIAL PRIMARY KEY,
    code_prefix  TEXT NOT NULL UNIQUE,
    title        TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    sort_order   INTEGER NOT NULL DEFAULT 0,
    is_published BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS code_sections (
    id              BIGSERIAL PRIMARY KEY,
    chapter_id      BIGINT NOT NULL REFERENCES code_chapters(id) ON DELETE CASCADE,
    parent_id       BIGINT REFERENCES code_sections(id) ON DELETE CASCADE,
    node_type       TEXT NOT NULL DEFAULT 'section',
    section_number  TEXT NOT NULL,
    article         TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL,
    summary         TEXT NOT NULL DEFAULT '',
    body            TEXT NOT NULL DEFAULT '',
    ordinance_ref   TEXT NOT NULL DEFAULT '',
    effective_date  TEXT NOT NULL DEFAULT '',
    source_pdf_url  TEXT NOT NULL DEFAULT '',
    object_key      TEXT NOT NULL DEFAULT '',
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_published    BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (chapter_id, section_number)
);
ALTER TABLE code_sections ADD COLUMN IF NOT EXISTS article TEXT NOT NULL DEFAULT '';
ALTER TABLE code_sections ADD COLUMN IF NOT EXISTS parent_id BIGINT REFERENCES code_sections(id) ON DELETE CASCADE;
ALTER TABLE code_sections ADD COLUMN IF NOT EXISTS node_type TEXT NOT NULL DEFAULT 'section';
CREATE INDEX IF NOT EXISTS code_sections_chap_idx ON code_sections(chapter_id, sort_order, id);
CREATE INDEX IF NOT EXISTS code_sections_parent_idx ON code_sections(parent_id, sort_order, id);
CREATE TABLE IF NOT EXISTS code_revisions (
    id               BIGSERIAL PRIMARY KEY,
    section_id       BIGINT NOT NULL REFERENCES code_sections(id) ON DELETE CASCADE,
    ordinance_number TEXT NOT NULL DEFAULT '',
    effective_date   TEXT NOT NULL DEFAULT '',
    change_summary   TEXT NOT NULL DEFAULT '',
    previous_body    TEXT NOT NULL DEFAULT '',
    new_body         TEXT NOT NULL DEFAULT '',
    edited_by        TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS code_revisions_sec_idx ON code_revisions(section_id, id DESC);
"""

_SEED_CODE: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("1XX", "Application of Code", [
        ("101", "Adoption of Code", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-101-Series-Adoption-of-Code.pdf"),
        ("102", "Rules of Construction", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-102-Rules-of-Construction.pdf"),
        ("103", "Definitions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-103-Defenitions.pdf"),
    ]),
    ("2XX", "Infrastructure Services & Building Regulations", [
        ("201", "City Water System", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-201-City-Water-Systems.pdf"),
        ("202", "City Plumbing & Sewerage Systems", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-202-City-Plumbing-and-Sewage-System.pdf"),
        ("203", "City Building Regulations", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-203-City-Building-Regulations.pdf"),
        ("204", "Residential Numbering", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-204-Residential-Numbering.pdf"),
        ("205", "Contractor Licensing", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-205-Contractor-Licensing.pdf"),
        ("206", "NSP Electrical Distribution System Maintenance", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-206-NSP-Electrical-Distribution-System-Maintenance.pdf"),
        ("207", "NSP Gas Distribution System Maintenance", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-207-NSP-Gas-Distribution-System-Maintenance.pdf"),
        ("208A", "Right-of-Way Management", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-208A-Right-of-Way-Management.pdf"),
    ]),
    ("3XX", "Zoning Regulations", [
        ("300", "Land Use", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-300-Land-Use.pdf"),
        ("301", "Zoning Code: General Provisions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-301-Zoning-Code-General-Provisions.pdf"),
        ("302", "Zoning Code: Requirements & Performance Standards", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-302-Zoning-Code-Requirements-and-Performance-Standards-v2024.12.10.pdf"),
        ("303", "Zoning Code: Administration", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-303-Zoning-Code-Planning-Commission.pdf"),
        ("304", "Zoning Code: Variances & Appeals", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-304-Zoning-Code-Variances-v2024.09.18-1.pdf"),
        ("305", "Zoning Code: Interim Use Permits", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-305-Zoning-Code-Interim-Use-Permits.pdf"),
        ("306", "Zoning Code: Conditional Use Permits", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-306-Zoning-Code-Conditional-Use-Permits.pdf"),
        ("307", "Zoning Code: Zoning Permit", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-307-Zoning-Code-Zoning-Permit.pdf"),
        ("308", "Subdivision of Land", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-308-Subdivision-of-Land.pdf"),
        ("310", "Administrative Appeals", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-310-Administrative-Appeals.pdf"),
    ]),
    ("4XX", "Public Welfare & Requirements", [
        ("402", "Solid & Hazardous Waste Management", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-402-Solid-Waste-and-Recycling-v2024.12.10.pdf"),
        ("403", "Tree Diseases", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-403-Tree-Diseases.pdf"),
        ("404", "Housing", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-404-Housing.pdf"),
        ("405", "National Flood Insurance Program", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-405-Floodplain-Management-Ordinance.pdf"),
        ("406", "User Charge for Excessive Consumption of Law Enforcement Services", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-406-User-Charge-for-Excessive-Consumption-of-Law-Enforcement.pdf"),
        ("407", "Vacant Buildings", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-407-Vacant-Buildings.pdf"),
        ("408", "Exclusion Zones & Prohibition of Certain Employee-Related Activities", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-408-Exclusion-Zones-and-Prohibitions.pdf"),
        ("409", "Predatory Offender Residency Restrictions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-409-Predatory-Offender-Residency-Restrictions.pdf"),
    ]),
    ("5XX", "Motor & Recreational Vehicle Regulations", [
        ("502", "Parking", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-502-Parking.pdf"),
        ("503", "Weight Restrictions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-503-Weight-Restrictions.pdf"),
        ("504", "Snowmobiles & All-Terrain Vehicles", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-504-Snowmobile-and-All-Terrain-Vehicles-Registration.pdf"),
    ]),
    ("6XX", "Public Safety, Property & Community Standards", [
        ("601", "Signs & Billboards", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-601-Signs.pdf"),
        ("602", "Inflammable & Explosive Materials", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-602-Inflammable-and-Explosive-Materials.pdf"),
        ("603", "Fire Hazards", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-603-Fire-Hazards.pdf"),
        ("604", "Open Burning", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-604-Open-Burning.pdf"),
        ("605", "Animals", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-605-Animals.pdf"),
        ("606", "Public Nuisances", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-606-Public-Nuisance.pdf"),
        ("607", "Open Space, Park Areas & Facilities", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-607-Birchwood-Park-System.pdf"),
        ("609", "Firearms", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-609-Firearms-Hunting-and-Trapping.pdf"),
        ("610", "Curfew for Minors", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-610-Tobacco-Cannabis-and-Cannibas-Products.pdf"),
        ("613", "Unclaimed & Abandoned Property", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-613-Unclaimed-and-Abandoned-Property.pdf"),
        ("614", "Abandoned & Junked Motor Vehicles", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-614-Abandoned-and-Junked-Motor-Vehicles.pdf"),
        ("615", "Exterior Storage", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-615-Exterior-Storage.pdf"),
        ("616", "Excessive Noise", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-616-Excessive-Noise.pdf"),
        ("617", "Public Lake Tracts", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-617-Birchwood-Dock-Association.pdf"),
        ("618", "Complaints", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-618-Complaints.pdf"),
        ("619", "Penalties & Enforcement", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-619-Penalties-and-Enforcement.pdf"),
        ("620", "Feeding Deer", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-620-Feeding-Deer.pdf"),
        ("621", "Storage of Personal Property", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-621-Storage-of-Personal-Property.pdf"),
        ("622", "Regulation of Solicitors", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-622-Regulation-of-Solicitors.pdf"),
        ("623", "Animal Barriers", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-623-Animal-Barriers.pdf"),
    ]),
    ("7XX", "Fees for Services & Street Names", [
        ("701", "Fees", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-701-Fees.pdf"),
        ("702", "Street Names", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-702-Street-Names.pdf"),
    ]),
    ("8XX", "City Fees and Financial Agreements", [
        ("801", "Fund Balances", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode801.pdf"),
        ("802", "Public Works Reserve Fund", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode802.pdf"),
        ("803", "Capital Projects Fund", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode803.pdf"),
        ("804", "Parks Special Revenue Fund", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode804.pdf"),
        ("805", "Public Improvements Financing & Assessment", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode805.pdf"),
        ("806", "Compensation", "https://cityofbirchwood.com/wp-content/uploads/2026/06/BirchwoodCityCode806.pdf"),
    ]),
    ("9XX", "City Franchise Agreements and Definitions", [
        ("901", "Definitions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-901-Definitions.pdf"),
        ("902", "Cable Franchise", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-902-Franchise.pdf"),
        ("903", "Operation in Streets and Rights of Way", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-903-Operation-in-Streets-and-Rights-of-Way.pdf"),
        ("904", "Removal or Abandonment of System", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-904-Removal-or-Abandonment-of-System.pdf"),
        ("905", "System Design and Capacity", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-905-System-Design-and-Capacity.pdf"),
        ("906", "Programming and Services", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-906-Programming-and-Services.pdf"),
        ("907", "Local PEG Programming", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-907-Local-PEG-Programming.pdf"),
        ("908", "Regulatory Provisions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-908-Regulatory-Provisions.pdf"),
        ("909", "Bond", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-909-Bond.pdf"),
        ("910", "Security Fund", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-910-Security-Fund.pdf"),
        ("911", "Violation Procedure", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-911-Violation-Procedure.pdf"),
        ("912", "Foreclosure and Receivership", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-912-Foreclosure-and-Receivership.pdf"),
        ("913", "Reporting Requirements", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-913-Reporting-Requirements.pdf"),
        ("914", "Customer Service Policies", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-914-Customer-Service-Policies.pdf"),
        ("915", "Subscriber Practices", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-915-Subscriber-Practices.pdf"),
        ("916", "Compensation and Financial Provisions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-916-Compensation-and-Financial-Provisions.pdf"),
        ("917", "Miscellaneous Provisions", "https://cityofbirchwood.com/wp-content/uploads/2026/06/Section-917-Miscellaneous-Provisions.pdf"),
    ]),
]


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424245)")
        conn.execute(SCHEMA)
        if os.environ.get("SEED_CITY_PROFILE", "").strip().lower() != "birchwood":
            return
        if conn.execute("SELECT COUNT(*) FROM code_chapters").fetchone()[0] > 0:
            return
        for c_idx, (prefix, c_title, sections) in enumerate(_SEED_CODE):
            conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, sort_order) "
                "VALUES (%s, %s, %s) ON CONFLICT (code_prefix) DO NOTHING",
                (prefix, c_title, c_idx + 1),
            )
            chap_id = conn.execute(
                "SELECT id FROM code_chapters WHERE code_prefix = %s", (prefix,)
            ).fetchone()[0]
            for s_idx, (sec_num, s_title, pdf_url) in enumerate(sections):
                conn.execute(
                    "INSERT INTO code_sections "
                    "(chapter_id, section_number, title, source_pdf_url, sort_order) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (chapter_id, section_number) DO NOTHING",
                    (chap_id, sec_num, s_title, pdf_url, s_idx + 1),
                )

