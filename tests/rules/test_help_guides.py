"""The built-in help guides stay complete and match the app."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.support.nginx import read_nginx_config
from app import docs, main  # noqa: F401  (importing the app registers every module)
from app.registry import get_all_registered_modules

from tests.support.web_source import source_file, source_files

ROOT = Path(__file__).resolve().parents[2]
GUIDES = docs.builtin_guides()
UNCOVERED_FILE = Path(__file__).with_name("help_uncovered.txt")
# The most screens that may be without a guide. Lower it as guides are written; never raise it.
MOST_UNCOVERED = 0

HOWTO_HEADINGS = [
    "Who can do this", "Before you start", "Steps", "What happens next",
    "How to undo it", "If something goes wrong", "Related",
]
_GUIDE_LINK = re.compile(r"\]\(([a-z0-9-]+)\.md(?:#([a-z0-9-]+))?\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _heading_id(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _screens() -> set[str]:
    """Every workspace screen: the menu entries of the modules, and the ones the shell adds."""
    screens = {
        item["section"]
        for module in get_all_registered_modules()
        for group in module.nav_groups
        for item in group.get("items", [])
    }
    route_meta = source_file("core/routeMeta").read_text(encoding="utf-8")
    fallback = route_meta[route_meta.index("const FALLBACK") : route_meta.index("};")]
    return screens | set(re.findall(r"^\s+'?([a-z-]+)'?: \[", fallback, re.M))


def _ui_text() -> str:
    """The source of everything a reader sees, where the names in guides must appear."""
    files = [
        path
        for path in source_files()
        if "__tests__" not in path.parts and "test" not in path.parts and not path.name.startswith("HelpDocs")
    ]
    files += (ROOT / "api/app/modules").rglob("*.py")
    # Shared code words the questions the server asks before it goes on.
    files += (path for path in (ROOT / "api/app").rglob("*.py") if "ask_first(" in path.read_text(encoding="utf-8"))
    files.append(ROOT / "web/src/core/words.json")
    text = "\n".join(path.read_text(encoding="utf-8") for path in files)
    return text.replace("&amp;", "&").replace("&rsquo;", "’")


def test_every_guide_file_is_named_for_its_slug_and_has_valid_front_matter():
    files = [*docs.BUILTIN_DIR.glob("*.md"), *(ROOT / "api/app/modules").glob("*/help_docs/*.md")]
    assert sorted(GUIDES) == sorted(path.stem for path in files)
    for guide in GUIDES.values():
        assert docs._SLUG_RE.match(guide.slug), guide.slug
        assert guide.title and guide.category and guide.body, guide.slug
        assert guide.audience in docs.AUDIENCE_VALUES, guide.slug
        assert guide.kind in ("overview", "howto"), guide.slug


def test_links_between_guides_lead_somewhere():
    for guide in GUIDES.values():
        for slug, anchor in _GUIDE_LINK.findall(guide.body):
            assert slug in GUIDES, f"{guide.slug} links to a missing guide: {slug}"
            if anchor:
                headings = re.findall(r"^##+ (.+)$", GUIDES[slug].body, re.M)
                assert anchor in map(_heading_id, headings), f"{guide.slug} links to {slug}#{anchor}"


def test_links_into_the_app_lead_to_a_real_page():
    nginx = read_nginx_config("web/nginx.conf")
    public = set(re.search(r"location ~ \^/\(([a-z|]+)\)\(/\.\*\)", nginx)[1].split("|")) | {"code"}
    screens = _screens()
    for guide in GUIDES.values():
        for url in re.findall(r"(?<!!)\[[^\]]+\]\((/[^)]*)\)", guide.body):
            path = url.split("#")[0].strip("/")
            if path.startswith("app/"):
                assert path[4:] in screens, f"{guide.slug} links to a screen that does not exist: {url}"
            else:
                assert path in public, f"{guide.slug} links to a page that does not exist: {url}"


def test_images_exist_and_say_what_they_show():
    for guide in GUIDES.values():
        for alt, src in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", guide.body):
            assert alt.strip(), f"{guide.slug}: image without alt text: {src}"
            assert (ROOT / "web/public" / src.lstrip("/")).is_file(), f"{guide.slug}: missing image {src}"


@pytest.mark.parametrize("guide", [g for g in GUIDES.values() if g.kind == "howto"], ids=lambda g: g.slug)
def test_a_how_to_has_every_part_of_the_template(guide):
    assert re.findall(r"^## (.+)$", guide.body, re.M) == HOWTO_HEADINGS


def test_every_screen_a_guide_names_exists():
    screens = _screens()
    for guide in GUIDES.values():
        assert not set(guide.routes) - screens, f"{guide.slug} names screens that do not exist"


def test_screens_without_a_guide_are_listed_and_only_get_fewer():
    covered = {route for guide in GUIDES.values() for route in guide.routes}
    listed = {
        line.strip()
        for line in UNCOVERED_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert listed == _screens() - covered, "Update help_uncovered.txt, or write a guide for the new screen"
    assert len(listed) <= MOST_UNCOVERED


def test_names_in_bold_are_on_screen():
    """Bold is for names of menus, buttons and fields, so that a renamed one fails here."""
    ui = _ui_text()
    missing = [
        f"{guide.slug}: {name}"
        for guide in GUIDES.values()
        for name in _BOLD.findall(guide.body)
        if name not in ui
    ]
    assert not missing
