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

"""Tools."""

from __future__ import annotations

import pytest

from app.ai_assistant import conversation, provider_settings
from app.ai_assistant import providers as ai_providers
from tests.support.assistant import command, plain, streamed


def test_ai_blog_notice_page_publish_without_duplication(admin_client):
    from app import ai_assistant

    admin_client.put("/api/modules/admin/communications", json={"enabled": True})
    user = admin_client.get("/api/me").json()
    title = "Friendly Reminder: Please Keep Dogs Away from Local Feral Cat Herds"

    # 1. Blog post: create draft -> publish via update_blog_post -> no duplicate
    res_draft, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": title, "summary": "Keep dogs leashed.", "body": "Please keep dogs away.", "is_published": False},
        user,
    )
    assert res_draft["ok"] is True, res_draft
    assert res_draft["is_published"] is False
    post_id = res_draft["post_id"]

    listed, _ = ai_assistant.execute_tool("list_blog_posts", {"search": "Feral Cat"}, user)
    assert listed["ok"] is True
    assert any(p["id"] == post_id and p["is_published"] is False for p in listed["posts"])

    res_pub, _ = ai_assistant.execute_tool(
        "update_blog_post",
        {"post_id": post_id, "is_published": True},
        user,
    )
    assert res_pub["ok"] is True
    assert res_pub["post_id"] == post_id
    assert res_pub["is_published"] is True

    # Calling create_blog_post again with the same title must NOT create a duplicate
    res_dup, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": title, "body": "Duplicate attempt", "is_published": True},
        user,
    )
    assert res_dup["ok"] is False

    # 2. Blog post draft -> create_blog_post(is_published=True) must not publish or change it
    draft2_title = "Street Sweeping Schedule Change"
    d2, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": draft2_title, "body": "Sweeping starts Monday.", "is_published": False},
        user,
    )
    p2, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": draft2_title, "body": "Sweeping starts Tuesday.", "is_published": True},
        user,
    )
    assert p2["ok"] is False
    assert "update_blog_post" in p2["error"] and str(d2["post_id"]) in p2["error"]
    listed2, _ = ai_assistant.execute_tool("list_blog_posts", {"search": draft2_title}, user)
    assert [p["is_published"] for p in listed2["posts"]] == [False]

    # 3. Notice: create draft -> update_notice publishes same row
    n_draft, _ = ai_assistant.execute_tool(
        "create_notice",
        {"title": "Water Main Flushing", "category": "Notice", "body": "Next Tuesday.", "is_public": False},
        user,
    )
    assert n_draft["ok"] is True
    assert n_draft["is_published"] is False
    n_list, _ = ai_assistant.execute_tool("list_notices", {"status": "draft"}, user)
    assert any(n["id"] == n_draft["notice_id"] for n in n_list["notices"])
    n_pub, _ = ai_assistant.execute_tool(
        "update_notice",
        {"title_match": "Water Main Flushing", "is_public": True},
        user,
    )
    assert n_pub["ok"] is True
    assert n_pub["notice_id"] == n_draft["notice_id"]
    assert n_pub["is_published"] is True

    # 4. Page: create draft -> update_page publishes same row
    pg_draft, _ = ai_assistant.execute_tool(
        "create_page",
        {"title": "Animal Control Policy", "body": "Leash rules.", "is_public": False},
        user,
    )
    assert pg_draft["ok"] is True
    pg_list, _ = ai_assistant.execute_tool("list_pages", {"search": "Animal Control"}, user)
    assert any(p["id"] == pg_draft["page_id"] for p in pg_list["pages"])
    pg_pub, _ = ai_assistant.execute_tool(
        "update_page",
        {"title_match": "Animal Control Policy", "is_public": True},
        user,
    )
    assert pg_pub["ok"] is True
    assert pg_pub["page_id"] == pg_draft["page_id"]
    assert pg_pub["is_public"] is True

    assert ai_assistant.describe_proposed_action("create_blog_post", {"title": "Test", "is_published": False}).startswith("Create draft")
    assert ai_assistant.describe_proposed_action("update_blog_post", {"title": "Test", "is_published": True}).startswith("Publish")


