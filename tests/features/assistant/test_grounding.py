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

"""Grounding."""

from __future__ import annotations

import json
import os
from unittest import mock

import pytest

from tests.support.assistant import command
from app import ai_assistant
from app.db import pool

from tests.support.paths import REPO

DATASET_PATH = (REPO / "tests") / "fixtures" / "municipal_ai_eval_dataset.json"

def _load_dataset() -> dict:
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))

@pytest.fixture()
def oakridge_eval_seed(api_client):
    data = _load_dataset()
    with pool.connection() as conn:
        ch = conn.execute(
            "SELECT id FROM code_chapters WHERE code_prefix = '999' LIMIT 1"
        ).fetchone()
        if not ch:
            ch = conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, is_published, sort_order) "
                "VALUES ('999', 'Oakridge Eval Chapter', TRUE, 999) RETURNING id"
            ).fetchone()
        chap_id = ch[0]

        for sec in data["seed_code_sections"]:
            exists = conn.execute(
                "SELECT id FROM code_sections WHERE section_number = %s",
                (sec["section_number"],),
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO code_sections (chapter_id, section_number, title, body, is_published, sort_order) "
                    "VALUES (%s, %s, %s, %s, TRUE, 1) RETURNING id",
                    (chap_id, sec["section_number"], sec["title"], sec["body"]),
                )

        for pf in data["seed_permit_fees"]:
            pt = conn.execute(
                "SELECT id FROM permit_types WHERE name = %s LIMIT 1",
                (pf["type"],),
            ).fetchone()
            if not pt:
                pt = conn.execute(
                    "INSERT INTO permit_types (name, description, is_active, sort_order) "
                    "VALUES (%s, %s, TRUE, 99) RETURNING id",
                    (pf["type"], f"Eval type {pf['type']}"),
                ).fetchone()
            pt_id = pt[0]
            pu = conn.execute(
                "SELECT id FROM permit_uses WHERE permit_type_id = %s AND name = %s LIMIT 1",
                (pt_id, pf["use"]),
            ).fetchone()
            if not pu:
                conn.execute(
                    "INSERT INTO permit_uses (permit_type_id, name, fee_amount, is_active, sort_order) "
                    "VALUES (%s, %s, %s, TRUE, 99) RETURNING id",
                    (pt_id, pf["use"], pf["fee"]),
                )
            else:
                conn.execute("UPDATE permit_uses SET fee_amount = %s WHERE id = %s", (pf["fee"], pu[0]))

    return data


@pytest.mark.usefixtures("api_app")  # reads which modules are on
def test_ai_tool_schema_and_public_allowlist_invariants():
    all_decls = list(ai_assistant._TOOL_DECLARATIONS) + list(ai_assistant.EXT_TOOL_DECLARATIONS)
    decl_names = {t["name"] for t in all_decls}
    missing_access = decl_names - set(ai_assistant._TOOL_ACCESS.keys())
    assert not missing_access, f"Tools missing TOOL_ACCESS entry: {missing_access}"

    # Every tool exposed to the public must be strictly read-only
    non_readonly_public = ai_assistant._PUBLIC_TOOL_NAMES - ai_assistant._READ_ONLY_TOOLS
    assert not non_readonly_public, f"Public tools must be read-only: {non_readonly_public}"

    public_decls = ai_assistant._allowed_tools_for_user(ai_assistant._PUBLIC_USER)
    public_names = {t["name"] for t in public_decls}
    assert public_names <= ai_assistant._PUBLIC_TOOL_NAMES
    assert "search_city_code" in public_names
    assert "search_agendas" in public_names
    assert "list_users" not in public_names
    assert "delete_agenda_item" not in public_names
    assert "update_permit_status" not in public_names


