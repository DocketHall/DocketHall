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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ....answers import Answer
from .values import (AudienceKind, DigestStatus, StoryKind)


class NewsletterListOut(Answer):
    id: str
    label: str
    kind: AudienceKind
    count: int


class NewsletterAudiencesOut(Answer):
    lists: list[NewsletterListOut]
    groups: list[NewsletterListOut]


class NewsletterStoryItemOut(Answer):
    url: str
    body: str
    when: str
    title: str
    status: str
    location: str


class NewsletterStoriesOut(Answer):
    kind: StoryKind
    items: list[NewsletterStoryItemOut]
    heading: str


class DigestIssueOut(Answer):
    id: int
    slug: str
    topic: str
    subject: str
    subtitle: str
    window_start: str
    window_end: str
    sections: list[NewsletterStoriesOut]
    status: DigestStatus
    archive_public: bool
    sent_at: str | None
    recipient_count: int
    created_by: str
    sent_by: str
    created_at: str


class DigestListOut(Answer):
    digests: list[DigestIssueOut]


class DigestTestOut(Answer):
    ok: bool
    sent_to: str


class DigestOut(Answer):
    ok: bool
    slug: str
    recipient_count: int


class MailchimpImportResultOut(Answer):
    dry_run: bool
    topic: str
    valid: int
    new: int
    already_subscribed: int
    skipped_status: int
    invalid: int
