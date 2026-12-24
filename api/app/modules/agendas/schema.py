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

"""Staff agenda management and supporting document object storage."""
"""The tables, first rows and constants of agendas."""
import json
import logging
import re
from dataclasses import dataclass

from ...rows import Conn

logger = logging.getLogger(__name__)


@dataclass
class CopySource:
    bucket_name: str
    object_name: str


STAFF_ROLES = {"admin_staff", "admin"}
DEFAULT_BODIES = ["City Council", "Parks Committee", "Planning Commission"]
DEFAULT_SECTIONS = ["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]
DEFAULT_CATEGORIES = [
    {"name": "In-Progress Agendas", "warn_on_leave": False},
    {"name": "Finalized Agendas", "warn_on_leave": True},
]

ALLOWED_DOCS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".csv": "text/csv",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_ZIP_EXTS = {".docx", ".xlsx", ".pptx"}
_TEXT_EXTS = {".csv", ".txt", ".md"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_DOC_BYTES = 100 * 1024 * 1024

TABLES = """
CREATE TABLE agendas (
    id                       BIGSERIAL PRIMARY KEY,
    title                    TEXT NOT NULL,
    body                     TEXT NOT NULL DEFAULT '',
    meeting_date             DATE,
    meeting_time             TEXT NOT NULL DEFAULT '',
    status                   TEXT NOT NULL DEFAULT 'In-Progress Agendas',
    finalized_at             TIMESTAMPTZ,
    created_by               BIGINT REFERENCES users(id) ON DELETE SET NULL,
    minutes_attendance       TEXT NOT NULL DEFAULT '',
    minutes_notes            TEXT NOT NULL DEFAULT '',
    media_url                TEXT NOT NULL DEFAULT '',
    media_type               TEXT NOT NULL DEFAULT ''
        CONSTRAINT agendas_media_type_allowed CHECK (media_type IN ('', 'video', 'audio')),
    -- Text alternatives for the meeting recording. "confirmed" means staff checked them for this recording.
    media_transcript         TEXT NOT NULL DEFAULT '',
    media_captions_vtt       TEXT NOT NULL DEFAULT '',
    media_captions_name      TEXT NOT NULL DEFAULT '',
    media_captions_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    minutes_status           TEXT NOT NULL DEFAULT 'draft'
        CONSTRAINT agendas_minutes_status_allowed CHECK (minutes_status IN ('draft', 'approved')),
    amended_at               TIMESTAMPTZ,
    uploaded_packet_key      TEXT NOT NULL DEFAULT '',
    uploaded_packet_name     TEXT NOT NULL DEFAULT '',
    uploaded_packet_text     TEXT NOT NULL DEFAULT '',
    uploaded_minutes_key     TEXT NOT NULL DEFAULT '',
    uploaded_minutes_name    TEXT NOT NULL DEFAULT '',
    uploaded_minutes_text    TEXT NOT NULL DEFAULT '',
    scheduled_publish_at     TIMESTAMPTZ,
    live_item_id             BIGINT,
    live_board_active        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agendas_pdf_fts_idx ON agendas USING GIN (
    to_tsvector(
        'english',
        coalesce(title, '') || ' ' || coalesce(body, '') || ' ' ||
        coalesce(uploaded_packet_text, '') || ' ' || coalesce(uploaded_minutes_text, '')
    )
);
CREATE INDEX agendas_created_by_idx ON agendas (created_by) WHERE created_by IS NOT NULL;
CREATE INDEX agendas_live_item_idx ON agendas (live_item_id) WHERE live_item_id IS NOT NULL;

CREATE TABLE agenda_items (
    id                 BIGSERIAL PRIMARY KEY,
    agenda_id          BIGINT REFERENCES agendas(id) ON DELETE CASCADE,
    position           INTEGER NOT NULL,
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    section            TEXT NOT NULL DEFAULT '',
    presenter          TEXT NOT NULL DEFAULT '',
    recommended_motion TEXT NOT NULL DEFAULT '',
    fiscal_impact      TEXT NOT NULL DEFAULT '',
    revision_status    TEXT NOT NULL DEFAULT ''
        CONSTRAINT agenda_items_revision_status_allowed CHECK (revision_status IN ('', 'revised', 'addendum')),
    target_body        TEXT NOT NULL DEFAULT '',
    target_date        DATE,
    todo_status        TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT agenda_items_todo_status_allowed CHECK (todo_status IN ('', 'open', 'in_progress', 'done')),
    assigned_to        TEXT NOT NULL DEFAULT '',
    recurrence         TEXT NOT NULL DEFAULT 'none'
        CONSTRAINT agenda_items_recurrence_allowed CHECK (recurrence IN (
            'none', 'every_agenda', 'monthly', 'quarterly', 'yearly', 'first_agenda_month'
        )),
    recurrence_month   INTEGER,
    source_agenda_id   BIGINT REFERENCES agendas(id) ON DELETE SET NULL,
    source_item_id     BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    completed_at       TIMESTAMPTZ,
    folder             TEXT NOT NULL DEFAULT '',
    minutes_action     TEXT NOT NULL DEFAULT '',
    minutes_motion_by  TEXT NOT NULL DEFAULT '',
    minutes_second_by  TEXT NOT NULL DEFAULT '',
    minutes_vote       TEXT NOT NULL DEFAULT '',
    minutes_notes      TEXT NOT NULL DEFAULT '',
    video_timestamp    TEXT NOT NULL DEFAULT '',
    minutes_roll_call  JSONB NOT NULL DEFAULT '[]'::jsonb,
    ordinance_number   TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_items_agenda_idx ON agenda_items (agenda_id, position);
CREATE INDEX agenda_items_source_item_idx ON agenda_items (source_item_id) WHERE source_item_id IS NOT NULL;
CREATE INDEX agenda_items_source_agenda_idx ON agenda_items (source_agenda_id) WHERE source_agenda_id IS NOT NULL;
ALTER TABLE agendas ADD CONSTRAINT agendas_live_item_id_fkey
    FOREIGN KEY (live_item_id) REFERENCES agenda_items(id) ON DELETE SET NULL DEFERRABLE INITIALLY IMMEDIATE;

CREATE TABLE backlog_agenda_links (
    backlog_item_id BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (backlog_item_id, agenda_id)
);
CREATE INDEX backlog_agenda_links_agenda_idx ON backlog_agenda_links (agenda_id);

CREATE TABLE agenda_speakers (
    id               BIGSERIAL PRIMARY KEY,
    agenda_id        BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id   BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    speaker_name     TEXT NOT NULL,
    organization     TEXT NOT NULL DEFAULT '',
    email            TEXT NOT NULL DEFAULT '',
    phone            TEXT NOT NULL DEFAULT '',
    stance           TEXT NOT NULL DEFAULT 'neutral'
        CONSTRAINT agenda_speakers_stance_allowed CHECK (stance IN ('in_favor', 'opposed', 'neutral')),
    topic_note       TEXT NOT NULL DEFAULT '',
    queue_order      INTEGER NOT NULL DEFAULT 1,
    status           TEXT NOT NULL DEFAULT 'waiting'
        CONSTRAINT agenda_speakers_status_allowed CHECK (status IN (
            'waiting', 'speaking', 'completed', 'skipped', 'cancelled'
        )),
    speaking_seconds INTEGER NOT NULL DEFAULT 180,
    client_key       TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_agenda_speakers_agenda ON agenda_speakers (agenda_id, queue_order, id);
CREATE INDEX agenda_speakers_agenda_item_idx ON agenda_speakers (agenda_item_id) WHERE agenda_item_id IS NOT NULL;

CREATE TABLE agenda_public_comments (
    id             BIGSERIAL PRIMARY KEY,
    agenda_id      BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    agenda_item_id BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    author_user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    author_name    TEXT NOT NULL,
    author_email   TEXT NOT NULL DEFAULT '',
    author_address TEXT NOT NULL DEFAULT '',
    body           TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'approved'
        CONSTRAINT agenda_public_comments_status_allowed CHECK (status IN ('approved', 'hidden')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_comments_agenda_idx ON agenda_public_comments (agenda_id, id DESC);
CREATE INDEX agenda_public_comments_agenda_item_idx ON agenda_public_comments (agenda_item_id) WHERE agenda_item_id IS NOT NULL;
CREATE INDEX agenda_public_comments_author_user_idx ON agenda_public_comments (author_user_id) WHERE author_user_id IS NOT NULL;

CREATE TABLE agenda_status_log (
    id             BIGSERIAL PRIMARY KEY,
    agenda_id      BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    action         TEXT NOT NULL,
    actor_username TEXT NOT NULL DEFAULT '',
    note           TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_status_log_idx ON agenda_status_log (agenda_id, created_at DESC, id DESC);

CREATE TABLE agenda_templates (
    id           BIGSERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    body         TEXT NOT NULL DEFAULT '',
    meeting_time TEXT NOT NULL DEFAULT '',
    items        JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE document_templates (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    doc_kind      TEXT NOT NULL DEFAULT 'resolution',
    description   TEXT NOT NULL DEFAULT '',
    body_template TEXT NOT NULL DEFAULT '',
    is_system     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agenda_documents (
    id             BIGSERIAL PRIMARY KEY,
    agenda_item_id BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    title          TEXT NOT NULL,
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL,
    size_bytes     BIGINT NOT NULL,
    sha256         TEXT NOT NULL,
    object_key     TEXT NOT NULL,
    uploaded_by    BIGINT REFERENCES users(id) ON DELETE SET NULL,
    alt_text       TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_docs_item_idx ON agenda_documents (agenda_item_id, position);
CREATE INDEX agenda_documents_uploaded_by_idx ON agenda_documents (uploaded_by) WHERE uploaded_by IS NOT NULL;

CREATE TABLE council_submissions (
    id                 BIGSERIAL PRIMARY KEY,
    submitted_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    submitted_username TEXT NOT NULL DEFAULT '',
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    section            TEXT NOT NULL DEFAULT '',
    recommended_motion TEXT NOT NULL DEFAULT '',
    fiscal_impact      TEXT NOT NULL DEFAULT '',
    target_date        DATE,
    target_note        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT council_submissions_status_allowed CHECK (status IN ('pending', 'accepted', 'declined')),
    accepted_agenda_id BIGINT REFERENCES agendas(id) ON DELETE SET NULL,
    accepted_item_id   BIGINT REFERENCES agenda_items(id) ON DELETE SET NULL,
    reviewed_by        BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username  TEXT NOT NULL DEFAULT '',
    review_note        TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at        TIMESTAMPTZ,
    target_agenda_id   BIGINT REFERENCES agendas(id) ON DELETE SET NULL
);
CREATE INDEX council_submissions_submitter_idx ON council_submissions (submitted_by);
CREATE INDEX council_submissions_accepted_agenda_idx ON council_submissions (accepted_agenda_id) WHERE accepted_agenda_id IS NOT NULL;
CREATE INDEX council_submissions_accepted_item_idx ON council_submissions (accepted_item_id) WHERE accepted_item_id IS NOT NULL;
CREATE INDEX council_submissions_reviewed_by_idx ON council_submissions (reviewed_by) WHERE reviewed_by IS NOT NULL;
CREATE INDEX council_submissions_target_agenda_idx ON council_submissions (target_agenda_id) WHERE target_agenda_id IS NOT NULL;

CREATE TABLE council_submission_documents (
    id                BIGSERIAL PRIMARY KEY,
    submission_id     BIGINT NOT NULL REFERENCES council_submissions(id) ON DELETE CASCADE,
    title             TEXT NOT NULL,
    filename          TEXT NOT NULL,
    content_type      TEXT NOT NULL,
    size_bytes        BIGINT NOT NULL,
    sha256            TEXT NOT NULL,
    object_key        TEXT NOT NULL,
    uploaded_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    uploaded_username TEXT NOT NULL DEFAULT '',
    approval_status   TEXT NOT NULL DEFAULT 'approved'
        CONSTRAINT council_submission_documents_approval_status_allowed CHECK (approval_status IN (
            'pending', 'approved', 'declined'
        )),
    reviewed_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewed_username TEXT NOT NULL DEFAULT '',
    agenda_doc_id     BIGINT REFERENCES agenda_documents(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at       TIMESTAMPTZ
);
CREATE INDEX council_sub_docs_idx ON council_submission_documents (submission_id, id);
CREATE INDEX council_submission_documents_uploaded_by_idx ON council_submission_documents (uploaded_by) WHERE uploaded_by IS NOT NULL;
CREATE INDEX council_submission_documents_reviewed_by_idx ON council_submission_documents (reviewed_by) WHERE reviewed_by IS NOT NULL;
CREATE INDEX council_submission_documents_agenda_doc_idx ON council_submission_documents (agenda_doc_id) WHERE agenda_doc_id IS NOT NULL;

CREATE TABLE agenda_preferences (
    id                        INTEGER PRIMARY KEY CHECK (id = 1),
    include_item_cover_sheets BOOLEAN NOT NULL DEFAULT TRUE,
    include_page_numbers      BOOLEAN NOT NULL DEFAULT TRUE,
    meeting_location          TEXT NOT NULL DEFAULT '',
    meeting_time              TEXT NOT NULL DEFAULT '',
    other_notes               TEXT NOT NULL DEFAULT '',
    footer_disclosures        TEXT NOT NULL DEFAULT '',
    bodies                    JSONB NOT NULL DEFAULT '["City Council", "Parks Committee", "Planning Commission"]'::jsonb,
    sections                  JSONB NOT NULL DEFAULT '["Opening", "Consent", "Old Business", "New Business", "Public Hearing", "Closing"]'::jsonb,
    categories                JSONB NOT NULL DEFAULT '[{"name": "In-Progress Agendas", "warn_on_leave": false}, {"name": "Finalized Agendas", "warn_on_leave": true}]'::jsonb,
    posting_notice_hours      INTEGER NOT NULL DEFAULT 72,
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE agenda_packet_queue (
    agenda_id       BIGINT PRIMARY KEY REFERENCES agendas(id) ON DELETE CASCADE,
    queued_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT NOT NULL DEFAULT ''
);
"""

def extract_pdf_text(data: bytes, max_chars: int = 500_000) -> str:
    """Extract plain text from PDF bytes using PyMuPDF, capped at max_chars."""
    if not data:
        return ""
    try:
        # Imported here: slow to load.
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            chunks: list[str] = []
            total = 0
            for page in doc:
                txt = page.get_text("text") or ""
                if txt:
                    chunks.append(txt)
                    total += len(txt) + 1
                    if total >= max_chars:
                        break
            return "\n".join(chunks).strip()[:max_chars]
        finally:
            doc.close()
    except Exception:
        logger.warning("Could not read the text of a PDF", exc_info=True)
        return ""


_COUNCIL_MEETING = [
    {"section": "Opening", "title": "Call to Order & Pledge of Allegiance", "description": "", "presenter": "Mayor", "recommended_motion": "", "fiscal_impact": ""},
    {"section": "Opening", "title": "Roll Call & Approval of Agenda", "description": "", "presenter": "City Clerk", "recommended_motion": "Move to approve the agenda as presented.", "fiscal_impact": "None"},
    {"section": "Public Input", "title": "Public Comment", "description": "Members of the public may address the Council for up to 3 minutes.", "presenter": "", "recommended_motion": "", "fiscal_impact": ""},
    {"section": "Consent Agenda", "title": "Approval of Prior Meeting Minutes", "description": "", "presenter": "City Clerk", "recommended_motion": "Move to approve the Consent Agenda.", "fiscal_impact": "None"},
    {"section": "New Business", "title": "Staff Reports & Resolutions", "description": "", "presenter": "City Manager", "recommended_motion": "", "fiscal_impact": ""},
    {"section": "Closing", "title": "Adjournment", "description": "", "presenter": "Mayor", "recommended_motion": "Move to adjourn.", "fiscal_impact": ""},
]

# Name, kind, description and text.
_DOCUMENT_TEMPLATES = [
    (
        "Standard Resolution",
        "resolution",
        "League of Minnesota Cities model resolution with centered bold header, WHEREAS recitals, and BE IT RESOLVED clause.",
        "[center]**RESOLUTION NO. {{doc_number}}**[/center]\n\n"
        "[center]**A Resolution {{title}}**[/center]\n\n"
        "WHEREAS, [insert reasons for supporting the need for the resolution in separate whereas clauses].\n\n"
        "**NOW THEREFORE,** BE IT RESOLVED BY THE CITY COUNCIL OF THE CITY OF {{city_name}}, MINNESOTA AS FOLLOWS:\n\n"
        "Describe the substance of the resolution or the action being taken.\n\n"
        "Passed by the City Council of {{city_name}}, Minnesota this {{meeting_date}}.",
    ),
    (
        "Standard Ordinance",
        "ordinance",
        "League of Minnesota Cities model ordinance with Findings & Purpose, Sections, Repeal, Penalty alternates, and Effective Date.",
        "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
        "[center]**An Ordinance {{title}}**[/center]\n\n"
        "**Findings and Purpose:**\n\n"
        "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
        "**Section 1.**\n"
        "[Definitions, if any words or phrases used in the ordinance need defining.]\n\n"
        "**Section 2.**\n"
        "[General provisions stated in separate sections and subsections in logical order.]\n\n"
        "Section [insert section number here]. **Repeal.** (Repeal any prior inconsistent ordinance by referring to its number, title, and adoption date.)\n\n"
        "Section [insert section number here]. **Penalty.**\n"
        "Alternate 1. Any person violating any provision of this ordinance shall, upon conviction, be punished by a fine not exceeding $1,000 or by imprisonment for a period not exceeding 90 days, or both, plus, in either case, the costs of prosecution.\n\n"
        "Alternate 2. Any person who violates any provision of this ordinance shall, upon conviction, be punished by a fine of not more than $300.\n\n"
        "**Section 3.**\n"
        "**Effective date.** This ordinance becomes effective on {{effective_date}} from and after its passage and publication.\n\n"
        "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
    ),
    (
        "Amending an Existing Ordinance",
        "ordinance",
        "League of Minnesota Cities model ordinance for amending an existing ordinance or section.",
        "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
        "**An Ordinance Amending Ordinance No. [Insert Ordinance No. here] Adopted on [Insert Date Adopted Here], and Titled “An Ordinance Relating To {{title}}”**\n\n"
        "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
        "**Section 1.**\n"
        "Ordinance No. [insert number here] adopted on [insert date adopted here] and titled “An ordinance [insert ordinance title here]” is amended to read:\n\n"
        "**Section 2.**\n"
        "[Repeat the ordinance, section, or subsection as it will read when amended.]\n\n"
        "**Section 3.**\n"
        "This ordinance becomes effective on {{effective_date}} from and after its passage and publication.\n\n"
        "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
    ),
    (
        "Adopting a City Code",
        "ordinance",
        "League of Minnesota Cities model ordinance enacting and adopting a City Code of Ordinances (Minn. Stat. §§ 415.02, 415.021).",
        "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
        "**An Ordinance enacting a Code of ordinances for the City of {{city_name}}, Minnesota Amending, Restating, Revising, Updating, codifying, and compiling certain ordinances of the City Dealing with the Subjects Embraced in the Code of Ordinances, and Providing Penalties for the Violation of the Code of Ordinances**\n\n"
        "WHEREAS Minnesota Statutes §§ 415.02 and 415.021 authorize the city to cause its ordinances to be codified and printed in a book, now therefore:\n\n"
        "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
        "**Section 1.**\n"
        "The general ordinances of the city as amended, restated, revised, updated, codified, and compiled in book form, including penalties for the violations of various provisions thereof, are adopted and shall constitute the Code of Ordinances of the City of {{city_name}}. This Code of Ordinances also adopts, by reference, certain statutes and administrative rules of the State of Minnesota as named in the Code of Ordinances.\n\n"
        "**Section 2.**\n"
        "The Code of Ordinances as adopted in Section 1 shall consist of the following titles:\n\n"
        "**Section 3.**\n"
        "All prior ordinances pertaining to subjects treated in the Code of Ordinances shall be deemed repealed from and after the effective date of this ordinance, except as they are included and re-ordained in whole or in part in the Code of Ordinances; provided this repeal shall not affect any offense committed or penalty incurred, or any right established prior to the effective date of this ordinance, nor shall this repeal affect the provisions of ordinances levying taxes; appropriating money; annexing or detaching territory; establishing franchises; granting special rights to certain persons; authorizing public improvements; authorizing the issuance of bonds or borrowing of money; authorizing the purchase or sale of real or personal property; granting or accepting easements, plat or dedication of land to public use; or vacating or setting the boundaries of streets or other public places; nor shall this repeal affect any other ordinance of a temporary or special nature or pertaining to subjects not contained in or covered by the Code of Ordinances. All fees established in prior ordinances shall remain in effect unless amended in this Code of Ordinances, or until an ordinance adopting a fee schedule is adopted or amended.\n\n"
        "**Section 4.**\n"
        "This ordinance adopting the Code of Ordinances shall be a sufficient publication of any ordinance included in it and not previously published in the city’s official newspaper. The city clerk shall cause a substantial quantity of the Code of Ordinances to be printed for general distribution to the public at actual cost, and shall furnish a copy of the Code of Ordinances to the County Law Library or its designated depository. The official copy of this Code of Ordinances shall be marked and be kept in the office of the city clerk.\n\n"
        "**Section 5.**\n"
        "The Code of Ordinances is declared to be prima facie evidence of the law of the city and shall be received in evidence as provided by Minnesota Statutes by the courts of the State of Minnesota.\n\n"
        "**Section 6.**\n"
        "This ordinance adopting the Code of Ordinances, and the Code of Ordinances itself, shall take effect upon publication of this ordinance in the city’s official newspaper.\n\n"
        "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}.",
    ),
    (
        "Mayoral Proclamation",
        "proclamation",
        "Ceremonial proclamation for community recognition or awareness.",
        "WHEREAS, {{city_name}} recognizes the contributions and importance of {{title}};\n\n"
        "NOW, THEREFORE, I, Mayor of {{city_name}}, do hereby proclaim {{title}} on this {{meeting_date}}, and encourage all residents to observe this occasion.",
    ),
    (
        "Staff Report / Memo",
        "memo",
        "Structured staff memorandum with background, fiscal impact, and recommendation.",
        "TO: Mayor and City Council, {{city_name}}\n"
        "DATE: {{meeting_date}}\n"
        "SUBJECT: {{title}}\n\n"
        "BACKGROUND:\nProvide relevant context, history, and staff analysis.\n\n"
        "FISCAL IMPACT:\nState budget account, cost estimate, or 'None'.\n\n"
        "RECOMMENDATION:\nStaff recommends that the City Council approve {{title}}.",
    ),
]


def add_defaults(conn: Conn) -> None:
    """The settings, and the templates for a meeting and for documents."""
    conn.execute("INSERT INTO agenda_preferences (id, include_item_cover_sheets) VALUES (1, TRUE)")
    conn.execute(
        "INSERT INTO agenda_templates (name, body, meeting_time, items) VALUES (%s, %s, %s, %s::jsonb)",
        ("Regular City Council Meeting", "City Council", "18:30", json.dumps(_COUNCIL_MEETING)),
    )
    for template in _DOCUMENT_TEMPLATES:
        conn.execute(
            "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
            "VALUES (%s, %s, %s, %s, TRUE)",
            template,
        )