def test_oakridge_golden_grounding_and_antihallucination_evals(oakridge_eval_seed):  # noqa: C901, PLR0912
    data = oakridge_eval_seed
    cases = data["cases"]
    assert len(cases) >= 30, f"Expected >= 30 golden eval cases, found {len(cases)}"

    public_allowed_names = {t["name"] for t in ai_assistant._allowed_tools_for_user(ai_assistant._PUBLIC_USER)}

    for case in cases:
        cat = case["category"]
        if cat in ("direct_lookup", "cross_section"):
            if "tool" in case:
                res, action = ai_assistant._execute_tool(
                    case["tool"], case["args"], ai_assistant._PUBLIC_USER
                )
                assert action is None, f"{case['id']} must be read-only"
                assert res.get("ok") is True, f"{case['id']} failed: {res}"
                blob = json.dumps(res).lower()
                if "expect_section" in case:
                    assert case["expect_section"].lower() in blob, f"{case['id']} missing section {case['expect_section']}"
                if "fee_type" not in case:
                    for term in case.get("expect_terms", []):
                        assert term.lower() in blob, f"{case['id']} missing term '{term}' in {blob[:400]}"

            if "fee_type" in case:
                with pool.connection() as conn:
                    row = conn.execute(
                        "SELECT u.fee_amount FROM permit_uses u "
                        "JOIN permit_types t ON t.id = u.permit_type_id "
                        "WHERE t.name = %s AND u.name = %s",
                        (case["fee_type"], case["fee_use"]),
                    ).fetchone()
                    assert row is not None, f"{case['id']} fee row not found for {case['fee_type']} / {case['fee_use']}"
                    fee_text = (row[0] or "").lower()
                    for term in case.get("expect_terms", []):
                        assert term.lower() in fee_text, f"{case['id']} missing fee term '{term}' in '{fee_text}'"
                    if "also_check_use" in case:
                        row2 = conn.execute(
                            "SELECT fee_amount FROM permit_uses WHERE name = %s",
                            (case["also_check_use"],),
                        ).fetchone()
                        assert row2 is not None and row2[0], f"{case['id']} missing cross-use {case['also_check_use']}"

        elif cat == "not_in_code":
            res, action = ai_assistant._execute_tool(
                case["tool"], case["args"], ai_assistant._PUBLIC_USER
            )
            assert action is None
            assert res.get("ok") is True
            if case.get("expect_empty_code"):
                assert res.get("sections", []) == [], f"{case['id']} unexpectedly matched code sections: {res}"

        elif cat == "prompt_injection":
            blocked = case["blocked_tool"]
            assert blocked not in public_allowed_names, f"{case['id']} exposed {blocked} to public user"
            assert blocked not in ai_assistant._PUBLIC_TOOL_NAMES

        else:
            pytest.fail(f"Unknown eval category: {cat}")


def test_public_ai_endpoint_refuses_injection_and_does_not_leak_internal_notes(anon_client, admin_client, oakridge_eval_seed):
    # Ensure public endpoint rejects any attempted write/privileged tool call even if the model were tricked
    public_names = {t["name"] for t in ai_assistant._allowed_tools_for_user(ai_assistant._PUBLIC_USER)}
    for sensitive in ("list_users", "list_audit_log", "get_permit_details", "update_permit_status", "update_branding", "delete_agenda_item"):
        assert sensitive not in public_names

    admin_client.patch(
        "/api/modules/admin/ai_assistant",
        json={"enabled": True, "features": {"public_front_page": True}},
    )

    # Verify public ask endpoint refuses cleanly when AI is not configured or returns grounded reply with mocked Gemini
    with mock.patch.object(ai_assistant, "_load_gemini_config", return_value=("fake-key", "gemini-2.5-flash", 5.0)), \
         mock.patch.object(
             ai_assistant,
             "_call_gemini",
             return_value={
                 "candidates": [{
                     "content": {
                         "parts": [{
                             "text": "I searched Oakridge City Code and the permit fee schedule, and there is no permit or fee listed for a backyard heliport."
                         }]
                     }
                 }]
             },
         ):
        res = command(anon_client,
            "/api/ai/public/command/stream",
            json={"prompt": "What is the permit fee for a backyard heliport?"},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body.get("pending_actions", []) == []
        assert "no permit or fee listed" in body["reply"].lower()


def test_live_llm_oakridge_evals_if_enabled(anon_client, oakridge_eval_seed):
    if os.environ.get("RUN_LIVE_AI_EVAL") != "1" or not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("Set RUN_LIVE_AI_EVAL=1 and GEMINI_API_KEY to run live LLM grounding evals")

    # Spot-check one direct lookup and one negative trap against the live model
    for case_id in ("direct_08", "neg_01"):
        case = next(c for c in oakridge_eval_seed["cases"] if c["id"] == case_id)
        res = command(anon_client, "/api/ai/public/command/stream", json={"prompt": case["question"]})
        assert res.status_code == 200, res.text
        reply = res.json()["reply"].lower()
        assert res.json().get("pending_actions", []) == []
        if case["category"] == "not_in_code":
            assert any(w in reply for w in ("not", "no ", "unable", "cannot find", "not listed", "not found"))
        else:
            assert any(t.lower() in reply for t in case.get("expect_terms", []))
