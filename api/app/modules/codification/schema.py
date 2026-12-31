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
"""The tables, constants and sample of the city code."""
from typing import get_args
import re

from ...env import settings as env_settings
from ...db.rows import Conn, returned_row
from .values import NodeType

MAX_ZIP_FILES = env_settings.max_codification_zip_files
MAX_ZIP_UNCOMPRESSED_BYTES = env_settings.max_codification_zip_bytes
MAX_HTML_BYTES = 5 * 1024 * 1024
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_NODE_TYPES = set(get_args(NodeType))

TABLES = """
CREATE TABLE code_chapters (
    id           BIGSERIAL PRIMARY KEY,
    code_prefix  TEXT NOT NULL UNIQUE,
    title        TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    sort_order   INTEGER NOT NULL DEFAULT 0,
    is_published BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE UNIQUE INDEX code_chapters_code_prefix_any_case_uniq ON code_chapters (LOWER(code_prefix)) WHERE code_prefix <> '';

CREATE FUNCTION code_search_words(words TEXT) RETURNS tsvector LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
    RETURN to_tsvector('english'::regconfig, words);
EXCEPTION WHEN program_limit_exceeded THEN
    RETURN to_tsvector('english'::regconfig, left(words, 100000));
END $$;

CREATE TABLE code_sections (
    id             BIGSERIAL PRIMARY KEY,
    chapter_id     BIGINT NOT NULL REFERENCES code_chapters(id) ON DELETE CASCADE,
    parent_id      BIGINT REFERENCES code_sections(id) ON DELETE CASCADE,
    node_type      TEXT NOT NULL DEFAULT 'section'
        CONSTRAINT code_sections_node_type_allowed CHECK (node_type IN ('article', 'division', 'series', 'section')),
    section_number TEXT NOT NULL,
    article        TEXT NOT NULL DEFAULT '',
    title          TEXT NOT NULL,
    summary        TEXT NOT NULL DEFAULT '',
    body           TEXT NOT NULL DEFAULT '',
    ordinance_ref  TEXT NOT NULL DEFAULT '',
    effective_date TEXT NOT NULL DEFAULT '',
    source_pdf_url TEXT NOT NULL DEFAULT '',
    object_key     TEXT NOT NULL DEFAULT '',
    file_stored_at TIMESTAMPTZ,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_published   BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    public_search  tsvector GENERATED ALWAYS AS (
        code_search_words(title || ' ' || body)
    ) STORED,
    UNIQUE (chapter_id, section_number)
);
CREATE INDEX code_sections_chap_idx ON code_sections (chapter_id, sort_order, id);
CREATE INDEX code_sections_parent_idx ON code_sections (parent_id, sort_order, id);
CREATE INDEX code_sections_public_search_idx ON code_sections USING GIN (public_search);
CREATE UNIQUE INDEX code_sections_section_number_any_case_uniq ON code_sections (chapter_id, LOWER(section_number)) WHERE section_number <> '';
CREATE FUNCTION code_sections_file_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.file_stored_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER code_sections_file_stored_at BEFORE UPDATE OF object_key ON code_sections
    FOR EACH ROW WHEN (NEW.object_key IS DISTINCT FROM OLD.object_key) EXECUTE FUNCTION code_sections_file_stored_at();

CREATE TABLE code_revisions (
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
CREATE INDEX code_revisions_sec_idx ON code_revisions (section_id, id DESC);

CREATE FUNCTION pdf_withdraw_exemption() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE pdf_triage_status
    SET triage_status = 'active', exempt_reason = '', updated_by = 'system:no-longer-exempt', updated_at = now()
    WHERE source_type = TG_ARGV[0] AND source_id = NEW.id AND triage_status = 'archived_exempt';
    RETURN NEW;
END $$;
CREATE TRIGGER code_sections_no_longer_repealed AFTER UPDATE OF title ON code_sections
    FOR EACH ROW WHEN (NEW.title !~* '(^\\W*|[;:.(–—]\\s*|\\[\\s*|\\s-\\s*)repealed(\\s*$|\\s*[.;:,)\\]]|\\s+(by|effective|on)\\y)')
    EXECUTE FUNCTION pdf_withdraw_exemption('codification');
"""