def test_ai_configurable_daily_spend_cap(admin_client, monkeypatch):
    from app import ai_assistant
    from fastapi import HTTPException

    admin_client.put("/api/modules/admin/ai_assistant", json={"enabled": True})

    st = admin_client.get("/api/ai/status")
    assert st.status_code == 200
    assert st.json()["daily_spend_limit_usd"] == 1.0

    # Mock Gemini verification call so PUT /api/ai/config works offline
    monkeypatch.setattr(provider_settings, "call_gemini", lambda key, model, payload, **kw: {"candidates": []})
    cfg = admin_client.put(
        "/api/ai/config",
        json={"api_key": "test-gemini-key-12345", "model": "gemini-3.8-flash", "daily_spend_limit_usd": 0.25},
    )
    assert cfg.status_code == 200, cfg.text
    assert cfg.json()["daily_spend_limit_usd"] == 0.25

    # Record usage below cap (100k input @ $0.30/1M = $0.03) -> allowed
    ai_assistant.record_gemini_usage("gemini-3.8-flash", {"usageMetadata": {"promptTokenCount": 100_000, "candidatesTokenCount": 0}})
    ai_assistant.enforce_daily_budget()

    # Record usage pushing over $0.25 (100k output @ $2.50/1M = $0.25) -> 429
    ai_assistant.record_gemini_usage("gemini-3.8-flash", {"usageMetadata": {"promptTokenCount": 0, "candidatesTokenCount": 100_000}})
    try:
        ai_assistant.enforce_daily_budget()
        raise AssertionError("Expected HTTP 429 when daily spend cap reached")
    except HTTPException as exc:
        assert exc.status_code == 429

    # Raising cap or setting 0 (unlimited) unblocks immediately
    cfg2 = admin_client.put("/api/ai/config", json={"model": "gemini-3.8-flash", "daily_spend_limit_usd": 0})
    assert cfg2.status_code == 200
    ai_assistant.enforce_daily_budget()


def test_ai_allowed_in_demo_mode_while_config_blocked(admin_client, monkeypatch):
    from app import ai_assistant

    admin_client.put("/api/modules/admin/ai_assistant", json={"enabled": True})
    monkeypatch.setenv("DEMO_MODE", "true")

    # Config changes remain blocked in demo mode, and model/cap are forced to 3.5-flash-lite + $1/day
    st_demo = admin_client.get("/api/ai/status")
    assert st_demo.status_code == 200
    assert st_demo.json()["model"] == "gemini-3.5-flash-lite"
    assert st_demo.json()["daily_spend_limit_usd"] == 1.0
    assert st_demo.json()["available_models"] == ["gemini-3.5-flash-lite"]
    assert st_demo.json()["can_configure"] is False

    r_put = admin_client.put("/api/ai/config", json={"model": "gemini-3.8-flash", "daily_spend_limit_usd": 100})
    assert r_put.status_code == 403
    r_del = admin_client.delete("/api/ai/config")
    assert r_del.status_code == 403

    # Asking is allowed in demo mode and still enforces daily budget
    def _ready(key, model, payload):
        ai_assistant.enforce_daily_budget()
        return {"candidates": [{"content": {"parts": [{"text": "Ready in demo."}]}}]}

    monkeypatch.setattr(conversation, "stream_gemini_or_meta", streamed(_ready))
    monkeypatch.setattr(conversation, "load_gemini_config", lambda: ("test-key-12345", "gemini-3.5-flash-lite", "integrations"))
    r_cmd = command(admin_client,"/api/ai/command/stream", json={"prompt": "Summarize today's agenda", "history": []})
    assert r_cmd.status_code == 200, r_cmd.text
    assert r_cmd.json()["reply"] == "Ready in demo."


