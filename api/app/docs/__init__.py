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

"""Software user documentation.

Built-in guides are the Markdown files in `help_docs/`, here and in a module's own folder, so they change with each release. The
database holds only what a city writes itself: its own guides, and its versions of built-in ones.
A row whose slug matches a built-in replaces it until it is reverted.
"""
import hashlib
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ..values.bounded_types import RequiredText
from ..answers.paging import Limit, Offset, cut_page
from .. import registry
from ..audit import record_audit
from ..auth.sessions import current_user, in_person, is_full_admin, require_permission
from ..auth.roles import does_staff_work, has_permission
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..db import pool
from .models import PublicGuideOut
from ..values.slugs import slugify
from ..db.rows import Conn, Row, returned_row
from ..saving.two_editors import ask_before_overwriting
from ..answers import LEFT_OUT, Answer

router = APIRouter(prefix="/api/docs", tags=["docs"])

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
AUDIENCE_VALUES = ("all", "public", "council", "staff", "admin")
APP = Path(__file__).parents[1]
BUILTIN_DIR = APP / "help_docs"

TABLES = """
CREATE TABLE core_help_guides (
    id           BIGSERIAL PRIMARY KEY,
    slug         TEXT NOT NULL UNIQUE,
    title        TEXT NOT NULL,
    category     TEXT NOT NULL DEFAULT 'General',
    audience     TEXT NOT NULL DEFAULT 'all'
        CONSTRAINT core_help_guides_audience_allowed CHECK (audience IN ('all', 'public', 'council', 'staff', 'admin')),
    sort_order   INTEGER NOT NULL DEFAULT 100,
    body         TEXT NOT NULL DEFAULT '',
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    base_hash    TEXT NOT NULL DEFAULT '',
    updated_by   TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE core_help_feedback (
    kind    TEXT NOT NULL
        CONSTRAINT core_help_feedback_kind_allowed CHECK (kind IN ('helpful', 'unhelpful', 'no_results')),
    subject TEXT NOT NULL,
    hits    INTEGER NOT NULL DEFAULT 1,
    last_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, subject)
);
"""

# Anyone may send feedback, so the number of different search phrases kept has a ceiling.
_MAX_SEARCHES_KEPT = 500

# Every reader's list of guides holds the city's own in full, so together they have a ceiling too.
_MAX_CITY_GUIDES = 300
_MAX_CITY_GUIDE_TEXT = 5_000_000

_COLUMNS = "id, slug, title, category, audience, sort_order, body, is_published, base_hash, updated_by, created_at, updated_at"


class HelpFeedbackOut(Answer):
    kind: str
    subject: str
    hits: int


class HelpGuideOut(Answer):
    slug: str
    title: str
    category: str
    audience: str
    sort_order: int
    body: str
    is_published: bool
    source: Literal["builtin", "city", "customized"] = LEFT_OUT
    routes: list[str]
    builtin_changed: bool = LEFT_OUT
    updated_by: str = LEFT_OUT
    updated_at: str | None


@dataclass(frozen=True)
class BuiltinGuide:
    slug: str
    title: str
    category: str
    audience: str
    sort_order: int
    body: str
    kind: str
    routes: tuple[str, ...]
    # Modules, or `module.feature`, without which the guide is no use.
    needs: tuple[str, ...] = ()
    # The module whose folder it is in.
    module: str = ""

    @property
    def digest(self) -> str:
        text = "\x00".join((self.title, self.category, self.audience, self.body))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_guide(text: str) -> BuiltinGuide:
    """Read a guide file: `key: value` front matter between `---` lines, then Markdown."""
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not match:
        raise ValueError("A guide starts with front matter between --- lines")
    meta = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        value = value.strip()
        # A title holding a colon is often quoted, as YAML would need.
        if len(value) > 1 and value[0] == value[-1] == '"':
            value = value[1:-1]
        meta[key.strip()] = value
    def listed(key: str) -> tuple[str, ...]:
        return tuple(r.strip() for r in meta.get(key, "").strip("[]").split(",") if r.strip())

    return BuiltinGuide(
        slug=meta["slug"],
        title=meta["title"],
        category=meta["category"],
        audience=meta["audience"],
        sort_order=int(meta["sort_order"]),
        kind=meta.get("type", "overview"),
        routes=listed("routes"),
        needs=listed("needs"),
        body=match.group(2).strip(),
    )


@lru_cache(maxsize=1)
def builtin_guides() -> dict[str, BuiltinGuide]:
    guides = [parse_guide(path.read_text(encoding="utf-8")) for path in sorted(BUILTIN_DIR.glob("*.md"))]
    guides += [
        replace(parse_guide(path.read_text(encoding="utf-8")), module=path.parent.parent.name)
        for path in sorted(APP.glob("modules/*/help_docs/*.md"))
    ]
    return {guide.slug: guide for guide in guides}


