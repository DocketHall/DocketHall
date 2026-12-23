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

"""Every change staff make to the website is in the audit log: who, what kind of thing, and which one."""

import hashlib

from tests.support.payments import ok, sql, uid
from tests.support.website import audits, picture

IMAGE = {"file": ("p.png", picture(), "image/png")}


def test_page_and_quick_link_changes_are_recorded(admin_client, monkeypatch):
    from app import pages
    from app.pages import statement as statement_text

    page = str(ok(admin_client.post("/api/pages", json={"title": "Parks", "body": "Text"}), 201)["id"])
    ok(admin_client.patch(f"/api/pages/{page}", json={"summary": "New"}))
    ok(admin_client.delete(f"/api/pages/{page}"))
    link = str(ok(admin_client.post("/api/pages/quick-links", json={"label": "Pay", "url": "/pay"}), 201)["id"])
    ok(admin_client.patch(f"/api/pages/quick-links/{link}", json={"label": "Pay a bill"}))
    ok(admin_client.delete(f"/api/pages/quick-links/{link}"))
    ok(admin_client.post("/api/pages/seed-legal-templates"))
    statement = ok(admin_client.post("/api/pages/accessibility-statement/use-current-template"))["id"]
    # A later version replaces text that an earlier one generated and nobody edited.
    sql("UPDATE city_pages SET body = 'Old text' WHERE id = %s", statement)
    monkeypatch.setattr(statement_text, "_OLD_STATEMENT_HASHES", {hashlib.sha256(b"Old text").hexdigest()})
    pages.bootstrap()
    assert audits("pages.") == [
        ("admin", "pages.create", "city_pages", page),
        ("admin", "pages.update", "city_pages", page),
        ("admin", "pages.delete", "city_pages", page),
        ("admin", "pages.quick_link_create", "quick_link", link),
        ("admin", "pages.quick_link_update", "quick_link", link),
        ("admin", "pages.quick_link_delete", "quick_link", link),
        ("admin", "pages.seed_legal_templates", "city_pages", "legal_templates"),
        ("admin", "pages.statement_replaced", "city_pages", str(statement)),
        ("system", "pages.statement_updated", "city_pages", str(statement)),
    ]


def test_blog_changes_are_recorded(admin_client, anon_client):
    from app.blog import routes

    def do(method, path, status=200, **kw):
        return ok(admin_client.request(method, f"/api/blog/{path}", **kw), status)

    category = str(do("POST", "categories", 201, json={"name": f"News {uid()}"})["id"])
    do("PATCH", f"categories/{category}", json={"description": "New"})
    do("POST", f"categories/{category}/image", files=IMAGE)
    do("DELETE", f"categories/{category}/image")
    post = str(do("POST", "posts", 201, json={
        "category_id": int(category), "title": "Parks", "body": "Text", "is_published": True,
        "publish_at": "2099-01-01T00:00:00Z"})["id"])
    sql("UPDATE blog_posts SET publish_at = now() - interval '1 minute'")
    assert routes.run_scheduled_publishing() == 1
    do("PATCH", f"posts/{post}", json={"title": "Parks and trails"})
    do("POST", f"posts/{post}/image", files=IMAGE)
    do("DELETE", f"posts/{post}/image")
    ok(anon_client.post(f"/api/blog/public/posts/{post}/comments", json={"author_name": "Sam", "body": "Good"}), 201)
    comment = str(sql("SELECT id FROM blog_comments")[0])
    do("PATCH", f"comments/{comment}", json={"status": "approved"})
    do("DELETE", f"comments/{comment}")
    do("DELETE", f"posts/{post}")
    do("DELETE", f"categories/{category}")
    assert audits("blog.") == [
        ("admin", "blog.category_create", "blog_categories", category),
        ("admin", "blog.category_update", "blog_categories", category),
        ("admin", "blog.category_image", "blog_categories", category),
        ("admin", "blog.category_image_delete", "blog_categories", category),
        ("admin", "blog.post_create", "blog_posts", post),
        ("system", "blog.scheduled_publish", "blog_posts", post),
        ("admin", "blog.post_update", "blog_posts", post),
        ("admin", "blog.post_image", "blog_posts", post),
        ("admin", "blog.post_image_delete", "blog_posts", post),
        ("admin", "blog.comment_moderate", "blog_comments", comment),
        ("admin", "blog.comment_delete", "blog_comments", comment),
        ("admin", "blog.post_delete", "blog_posts", post),
        ("admin", "blog.category_delete", "blog_categories", category),
    ]


def test_taking_answers_out_of_the_system_is_recorded(admin_client, anon_client):
    form = str(ok(admin_client.post("/api/forms", json={"title": "Survey", "fields": [{"key": "note", "label": "Note"}]}), 201)["id"])
    answer = str(ok(anon_client.post(f"/api/forms/public/{form}/submit", json={"responses": {"note": "Hi"}}), 201)["id"])
    assert admin_client.get(f"/api/forms/{form}/submissions.csv").status_code == 200
    assert admin_client.get(f"/api/forms/submissions/{answer}/pdf").status_code == 200
    assert audits("form.submission") == [
        ("admin", "form.submissions_export", "city_forms", form),
        ("admin", "form.submission_pdf", "form_submission", answer),
    ]