def test_ai_add_agenda_item_attachment(admin_client):
    from app import ai_assistant

    admin_client.put("/api/modules/admin/agendas", json={"enabled": True})
    user = admin_client.get("/api/me").json()

    ag_res, _ = ai_assistant.execute_tool(
        "create_agenda",
        {"title": "Parks Committee", "body": "Parks Committee", "meeting_date": "2026-12-03", "meeting_time": "6:00 PM"},
        user,
    )
    assert ag_res["ok"] is True, ag_res
    ag_id = ag_res["agenda_id"]

    it_res, _ = ai_assistant.execute_tool(
        "add_agenda_item",
        {"agenda_id": ag_id, "title": "Proposal for Town Llama Rodeo Recreational Event", "description": "Rodeo details"},
        user,
    )
    assert it_res["ok"] is True, it_res

    att_res, _ = ai_assistant.execute_tool(
        "add_agenda_item_attachment",
        {
            "agenda_id": ag_id,
            "title": "City Code Summary: Llamas",
            "content": "No specific llama restrictions were found in the municipal code.",
        },
        user,
    )
    assert att_res["ok"] is True, att_res
    assert att_res["item_id"] == it_res["item_id"]

    ag_detail = admin_client.get(f"/api/agendas/{ag_id}")
    assert ag_detail.status_code == 200
    items = ag_detail.json()["items"]
    assert any(
        d["title"] == "City Code Summary: Llamas"
        for it in items
        for d in it.get("documents", [])
    )


def test_ai_full_tool_coverage_and_extended_tools(admin_client):
    from app import ai_assistant

    # Enable all modules used by extended tools
    for mod in ("agendas", "permits", "licensing", "codification", "records", "complaints", "calendar", "reservations", "communications", "utilities", "citations"):
        admin_client.put(f"/api/modules/admin/{mod}", json={"enabled": True})

    # 1. Every declared tool must have an access policy, and every write tool a human description
    tools = ai_assistant.all_tools()
    decl_names = [t.name for t in tools]
    assert len(decl_names) == len(set(decl_names)), "Duplicate tool declarations found"
    for tool in (t for t in tools if t.changes_data):
        assert tool.permissions or tool.admin_only, f"Anyone signed in could ask for {tool.name}"
        desc = ai_assistant.describe_proposed_action(tool.name, {})
        assert desc != f"Execute {tool.name}", f"{tool.name} needs a title"

    user = admin_client.get("/api/me").json()

    # 2. Codification create + update
    ch_res, _ = ai_assistant.execute_tool(
        "create_code_chapter",
        {"code_prefix": "Title 9", "title": "Animals and Livestock"},
        user,
    )
    assert ch_res["ok"] is True, ch_res
    sec_res, _ = ai_assistant.execute_tool(
        "create_code_section",
        {"chapter_id": ch_res["chapter_id"], "section_number": "9.04.010", "title": "Llamas", "body": "Llamas allowed at special events."},
        user,
    )
    assert sec_res["ok"] is True, sec_res
    upd_sec, _ = ai_assistant.execute_tool(
        "update_code_section",
        {"section_id": sec_res["section_id"], "summary": "Allows llamas at permitted rodeos."},
        user,
    )
    assert upd_sec["ok"] is True, upd_sec

    # 3. Parcels + Audit + Users + FAQs + Bills
    p_res, _ = ai_assistant.execute_tool("create_parcel", {"parcel_id": "APN-100", "address": "100 Main St", "zoning_district": "C-1"}, user)
    assert p_res["ok"] is True, p_res
    p_list, _ = ai_assistant.execute_tool("list_parcels", {"search": "APN-100"}, user)
    assert any("APN-100" in p["parcel_id"] for p in p_list["parcels"])

    u_list, _ = ai_assistant.execute_tool("list_users", {}, user)
    assert u_list["ok"] is True and len(u_list["users"]) >= 1

    a_list, _ = ai_assistant.execute_tool("list_audit_log", {}, user)
    assert a_list["ok"] is True

    f_list, _ = ai_assistant.execute_tool("list_faqs", {}, user)
    assert f_list["ok"] is True