class DocIn(BaseModel):
    slug: str = Field(default="", max_length=120)
    title: RequiredText = Field(..., max_length=500)
    category: str = Field(default="General", max_length=120)
    audience: Literal["all", "public", "council", "staff", "admin"] = "all"
    sort_order: int = 100
    body: str = Field(default="", max_length=200000)
    is_published: bool = True


def _city_guide(row: Row, builtin: BuiltinGuide | None) -> dict:
    return {
        "slug": row["slug"],
        "title": row["title"],
        "category": row["category"],
        "audience": row["audience"],
        "sort_order": row["sort_order"],
        "body": row["body"],
        "is_published": bool(row["is_published"]),
        "source": "customized" if builtin else "city",
        "routes": list(builtin.routes) if builtin else [],
        "builtin_changed": bool(builtin and row["base_hash"] != builtin.digest),
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _builtin_guide(guide: BuiltinGuide) -> dict:
    return {
        "slug": guide.slug,
        "title": guide.title,
        "category": guide.category,
        "audience": guide.audience,
        "sort_order": guide.sort_order,
        "body": guide.body,
        "is_published": True,
        "source": "builtin",
        "routes": list(guide.routes),
        "builtin_changed": False,
        "updated_by": "",
        "updated_at": None,
    }


def _all_guides() -> list[dict]:
    """Built-in guides with the city's versions laid over them, then the city's own."""
    with pool.connection() as conn:
        rows = conn.execute(f"SELECT {_COLUMNS} FROM core_help_guides").fetchall()
        had = {module.id for module in registry.modules_of_city(conn)}
    # A guide to a module that this city was not given is not shown to anyone, even to edit.
    builtins = {slug: guide for slug, guide in builtin_guides().items() if not guide.module or guide.module in had}
    merged = {slug: _builtin_guide(guide) for slug, guide in builtins.items()}
    for row in rows:
        merged[row["slug"]] = _city_guide(row, builtins.get(row["slug"]))
    return sorted(merged.values(), key=lambda g: (g["sort_order"], g["title"].lower()))


def _screen_switches() -> dict[str, tuple[str, str]]:
    """Which module, and which of its features, each menu screen belongs to."""
    return {
        item["section"]: (module.id, item.get("feature", ""))
        for module in registry.get_all_registered_modules()
        for group in module.nav_groups
        for item in group.get("items", [])
    }


def _in_use(guides: list[dict]) -> list[dict]:
    """Leave out guides about parts of the app this city has turned off."""
    enabled = set(registry.get_enabled_module_ids())
    features = registry.get_all_module_features()
    screens = _screen_switches()

    def on(module: str, feature: str = "") -> bool:
        return module in enabled and (not feature or features.get(module, {}).get(feature, True))

    def useful(guide: dict) -> bool:
        builtin = builtin_guides().get(guide["slug"])
        if builtin and builtin.module and not on(builtin.module):
            return False
        if builtin and not all(on(*need.split(".", 1)) for need in builtin.needs):
            return False
        # A screen outside every module is always there.
        return not guide["routes"] or any(route not in screens or on(*screens[route]) for route in guide["routes"])

    return [g for g in guides if useful(g)]


def _without_editor_fields(guide: dict) -> dict:
    return {k: v for k, v in guide.items() if k not in ("updated_by", "builtin_changed", "source")}


def _allowed_audiences_for_user(user: dict) -> tuple[str, ...]:
    role = (user or {}).get("role") or ""
    if is_full_admin(user) or has_permission(user, "settings.manage"):
        return AUDIENCE_VALUES
    if not in_person(user):  # A token reads the staff guides when one of its permissions is for a job at the city.
        return ("all", "public", "staff") if does_staff_work({**user, "role": "non_admin_staff"}) else ("all", "public")
    if role in ("admin_staff", "non_admin_staff"):
        return ("all", "public", "council", "staff")
    if role == "council_member":
        return ("all", "public", "council")
    return ("all", "public")


_FILLER = {"a", "an", "the", "i", "do", "how", "to", "can", "my", "of", "in", "on", "is", "for", "and", "what", "where"}


# HelpMarkdown.jsx reads the same links on the help pages.
# Words without "[", so that a text full of them does not take a time that grows with its square.
_GUIDE_LINK_RE = re.compile(r"\[([^\[\]]+)\]\((?:\./)?([a-z0-9][a-z0-9-]*)\.md(#[a-z0-9-]+)?\)")


def _with_links_for(body: str, base: str, slugs: set[str]) -> str:
    """Give links to these guides their address, and leave only the words of links to any other guide."""
    return _GUIDE_LINK_RE.sub(
        lambda link: f"[{link[1]}]({base}/{link[2]}{link[3] or ''})" if link[2] in slugs else link[1], body
    )


def search_guides(user: dict, query: str, limit: int = 3) -> list[dict]:
    """The guides this reader may see that best answer a question, for the assistant."""
    signed_in = bool(user.get("id"))
    audiences = _allowed_audiences_for_user(user) if signed_in else ("all", "public")
    terms = [w for w in re.findall(r"[a-z0-9]+", (query or "").lower()) if w not in _FILLER]
    scored = []
    readable = [g for g in _in_use(_all_guides()) if g["is_published"] and g["audience"] in audiences]
    for guide in readable:
        title, body = guide["title"].lower(), guide["body"].lower()
        # A question holds words no guide has, so any match counts and more matches rank higher.
        score = sum(10 if term in title else 1 if term in body else 0 for term in terms)
        if score:
            scored.append((-score, guide["sort_order"], guide["slug"], guide))
    base = "/app/help" if signed_in else "/help"
    slugs = {guide["slug"] for guide in readable}
    return [
        {"title": guide["title"], "url": f"{base}/{slug}", "text": _with_links_for(guide["body"], base, slugs)[:6000]}
        for _, _, slug, guide in sorted(scored, key=lambda hit: hit[:3])[:limit]
    ]


@router.get("/public", response_model=list[PublicGuideOut], response_model_exclude_unset=True)
def list_public_docs():
    return [
        _without_editor_fields(g) for g in _in_use(_all_guides())
        if g["is_published"] and g["audience"] in ("all", "public")
    ][:200]


class FeedbackIn(BaseModel):
    kind: Literal["helpful", "unhelpful", "no_results"]
    # The guide's slug, or the words that found nothing.
    subject: RequiredText = Field(..., max_length=80)


@router.post("/feedback", status_code=204)
def send_feedback(body: FeedbackIn):
    """Count a reader's answer. Nothing about who sent it is kept."""
    # audit-exempt: an anonymous count, not a change to city records
    if is_demo_mode():
        return
    subject = " ".join(body.subject.lower().split())
    if body.kind != "no_results" and subject not in {g["slug"] for g in _all_guides() if g["is_published"]}:
        raise HTTPException(status_code=404, detail="Documentation page not found")
    # Search boxes get pasted addresses and account numbers, which are not worth keeping.
    if not subject or (body.kind == "no_results" and ("@" in subject or re.search(r"\d{3}", subject))):
        return
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO core_help_feedback (kind, subject) VALUES (%s, %s) "
            "ON CONFLICT (kind, subject) DO UPDATE SET hits = core_help_feedback.hits + 1, last_at = now()",
            (body.kind, subject),
        )
        if body.kind == "no_results":
            # Make room by dropping what was searched for least, the oldest first, so junk cannot fill the list for good.
            conn.execute(
                "DELETE FROM core_help_feedback WHERE kind = 'no_results' AND subject IN ("
                "SELECT subject FROM core_help_feedback WHERE kind = 'no_results' AND subject <> %s "
                "ORDER BY hits DESC, last_at DESC, subject OFFSET %s)",
                (subject, _MAX_SEARCHES_KEPT - 1),
            )


