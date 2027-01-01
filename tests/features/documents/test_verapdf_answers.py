"""What the full PDF/UA check answers when veraPDF is missing, fails or says something unexpected."""
import subprocess
from types import SimpleNamespace

import pytest

from app.pdf import verapdf
from tests.support.payments import ok
from tests.support.platform import PDF


def _check(client):
    return ok(client.post("/api/pdf/verapdf", files={"file": ("a.pdf", PDF, "application/pdf")}))


def test_a_server_without_verapdf_says_so(admin_client, monkeypatch):
    monkeypatch.setattr(verapdf, "find_verapdf_binary", lambda: None)
    answer = _check(admin_client)
    assert (answer["available"], answer["compliant"]) == (False, None)
    assert "not installed" in answer["message"]


@pytest.mark.parametrize(("printed", "rule"), [(b"not json", "parse_error"), (b"{}", "no_job")])
def test_a_report_that_cannot_be_read_does_not_pass(admin_client, monkeypatch, printed, rule):
    monkeypatch.setattr(verapdf, "find_verapdf_binary", lambda: "verapdf")
    monkeypatch.setattr(verapdf, "run_limited", lambda *_, **__: SimpleNamespace(stdout=printed))
    answer = _check(admin_client)
    assert (answer["compliant"], [issue["rule"] for issue in answer["issues"]]) == (False, [rule])


@pytest.mark.parametrize(("error", "compliant"), [(subprocess.TimeoutExpired("verapdf", 1), False), (OSError("gone"), None)])
def test_a_check_that_did_not_finish_does_not_pass(admin_client, monkeypatch, error, compliant):
    def fails(*_, **__):
        raise error

    monkeypatch.setattr(verapdf, "find_verapdf_binary", lambda: "verapdf")
    monkeypatch.setattr(verapdf, "run_limited", fails)
    assert _check(admin_client)["compliant"] is compliant