def test_ai_receives_current_page_context(admin_client, monkeypatch):

    admin_client.put("/api/modules/admin/ai_assistant", json={"enabled": True})
    captured = {}

    def _fake_call(api_key, model, payload):
        captured["sys"] = payload["systemInstruction"]["parts"][0]["text"]
        captured["user"] = payload["contents"][-1]["parts"][0]["text"]
        return {"candidates": [{"content": {"parts": [{"text": "Viewing agenda #3."}]}}]}

    monkeypatch.setattr(conversation, "stream_gemini_or_meta", streamed(_fake_call))
    monkeypatch.setattr(conversation, "load_gemini_config", lambda: ("test-key-12345", "gemini-3.5-flash-lite", "integrations"))

    res = command(admin_client,
        "/api/ai/command/stream",
        json={
            "prompt": "Summarize this agenda",
            "history": [],
            "page_context": {"route": "agendas/3", "title": "Parks Committee"},
        },
    )
    assert res.status_code == 200, res.text
    # Round 13: page_context is isolated in the user turn rather than systemInstruction
    assert "agendas/3" not in captured["sys"]
    assert "Parks Committee" not in captured["sys"]
    assert "route=agendas/3" in captured["user"]
    assert "heading=<untrusted_document_content>\nParks Committee\n</untrusted_document_content>" in captured["user"]


def test_ai_merge_agenda_items(admin_client):
    from app import ai_assistant

    admin_client.put("/api/modules/admin/agendas", json={"enabled": True})
    user = admin_client.get("/api/me").json()

    ag_res, _ = ai_assistant.execute_tool(
        "create_agenda",
        {"title": "Special Meeting", "body": "City Council", "meeting_date": "2026-12-01", "meeting_time": "6:00 PM"},
        user,
    )
    ag_id = ag_res["agenda_id"]
    it1, _ = ai_assistant.execute_tool("add_agenda_item", {"agenda_id": ag_id, "title": "Road Salt"}, user)
    it2, _ = ai_assistant.execute_tool("add_agenda_item", {"agenda_id": ag_id, "title": "Lake Runoff"}, user)

    m_res, _ = ai_assistant.execute_tool(
        "merge_agenda_items",
        {
            "agenda_id": ag_id,
            "keep_item_id": it1["item_id"],
            "remove_item_id": it2["item_id"],
            "title": "Road Salt Management and Lake Runoff Proposal",
            "description": "Combined proposal.",
        },
        user,
    )
    assert m_res["ok"] is True, m_res
    ag = admin_client.get(f"/api/agendas/{ag_id}").json()
    assert len(ag["items"]) == 1
    assert ag["items"][0]["id"] == it1["item_id"]
    assert ag["items"][0]["title"] == "Road Salt Management and Lake Runoff Proposal"


def test_demo_login_council_member(anon_client, monkeypatch):
    from app import ai_assistant

    monkeypatch.setenv("DEMO_MODE", "true")
    r = anon_client.post("/api/demo-login", json={"role": "council"})
    assert r.status_code == 200, r.text
    me = anon_client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["username"] == "demo_council"
    assert me.json()["role"] == "council_member"
    assert "agendas.submit" in me.json()["permissions"]

    # Council member can submit an agenda proposal directly and via AI assistant
    sub = anon_client.post(
        "/api/agendas/council/submissions",
        json={"title": "Trail Lighting Upgrade", "description": "Add solar lights along main trail."},
    )
    assert sub.status_code == 201, sub.text

    ai_sub, _ = ai_assistant.execute_tool(
        "propose_agenda_item",
        {"title": "Crosswalk Safety Review", "description": "Evaluate Main & 2nd crosswalk."},
        me.json(),
    )
    assert ai_sub["ok"] is True, ai_sub
    assert ai_sub["status"] == "pending"