@router.get("/feedback", response_model=list[HelpFeedbackOut], response_model_exclude_unset=True)
def read_feedback(
    response: Response, limit: Limit = 200, offset: Offset = 0,
    _: dict = Depends(require_permission("settings.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT kind, subject, hits FROM core_help_feedback ORDER BY hits DESC, subject, kind LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
    rows = cut_page(response, rows, limit, offset)
    return [{"kind": r["kind"], "subject": r["subject"], "hits": r["hits"]} for r in rows]


@router.get("", response_model=list[HelpGuideOut], response_model_exclude_unset=True)
def list_docs(user: dict | None = Depends(current_user)):
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if has_permission(user, "settings.manage"):
        return _all_guides()
    audiences = _allowed_audiences_for_user(user)
    return [_without_editor_fields(g) for g in _in_use(_all_guides()) if g["is_published"] and g["audience"] in audiences]


def _checked(body: DocIn) -> tuple[str, str]:
    return body.title, (body.category or "").strip() or "General"


def _check_slug(slug: str) -> None:
    if not _SLUG_RE.match(slug):
        raise HTTPException(status_code=400, detail="Slug must be 2-64 lowercase letters, digits, or hyphens")


def _taken(slug: str) -> HTTPException:
    return HTTPException(status_code=409, detail=f"A documentation page with slug '{slug}' already exists")


def _refuse_too_much(conn: Conn, slug: str, body: str) -> None:
    others = returned_row(conn.execute(
        "SELECT count(*) AS guides, COALESCE(sum(length(body)), 0) AS text FROM core_help_guides WHERE slug <> %s", (slug,)
    ))
    if others["guides"] >= _MAX_CITY_GUIDES or others["text"] + len(body) > _MAX_CITY_GUIDE_TEXT:
        raise HTTPException(status_code=409, detail="The help guides are full. Delete or shorten one first.")


@router.post("", status_code=201, response_model=HelpGuideOut, response_model_exclude_unset=True)
def create_doc(
    body: DocIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Creating help documentation")
    title, category = _checked(body)
    slug = slugify(body.slug or title, "guide", 64)
    _check_slug(slug)
    if slug in builtin_guides():
        raise _taken(slug)
    try:
        with pool.connection() as conn:
            _refuse_too_much(conn, slug, body.body)
            row = returned_row(conn.execute(
                "INSERT INTO core_help_guides "
                "(slug, title, category, audience, sort_order, body, is_published, updated_by) "
                f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_COLUMNS}",
                (slug, title, category, body.audience, int(body.sort_order), body.body or "", bool(body.is_published), user["username"]),
            ))
            record_audit(user["username"], "doc.create", "help_doc", slug, f"Created doc '{title}'", conn=conn)
    except UniqueViolation as exc:
        raise _taken(slug) from exc
    return _city_guide(row, None)


@router.put("/{slug}", response_model=HelpGuideOut, response_model_exclude_unset=True)
def update_doc(
    slug: str,
    body: DocIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Save a city guide, or the city's version of a built-in one."""
    require_not_demo_mode("Updating help documentation")
    title, category = _checked(body)
    values = (title, category, body.audience, int(body.sort_order), body.body or "", bool(body.is_published), user["username"])
    builtin = builtin_guides().get(slug)
    # A built-in keeps its address, so that links to it go on working.
    # The editor sends the saved address back; only a changed one is rebuilt.
    typed = (body.slug or "").strip()
    new_slug = slug if builtin or not typed or typed == slug else slugify(typed, "guide", 64)
    _check_slug(new_slug)
    if new_slug != slug and new_slug in builtin_guides():
        raise _taken(new_slug)
    try:
        with pool.connection() as conn:
            row: Row | None
            ask_before_overwriting(conn, "core_help_guides", {"title": title, "body": body.body or ""}, {"slug": slug}, logged=("help_doc", slug))
            _refuse_too_much(conn, slug, body.body)
            if builtin:
                row = returned_row(conn.execute(
                    "INSERT INTO core_help_guides "
                    "(slug, title, category, audience, sort_order, body, is_published, updated_by, base_hash) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (slug) DO UPDATE SET title = EXCLUDED.title, category = EXCLUDED.category, "
                    "audience = EXCLUDED.audience, sort_order = EXCLUDED.sort_order, body = EXCLUDED.body, "
                    "is_published = EXCLUDED.is_published, updated_by = EXCLUDED.updated_by, "
                    f"base_hash = EXCLUDED.base_hash, updated_at = now() RETURNING {_COLUMNS}",
                    (slug, *values, builtin.digest),
                ))
            else:
                row = conn.execute(
                    "UPDATE core_help_guides SET slug = %s, title = %s, category = %s, audience = %s, "
                    "sort_order = %s, body = %s, is_published = %s, updated_by = %s, updated_at = now() "
                    f"WHERE slug = %s RETURNING {_COLUMNS}",
                    (new_slug, *values, slug),
                ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Documentation page not found")
            record_audit(user["username"], "doc.update", "help_doc", new_slug, f"Updated doc '{title}'", conn=conn)
    except UniqueViolation as exc:
        raise _taken(new_slug) from exc
    return _city_guide(row, builtin)


@router.delete("/{slug}", status_code=204)
def delete_doc(
    slug: str,
    user: dict = Depends(require_permission("settings.manage")),
):
    """Delete a city guide, or revert a built-in one to the version that ships with the app."""
    require_not_demo_mode("Deleting help documentation")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM core_help_guides WHERE slug = %s RETURNING title", (slug,)).fetchone()
        if not row:
            if slug in builtin_guides():
                raise HTTPException(status_code=400, detail="Built-in guides cannot be deleted. Unpublish it instead.")
            raise HTTPException(status_code=404, detail="Documentation page not found")
        action = ("doc.revert", "Reverted doc") if slug in builtin_guides() else ("doc.delete", "Deleted doc")
        record_audit(user["username"], action[0], "help_doc", slug, f"{action[1]} '{row['title']}'", conn=conn)