_SEED_CODE: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("1XX", "Application of Code", [
        ("101", "Adoption of Code", ""),
        ("102", "Rules of Construction", ""),
        ("103", "Definitions", ""),
    ]),
    ("2XX", "Infrastructure Services & Building Regulations", [
        ("201", "City Water System", ""),
        ("202", "City Plumbing & Sewerage Systems", ""),
        ("203", "City Building Regulations", ""),
        ("204", "Residential Numbering", ""),
        ("205", "Contractor Licensing", ""),
        ("206", "Electrical Distribution System Maintenance", ""),
        ("207", "Gas Distribution System Maintenance", ""),
        ("208A", "Right-of-Way Management", ""),
    ]),
    ("3XX", "Zoning Regulations", [
        ("300", "Land Use", ""),
        ("301", "Zoning Code: General Provisions", ""),
        ("302", "Zoning Code: Requirements & Performance Standards", ""),
        ("303", "Zoning Code: Administration", ""),
        ("304", "Zoning Code: Variances & Appeals", ""),
        ("305", "Zoning Code: Interim Use Permits", ""),
        ("306", "Zoning Code: Conditional Use Permits", ""),
        ("307", "Zoning Code: Zoning Permit", ""),
        ("308", "Subdivision of Land", ""),
        ("310", "Administrative Appeals", ""),
    ]),
    ("4XX", "Public Welfare & Requirements", [
        ("402", "Solid & Hazardous Waste Management", ""),
        ("403", "Tree Diseases", ""),
        ("404", "Housing", ""),
        ("405", "National Flood Insurance Program", ""),
        ("406", "Excessive Consumption of Law Enforcement Services", ""),
        ("407", "Vacant Buildings", ""),
        ("408", "Prohibited Commercial Activities", ""),
        ("409", "Residency Restrictions", ""),
    ]),
    ("5XX", "Motor & Recreational Vehicle Regulations", [
        ("502", "Parking", ""),
        ("503", "Weight Restrictions", ""),
        ("504", "Snowmobiles & All-Terrain Vehicles", ""),
    ]),
    ("6XX", "Public Safety, Property & Community Standards", [
        ("601", "Signs & Billboards", ""),
        ("602", "Inflammable & Explosive Materials", ""),
        ("603", "Fire Hazards", ""),
        ("604", "Open Burning", ""),
        ("605", "Animals", ""),
        ("606", "Public Nuisances", ""),
        ("607", "Open Space, Park Areas & Facilities", ""),
        ("609", "Firearms", ""),
        ("610", "Curfew for Minors", ""),
        ("613", "Unclaimed & Abandoned Property", ""),
        ("614", "Abandoned & Junked Motor Vehicles", ""),
        ("615", "Exterior Storage", ""),
        ("616", "Excessive Noise", ""),
        ("617", "Public Waterfront & Park Tracts", ""),
        ("618", "Complaints", ""),
        ("619", "Penalties & Enforcement", ""),
        ("620", "Feeding Wildlife", ""),
        ("621", "Storage of Personal Property", ""),
        ("622", "Regulation of Solicitors", ""),
        ("623", "Animal Barriers", ""),
    ]),
    ("7XX", "Fees for Services & Street Names", [
        ("701", "Fees", ""),
        ("702", "Street Names", ""),
    ]),
    ("8XX", "City Fees and Financial Agreements", [
        ("801", "Fund Balances", ""),
        ("802", "Public Works Reserve Fund", ""),
        ("803", "Capital Projects Fund", ""),
        ("804", "Parks Special Revenue Fund", ""),
        ("805", "Public Improvements Financing & Assessment", ""),
        ("806", "Compensation", ""),
    ]),
    ("9XX", "City Franchise Agreements and Definitions", [
        ("901", "Definitions", ""),
        ("902", "Cable Franchise", ""),
        ("903", "Operation in Streets and Rights of Way", ""),
        ("904", "Removal or Abandonment of System", ""),
        ("905", "System Design and Capacity", ""),
        ("906", "Programming and Services", ""),
        ("907", "Local PEG Programming", ""),
        ("908", "Regulatory Provisions", ""),
        ("909", "Bond", ""),
        ("910", "Security Fund", ""),
        ("911", "Violation Procedure", ""),
        ("912", "Foreclosure and Receivership", ""),
        ("913", "Reporting Requirements", ""),
        ("914", "Customer Service Policies", ""),
        ("915", "Subscriber Practices", ""),
        ("916", "Compensation and Financial Provisions", ""),
        ("917", "Miscellaneous Provisions", ""),
    ]),
]


def add_defaults(conn: Conn) -> None:
    """The sample code, on a server that asks for it."""
    if not env_settings.seed_sample_code:
        return
    for c_idx, (prefix, c_title, sections) in enumerate(_SEED_CODE):
        conn.execute(
            "INSERT INTO code_chapters (code_prefix, title, sort_order) "
            "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (prefix, c_title, c_idx + 1),
        )
        chap_id = returned_row(conn.execute(
            "SELECT id FROM code_chapters WHERE code_prefix = %s", (prefix,)
        ))[0]
        for s_idx, (sec_num, s_title, pdf_url) in enumerate(sections):
            conn.execute(
                "INSERT INTO code_sections "
                "(chapter_id, section_number, title, source_pdf_url, sort_order) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (chap_id, sec_num, s_title, pdf_url, s_idx + 1),
            )