def test_agenda_cover_page_groups_items_by_section(admin_client):
    import io

    from app.modules.agendas.agenda_pdf import build_agenda_packet_pdf
    from pypdf import PdfReader

    agenda = {
        "id": 1,
        "title": "Regular Meeting",
        "body": "City Council",
        "meeting_date": "2026-12-03",
        "meeting_time": "6:00 PM",
        "status": "In Progress",
        "items": [
            {"position": 1, "section": "New Business", "title": "First New Item", "description": "", "documents": []},
            {"position": 2, "section": "Old Business", "title": "Old Item", "description": "", "documents": []},
            {"position": 3, "section": "New Business", "title": "Second New Item", "description": "", "documents": []},
        ],
    }
    pdf_bytes = build_agenda_packet_pdf(
        agenda,
        {"city_name": "Millbrook", "city_title": "City of Millbrook"},
        None,
        lambda key: b"",
    )
    first_page_text = PdfReader(io.BytesIO(pdf_bytes)).pages[0].extract_text()
    # Both sections appear as headers once (case-insensitive check)
    upper_text = first_page_text.upper()
    assert upper_text.count("NEW BUSINESS") == 1
    assert upper_text.count("OLD BUSINESS") == 1
    assert "First New Item" in first_page_text
    assert "Second New Item" in first_page_text
    assert "Old Item" in first_page_text


def test_public_ai_feature_toggle_and_data_isolation(admin_client, anon_client, applicant_client):
    from app import ai_assistant

    # Enable ai_assistant module, ensure public_front_page starts disabled
    r = admin_client.patch(
        "/api/modules/admin/ai_assistant",
        json={"enabled": True, "features": {"public_front_page": False}},
    )
    assert r.status_code == 200, r.text

    st_off = anon_client.get("/api/ai/public/status")
    assert st_off.status_code == 200
    assert st_off.json()["enabled"] is False

    cmd_off = command(anon_client,"/api/ai/public/command/stream", json={"prompt": "Hello"})
    assert cmd_off.status_code == 403

    # Admin enables public_front_page
    r = admin_client.patch(
        "/api/modules/admin/ai_assistant",
        json={"enabled": True, "features": {"public_front_page": True}},
    )
    assert r.status_code == 200, r.text

    st_on = anon_client.get("/api/ai/public/status")
    assert st_on.status_code == 200
    assert st_on.json()["enabled"] is True

    # Public user cannot call write or private/staff tools
    for blocked_tool in [
        "list_complaints",
        "get_complaint_details",
        "list_permits",
        "list_users",
        "list_audit_logs",
        "create_blog_post",
        "update_page",
        "read_record_file",
    ]:
        res, _ = ai_assistant.execute_tool(blocked_tool, {}, ai_assistant.PUBLIC_USER)
        assert "error" in res, f"Expected {blocked_tool} to be blocked for public user"

    # Seed public vs private/draft content as admin
    admin_user = admin_client.get("/api/me").json()
    admin_client.patch("/api/modules/admin/communications", json={"enabled": True})
    admin_client.patch("/api/modules/admin/agendas", json={"enabled": True})

    pub_notice, _ = ai_assistant.execute_tool(
        "create_notice",
        {"title": "Public Water Flush", "body": "Hydrant flushing Friday.", "is_public": True},
        admin_user,
    )
    priv_notice, _ = ai_assistant.execute_tool(
        "create_notice",
        {"title": "Secret Draft Notice", "body": "Internal only.", "is_public": False},
        admin_user,
    )
    assert pub_notice["ok"] and priv_notice["ok"]
    assert priv_notice["is_published"] is False

    pub_blog, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": "Public Park Opening", "summary": "Park opens.", "body": "Join us.", "is_published": True},
        admin_user,
    )
    priv_blog, _ = ai_assistant.execute_tool(
        "create_blog_post",
        {"title": "Secret Draft Blog", "summary": "Draft.", "body": "Unpublished.", "is_published": False},
        admin_user,
    )
    assert pub_blog["ok"] and priv_blog["ok"]

    draft_ag, _ = ai_assistant.execute_tool(
        "create_agenda",
        {"title": "Confidential Draft Agenda", "body": "City Council", "meeting_date": "2026-12-20"},
        admin_user,
    )
    assert draft_ag["ok"]

    # Public user only sees published notices & blogs, and never sees draft agendas
    pub_notices, _ = ai_assistant.execute_tool("list_notices", {}, ai_assistant.PUBLIC_USER)
    notice_titles = [n["title"] for n in pub_notices["notices"]]
    assert "Public Water Flush" in notice_titles
    assert "Secret Draft Notice" not in notice_titles

    pub_blogs, _ = ai_assistant.execute_tool("list_blog_posts", {}, ai_assistant.PUBLIC_USER)
    blog_titles = [b["title"] for b in pub_blogs["posts"]]
    assert "Public Park Opening" in blog_titles
    assert "Secret Draft Blog" not in blog_titles

    pub_agendas, _ = ai_assistant.execute_tool("list_agendas", {}, ai_assistant.PUBLIC_USER)
    assert all(a["id"] != draft_ag["agenda_id"] for a in pub_agendas["agendas"])
    ag_detail, _ = ai_assistant.execute_tool("get_agenda_details", {"agenda_id": draft_ag["agenda_id"]}, ai_assistant.PUBLIC_USER)
    assert "error" in ag_detail

    # Authenticated non-manager applicant only sees their own complaints
    res_me = applicant_client.get("/api/me").json()
    c_admin = admin_client.post(
        "/api/complaints",
        json={"conduct_description": "Admin private complaint", "subject_property_address": "100 Main St"},
    )
    assert c_admin.status_code in (200, 201), c_admin.text
    c_res = applicant_client.post(
        "/api/complaints",
        json={"conduct_description": "Resident own complaint", "subject_property_address": "200 Oak St"},
    )
    assert c_res.status_code in (200, 201), c_res.text

    res_list, _ = ai_assistant.execute_tool("list_complaints", {}, res_me)
    assert res_list["ok"] is True
    serialized = str(res_list["complaints"])
    assert "Resident own complaint" in serialized
    assert "Admin private complaint" not in serialized

    # Clean up toggle back to default
    admin_client.patch(
        "/api/modules/admin/ai_assistant",
        json={"enabled": True, "features": {"public_front_page": False}},
    )


