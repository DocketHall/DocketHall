"""Regression tests for Round 95 codification bulk import & worker security hardening."""
from __future__ import annotations

import asyncio
import pathlib
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app.codification import bulk_import, bulk_workers  # noqa: E402


class _FakeResult:
    def __init__(self, rows=None, rowcount=0):
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0), rowcount=1)
        return _FakeResult([], rowcount=1)

    @contextmanager
    def transaction(self):
        yield


class SecurityRound95Tests(unittest.TestCase):
    def test_upsert_section_tree_depth_node_limit_and_parent_cycle_check(self):
        conn = _FakeConn([])
        stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
        with self.assertRaises(HTTPException) as ctx_depth:
            bulk_import._upsert_section_tree(
                conn, 1, [{"section_number": "1.01"}], None, True, {"username": "admin"}, stats, {}, "ch1",
                depth=bulk_import._MAX_TREE_DEPTH + 1,
            )
        self.assertEqual(ctx_depth.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx_nodes:
            bulk_import._upsert_section_tree(
                conn, 1, [{"section_number": "1.01"}], None, True, {"username": "admin"}, stats, {}, "ch1",
                node_counter=[bulk_import._MAX_TREE_NODES],
            )
        self.assertEqual(ctx_nodes.exception.status_code, 400)

        # Overwriting an existing section calls _validate_parent_ref
        conn_ovr = _FakeConn([
            [(0,)],
            [(10, None, "section", "Old Title", "", "", "", "", "", "")],
        ])
        with (
            patch("api.app.codification.routes._validate_parent_ref") as val_mock,
            self.assertRaises(HTTPException) as ctx_cyc,
        ):
            val_mock.side_effect = HTTPException(status_code=400, detail="cycle")
            bulk_import._upsert_section_tree(
                conn_ovr, 1, [{"section_number": "1.01", "title": "New"}], 99, True, {"username": "admin"}, stats, {}, "ch1"
            )
        self.assertEqual(ctx_cyc.exception.status_code, 400)
        val_mock.assert_called_once_with(conn_ovr, 1, 10, 99)

        routes_src = (ROOT / "api" / "app" / "codification" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("NOT (cs.id = ANY(sub.path))", routes_src)

    def test_import_code_pdfs_rejects_oversized_cumulative_upload_during_read(self):
        up1 = MagicMock(filename="a.pdf")
        up1.read = AsyncMock(return_value=b"%PDF-" + b"a" * (bulk_import.MAX_ZIP_UNCOMPRESSED_BYTES // 2 + 100))
        up2 = MagicMock(filename="b.pdf")
        up2.read = AsyncMock(return_value=b"%PDF-" + b"b" * (bulk_import.MAX_ZIP_UNCOMPRESSED_BYTES // 2 + 100))

        with (
            patch.object(bulk_import, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx,
        ):
            asyncio.run(bulk_import.import_code_pdfs(files=[up1, up2], user={"username": "admin"}))
        self.assertEqual(ctx.exception.status_code, 413)

    def test_bulk_section_delete_cleans_inline_section_images(self):
        conn = _FakeConn([
            [(10,), (11,)],                         # target_ids
            [(10, "k10.pdf"), (11, "")],            # del_rows
            [],                                     # DELETE FROM code_sections
        ])

        @contextmanager
        def _ctx():
            yield conn

        removed = []
        with (
            patch.object(bulk_workers, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(bulk_workers, "record_audit"),
            patch.object(bulk_workers, "_remove_storage_objects", side_effect=removed.extend),
            patch("api.app.codification.routes._collect_section_image_keys", return_value=["codification/images/11/abc.png"]) as col_mock,
        ):
            res = bulk_workers._bulk_section_action_worker(
                bulk_workers.BulkSectionActionIn(section_ids=[10], action="delete"),
                {"username": "admin"},
            )
        col_mock.assert_called_once_with([10, 11])
        self.assertEqual(removed, ["k10.pdf", "codification/images/11/abc.png"])
        self.assertEqual(res["affected"], 1)

    def test_bulk_import_linked_pdfs_enforces_batch_limit(self):
        with self.assertRaises(ValidationError):
            bulk_workers.BulkImportLinkedIn(limit=51)

        conn = _FakeConn([[]])

        @contextmanager
        def _ctx():
            yield conn

        with (
            patch.object(bulk_workers, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()),
            patch.object(bulk_workers, "record_audit"),
        ):
            bulk_workers._run_bulk_linked_worker(bulk_workers.BulkImportLinkedIn(limit=25, offset=10), {"username": "admin"})
        q, p = conn.executed[0]
        self.assertIn("LIMIT %s OFFSET %s", str(q))
        self.assertEqual(p, (25, 10))


if __name__ == "__main__":
    unittest.main()
