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


"""Changes to the tables of the website and communications since they were first made."""
from ...migrations import Migration
from ...unique_names import Name, OneOfEach

MIGRATIONS = (
    Migration("0001", "form_answer_forwarding", """
        ALTER TABLE city_form_submissions ADD COLUMN forward_status TEXT NOT NULL DEFAULT ''
            CONSTRAINT city_form_submissions_forward_status_allowed CHECK (forward_status IN ('', 'waiting', 'sent', 'not_sent'));
        CREATE INDEX city_form_subs_waiting_idx ON city_form_submissions (form_id, id) WHERE forward_status = 'waiting';
    """),
    Migration(
        "0002", "notice_response_client_key",
        "ALTER TABLE city_notice_responses ADD COLUMN client_key TEXT NOT NULL DEFAULT ''",
    ),
    Migration(
        "0003", "notice_attachment_size",
        "ALTER TABLE city_notices ADD COLUMN attachment_size_bytes BIGINT NOT NULL DEFAULT 0",
    ),
    # When the file there now was stored (pdf_accessibility/exemptions.py). A file uploaded before this was recorded
    # was stored no later than the last change to its notice.
    Migration("0004", "when_attachments_were_stored", """
        ALTER TABLE city_notices ADD COLUMN attachment_stored_at TIMESTAMPTZ;
        UPDATE city_notices SET attachment_stored_at = updated_at WHERE attachment_key <> '';
        CREATE FUNCTION city_notices_attachment_stored_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.attachment_stored_at := now();
            RETURN NEW;
        END $$;
        CREATE TRIGGER city_notices_attachment_stored_at BEFORE UPDATE OF attachment_key ON city_notices
            FOR EACH ROW WHEN (NEW.attachment_key IS DISTINCT FROM OLD.attachment_key) EXECUTE FUNCTION city_notices_attachment_stored_at();
    """),
    # The example House Watch form took a return before the departure. A form staff have since changed keeps its rule.
    Migration("0005", "house_watch_return_not_before_departure", """
        UPDATE city_forms SET fields = (
            SELECT jsonb_agg(
                CASE WHEN question->>'key' = 'return_date' AND question->>'type' = 'date' AND NOT question ? 'not_before'
                     THEN question || '{"not_before": "departure_date"}'::jsonb ELSE question END
                ORDER BY place)
            FROM jsonb_array_elements(fields) WITH ORDINALITY AS listed(question, place))
        WHERE slug = 'house-watch' AND fields @> '[{"key": "departure_date", "type": "date"}]'::jsonb
    """, repeat_on_restore=True),
    # Whether publishing this notice emails the people signed up for notices, kept until the scheduler publishes it.
    Migration(
        "0006", "notice_subscriber_choice",
        "ALTER TABLE city_notices ADD COLUMN notify_subscribers BOOLEAN NOT NULL DEFAULT TRUE",
    ),
    # New cities once started with a form that asked for records. Its answers never reach the records requests, so they
    # get no due date there. It comes off the website where records requests are taken, unless staff have changed it.
    # Its answers are kept.
    Migration("0007", "one_way_to_ask_for_records", """
        UPDATE city_forms SET is_public = FALSE
        WHERE slug = 'data-request' AND created_by = 'system' AND updated_at = created_at
          AND EXISTS (SELECT 1 FROM core_modules WHERE module_id = 'records' AND enabled
                      AND COALESCE((features->>'foia_requests')::boolean, TRUE))
    """, repeat_on_restore=True),
    # A form that asks who is sending it takes a phone number in place of an email.
    Migration(
        "0008", "form_answer_phone",
        "ALTER TABLE city_form_submissions ADD COLUMN submitter_phone TEXT NOT NULL DEFAULT ''",
    ),
    # The example volunteer application could be sent with no way to reply. A form staff have since changed is left alone.
    Migration("0009", "volunteers_say_how_to_reply", """
        UPDATE city_forms SET allow_anonymous = FALSE
        WHERE slug = 'commission-application' AND created_by = 'system' AND updated_at = created_at
    """, repeat_on_restore=True),
    # Emailing subscribers is something staff choose. Drafts from before have a choice that nobody made.
    Migration("0010", "emailing_a_notice_is_chosen", """
        ALTER TABLE city_notices ALTER COLUMN notify_subscribers SET DEFAULT FALSE;
        UPDATE city_notices SET notify_subscribers = FALSE WHERE NOT is_published;
    """),
    OneOfEach("0011", "one_blog_category_of_each_name", names=(Name("blog_categories", "name"),)),
)