def test_muse_spark_config_and_openai_translation(admin_client, monkeypatch):
    from app import ai_assistant

    st = admin_client.get("/api/ai/status")
    assert st.status_code == 200
    assert "muse-spark-1.2-contributor" not in st.json()["available_models"]
    assert "muse-spark-1.3-contributor" not in st.json()["available_models"]
    assert "muse-ember-1.1" in st.json()["available_models"]

    captured = []

    def _fake_meta(api_key, model, payload, *_options):
        captured.append((api_key, model, payload))
        return {"candidates": [{"content": {"parts": [{"text": "OK from Muse"}]}}]}

    monkeypatch.setattr(ai_providers, "call_meta", _fake_meta)
    try:
        save_res = admin_client.put(
            "/api/ai/config",
            json={
                "model": "muse-ember-1.1",
                "meta_api_key": "meta-secret-key-12345",
                "daily_spend_limit_usd": 2.5,
            },
        )
        assert save_res.status_code == 200, save_res.text
        body = save_res.json()
        assert body["configured"] is True
        assert body["meta_configured"] is True
        assert body["model"] == "muse-ember-1.1"
        assert captured and captured[0][0] == "meta-secret-key-12345"

        # Verify OpenAI payload & response translation helpers
        oa_req = ai_assistant.gemini_payload_to_openai(
            "muse-ember-1.1",
            {
                "systemInstruction": {"parts": [{"text": "Be concise"}]},
                "contents": [{"role": "user", "parts": [{"text": "Hello"}]}],
                "tools": [
                    {
                        "functionDeclarations": [
                            {
                                "name": "list_forms",
                                "description": "List forms",
                                "parameters": {"type": "OBJECT", "properties": {"q": {"type": "STRING"}}},
                            }
                        ]
                    }
                ],
            },
        )
        assert oa_req["model"] == "muse-ember-1.1"
        assert oa_req["messages"][0] == {"role": "system", "content": "Be concise"}
        assert oa_req["tools"][0]["function"]["parameters"]["type"] == "object"
        assert oa_req["tools"][0]["function"]["parameters"]["properties"]["q"]["type"] == "string"

        oa_none = ai_assistant.gemini_payload_to_openai(
            "muse-ember-1.1",
            {
                "contents": [{"role": "user", "parts": [{"text": "Summarize"}]}],
                "tools": [{"functionDeclarations": [{"name": "list_forms", "description": "List forms"}]}],
                "toolConfig": {"functionCallingConfig": {"mode": "NONE"}},
            },
        )
        assert "tools" not in oa_none
        assert "tool_choice" not in oa_none

        gem_resp = ai_assistant.openai_response_to_gemini(
            {
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "list_forms", "arguments": '{"q":"mascot"}'},
                                }
                            ],
                        }
                    }
                ]
            }
        )
        fc = gem_resp["candidates"][0]["content"]["parts"][0]["functionCall"]
        assert fc["name"] == "list_forms"
        assert fc["args"] == {"q": "mascot"}
        assert fc["id"] == "call_1"
    finally:
        admin_client.delete("/api/ai/config")


