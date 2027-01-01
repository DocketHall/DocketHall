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

"""Action items about agendas for the notification bell."""
from __future__ import annotations

from ...values.dates import in_words
from ...registry.notification_items import ActionItem, Bell, snippet
from .packet_queue import MAX_ATTEMPTS
from ...text.words import words_for


def council_proposal_items(bell: Bell) -> list[ActionItem]:
    """Proposed agenda items waiting to be assigned."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, title, submitted_username, target_date, created_at
        FROM council_submissions
        WHERE status = 'pending'
        ORDER BY created_at DESC
        """
    )
    for r in rows:
        sid, stitle, sub_user = r["id"], r["title"], r["submitted_username"]
        target_date, created_at = r["target_date"], r["created_at"]
        date_txt = f" · target {in_words(target_date)}" if target_date else ""
        items.append({
            "key": f"agenda-proposal-{sid}",
            "category": "agendas",
            "badge": "Agenda Proposal",
            "severity": "urgent",
            "title": stitle,
            "detail": f"Proposed by @{sub_user}{date_txt} — awaiting assignment.",
            "route": "#agendas/queue",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def proposal_file_items(bell: Bell) -> list[ActionItem]:
    """Files added to a proposal after it was accepted, waiting for staff to approve them."""
    rows = bell.rows_waiting(
        """
        SELECT sd.id, sd.filename, sd.uploaded_username, sd.created_at, s.title
        FROM council_submission_documents sd
        JOIN council_submissions s ON s.id = sd.submission_id
        WHERE sd.approval_status = 'pending'
        ORDER BY sd.created_at DESC
        """
    )
    return [
        {
            "key": f"agenda-proposal-file-{r['id']}",
            "category": "agendas",
            "badge": "Proposal File",
            "severity": "standard",
            "title": r["title"],
            "detail": f"@{r['uploaded_username']} added {r['filename']} — awaiting approval.",
            "route": "#agendas/queue",
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


def missing_packet_items(bell: Bell) -> list[ActionItem]:
    """Published agendas whose packet could not be made after several tries."""
    rows = bell.rows_waiting(
        "SELECT q.agenda_id, q.queued_at, a.title FROM agenda_packet_queue q JOIN agendas a ON a.id = q.agenda_id "
        "WHERE q.attempts >= %s AND q.next_attempt_at <= now() ORDER BY q.queued_at DESC",
        (MAX_ATTEMPTS,),
    )
    return [
        {
            "key": f"agenda-packet-{r['agenda_id']}",
            "category": "agendas",
            "badge": "Packet Not Made",
            "severity": "standard",
            "title": r["title"] or f"Agenda #{r['agenda_id']}",
            "detail": "The packet PDF could not be made. It may be too large: attach long reports and photos as PDF files.",
            "route": f"#agendas/{r['agenda_id']}",
            "created_at": r["queued_at"].isoformat(),
        }
        for r in rows
    ]


def public_comment_items(bell: Bell) -> list[ActionItem]:
    """Public comments from the last two weeks."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT c.id, c.agenda_id, a.title AS agenda_title, c.author_name, c.body, c.created_at
        FROM agenda_public_comments c
        JOIN agendas a ON a.id = c.agenda_id
        WHERE c.created_at > now() - interval '14 days'
        ORDER BY c.id DESC
        """
    )
    for r in rows:
        cid, aid, atitle = r["id"], r["agenda_id"], r["agenda_title"]
        author, body, created_at = r["author_name"], r["body"], r["created_at"]
        items.append({
            "key": f"agenda-comment-{cid}",
            "category": "agendas",
            "badge": "Public Comment",
            "severity": "standard",
            "title": atitle or f"Agenda #{aid}",
            "detail": f"From {author}: {snippet(body)}",
            "route": f"#agendas/{aid}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def speaker_items(bell: Bell) -> list[ActionItem]:
    """People waiting to speak."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT s.id, s.agenda_id, a.title AS agenda_title, s.speaker_name, s.stance, s.topic_note, s.created_at
        FROM agenda_speakers s
        JOIN agendas a ON a.id = s.agenda_id
        WHERE s.status = 'waiting'
        ORDER BY s.id DESC
        """
    )
    for r in rows:
        sid, aid, atitle, sname = r["id"], r["agenda_id"], r["agenda_title"], r["speaker_name"]
        stance, topic, created_at = r["stance"], r["topic_note"], r["created_at"]
        items.append({
            "key": f"agenda-speaker-{sid}",
            "category": "agendas",
            "badge": "Speaker Sign-Up",
            "severity": "standard",
            "title": f"{sname} · {atitle or f'Agenda #{aid}'}",
            "detail": f"Stance: {words_for('speaker_stance', stance)}" + (f" — {snippet(topic)}" if topic else ""),
            "route": f"#agendas/{aid}/live",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