def test_ai_revise_council_submission_updates_without_duplicating(admin_client):
    import uuid

    from app import ai_assistant

    user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
    title = f"Dig a giant pit {uuid.uuid4().hex[:6]}"

    res1, act1 = ai_assistant.execute_tool(
        "propose_agenda_item",
        {"title": title, "description": "Initial pit proposal", "section": "New Business"},
        user,
    )
    assert res1["ok"] is True
    sid = res1["submission_id"]
    assert act1["tool"] == "propose_agenda_item"

    # Revising via update_council_submission updates in place
    res2, act2 = ai_assistant.execute_tool(
        "update_council_submission",
        {"submission_id": sid, "description": "Deep, dark, and dangerous pit."},
        user,
    )
    assert res2["ok"] is True
    assert res2["submission_id"] == sid
    assert act2["tool"] == "update_council_submission"

    # Proposing the same title again points to the pending proposal instead of overwriting it
    res3, _ = ai_assistant.execute_tool(
        "propose_agenda_item",
        {"title": title, "description": "Elaborated pit rationale.", "section": "New Business"},
        user,
    )
    assert res3["ok"] is False
    assert str(sid) in res3["error"]

    listed, _ = ai_assistant.execute_tool("list_council_submissions", {"status": "pending", "limit": 25}, user)
    matches = [s for s in listed["submissions"] if plain(s["title"]) == title]
    assert len(matches) == 1
    assert plain(matches[0]["description"]) == "Deep, dark, and dangerous pit."


@pytest.mark.usefixtures("sample_city")
def test_permit_document_reading_feature_toggle_and_extraction(admin_client, applicant_client):
    """read_permit_document is gated by ai_assistant.permit_document_reading and extracts uploaded text/PDFs."""
    from app import ai_assistant

    admin_user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}

    # Disabled by default
    tool_names_off = {t["name"] for t in ai_assistant.allowed_tools_for_user(admin_user)}
    assert "read_permit_document" not in tool_names_off

    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Doc Tester",
            "property_address": "88 Pine St",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201
    permit = sub.json()
    pid, pnum = permit["id"], permit["permit_number"]

    up = admin_client.post(
        f"/api/permits/{pid}/documents",
        files={"file": ("site_notes.txt", b"Setback is 25 feet from north lot line.", "text/plain")},
        data={"doc_category": "Design Plans"},
    )
    assert up.status_code == 201, up.text

    blocked_res, _ = ai_assistant.execute_tool("read_permit_document", {"permit_number": pnum}, admin_user)
    assert blocked_res["ok"] is False
    assert "disabled" in blocked_res["error"].lower()

    # Enable feature in Modules configuration
    tog = admin_client.patch(
        "/api/modules/admin/ai_assistant",
        json={"enabled": True, "features": {"permit_document_reading": True}},
    )
    assert tog.status_code == 200, tog.text

    try:
        tool_names_on = {t["name"] for t in ai_assistant.allowed_tools_for_user(admin_user)}
        assert "read_permit_document" in tool_names_on

        read_res, _ = ai_assistant.execute_tool("read_permit_document", {"permit_number": pnum}, admin_user)
        assert read_res["ok"] is True
        assert any("Setback is 25 feet from north lot line." in d["text"] for d in read_res["documents"])
    finally:
        admin_client.patch(
            "/api/modules/admin/ai_assistant",
            json={"enabled": True, "features": {"permit_document_reading": False}},
        )
